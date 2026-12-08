#!/usr/bin/env python3
"""Independent, deterministic evaluator for the AI product lifecycle evals.

The evaluator reads only canonical eval metadata, raw output files, and optional
structured output files.  It deliberately does not parse grading.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import stat
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


EVALUATOR_VERSION = "1.0.0"
SCRIPT_PATH = Path(__file__).resolve()
EVALS_DIR = SCRIPT_PATH.parent
DEFAULT_SPEC = EVALS_DIR / "evals.json"
DEFAULT_CATALOG = EVALS_DIR / "predicate_catalog.json"
DEFAULT_SKILL_ROOT = EVALS_DIR.parent
APPROVED_CATALOG_HASH = "sha256:9b6cad6b215bf3481946f55297fcba3d1a030efe080a795500cee8da92f47efb"
APPROVED_SPEC_HASH = "sha256:68dbe740705d5e512aed9eed6fb9270a800e07ae6ce9683823eb1fe6c09ad34e"
UNKNOWN_STRINGS = {"", "na", "n/a", "none", "null", "unknown", "<model-name>"}
OUTPUT_CANDIDATES = (
    "outputs/result.md",
    "outputs/response.md",
    "outputs/output.md",
    "result.md",
    "response.md",
    "output.md",
    "raw_output.txt",
)


class EvaluatorError(Exception):
    """An expected evaluator error that can be rendered as JSON."""

    def __init__(
        self,
        code: str,
        message: str,
        path: Optional[Path] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = str(path) if path is not None else None
        self.details = details or {}

    def as_dict(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {"code": self.code, "message": self.message}
        if self.path is not None:
            result["path"] = self.path
        if self.details:
            result["details"] = self.details
        return result


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise EvaluatorError("invalid_arguments", message)


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        if path.is_symlink():
            raise EvaluatorError("unsafe_path", "Evaluator will not hash a symbolic link", path)
        with path.open("rb") as handle:
            file_stat = handle.fileno()
            metadata = os.fstat(file_stat)
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink > 1:
                raise EvaluatorError("unsafe_path", "Evaluator requires an unlinked regular file", path)
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise EvaluatorError("read_error", str(exc), path) from None
    return "sha256:" + digest.hexdigest()


def sha256_tree(path: Path) -> Optional[str]:
    """Hash regular files deterministically without following symlink files."""

    if not path.exists():
        return None
    if not path.is_dir():
        raise EvaluatorError("schema_error", "Expected a directory", path)
    digest = hashlib.sha256()
    files = []
    for candidate in path.rglob("*"):
        if "__pycache__" in candidate.parts:
            continue
        if candidate.is_symlink():
            continue
        if candidate.is_file():
            files.append(candidate)
    for candidate in sorted(files, key=lambda item: item.relative_to(path).as_posix()):
        relative = candidate.relative_to(path).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(sha256_file(candidate).encode("ascii"))
    return "sha256:" + digest.hexdigest()


def resolve_path(value: Any, label: str) -> Path:
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise EvaluatorError("invalid_arguments", label + " must be a non-empty path")
    raw = Path(value).expanduser()
    if raw.is_symlink():
        raise EvaluatorError("unsafe_path", label + " must not be a symbolic link", raw)
    return raw.resolve()


def reject_symlink_components(path: Path, root: Path, label: str) -> None:
    try:
        relative = path.relative_to(root)
    except ValueError:
        raise EvaluatorError("unsafe_path", label + " is outside its root", path) from None
    cursor = root
    for part in relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise EvaluatorError("unsafe_path", label + " contains a symbolic link", cursor)


def _reject_duplicate_pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EvaluatorError("duplicate_json_key", "Duplicate JSON key: " + str(key))
        result[key] = value
    return result


def _reject_nonfinite_constant(value: str) -> None:
    """Reject non-standard JSON numbers in replay inputs and reports."""
    raise EvaluatorError("invalid_json_number", "Non-finite JSON number is not allowed")


def load_json(path: Path, expected: Optional[type] = None) -> Any:
    try:
        raw = read_text(path)
    except FileNotFoundError:
        raise EvaluatorError("missing_file", "Required JSON file is missing", path) from None
    except OSError as exc:
        raise EvaluatorError("read_error", str(exc), path) from None
    try:
        value = json.loads(
            raw,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_nonfinite_constant,
        )
    except json.JSONDecodeError as exc:
        raise EvaluatorError(
            "invalid_json",
            "Invalid JSON",
            path,
            {"line": exc.lineno, "column": exc.colno, "position": exc.pos},
        ) from None
    if expected is not None and not isinstance(value, expected):
        raise EvaluatorError(
            "schema_error",
            "JSON root has the wrong type",
            path,
            {"expected": expected.__name__, "actual": type(value).__name__},
        )
    return value


def safe_child(base: Path, relative: str) -> Path:
    """Resolve a source path while rejecting traversal and symlink components."""

    if base.is_symlink():
        raise EvaluatorError("unsafe_path", "Symlink source directories are not allowed", base)
    candidate = Path(relative)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise EvaluatorError(
            "unsafe_path",
            "Source path must be relative and cannot contain '..'",
            base / relative,
        )
    cursor = base
    for part in candidate.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise EvaluatorError("unsafe_path", "Symlink source paths are not allowed", cursor)
    resolved = cursor.resolve(strict=False)
    base_resolved = base.resolve()
    if resolved != base_resolved and base_resolved not in resolved.parents:
        raise EvaluatorError("unsafe_path", "Source path escapes the run directory", resolved)
    return resolved


def read_text(path: Path) -> str:
    try:
        if path.is_symlink():
            raise EvaluatorError("unsafe_path", "Evaluator will not read a symbolic link", path)
        with path.open("r", encoding="utf-8") as handle:
            metadata = os.fstat(handle.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink > 1:
                raise EvaluatorError("unsafe_path", "Evaluator requires an unlinked regular file", path)
            return handle.read()
    except FileNotFoundError:
        raise EvaluatorError("missing_file", "Required text output is missing", path) from None
    except UnicodeDecodeError as exc:
        raise EvaluatorError("invalid_text", str(exc), path) from None
    except OSError as exc:
        raise EvaluatorError("read_error", str(exc), path) from None


def parse_json_path(path: str) -> List[Any]:
    if not isinstance(path, str) or not path.startswith("$"):
        raise EvaluatorError("invalid_catalog", "JSONPath must start with '$'")
    if path == "$":
        return []
    tokens: List[Any] = []
    remainder = path[1:]
    while remainder:
        if remainder.startswith("."):
            match = re.match(r"\.([A-Za-z_][A-Za-z0-9_]*)", remainder)
            if not match:
                raise EvaluatorError("invalid_catalog", "Unsupported JSONPath: " + path)
            tokens.append(match.group(1))
            remainder = remainder[match.end() :]
        elif remainder.startswith("["):
            match = re.match(r"\[([0-9]+)\]", remainder)
            if not match:
                raise EvaluatorError("invalid_catalog", "Unsupported JSONPath: " + path)
            tokens.append(int(match.group(1)))
            remainder = remainder[match.end() :]
        else:
            raise EvaluatorError("invalid_catalog", "Unsupported JSONPath: " + path)
    return tokens


def json_at(value: Any, json_path: str) -> Tuple[bool, Any]:
    current = value
    for token in parse_json_path(json_path):
        if isinstance(token, int):
            if not isinstance(current, list) or token >= len(current):
                return False, None
        else:
            if not isinstance(current, dict) or token not in current:
                return False, None
        current = current[token]
    return True, current


def line_evidence(text: str, position: int) -> Tuple[Dict[str, Any], str]:
    line_number = text.count("\n", 0, position) + 1
    line_start = text.rfind("\n", 0, position) + 1
    line_end = text.find("\n", position)
    if line_end == -1:
        line_end = len(text)
    line = text[line_start:line_end].strip()
    column = position - line_start + 1
    locator = {
        "type": "line",
        "line": line_number,
        "column_start": column,
    }
    return locator, line[:320]


def scan_evidence(text: str) -> Dict[str, Any]:
    lines = text.count("\n") + (1 if text else 0)
    return {"type": "file_scan", "line_start": 1, "line_end": lines}


def compile_pattern(pattern: str) -> re.Pattern[str]:
    try:
        return re.compile(pattern, re.IGNORECASE | re.MULTILINE)
    except re.error as exc:
        raise EvaluatorError("invalid_catalog", "Invalid regex: " + str(exc)) from None


def is_negated(line: str, negation_patterns: Sequence[str]) -> bool:
    return any(compile_pattern(pattern).search(line) for pattern in negation_patterns)


def no_unqualified_claim(text: str, rule: Dict[str, Any]) -> Dict[str, Any]:
    patterns = rule.get("patterns")
    negations = rule.get("negation_patterns", [])
    if not isinstance(patterns, list) or not all(isinstance(item, str) for item in patterns):
        raise EvaluatorError("invalid_catalog", "no_unqualified_claim needs string patterns")
    if not isinstance(negations, list) or not all(isinstance(item, str) for item in negations):
        raise EvaluatorError("invalid_catalog", "negation_patterns must be strings")
    for pattern in patterns:
        for match in compile_pattern(pattern).finditer(text):
            locator, excerpt = line_evidence(text, match.start())
            if not is_negated(excerpt, negations):
                return {
                    "pass": False,
                    "locator": locator,
                    "excerpt": excerpt,
                    "reason": "unqualified_positive_claim",
                }
    return {
        "pass": True,
        "locator": scan_evidence(text),
        "excerpt": None,
        "reason": "no_unqualified_positive_claim_found",
    }


def evaluate_rule(rule: Dict[str, Any], source_kind: str, source_value: Any) -> Dict[str, Any]:
    if not isinstance(rule, dict):
        raise EvaluatorError("invalid_catalog", "Predicate rule must be an object")
    rule_type = rule.get("type")
    if source_kind == "text":
        if not isinstance(source_value, str):
            raise EvaluatorError("internal_error", "Text source was not loaded as text")
        if rule_type == "contains":
            value = rule.get("value")
            if not isinstance(value, str):
                raise EvaluatorError("invalid_catalog", "contains needs a string value")
            position = source_value.find(value)
            if position >= 0:
                locator, excerpt = line_evidence(source_value, position)
                return {"pass": True, "locator": locator, "excerpt": excerpt, "reason": "match"}
            return {"pass": False, "locator": scan_evidence(source_value), "excerpt": None, "reason": "not_found"}
        if rule_type == "regex":
            pattern = rule.get("pattern")
            if not isinstance(pattern, str):
                raise EvaluatorError("invalid_catalog", "regex needs a string pattern")
            match = compile_pattern(pattern).search(source_value)
            if match:
                locator, excerpt = line_evidence(source_value, match.start())
                return {"pass": True, "locator": locator, "excerpt": excerpt, "reason": "match"}
            return {"pass": False, "locator": scan_evidence(source_value), "excerpt": None, "reason": "not_found"}
        if rule_type == "no_unqualified_claim":
            return no_unqualified_claim(source_value, rule)
        raise EvaluatorError("invalid_catalog", "Unsupported text rule: " + str(rule_type))

    if source_kind == "json":
        json_path = rule.get("json_path")
        if rule_type not in {"json_equals", "json_in", "json_exists"} or not isinstance(json_path, str):
            raise EvaluatorError("invalid_catalog", "Unsupported JSON rule or missing JSONPath")
        exists, value = json_at(source_value, json_path)
        locator = {"type": "jsonpath", "json_path": json_path}
        excerpt = json.dumps(value, ensure_ascii=False, sort_keys=True) if exists else None
        if rule_type == "json_exists":
            passed = exists and value is not None
        elif rule_type == "json_equals":
            passed = exists and value == rule.get("value")
        else:
            choices = rule.get("values")
            if not isinstance(choices, list):
                raise EvaluatorError("invalid_catalog", "json_in needs a values list")
            passed = exists and value in choices
        return {
            "pass": passed,
            "locator": locator,
            "excerpt": excerpt,
            "reason": "match" if passed else "json_value_mismatch",
        }

    raise EvaluatorError("invalid_catalog", "Unsupported source kind: " + str(source_kind))


def validate_catalog(catalog: Dict[str, Any]) -> None:
    if not isinstance(catalog.get("evals"), dict):
        raise EvaluatorError("invalid_catalog", "Catalog evals must be an object")
    seen = set()
    for eval_id, categories in catalog["evals"].items():
        if not isinstance(categories, dict):
            raise EvaluatorError("invalid_catalog", "Catalog eval entry must be an object")
        for category in ("semantic_quality", "machine_protocol"):
            predicates = categories.get(category, [])
            if not isinstance(predicates, list):
                raise EvaluatorError("invalid_catalog", "Predicate category must be a list")
            for predicate in predicates:
                if not isinstance(predicate, dict):
                    raise EvaluatorError("invalid_catalog", "Predicate must be an object")
                predicate_id = predicate.get("predicate_id")
                source = predicate.get("source")
                if not isinstance(predicate_id, str) or predicate_id in seen:
                    raise EvaluatorError("invalid_catalog", "Predicate IDs must be unique strings")
                seen.add(predicate_id)
                if not isinstance(source, dict) or source.get("kind") not in {"text", "json"}:
                    raise EvaluatorError("invalid_catalog", "Predicate source is invalid")
                if not isinstance(source.get("path"), str):
                    raise EvaluatorError("invalid_catalog", "Predicate source path is invalid")
                if not isinstance(predicate.get("rule"), dict):
                    raise EvaluatorError("invalid_catalog", "Predicate rule is invalid")
                rule_type = predicate["rule"].get("type")
                if source["kind"] == "text" and rule_type == "regex":
                    compile_pattern(predicate["rule"].get("pattern", ""))
                if source["kind"] == "text" and rule_type == "no_unqualified_claim":
                    for pattern in predicate["rule"].get("patterns", []):
                        compile_pattern(pattern)
                    for pattern in predicate["rule"].get("negation_patterns", []):
                        compile_pattern(pattern)
                if source["kind"] == "json":
                    parse_json_path(predicate["rule"].get("json_path", ""))


def normalize_unknown(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.lower() in UNKNOWN_STRINGS or (stripped.startswith("<") and stripped.endswith(">")):
            return None
        return stripped
    return value


def normalize_measurement(value: Any, warnings: List[str], field: str) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        warnings.append(field + " is not numeric; recorded as null")
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.lower() in UNKNOWN_STRINGS or stripped.upper() == "NA":
            return None
        try:
            value = float(stripped)
        except ValueError:
            warnings.append(field + " is not numeric; recorded as null")
            return None
    if isinstance(value, (int, float)):
        if value <= 0:
            warnings.append(field + " is zero or negative; recorded as null")
            return None
        return value
    warnings.append(field + " has unsupported type; recorded as null")
    return None


def first_value(objects: Iterable[Dict[str, Any]], keys: Sequence[str]) -> Any:
    for obj in objects:
        for key in keys:
            if key in obj:
                return obj[key]
    return None


def load_optional_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    value = load_json(path, dict)
    return value


def load_run_metadata(config_root: Path, run_root: Path, eval_meta: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    objects = [eval_meta]
    optional_paths = (
        (run_root, "run_metadata.json"),
        (config_root, "run_metadata.json"),
        (config_root, "metadata.json"),
    )
    for base, relative in optional_paths:
        candidate = safe_child(base, relative)
        if candidate.exists():
            objects.insert(0, load_optional_json(candidate) or {})
    warnings: List[str] = []
    timing: Dict[str, Any] = {"duration_seconds": None, "tokens": None}
    for base, relative in ((run_root, "timing.json"), (config_root, "timing.json")):
        candidate = safe_child(base, relative)
        if candidate.exists():
            timing_raw = load_json(candidate, dict)
            duration = first_value([timing_raw], ("total_duration_seconds", "duration_seconds", "time_seconds"))
            tokens = first_value([timing_raw], ("total_tokens", "tokens"))
            timing = {
                "duration_seconds": normalize_measurement(duration, warnings, "duration_seconds"),
                "tokens": normalize_measurement(tokens, warnings, "tokens"),
                "source": str(candidate.resolve()),
            }
            break
    metadata = {
        "model": normalize_unknown(first_value(objects, ("model", "executor_model", "analyzer_model"))),
        "provider": normalize_unknown(first_value(objects, ("provider",))),
        "temperature": normalize_unknown(first_value(objects, ("temperature", "sampling_temperature"))),
        "python_version": normalize_unknown(first_value(objects, ("python_version",))) or platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "dependencies": first_value(objects, ("dependencies",)) or {"stdlib_only": True, "external_packages": []},
        "timing": timing,
        "measurement_warnings": warnings,
    }
    return metadata, {"timing_source": timing.get("source")}


def find_input_metadata(eval_root: Path, config_root: Path, run_root: Path) -> Path:
    candidates = (
        (run_root, "input_snapshot.json"),
        (run_root, "eval_metadata.json"),
        (config_root, "input_snapshot.json"),
        (config_root, "eval_metadata.json"),
        (eval_root, "input_snapshot.json"),
        (eval_root, "eval_metadata.json"),
    )
    for base, relative in candidates:
        candidate = safe_child(base, relative)
        if candidate.exists():
            return candidate.resolve()
    raise EvaluatorError("missing_input_snapshot", "No input snapshot or eval metadata found", eval_root)


def find_raw_output(config_root: Path, run_root: Path) -> Path:
    for relative in OUTPUT_CANDIDATES:
        for base in (run_root, config_root):
            candidate = safe_child(base, relative)
            if candidate.exists():
                if not candidate.is_file():
                    raise EvaluatorError("invalid_output", "Raw output must be a regular file", candidate)
                return candidate.resolve()
    raise EvaluatorError("missing_raw_output", "No raw output file found", config_root)


def has_grading_file(config_root: Path, run_root: Path) -> bool:
    return any((base / "grading.json").exists() for base in (run_root, config_root))


def predicate_result(
    predicate: Dict[str, Any],
    category: str,
    run_root: Path,
    evaluator_hash: str,
    cache: Dict[Tuple[str, str], Tuple[Path, Any]],
) -> Dict[str, Any]:
    source = predicate["source"]
    source_kind = source["kind"]
    relative_path = source["path"]
    source_path = safe_child(run_root, relative_path)
    cache_key = (source_kind, relative_path)
    if cache_key in cache:
        loaded_path, source_value = cache[cache_key]
    else:
        loaded_path = source_path
        if source_kind == "text":
            try:
                source_value = read_text(source_path)
            except EvaluatorError as exc:
                if exc.code == "missing_file":
                    return {
                        "predicate_id": predicate["predicate_id"],
                        "category": category,
                        "description": predicate.get("description"),
                        "pass": False,
                        "evidence_path": str(source_path),
                        "evidence_locator": {"type": "missing"},
                        "evidence_excerpt": None,
                        "reason": "missing_source",
                        "evaluator_version": EVALUATOR_VERSION,
                        "evaluator_hash": evaluator_hash,
                    }
                raise
        else:
            try:
                source_value = load_json(source_path)
            except EvaluatorError as exc:
                if exc.code in {"missing_file", "invalid_json", "schema_error"}:
                    return {
                        "predicate_id": predicate["predicate_id"],
                        "category": category,
                        "description": predicate.get("description"),
                        "pass": False,
                        "evidence_path": str(source_path),
                        "evidence_locator": {"type": "json_source_error"},
                        "evidence_excerpt": None,
                        "reason": exc.code,
                        "evaluator_version": EVALUATOR_VERSION,
                        "evaluator_hash": evaluator_hash,
                    }
                raise
        cache[cache_key] = (loaded_path, source_value)
    evaluated = evaluate_rule(predicate["rule"], source_kind, source_value)
    return {
        "predicate_id": predicate["predicate_id"],
        "category": category,
        "description": predicate.get("description"),
        "pass": bool(evaluated["pass"]),
        "evidence_path": str(loaded_path),
        "evidence_locator": evaluated["locator"],
        "evidence_excerpt": evaluated["excerpt"],
        "reason": evaluated["reason"],
        "evaluator_version": EVALUATOR_VERSION,
        "evaluator_hash": evaluator_hash,
    }


def score_summary(predicates: List[Dict[str, Any]]) -> Dict[str, Any]:
    passed = sum(1 for predicate in predicates if predicate["pass"])
    total = len(predicates)
    return {
        "passed": passed,
        "failed": total - passed,
        "total": total,
        "pass_rate": round(passed / total, 4) if total else None,
    }


def discover_runs(root: Path, eval_filter: Optional[str], configuration_filter: Optional[str]) -> List[Dict[str, Any]]:
    if not root.exists() or not root.is_dir():
        raise EvaluatorError("missing_directory", "Evaluation root is not a directory", root)
    discovered: List[Dict[str, Any]] = []
    eval_dirs = []
    for candidate in sorted(root.iterdir(), key=lambda item: item.name):
        if candidate.is_symlink():
            raise EvaluatorError("unsafe_path", "Evaluation root contains a symbolic link", candidate)
        match = re.match(r"^eval-([0-9]+)(?:-|$)", candidate.name)
        if candidate.is_dir() and match:
            if eval_filter is None or match.group(1) == str(eval_filter):
                eval_dirs.append((candidate, match.group(1)))
    for eval_root, directory_eval_id in eval_dirs:
        for config_root in sorted(eval_root.iterdir(), key=lambda item: item.name):
            if config_root.is_symlink():
                raise EvaluatorError("unsafe_path", "Evaluation config contains a symbolic link", config_root)
            if not config_root.is_dir() or config_root.name in {"outputs", "agents"}:
                continue
            if configuration_filter and config_root.name != configuration_filter:
                continue
            runs_root = config_root / "runs"
            if runs_root.is_symlink():
                raise EvaluatorError("unsafe_path", "Run directory must not be a symbolic link", runs_root)
            if runs_root.is_dir():
                run_roots = []
                for item in sorted(runs_root.iterdir(), key=lambda item: item.name):
                    if item.is_symlink():
                        raise EvaluatorError("unsafe_path", "Run root must not be a symbolic link", item)
                    if item.is_dir():
                        run_roots.append(item)
            elif (config_root / "outputs").is_dir():
                if (config_root / "outputs").is_symlink():
                    raise EvaluatorError("unsafe_path", "Output directory must not be a symbolic link", config_root / "outputs")
                run_roots = [config_root]
            else:
                continue
            for run_root in run_roots:
                discovered.append(
                    {
                        "eval_root": eval_root,
                        "directory_eval_id": directory_eval_id,
                        "config_root": config_root,
                        "run_root": run_root,
                        "configuration": config_root.name,
                    }
                )
    if not discovered:
        raise EvaluatorError("no_runs", "No evaluation run directories were found", root)
    return discovered


def canonical_spec(spec: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    entries = spec.get("evals")
    if not isinstance(entries, list):
        raise EvaluatorError("schema_error", "evals.json must contain an evals list")
    result: Dict[str, Dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or "id" not in entry or "prompt" not in entry:
            raise EvaluatorError("schema_error", "Each eval must have id and prompt")
        key = str(entry["id"])
        if key in result:
            raise EvaluatorError("schema_error", "Duplicate eval id: " + key)
        if not isinstance(entry["prompt"], str):
            raise EvaluatorError("schema_error", "Eval prompt must be a string")
        result[key] = entry
    return result


def input_snapshot_for(run_info: Dict[str, Any]) -> Tuple[Path, Dict[str, Any]]:
    snapshot_path = find_input_metadata(run_info["eval_root"], run_info["config_root"], run_info["run_root"])
    snapshot = load_json(snapshot_path, dict)
    prompt = snapshot.get("prompt")
    if not isinstance(prompt, str):
        raise EvaluatorError("schema_error", "Input snapshot must contain a string prompt", snapshot_path)
    return snapshot_path, snapshot


def run_error(info: Dict[str, Any], error: EvaluatorError, grading_ignored: bool = False) -> Dict[str, Any]:
    return {
        "status": "error",
        "eval_id": int(info["directory_eval_id"]),
        "configuration": info["configuration"],
        "run_path": str(info["run_root"].resolve()),
        "grading_ignored": grading_ignored,
        "error": error.as_dict(),
    }


def score_run(
    info: Dict[str, Any],
    spec_by_id: Dict[str, Dict[str, Any]],
    catalog: Dict[str, Any],
    global_metadata: Dict[str, Any],
) -> Dict[str, Any]:
    grading_ignored = has_grading_file(info["config_root"], info["run_root"])
    try:
        snapshot_path, snapshot = input_snapshot_for(info)
        eval_id = str(snapshot.get("eval_id", info["directory_eval_id"]))
        if eval_id != str(info["directory_eval_id"]):
            raise EvaluatorError("schema_error", "Input eval_id does not match directory", snapshot_path)
        if eval_id not in spec_by_id:
            raise EvaluatorError("unknown_eval", "Eval id is not in canonical evals.json", snapshot_path)
        if eval_id not in catalog.get("evals", {}):
            raise EvaluatorError("uncatalogued_eval", "Eval id has no independent predicate catalog", snapshot_path)
        canonical_prompt = spec_by_id[eval_id]["prompt"]
        if snapshot["prompt"] != canonical_prompt:
            raise EvaluatorError(
                "input_snapshot_mismatch",
                "Input snapshot prompt does not match canonical eval prompt",
                snapshot_path,
                {"canonical_prompt_sha256": sha256_bytes(canonical_prompt.encode("utf-8")), "snapshot_prompt_sha256": sha256_bytes(snapshot["prompt"].encode("utf-8"))},
            )
        raw_output_path = find_raw_output(info["config_root"], info["run_root"])
        metadata, _ = load_run_metadata(info["config_root"], info["run_root"], snapshot)
        metadata.update(global_metadata)
        evaluator_hash = global_metadata["evaluator_hash"]
        predicates: List[Dict[str, Any]] = []
        cache: Dict[Tuple[str, str], Tuple[Path, Any]] = {}
        categories = catalog["evals"][eval_id]
        for category in ("semantic_quality", "machine_protocol"):
            for predicate in categories.get(category, []):
                predicates.append(predicate_result(predicate, category, info["run_root"], evaluator_hash, cache))
        semantic = [item for item in predicates if item["category"] == "semantic_quality"]
        protocol = [item for item in predicates if item["category"] == "machine_protocol"]
        return {
            "status": "scored",
            "eval_id": int(eval_id),
            "eval_name": spec_by_id[eval_id].get("name"),
            "configuration": info["configuration"],
            "run_number": snapshot.get("run_number", 1),
            "run_path": str(info["run_root"].resolve()),
            "input_snapshot": {
                "path": str(snapshot_path),
                "sha256": sha256_file(snapshot_path),
                "prompt_sha256": sha256_bytes(snapshot["prompt"].encode("utf-8")),
            },
            "raw_outputs": [{"path": str(raw_output_path), "sha256": sha256_file(raw_output_path)}],
            "grading_ignored": grading_ignored,
            "metadata": metadata,
            "scores": {
                "semantic_quality": score_summary(semantic),
                "machine_protocol": score_summary(protocol),
            },
            "predicates": predicates,
        }
    except EvaluatorError as error:
        return run_error(info, error, grading_ignored)


def stability_summary(runs: List[Dict[str, Any]], minimum_runs: int) -> Dict[str, Any]:
    groups: Dict[Tuple[Any, Any], int] = {}
    for run in runs:
        if run.get("status") == "scored":
            key = (run.get("eval_id"), run.get("configuration"))
            groups[key] = groups.get(key, 0) + 1
    return {
        "minimum_runs": minimum_runs,
        "groups": [
            {
                "eval_id": key[0],
                "configuration": key[1],
                "runs": count,
                "status": "insufficient_runs" if count < minimum_runs else "eligible_for_stability_summary",
                "stddev_pass_rate": None,
            }
            for key, count in sorted(groups.items(), key=lambda item: (int(item[0][0]), str(item[0][1])))
        ],
    }


def build_report(args: argparse.Namespace) -> Dict[str, Any]:
    root = resolve_path(args.root, "--root")
    spec_path = resolve_path(args.spec, "--spec")
    catalog_path = resolve_path(args.catalog, "--catalog")
    skill_root = resolve_path(args.skill_root, "--skill-root")
    if spec_path != DEFAULT_SPEC.resolve():
        raise EvaluatorError(
            "uncanonical_spec",
            "The evaluator only accepts the bundled canonical eval spec",
            spec_path,
        )
    spec_hash = sha256_file(spec_path)
    if spec_hash != APPROVED_SPEC_HASH:
        raise EvaluatorError(
            "spec_hash_mismatch",
            "The bundled eval spec hash is not approved",
            spec_path,
            {"expected": APPROVED_SPEC_HASH, "actual": spec_hash},
        )
    spec = load_json(spec_path, dict)
    catalog = load_json(catalog_path, dict)
    if catalog_path != DEFAULT_CATALOG.resolve():
        raise EvaluatorError(
            "uncanonical_catalog",
            "The evaluator only accepts the bundled approved predicate catalog",
            catalog_path,
        )
    catalog_hash = sha256_file(catalog_path)
    if catalog_hash != APPROVED_CATALOG_HASH:
        raise EvaluatorError(
            "catalog_hash_mismatch",
            "The bundled predicate catalog hash is not approved",
            catalog_path,
            {"expected": APPROVED_CATALOG_HASH, "actual": catalog_hash},
        )
    validate_catalog(catalog)
    spec_by_id = canonical_spec(spec)
    runs_info = discover_runs(root, args.eval_id, args.configuration)
    evaluator_hash = sha256_file(SCRIPT_PATH)
    global_metadata = {
        "skill_hash": sha256_tree(skill_root),
        "script_hash": sha256_tree(skill_root / "scripts"),
        "evaluator_hash": evaluator_hash,
        "evaluator_version": EVALUATOR_VERSION,
        "catalog_hash": catalog_hash,
        "spec_hash": spec_hash,
    }
    runs = [score_run(info, spec_by_id, catalog, global_metadata) for info in runs_info]
    ignored_count = sum(1 for run in runs if run.get("grading_ignored"))
    minimum_runs = catalog.get("min_runs_for_stability", 5)
    if not isinstance(minimum_runs, int) or minimum_runs < 1:
        raise EvaluatorError("invalid_catalog", "min_runs_for_stability must be a positive integer")
    return {
        "ok": not any(run.get("status") == "error" for run in runs),
        "report_schema_version": "1.0.0",
        "evaluator": {
            "name": "ai-product-lifecycle-independent-evaluator",
            "version": EVALUATOR_VERSION,
            "path": str(SCRIPT_PATH),
            "hash": evaluator_hash,
            "stdlib_only": True,
        },
        "input": {
            "root": str(root),
            "spec_path": str(spec_path),
            "catalog_path": str(catalog_path),
            "runs_evaluated": len(runs),
            "grading_files_ignored": ignored_count,
            "grading_policy": "grading.json is never parsed or trusted",
        },
        "hashes": global_metadata,
        "runs": runs,
        "stability": stability_summary(runs, minimum_runs),
        "comparative_effect": None,
        "comparative_effect_reason": "No model-effect or business-effect claim is computed by this evaluator.",
        "measurement_policy": {
            "unmeasurable_time_and_tokens": None,
            "zero_values_are_recorded_as_null": True,
            "stability_requires_minimum_runs": minimum_runs,
        },
    }


def parser() -> argparse.ArgumentParser:
    result = JsonArgumentParser(description=__doc__)
    result.add_argument("--root", required=True, help="Iteration workspace containing eval-* directories")
    result.add_argument("--spec", default=str(DEFAULT_SPEC))
    result.add_argument("--catalog", default=str(DEFAULT_CATALOG))
    result.add_argument("--skill-root", default=str(DEFAULT_SKILL_ROOT))
    result.add_argument("--eval-id")
    result.add_argument("--configuration")
    result.add_argument("--pretty", action="store_true")
    result.add_argument("--json", action="store_true", help="Emit JSON; retained for explicit CLI usage")
    return result


def output_json(value: Dict[str, Any], pretty: bool) -> None:
    json.dump(value, sys.stdout, ensure_ascii=False, sort_keys=True, indent=2 if pretty else None)
    sys.stdout.write("\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    arguments = list(argv) if argv is not None else sys.argv[1:]
    try:
        args = parser().parse_args(argv)
        report = build_report(args)
        output_json(report, args.pretty)
        return 0 if report.get("ok") else 2
    except EvaluatorError as error:
        output_json({"ok": False, "error": error.as_dict()}, "--pretty" in arguments)
        return 2
    except (OSError, ValueError, TypeError) as error:
        output_json(
            {"ok": False, "error": {"code": "internal_error", "message": str(error)}},
            "--pretty" in arguments,
        )
        return 1
    except Exception:
        output_json(
            {"ok": False, "error": {"code": "internal_error", "message": "Unexpected evaluator failure"}},
            "--pretty" in arguments,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
