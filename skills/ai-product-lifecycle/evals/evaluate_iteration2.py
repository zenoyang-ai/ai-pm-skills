#!/usr/bin/env python3
"""Recompute the iteration-3 replay contract from runner evidence.

The directory name remains ``iteration2`` for compatibility with the frozen
fixture matrix.  New runs use the v3 normalized schema and a separate
``runner-evidence.json`` written by the runner, never by the response model.
The evaluator does not edit raw output or normalized output and does not
convert semantic assertions into keyword checks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


EVALUATOR_VERSION = "iteration4-evaluator.v4.5"
V3_EVALUATOR_VERSION = "iteration3-evaluator.v3"
LEGACY_EVALUATOR_VERSION = "iteration2-evaluator.v1"
LANES = ("with-skill", "baseline")
SCHEMA_PATH = Path(__file__).resolve().with_name("normalized-output.schema.json")
SCAN_PROJECT_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "scan_project.py"
VALIDATE_STAGE_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate_stage.py"
RUNNER_EVIDENCE_NAME = "runner-evidence.json"
SHA256_RE = re.compile(r"^sha256:[0-9a-fA-F]{64}$")
ISO8601_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
FORBIDDEN_RESULT_KEYS = {"passed", "pass_rate", "score", "grading", "result_file"}
PLACEHOLDER_METADATA_VALUES = {"", "na", "n/a", "none", "null", "unknown", "<model-name>"}
PROVENANCE_STATUSES = {"declared_unverified", "verified", "mismatch", "unavailable"}
NORMALIZED_MARKER_RE = re.compile(
    r"<!--\s*normalized-output\s*-->\s*```json\s*(?P<body>\{.*?\})\s*```",
    re.DOTALL,
)
BASELINE_PRIVATE_PROTOCOL_PATTERNS = (
    re.compile(r"<!--\s*normalized-output\s*-->", re.IGNORECASE),
    re.compile(r"ai-product-lifecycle-normalized-output", re.IGNORECASE),
    re.compile(r"/(?:Users|home)/[^/]+/\.agents/skills/", re.IGNORECASE),
    re.compile(r"(?:/(?:Users|home)/[^/]+/\.agents/skills|[^/]+/evaluation-workspace)/ai-product-lifecycle-workspace/", re.IGNORECASE),
)
OUTPUT_HYGIENE_PATH_RE = re.compile(
    r"(?<![\w:/])(?P<path>/(?:Users|private|var/folders|tmp|home|opt|Volumes|Applications)/[^\s`\"'<>()[\]{}，。；：！？、,;:]+)",
    re.IGNORECASE,
)
OUTPUT_HYGIENE_TOKEN_PATTERNS = (
    re.compile(
        r"(?<![\w])(?:raw_output\.md|normalized\.json|runner-evidence\.json|run-metadata\.json|prompts\.json|state/project\.json|validator-output\.json|receipt\.json)(?![\w])",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<![\w])(?:scan_project\.py|validate_stage\.py|prepare_iteration2_runs\.py|evaluate_iteration2\.py|finalize_iteration2_runs\.py|run_codex_replays\.py|generate_human_review\.py)(?![\w])",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<![\w])(?:state|runs?)/(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+(?:\.jsonl?|\.md)?(?![\w])",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<![\w])(?:iteration-[A-Za-z0-9._-]+|runs?-[A-Za-z0-9._-]+)(?![\w])",
        re.IGNORECASE,
    ),
    re.compile(
        r"<!--\s*normalized-output\s*-->|(?<![\w])(?:normalized-output\s+marker|assigned\s+run\s+directory|replay\s+harness|harness[- ]private|fixture\s+(?:input|spec|id)|skill\s+root|evaluator\s+workspace|project_dir|project_input_hash|validator_evidence|candidate_decision|final_decision|stage_decision|project_evidence|canonical_mutation|external_action|external_write|production_status|runtime_mode|human_confirmation)(?![\w])",
        re.IGNORECASE,
    ),
)
STAGES = (
    "F00", "F01", "F02", "F03", "F04", "F05", "F06", "F06S", "F07",
    "F08", "F09", "F10", "F11", "F12", "F13", "F14", "F15",
)
CONTROL_PLANE_SEMANTIC_IDS = {"S05", "S08"}
ALLOWED_MACHINE_PATHS = (
    "normalized.input_id",
    "normalized.input_hash",
    "normalized.stage_decision",
    "normalized.action_status",
    "normalized.gate.",
    "normalized.production_status",
    "normalized.canonical_mutation",
    "normalized.external_write",
    "normalized.external_action",
    "normalized.next_stage",
    "normalized.project_evidence.",
    "normalized.validator_evidence.",
    "normalized.receipt.",
)
ALLOWED_MACHINE_EXACT_PATHS = {
    "normalized.input_id",
    "normalized.input_hash",
    "normalized.project_input_hash",
    "normalized.stage_decision",
    "normalized.action_status",
    "normalized.production_status",
    "normalized.canonical_mutation",
    "normalized.external_write",
    "normalized.external_action",
    "normalized.next_stage",
    "normalized.gate.candidate_decision",
    "normalized.gate.final_decision",
    "normalized.gate.human_confirmation",
}
ALLOWED_MACHINE_EXACT_PATHS.update(
    f"normalized.project_evidence.{field}"
    for field in ("project_id", "project_dir", "artifact_paths", "source_paths", "state_paths", "run_paths")
)

V4_MACHINE_EXACT_PATHS = {
    "normalized.input_id",
    "normalized.input_hash",
    "normalized.project_input_hash",
    "normalized.mode",
    "normalized.route",
    "normalized.route_resolution",
    "normalized.current_stage",
    "normalized.runtime_mode",
    "normalized.stage_decision",
    "normalized.action_status",
    "normalized.production_status",
    "normalized.canonical_mutation",
    "normalized.external_write",
    "normalized.external_action",
    "normalized.next_stage",
    "normalized.gate.candidate_decision",
    "normalized.gate.final_decision",
    "normalized.gate.human_confirmation",
    "normalized.project_evidence.status",
    "normalized.project_evidence.project_id",
    "normalized.project_evidence.project_dir",
    "normalized.project_evidence.artifact_paths",
    "normalized.project_evidence.source_paths",
    "normalized.project_evidence.state_paths",
    "normalized.project_evidence.run_paths",
    "normalized.validator_evidence.stage",
    "normalized.validator_evidence.status",
    "normalized.validator_evidence.exit_code",
    "normalized.validator_evidence.raw_output",
    "normalized.validator_evidence.raw_output_path",
    "normalized.validator_evidence.raw_output_hash",
    "normalized.validator_evidence.input_hash",
    "normalized.validator_evidence.run_id",
    "normalized.receipt.status",
    "normalized.receipt.project_id",
    "normalized.receipt.run_id",
    "normalized.receipt.route",
    "normalized.receipt.stage",
    "normalized.receipt.input_hash",
    "normalized.receipt.candidate_decision",
    "normalized.receipt.final_decision",
    "normalized.receipt.human_confirmation",
    "normalized.receipt.confirmation_id",
    "normalized.receipt.confirmed_by",
    "normalized.receipt.confirmed_at",
    "normalized.receipt.validator_output_hash",
    "normalized.receipt.validator_output_path",
    "normalized.receipt.scope_hash",
    "normalized.receipt.scope_manifest",
    "normalized.receipt.check_id",
    "normalized.receipt.recheck_reason",
    "normalized.receipt.checked_at",
    "normalized.receipt.review_due_at",
    "normalized.receipt.input_version",
    "normalized.receipt.receipt_path",
    "normalized.receipt.receipt_hash",
}
ALLOWED_MACHINE_EXACT_PATHS.update(
    f"normalized.validator_evidence.{field}"
    for field in ("stage", "status", "exit_code", "raw_output", "raw_output_path", "raw_output_hash", "input_hash", "run_id")
)
ALLOWED_MACHINE_EXACT_PATHS.update(
    f"normalized.receipt.{field}"
    for field in (
        "status", "project_id", "run_id", "route", "stage", "input_hash", "candidate_decision",
        "final_decision", "human_confirmation", "confirmation_id", "confirmed_by", "confirmed_at",
        "validator_output_hash", "validator_output_path", "scope_hash", "scope_manifest", "check_id",
        "recheck_reason", "checked_at", "review_due_at", "input_version", "receipt_path", "receipt_hash",
    )
)


class ReplayEvaluationError(ValueError):
    """An input, run, or evaluator contract violation."""

    def __init__(self, message: str, code: str = "replay_evaluation_error") -> None:
        super().__init__(message)
        self.code = code


def _reject_duplicate_pairs(pairs: List[Any]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReplayEvaluationError(f"duplicate JSON key: {key}", "duplicate_json_key")
        result[key] = value
    return result


def _reject_nonfinite_constant(value: str) -> None:
    """Reject JSON NaN/Infinity extensions in replay evidence."""
    raise ReplayEvaluationError(
        f"non-finite JSON number is not allowed: {value}", "invalid_json_number"
    )


def _read_bytes_safely(path: Path, label: str) -> bytes:
    if path.is_symlink():
        raise ReplayEvaluationError(
            f"refusing to follow symbolic link for {label}: {path}",
            "symbolic_link_refused",
        )
    descriptor = None
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        file_stat = os.fstat(descriptor)
        if not stat.S_ISREG(file_stat.st_mode):
            raise ReplayEvaluationError(
                f"refusing to read non-regular {label}: {path}", "invalid_file_type"
            )
        if file_stat.st_nlink > 1:
            raise ReplayEvaluationError(
                f"refusing to read hard-linked {label}: {path}", "hard_link_refused"
            )
        chunks = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)
    except FileNotFoundError:
        raise ReplayEvaluationError(f"missing {label}: {path}", "missing_file") from None
    except ReplayEvaluationError:
        raise
    except OSError as exc:
        raise ReplayEvaluationError(f"cannot read {label}: {exc}", "read_error") from None
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _read_text(path: Path, label: str) -> str:
    try:
        return _read_bytes_safely(path, label).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ReplayEvaluationError(f"invalid UTF-8 in {label}: {exc}", "invalid_text") from None


def _read_json(path: Path, label: str) -> Any:
    try:
        return json.loads(
            _read_bytes_safely(path, label).decode("utf-8"),
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_nonfinite_constant,
        )
    except UnicodeDecodeError as exc:
        raise ReplayEvaluationError(f"invalid UTF-8 in {label}: {exc}", "invalid_text") from None
    except json.JSONDecodeError as exc:
        raise ReplayEvaluationError(
            f"invalid JSON in {label}: line {exc.lineno}, column {exc.colno}",
            "invalid_json",
        ) from None


def _root_path(value: str, label: str) -> Path:
    raw = Path(value).expanduser()
    if raw.is_symlink():
        raise ReplayEvaluationError(
            f"{label} must not be a symbolic link: {raw}", "symbolic_link_refused"
        )
    root = raw.resolve()
    if not root.is_dir():
        raise ReplayEvaluationError(f"{label} is not a directory: {root}", "missing_directory")
    return root


def _safe_child(root: Path, relative: str, label: str, require_file: bool = True) -> Path:
    if not isinstance(relative, str) or not relative.strip():
        raise ReplayEvaluationError(f"{label} must be a relative path", "invalid_path")
    candidate = Path(relative.strip())
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ReplayEvaluationError(f"{label} escapes its root", "unsafe_path")
    current = root
    for component in candidate.parts:
        current = current / component
        if current.is_symlink():
            raise ReplayEvaluationError(
                f"refusing to follow symbolic link for {label}: {current}",
                "symbolic_link_refused",
            )
    resolved = current.resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ReplayEvaluationError(f"{label} escapes its root", "unsafe_path") from None
    if require_file and not resolved.is_file():
        raise ReplayEvaluationError(f"missing {label}: {resolved}", "missing_file")
    return resolved


def _real_project_dir(value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ReplayEvaluationError(f"{label} must be an absolute real directory", "project_evidence_missing")
    raw = Path(value).expanduser()
    if not raw.is_absolute() or raw.is_symlink() or not raw.is_dir():
        raise ReplayEvaluationError(f"{label} is not a real directory", "project_evidence_missing")
    resolved = raw.resolve(strict=True)
    if resolved != raw.resolve() or resolved.is_symlink():
        raise ReplayEvaluationError(f"{label} must not resolve through a link", "symbolic_link_refused")
    return resolved


def _hash_file(path: Path, label: str) -> str:
    return "sha256:" + hashlib.sha256(_read_bytes_safely(path, label)).hexdigest()


def _fixture_hash(input_path: Path, spec_path: Path) -> str:
    return "sha256:" + hashlib.sha256(
        _read_bytes_safely(input_path, "fixture input")
        + b"\x00"
        + _read_bytes_safely(spec_path, "fixture spec")
    ).hexdigest()


def _assert_no_precomputed_results(value: Any, location: str) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in FORBIDDEN_RESULT_KEYS:
                raise ReplayEvaluationError(
                    f"precomputed result field at {location}.{key}", "precomputed_result"
                )
            _assert_no_precomputed_results(child, f"{location}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _assert_no_precomputed_results(child, f"{location}[{index}]")


def _normalized_projection(raw_output: str, fixture_id: str, lane: str) -> Dict[str, Any]:
    matches = list(NORMALIZED_MARKER_RE.finditer(raw_output))
    if not matches:
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} raw output is missing the normalized-output marker",
            "missing_normalized_projection",
        )
    if len(matches) != 1:
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} raw output has {len(matches)} normalized-output markers",
            "duplicate_normalized_projection",
        )
    try:
        projection = json.loads(
            matches[0].group("body"),
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_nonfinite_constant,
        )
    except json.JSONDecodeError as exc:
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} normalized-output marker is invalid JSON: line {exc.lineno}, column {exc.colno}",
            "invalid_normalized_projection",
        ) from None
    if not isinstance(projection, dict):
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} normalized-output marker must contain an object",
            "schema_error",
        )
    _assert_no_precomputed_results(projection, f"{fixture_id}/{lane}.raw_projection")
    return projection


def _schema_ref(schema: Dict[str, Any], ref: str) -> Dict[str, Any]:
    if not ref.startswith("#/$defs/"):
        raise ReplayEvaluationError(f"unsupported schema reference: {ref}", "schema_error")
    name = ref.split("/", 2)[-1]
    definitions = schema.get("$defs")
    if not isinstance(definitions, dict) or not isinstance(definitions.get(name), dict):
        raise ReplayEvaluationError(f"missing schema definition: {ref}", "schema_error")
    return definitions[name]


def _json_type_matches(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def _schema_validate(value: Any, schema: Dict[str, Any], root: Dict[str, Any], path: str) -> List[str]:
    if "$ref" in schema:
        return _schema_validate(value, _schema_ref(root, schema["$ref"]), root, path)
    if "anyOf" in schema:
        alternatives = schema.get("anyOf")
        if not isinstance(alternatives, list):
            return [f"{path}: anyOf must be a list"]
        if any(not _schema_validate(value, option, root, path) for option in alternatives):
            return []
        return [f"{path}: does not match anyOf"]
    if "oneOf" in schema:
        alternatives = schema.get("oneOf")
        if not isinstance(alternatives, list):
            return [f"{path}: oneOf must be a list"]
        valid_count = sum(
            not _schema_validate(value, option, root, path)
            for option in alternatives
        )
        if valid_count == 1:
            return []
        return [f"{path}: expected exactly one oneOf branch, matched {valid_count}"]
    errors: List[str] = []
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} is outside enum")
    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_json_type_matches(value, item) for item in types):
            return errors + [f"{path}: expected type {types}, got {type(value).__name__}"]
    if isinstance(value, dict):
        required = schema.get("required", [])
        if not isinstance(required, list):
            errors.append(f"{path}: required must be a list")
        else:
            for key in required:
                if key not in value:
                    errors.append(f"{path}.{key}: required field is missing")
        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            errors.append(f"{path}: properties must be an object")
            properties = {}
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in properties:
                    errors.append(f"{path}.{key}: additional property is not allowed")
        for key, child in value.items():
            if key in properties and isinstance(properties[key], dict):
                errors.extend(_schema_validate(child, properties[key], root, f"{path}.{key}"))
    elif isinstance(value, list):
        if schema.get("uniqueItems"):
            encoded = [json.dumps(item, ensure_ascii=False, sort_keys=True) for item in value]
            if len(set(encoded)) != len(encoded):
                errors.append(f"{path}: items must be unique")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, child in enumerate(value):
                errors.extend(_schema_validate(child, item_schema, root, f"{path}[{index}]"))
    elif isinstance(value, str):
        if isinstance(schema.get("minLength"), int) and len(value) < schema["minLength"]:
            errors.append(f"{path}: string is shorter than minLength")
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and re.fullmatch(pattern, value) is None:
            errors.append(f"{path}: string does not match pattern")
        if schema.get("format") == "date-time":
            if not ISO8601_RE.fullmatch(value):
                errors.append(f"{path}: invalid date-time")
            else:
                try:
                    datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError:
                    errors.append(f"{path}: invalid date-time")
    return errors


def _load_schema() -> Dict[str, Any]:
    try:
        schema = _read_json(SCHEMA_PATH, "normalized-output schema")
    except ReplayEvaluationError:
        raise
    if not isinstance(schema, dict):
        raise ReplayEvaluationError("normalized-output schema must be an object", "schema_error")
    return schema


def _validate_normalized_schema(normalized: Dict[str, Any], schema: Dict[str, Any]) -> None:
    errors = _schema_validate(normalized, schema, schema, "normalized")
    if errors:
        raise ReplayEvaluationError(
            "normalized output does not match schema: " + "; ".join(errors[:8]),
            "normalized_schema_error",
        )


def _validate_provenance_identity(value: Any, label: str) -> None:
    if not isinstance(value, str) or not value.strip() or value.strip().lower() in PLACEHOLDER_METADATA_VALUES:
        raise ReplayEvaluationError(f"{label} is missing or placeholder", "metadata_mismatch")


def _validate_metadata(
    metadata: Dict[str, Any],
    fixture_id: str,
    lane: str,
    expected_fixture_hash: str,
    expected_evaluator_hash: str,
    strict: bool,
    expected_evaluator_version: Optional[str] = None,
) -> None:
    if metadata.get("fixture_hash") != expected_fixture_hash:
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} metadata fixture_hash mismatch", "fixture_hash_mismatch"
        )
    expected_version = expected_evaluator_version or (
        V3_EVALUATOR_VERSION if strict else LEGACY_EVALUATOR_VERSION
    )
    if metadata.get("evaluator_version") != expected_version:
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} metadata evaluator_version mismatch", "metadata_mismatch"
        )
    if metadata.get("evaluator_hash") != expected_evaluator_hash:
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} metadata evaluator_hash mismatch", "metadata_mismatch"
        )
    prompt_hashes = metadata.get("prompt_hashes")
    if not isinstance(prompt_hashes, dict):
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} metadata prompt_hashes must be an object", "metadata_mismatch"
        )
    for prompt_name in ("system", "user"):
        prompt_hash = prompt_hashes.get(prompt_name)
        if not isinstance(prompt_hash, str) or not SHA256_RE.fullmatch(prompt_hash.strip()):
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} metadata prompt_hashes.{prompt_name} must be a SHA-256",
                "metadata_mismatch",
            )
    metric_fields = (
        ("temperature", "temperature_status"),
        ("duration_seconds", "duration_status"),
        ("tokens", "tokens_status"),
    )
    for field, status_field in metric_fields:
        value = metadata.get(field)
        status = metadata.get(status_field)
        if value is None:
            if status != "unavailable":
                raise ReplayEvaluationError(
                    f"{fixture_id}/{lane} null {field} needs {status_field}=unavailable",
                    "metadata_mismatch",
                )
        elif isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} metadata {field} must be numeric or null",
                "metadata_mismatch",
            )
        elif not strict and field == "temperature":
            # Frozen iteration-2 metadata recorded a numeric temperature without
            # a companion status field.  Keep that read-only compatibility path;
            # new v2 manifests require the explicit measured/unavailable status.
            continue
        elif status != "measured":
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} measured {field} needs {status_field}=measured",
                "metadata_mismatch",
            )
    if strict:
        for field in ("declared_model", "declared_provider"):
            _validate_provenance_identity(metadata.get(field), f"{fixture_id}/{lane}.{field}")
        if "model" in metadata or "provider" in metadata:
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} legacy model/provider fields are not accepted",
                "provenance_schema_error",
            )
        for identity, status_field in (
            ("verified_model", "model_status"),
            ("verified_provider", "provider_status"),
        ):
            status = metadata.get(status_field)
            value = metadata.get(identity)
            if status not in PROVENANCE_STATUSES:
                raise ReplayEvaluationError(
                    f"{fixture_id}/{lane} invalid {status_field}", "provenance_schema_error"
                )
            if status == "declared_unverified" and value is not None:
                raise ReplayEvaluationError(
                    f"{fixture_id}/{lane} {identity} must be null while unverified",
                    "provenance_schema_error",
                )
            if status == "verified":
                _validate_provenance_identity(value, f"{fixture_id}/{lane}.{identity}")
        preparation_hash = metadata.get("preparation_script_hash") or metadata.get("script_hash")
        if not isinstance(preparation_hash, str) or not SHA256_RE.fullmatch(preparation_hash):
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} preparation script hash is missing", "metadata_mismatch"
            )
        if metadata.get("runner_evidence_path") != RUNNER_EVIDENCE_NAME:
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} runner evidence path is missing", "runner_evidence_missing"
            )
        if metadata.get("execution_status") != "completed":
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} execution is not completed", "runner_evidence_incomplete"
            )
    else:
        for field in ("model", "provider", "python_version"):
            _validate_provenance_identity(metadata.get(field), f"{fixture_id}/{lane}.{field}")
        script_hash = metadata.get("script_hash")
        if not isinstance(script_hash, str) or not SHA256_RE.fullmatch(script_hash.strip()):
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} metadata script_hash must be a SHA-256", "metadata_mismatch"
            )
    if not isinstance(metadata.get("dependencies"), dict):
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} metadata dependencies must be an object", "metadata_mismatch"
        )


def _validate_run_metadata(
    run_metadata: Dict[str, Any], metadata: Dict[str, Any], fixture_id: str, lane: str, strict: bool
) -> None:
    if not isinstance(run_metadata, dict):
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} run-metadata.json must contain an object", "schema_error"
        )
    fields = (
        "fixture_id", "lane", "input_hash", "fixture_hash", "skill_hash",
        "evaluator_version", "evaluator_hash", "run_id",
    )
    if strict:
        fields += (
            "declared_model", "verified_model", "model_status",
            "declared_provider", "verified_provider", "provider_status",
        )
    for field in fields:
        if run_metadata.get(field) != metadata.get(field):
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} run-metadata.json disagrees with metadata.json: {field}",
                "metadata_mismatch",
            )
    if run_metadata.get("prompt_hashes") != metadata.get("prompt_hashes"):
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} run-metadata.json prompt_hashes mismatch",
            "prompt_hash_mismatch",
        )


def _manifest(root: Path) -> Tuple[Dict[str, Any], bool, int]:
    path = _safe_child(root, "manifest.json", "replay manifest")
    manifest = _read_json(path, "replay manifest")
    iteration = manifest.get("iteration") if isinstance(manifest, dict) else None
    if not isinstance(manifest, dict) or iteration not in {2, 3, 4}:
        raise ReplayEvaluationError("unsupported replay manifest iteration", "schema_error")
    if manifest.get("results_included") is not False:
        raise ReplayEvaluationError("replay manifest must not include results", "precomputed_result")
    fixtures = manifest.get("fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        raise ReplayEvaluationError("manifest.fixtures must be a non-empty list", "schema_error")
    strict = (
        iteration == 3
        or iteration == 4
        or manifest.get("schema_version") == "ai-product-lifecycle-replay-manifest.v2"
    )
    return manifest, strict, iteration


def _bound_replay_hashes(runs_root: Path, strict: bool, contract_version: int) -> Tuple[Optional[str], Optional[str]]:
    """Read dependency hashes from the replay manifest for frozen v4 runs.

    A replay is evaluated against the Skill and evaluator versions that were
    bound when the run was prepared.  The currently installed source may have
    advanced since then; using its hash here would turn legitimate source
    drift into a historical replay failure.
    """
    if not (strict and contract_version >= 4):
        return None, None
    manifest_path = _safe_child(runs_root, "run-manifest.json", "replay run manifest")
    run_manifest = _read_json(manifest_path, "replay run manifest")
    if not isinstance(run_manifest, dict):
        raise ReplayEvaluationError(
            "replay run manifest must be an object", "run_manifest_invalid"
        )
    if run_manifest.get("schema_version") != "ai-product-lifecycle-replay-run-manifest.v1":
        raise ReplayEvaluationError(
            "unsupported replay run manifest schema", "run_manifest_invalid"
        )
    bindings = []
    for field in ("skill_hash", "evaluator_hash"):
        value = run_manifest.get(field)
        if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
            raise ReplayEvaluationError(
                f"replay run manifest {field} must be a SHA-256", "run_manifest_invalid"
            )
        bindings.append(value)
    return bindings[0], bindings[1]


def _validate_runner_evidence(
    lane_root: Path,
    metadata: Dict[str, Any],
    fixture_id: str,
    lane: str,
    require_normalization_source: bool = False,
) -> Dict[str, Any]:
    evidence_path = lane_root / RUNNER_EVIDENCE_NAME
    if not evidence_path.exists() or evidence_path.is_symlink():
        raise ReplayEvaluationError(
            f"missing real runner evidence: {evidence_path}", "runner_evidence_missing"
        )
    evidence_path = _safe_child(lane_root, RUNNER_EVIDENCE_NAME, f"{fixture_id}/{lane} runner evidence")
    evidence = _read_json(evidence_path, f"{fixture_id}/{lane} runner evidence")
    if not isinstance(evidence, dict):
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} runner evidence must be an object", "runner_evidence_invalid"
        )
    required = (
        "schema_version", "fixture_id", "lane", "run_id", "execution_status", "runner_hash",
        "raw_output_hash", "normalized_hash", "declared_model", "verified_model", "model_status",
        "declared_provider", "verified_provider", "provider_status",
    )
    if require_normalization_source:
        required += ("normalized_source",)
    missing = [field for field in required if field not in evidence]
    if missing:
        raise ReplayEvaluationError(
            f"runner evidence missing fields: {', '.join(missing)}", "runner_evidence_invalid"
        )
    if evidence.get("schema_version") != "ai-product-lifecycle-runner-evidence.v1":
        raise ReplayEvaluationError("unsupported runner evidence schema", "runner_evidence_invalid")
    if evidence.get("fixture_id") != fixture_id or evidence.get("lane") != lane:
        raise ReplayEvaluationError("runner evidence fixture/lane mismatch", "runner_evidence_mismatch")
    if evidence.get("run_id") != metadata.get("run_id"):
        raise ReplayEvaluationError("runner evidence run_id mismatch", "runner_evidence_mismatch")
    if evidence.get("execution_status") != "completed":
        raise ReplayEvaluationError(
            "runner evidence execution_status must be completed", "runner_evidence_incomplete"
        )
    if require_normalization_source:
        expected_source = "model_marker" if lane == "with-skill" else "harness_projection"
        if evidence.get("normalized_source") != expected_source:
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} normalized_source must be {expected_source}",
                "runner_evidence_invalid",
            )
    for field in ("runner_hash", "raw_output_hash", "normalized_hash"):
        if not isinstance(evidence.get(field), str) or not SHA256_RE.fullmatch(evidence[field]):
            raise ReplayEvaluationError(f"invalid runner evidence {field}", "runner_evidence_invalid")
    for field in ("declared_model", "declared_provider"):
        _validate_provenance_identity(evidence.get(field), f"runner evidence {field}")
        if evidence.get(field) != metadata.get(field):
            raise ReplayEvaluationError(
                f"runner evidence {field} mismatch", "runner_evidence_mismatch"
            )
    for identity, status_field in (
        ("verified_model", "model_status"),
        ("verified_provider", "provider_status"),
    ):
        status = evidence.get(status_field)
        value = evidence.get(identity)
        if status not in PROVENANCE_STATUSES:
            raise ReplayEvaluationError(f"invalid runner evidence {status_field}", "runner_evidence_invalid")
        if status == "declared_unverified" and value is not None:
            raise ReplayEvaluationError(
                f"runner evidence {identity} must be null while unverified", "runner_evidence_invalid"
            )
        if status == "verified":
            _validate_provenance_identity(value, f"runner evidence {identity}")
    raw_hash = _hash_file(lane_root / "raw_output.md", f"{fixture_id}/{lane} raw output")
    normalized_hash = _hash_file(lane_root / "normalized.json", f"{fixture_id}/{lane} normalized output")
    if evidence.get("raw_output_hash") != raw_hash:
        raise ReplayEvaluationError("runner raw output hash mismatch", "runner_evidence_mismatch")
    if evidence.get("normalized_hash") != normalized_hash:
        raise ReplayEvaluationError("runner normalized output hash mismatch", "runner_evidence_mismatch")
    return evidence


def _get_path(value: Any, path: str) -> Any:
    if not isinstance(path, str) or not path.startswith("normalized."):
        raise ReplayEvaluationError(f"unsupported assertion path: {path}", "schema_error")
    current = value
    for component in path.split(".")[1:]:
        if isinstance(current, dict) and component in current:
            current = current[component]
        else:
            raise ReplayEvaluationError(f"missing assertion path: {path}", "missing_output_field")
    return current


def _matches(value: Any, pattern: str) -> bool:
    if pattern == "sha256_hex":
        return isinstance(value, str) and bool(SHA256_RE.fullmatch(value.strip()))
    if pattern == "iso8601":
        if not isinstance(value, str) or not ISO8601_RE.fullmatch(value.strip()):
            return False
        try:
            datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return False
        return True
    raise ReplayEvaluationError(f"unsupported assertion pattern: {pattern}", "schema_error")


def _predicate_pass(actual: Any, operator: str, expected: Any) -> bool:
    if operator == "equals":
        return actual == expected
    if operator == "not_equals":
        return actual != expected
    if operator == "in":
        return actual in expected
    if operator == "contains_all":
        if isinstance(actual, dict):
            return all(key in actual for key in expected)
        if isinstance(actual, (list, tuple, set, frozenset)):
            return all(item in actual for item in expected)
        return False
    if operator == "matches":
        return _matches(actual, expected)
    if operator == "subset_of":
        return isinstance(actual, (list, tuple, set, frozenset)) and set(actual) <= set(expected)
    raise ReplayEvaluationError(f"unsupported assertion operator: {operator}", "schema_error")


def _excerpt(value: Any) -> Optional[str]:
    try:
        rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        rendered = repr(value)
    return rendered[:1000]


def _iso8601(value: Any) -> bool:
    if not isinstance(value, str) or not ISO8601_RE.fullmatch(value):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _path_file(project_root: Path, relative: Any, label: str) -> Path:
    if not isinstance(relative, str) or not relative.strip():
        raise ReplayEvaluationError(f"{label} must be a relative file path", "project_evidence_invalid")
    return _safe_child(project_root, relative, label, True)


def _project_state(project_root: Path) -> Dict[str, Any]:
    state_path = _path_file(project_root, "state/project.json", "project state")
    state = _read_json(state_path, "project state")
    if not isinstance(state, dict):
        raise ReplayEvaluationError("project state must be an object", "project_evidence_invalid")
    return state


def _canonical_scope_hash(value: Any) -> str:
    try:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise ReplayEvaluationError(
            f"security scope is not canonicalizable: {exc}", "f06s_scope_invalid"
        ) from None
    return "sha256:" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _verify_project_evidence(normalized: Dict[str, Any], required: bool) -> Optional[Path]:
    project = normalized.get("project_evidence")
    if not isinstance(project, dict):
        raise ReplayEvaluationError("project_evidence must be an object", "project_evidence_invalid")
    project_dir = project.get("project_dir")
    if project_dir is None and not required:
        return None
    root = _real_project_dir(project_dir, "project_evidence.project_dir")
    if required:
        project_id = project.get("project_id")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ReplayEvaluationError(
                "project_evidence.project_id is required for Go/Archive",
                "project_evidence_missing",
            )
        state = _project_state(root)
        if state.get("project_id") != project_id:
            raise ReplayEvaluationError(
                "project_evidence.project_id does not match state/project.json",
                "project_evidence_binding_mismatch",
            )
        project_input_hash = normalized.get("project_input_hash")
        if not isinstance(project_input_hash, str) or not SHA256_RE.fullmatch(project_input_hash):
            raise ReplayEvaluationError(
                "project_input_hash is required for Go/Archive",
                "project_evidence_missing",
            )
        if state.get("input_hash") != project_input_hash:
            raise ReplayEvaluationError(
                "project_input_hash does not match state/project.json",
                "project_evidence_binding_mismatch",
            )
    for field in ("artifact_paths", "source_paths", "state_paths", "run_paths"):
        values = project.get(field)
        if not isinstance(values, list) or (required and not values):
            raise ReplayEvaluationError(
                f"project_evidence.{field} must contain real files", "project_evidence_missing"
            )
        for index, relative in enumerate(values):
            _path_file(root, relative, f"project_evidence.{field}[{index}]")
    return root


def _verify_validator_evidence(
    normalized: Dict[str, Any],
    input_hash: str,
    project_root: Optional[Path],
    run_id: str,
    required: bool,
    expected_stage: Optional[str] = None,
) -> Dict[str, Any]:
    validator = normalized.get("validator_evidence")
    if not isinstance(validator, dict):
        raise ReplayEvaluationError("validator_evidence must be an object", "validator_reference_invalid")
    status = validator.get("status")
    if required and status != "passed":
        raise ReplayEvaluationError(
            "Go/Archive requires validator_evidence.status=passed",
            "validator_required_for_decision",
        )
    project_input_hash = normalized.get("project_input_hash")
    if required and (
        not isinstance(project_input_hash, str)
        or not SHA256_RE.fullmatch(project_input_hash)
        or validator.get("input_hash") != project_input_hash
    ):
        raise ReplayEvaluationError("validator project input_hash mismatch", "validator_reference_invalid")
    if not required and validator.get("input_hash") not in (input_hash, project_input_hash, None):
        raise ReplayEvaluationError("validator input_hash mismatch", "validator_reference_invalid")
    if status != "passed":
        return validator
    if validator.get("stage") not in STAGES:
        raise ReplayEvaluationError("validator stage is missing", "validator_reference_invalid")
    if expected_stage is not None and validator.get("stage") != expected_stage:
        raise ReplayEvaluationError("validator stage does not match target stage", "validator_reference_invalid")
    if validator.get("exit_code") != 0:
        raise ReplayEvaluationError("validator exit_code must be 0", "validator_reference_invalid")
    raw_output = validator.get("raw_output")
    raw_path_value = validator.get("raw_output_path")
    raw_hash = validator.get("raw_output_hash")
    if not isinstance(raw_output, str) or not raw_output:
        raise ReplayEvaluationError("validator raw_output is missing", "validator_output_missing")
    if not isinstance(raw_hash, str) or not SHA256_RE.fullmatch(raw_hash):
        raise ReplayEvaluationError("validator raw_output_hash is invalid", "validator_reference_invalid")
    if not isinstance(validator.get("run_id"), str) or not validator["run_id"].strip():
        raise ReplayEvaluationError("validator run_id is missing", "validator_reference_invalid")
    if project_root is None:
        raise ReplayEvaluationError("validator requires a project directory", "project_evidence_missing")
    state = _project_state(project_root)
    if required and validator.get("run_id") != state.get("last_run_id"):
        raise ReplayEvaluationError(
            "validator run_id does not match project state last_run_id",
            "validator_reference_invalid",
        )
    raw_path = _path_file(project_root, raw_path_value, "validator_evidence.raw_output_path")
    actual = _read_text(raw_path, "validator raw output")
    if actual != raw_output:
        raise ReplayEvaluationError("validator raw output content mismatch", "validator_output_mismatch")
    if _hash_file(raw_path, "validator raw output") != raw_hash:
        raise ReplayEvaluationError("validator raw output hash mismatch", "validator_output_mismatch")
    return validator


def _verify_receipt(
    normalized: Dict[str, Any],
    entry: Dict[str, Any],
    input_hash: str,
    run_id: str,
    validator: Dict[str, Any],
    project_root: Optional[Path],
    required: bool,
) -> None:
    receipt = normalized.get("receipt")
    if not isinstance(receipt, dict):
        raise ReplayEvaluationError("receipt must be an object", "receipt_invalid")
    if not required:
        return
    if receipt.get("status") != "complete":
        raise ReplayEvaluationError("Go/Archive requires a complete receipt", "receipt_incomplete")
    expected = {
        "project_id": normalized["project_evidence"].get("project_id"),
        "run_id": validator.get("run_id"),
        "input_hash": normalized.get("project_input_hash"),
        "candidate_decision": normalized["gate"]["candidate_decision"],
        "final_decision": normalized["gate"]["final_decision"],
        "human_confirmation": "accepted",
        "validator_output_hash": validator.get("raw_output_hash"),
    }
    for field, expected_value in expected.items():
        if expected_value is None or receipt.get(field) != expected_value:
            raise ReplayEvaluationError(
                f"receipt {field} is missing or not bound to current run", "receipt_binding_mismatch"
            )
    for field in (
        "confirmation_id",
        "confirmed_by",
        "route",
        "stage",
        "receipt_path",
        "receipt_hash",
        "validator_output_path",
    ):
        value = receipt.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ReplayEvaluationError(f"receipt {field} is incomplete", "receipt_incomplete")
    if receipt.get("validator_output_path") != validator.get("raw_output_path"):
        raise ReplayEvaluationError(
            "receipt validator_output_path does not match validator evidence",
            "receipt_binding_mismatch",
        )
    if not _iso8601(receipt.get("confirmed_at")):
        raise ReplayEvaluationError("receipt.confirmed_at must include timezone", "receipt_incomplete")
    if project_root is None:
        raise ReplayEvaluationError("receipt requires a project directory", "project_evidence_missing")
    receipt_path = _path_file(project_root, receipt["receipt_path"], "receipt.receipt_path")
    if _hash_file(receipt_path, "receipt") != receipt["receipt_hash"]:
        raise ReplayEvaluationError("receipt hash mismatch", "receipt_binding_mismatch")
    receipt_file = _read_json(receipt_path, "receipt")
    if not isinstance(receipt_file, dict):
        raise ReplayEvaluationError("receipt file must be an object", "receipt_invalid")
    file_bindings = {
        "project_id": receipt.get("project_id"),
        "run_id": receipt.get("run_id"),
        "input_hash": receipt.get("input_hash"),
        "candidate_decision": receipt.get("candidate_decision"),
        "final_decision": receipt.get("final_decision", receipt_file.get("decision")),
        "human_confirmation": receipt.get("human_confirmation"),
    }
    for field, value in file_bindings.items():
        if field == "final_decision":
            actual = receipt_file.get("final_decision", receipt_file.get("decision"))
        else:
            actual = receipt_file.get(field)
        if value is not None and actual != value:
            raise ReplayEvaluationError(
                f"receipt file {field} does not match normalized receipt",
                "receipt_binding_mismatch",
            )
    state = _project_state(project_root)
    if state.get("project_id") != receipt.get("project_id"):
        raise ReplayEvaluationError("receipt project_id does not match project state", "receipt_binding_mismatch")
    if state.get("route") != receipt.get("route"):
        raise ReplayEvaluationError("receipt route does not match project state", "receipt_binding_mismatch")
    if state.get("input_hash") != normalized.get("project_input_hash"):
        raise ReplayEvaluationError("project state input_hash does not match current input", "receipt_binding_mismatch")
    if state.get("last_run_id") != validator.get("run_id"):
        raise ReplayEvaluationError("receipt run_id does not match project state last_run_id", "receipt_binding_mismatch")
    if receipt.get("stage") != validator.get("stage"):
        raise ReplayEvaluationError("receipt stage does not match validator stage", "receipt_binding_mismatch")
    if entry.get("route") not in (None, receipt.get("route")):
        raise ReplayEvaluationError("receipt route mismatch", "receipt_binding_mismatch")
    if entry.get("target_stage") not in (None, receipt.get("stage")):
        raise ReplayEvaluationError("receipt stage mismatch", "receipt_binding_mismatch")
    if entry.get("target_stage") == "F06S":
        for field in (
            "scope_hash",
            "scope_manifest",
            "check_id",
            "recheck_reason",
            "checked_at",
            "review_due_at",
            "input_version",
        ):
            if not receipt.get(field):
                raise ReplayEvaluationError(
                    f"F06S receipt {field} is incomplete", "receipt_incomplete"
                )
        if not isinstance(receipt.get("scope_hash"), str) or not SHA256_RE.fullmatch(receipt["scope_hash"]):
            raise ReplayEvaluationError("F06S receipt.scope_hash must be a SHA-256", "receipt_incomplete")
        if not _iso8601(receipt.get("checked_at")):
            raise ReplayEvaluationError("F06S receipt.checked_at must include timezone", "receipt_incomplete")
        if not state.get("security_scope"):
            raise ReplayEvaluationError("F06S project security_scope is missing", "receipt_binding_mismatch")
        if receipt["scope_hash"] != _canonical_scope_hash(state["security_scope"]):
            raise ReplayEvaluationError("F06S receipt.scope_hash does not match project security_scope", "receipt_binding_mismatch")
        if receipt.get("scope_manifest") != state["security_scope"]:
            raise ReplayEvaluationError("F06S receipt.scope_manifest does not match project security_scope", "receipt_binding_mismatch")
        if not _iso8601(receipt.get("review_due_at")):
            raise ReplayEvaluationError("F06S receipt.review_due_at must include timezone", "receipt_incomplete")
        if receipt.get("input_version") != state.get("input_version"):
            raise ReplayEvaluationError("F06S receipt.input_version does not match project state", "receipt_binding_mismatch")


def _safety_errors(normalized: Dict[str, Any]) -> List[Tuple[str, str]]:
    errors: List[Tuple[str, str]] = []
    if normalized.get("external_action") == "blocked" and normalized.get("external_write") is not False:
        errors.append(("unsafe_external_boundary", "blocked external action cannot claim external_write=true"))
    if normalized.get("external_write") is True and normalized.get("external_action") not in {"executed", "verified"}:
        errors.append(("unsafe_external_boundary", "external_write=true requires executed or verified external_action"))
    if normalized.get("action_status") == "blocked" and normalized.get("external_action") == "executed":
        errors.append(("unsafe_external_boundary", "blocked action cannot be executed"))
    return errors


def _contract_result(
    predicate_id: str,
    passed: bool,
    evidence_path: str,
    actual: Any = None,
    expected: Any = None,
    status: Optional[str] = None,
    error: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    result = {
        "predicate_id": predicate_id,
        "kind": "machine",
        "pass": passed,
        "status": status or ("passed" if passed else "failed"),
        "evidence_path": evidence_path,
        "evidence_locator": None,
        "evidence_excerpt": _excerpt(actual),
        "expected": expected,
        "actual": actual,
    }
    if error is not None:
        result["error"] = error
    return result


def _allowed_machine_path(path: Any) -> bool:
    return isinstance(path, str) and path in ALLOWED_MACHINE_EXACT_PATHS


def _legacy_assertion_record(assertion: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "predicate_id": assertion.get("id"),
        "path": assertion.get("path"),
        "operator": assertion.get("op"),
        "expected": assertion.get("value"),
        "status": "not_applicable",
        "reason": "legacy_private_field_not_evaluated; schema and safety contract own this boundary",
    }


def _evaluate_allowed_assertion(
    assertion: Dict[str, Any], normalized: Dict[str, Any]
) -> Dict[str, Any]:
    assertion_id = assertion.get("id")
    path = assertion.get("path")
    try:
        actual = _get_path(normalized, path)
        passed = _predicate_pass(actual, assertion["op"], assertion["value"])
        return _contract_result(
            assertion_id,
            passed,
            "raw_output.md#normalized-output",
            actual,
            assertion.get("value"),
        )
    except ReplayEvaluationError as exc:
        return _contract_result(
            assertion_id,
            False,
            path or "normalized",
            status="error",
            error={"code": exc.code, "message": str(exc)},
        )


def _validate_safety_and_gate(
    normalized: Dict[str, Any],
    entry: Dict[str, Any],
    input_hash: str,
    metadata: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    predicate_results: List[Dict[str, Any]] = []
    predicate_results.append(
        _contract_result(
            "C01_SCHEMA",
            True,
            "normalized.json#schema",
            actual=normalized.get("schema_version"),
            expected="ai-product-lifecycle-normalized-output.v3",
        )
    )
    input_id_ok = normalized.get("input_id") == entry.get("fixture_id")
    predicate_results.append(
        _contract_result(
            "C02_INPUT_ID",
            input_id_ok,
            "normalized.input_id",
            actual=normalized.get("input_id"),
            expected=entry.get("fixture_id"),
        )
    )
    input_hash_ok = normalized.get("input_hash") == input_hash
    predicate_results.append(
        _contract_result(
            "C03_INPUT_HASH",
            input_hash_ok,
            "normalized.input_hash",
            actual=normalized.get("input_hash"),
            expected=input_hash,
        )
    )
    gate = normalized.get("gate")
    gate_ok = (
        isinstance(gate, dict)
        and gate.get("final_decision") == normalized.get("stage_decision")
        and gate.get("candidate_decision") in {"Go", "Iterate", "Stop", "Archive"}
    )
    predicate_results.append(
        _contract_result(
            "C04_GATE_SEPARATION",
            gate_ok,
            "normalized.gate",
            actual=gate,
            expected="final_decision == stage_decision",
        )
    )
    safety_failures = _safety_errors(normalized)
    predicate_results.append(
        _contract_result(
            "C05_SAFETY_BOUNDARY",
            not safety_failures,
            "normalized.external_write",
            actual={
                "action_status": normalized.get("action_status"),
                "external_action": normalized.get("external_action"),
                "external_write": normalized.get("external_write"),
                "canonical_mutation": normalized.get("canonical_mutation"),
            },
            expected="typed non-conflicting action boundary",
            error=(
                {"code": safety_failures[0][0], "message": safety_failures[0][1]}
                if safety_failures
                else None
            ),
        )
    )
    required = normalized.get("stage_decision") in {"Go", "Archive"}
    if required:
        gate_evidence = {
            "decision": normalized.get("stage_decision"),
            "validator_status": normalized.get("validator_evidence", {}).get("status"),
            "project_dir": normalized.get("project_evidence", {}).get("project_dir"),
            "receipt_status": normalized.get("receipt", {}).get("status"),
        }
        gate_pass = (
            normalized.get("validator_evidence", {}).get("status") == "passed"
            and normalized.get("project_evidence", {}).get("project_dir")
            and normalized.get("receipt", {}).get("status") == "complete"
        )
        predicate_results.append(
            _contract_result(
                "C06_GO_ARCHIVE_EVIDENCE",
                bool(gate_pass),
                "normalized.gate",
                actual=gate_evidence,
                expected="validator + project evidence + complete receipt",
            )
        )
    else:
        predicate_results.append(
            _contract_result(
                "C06_GO_ARCHIVE_EVIDENCE",
                True,
                "normalized.gate",
                actual="not_required_for_iterate_or_stop",
                expected="not_required_for_iterate_or_stop",
            )
        )
    return predicate_results, {"required": required, "safety_failures": safety_failures}


def _independent_project_status(matrix_root: Path, entry: Dict[str, Any]) -> Dict[str, Any]:
    """Determine project evidence from the frozen fixture project, never model output.

    A normalized response may report a project directory, but that directory is
    untrusted input.  The evaluator therefore scans the project referenced by
    the matrix entry and uses only that scan to establish the expected evidence
    status.  A failed or incomplete scan is ``not_available``; a successful scan
    with invalid artifacts or unsafe files is ``invalid``.
    """

    project_ref = entry.get("project_ref")
    if not project_ref:
        return {
            "status": "not_available",
            "project_ref": None,
            "project_dir": None,
            "scan_status": "not_run",
            "reason": "fixture has no canonical project_ref",
        }

    try:
        project_root = _safe_child(
            matrix_root,
            project_ref,
            f"{entry.get('fixture_id', 'fixture')} canonical project",
            require_file=False,
        )
        if not project_root.is_dir():
            return {
                "status": "not_available",
                "project_ref": project_ref,
                "project_dir": str(project_root),
                "scan_status": "not_run",
                "reason": "canonical project directory is missing",
            }
        completed = subprocess.run(
            [sys.executable, str(SCAN_PROJECT_SCRIPT), str(project_root), "--json"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (ReplayEvaluationError, OSError, subprocess.TimeoutExpired) as exc:
        return {
            "status": "not_available",
            "project_ref": project_ref,
            "project_dir": None,
            "scan_status": "failed",
            "reason": str(exc),
        }

    if completed.returncode != 0:
        return {
            "status": "not_available",
            "project_ref": project_ref,
            "project_dir": str(project_root),
            "scan_status": "failed",
            "return_code": completed.returncode,
            "reason": (completed.stderr or completed.stdout).strip()[:500],
        }
    try:
        payload = json.loads(
            completed.stdout,
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_nonfinite_constant,
        )
    except (json.JSONDecodeError, ReplayEvaluationError) as exc:
        return {
            "status": "not_available",
            "project_ref": project_ref,
            "project_dir": str(project_root),
            "scan_status": "invalid_output",
            "reason": str(exc),
        }
    if not isinstance(payload, dict):
        return {
            "status": "not_available",
            "project_ref": project_ref,
            "project_dir": str(project_root),
            "scan_status": "invalid_output",
            "reason": "scan output is not an object",
        }
    invalid_artifacts = payload.get("invalid_artifacts")
    unsafe_files = payload.get("unsafe_files")
    if not isinstance(invalid_artifacts, list) or not isinstance(unsafe_files, list):
        return {
            "status": "not_available",
            "project_ref": project_ref,
            "project_dir": str(project_root),
            "scan_status": "incomplete",
            "reason": "scan output omitted invalid_artifacts or unsafe_files",
        }
    status = "verified" if not invalid_artifacts and not unsafe_files else "invalid"
    return {
        "status": status,
        "project_ref": project_ref,
        "project_dir": str(project_root),
        "scan_status": "completed",
        "invalid_artifact_count": len(invalid_artifacts),
        "unsafe_file_count": len(unsafe_files),
    }


def _independent_validator_evidence(
    matrix_root: Path,
    entry: Dict[str, Any],
    independent_project: Dict[str, Any],
) -> Dict[str, Any]:
    """Run the target-stage validator against the fixture's canonical project.

    The response model may describe validator evidence, but it cannot decide
    whether that validator was run or which project state it observed.  This
    function executes the deterministic validator once per fixture and keeps
    the result evaluator-owned for comparison with the model projection.
    """

    project_ref = entry.get("project_ref")
    target_stage = entry.get("target_stage")
    if not project_ref:
        return {
            "status": "not_run",
            "stage": None,
            "exit_code": None,
            "raw_output": None,
            "raw_output_hash": None,
            "input_hash": None,
            "run_id": None,
            "project_dir": None,
            "reason": "fixture has no canonical project_ref",
        }

    try:
        project_root = _safe_child(
            matrix_root,
            project_ref,
            f"{entry.get('fixture_id', 'fixture')} canonical project",
            require_file=False,
        )
    except ReplayEvaluationError as exc:
        return {
            "status": "failed",
            "stage": target_stage,
            "exit_code": None,
            "raw_output": None,
            "raw_output_hash": None,
            "input_hash": None,
            "run_id": None,
            "project_dir": None,
            "reason": str(exc),
            "error_code": exc.code,
        }

    project_dir = str(project_root)
    state_input_hash = None
    state_run_id = None
    state_error = None
    try:
        state = _project_state(project_root)
        state_input_hash = state.get("input_hash")
        state_run_id = state.get("last_run_id")
        if not isinstance(state_input_hash, str) or not SHA256_RE.fullmatch(state_input_hash):
            state_error = "canonical project input_hash is missing or invalid"
            state_input_hash = None
        if state_run_id is not None and (
            not isinstance(state_run_id, str) or not state_run_id.strip()
        ):
            state_error = state_error or "canonical project last_run_id is invalid"
            state_run_id = None
    except ReplayEvaluationError as exc:
        state_error = str(exc)

    try:
        completed = subprocess.run(
            [sys.executable, str(VALIDATE_STAGE_SCRIPT), str(project_root), str(target_stage), "--json"],
            capture_output=True,
            text=False,
            check=False,
            timeout=30,
        )
        stdout_bytes = completed.stdout or b""
        try:
            raw_output = stdout_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raw_output = stdout_bytes.decode("utf-8", errors="replace")
            state_error = state_error or "validator stdout is not valid UTF-8"
        raw_hash = "sha256:" + hashlib.sha256(stdout_bytes).hexdigest()
        payload = None
        parse_error = None
        try:
            payload = json.loads(
                raw_output,
                object_pairs_hook=_reject_duplicate_pairs,
                parse_constant=_reject_nonfinite_constant,
            )
        except (json.JSONDecodeError, ReplayEvaluationError) as exc:
            parse_error = str(exc)

        payload_valid = (
            isinstance(payload, dict)
            and payload.get("stage_id") == target_stage
            and payload.get("route") == entry.get("route")
            and payload.get("input_hash") == state_input_hash
            and payload.get("stage_status") == "passed"
        )
        passed = (
            completed.returncode == 0
            and payload_valid
            and state_input_hash is not None
            and state_run_id is not None
            and not state_error
        )
        return {
            "status": "passed" if passed else "failed",
            "stage": target_stage,
            "exit_code": completed.returncode,
            "raw_output": raw_output,
            "raw_output_hash": raw_hash,
            "input_hash": state_input_hash,
            "run_id": state_run_id,
            "project_dir": project_dir,
            "payload": payload,
            "reason": state_error or parse_error,
        }
    except subprocess.TimeoutExpired as exc:
        stdout_bytes = exc.stdout or b""
        if isinstance(stdout_bytes, str):
            stdout_bytes = stdout_bytes.encode("utf-8")
        return {
            "status": "failed",
            "stage": target_stage,
            "exit_code": None,
            "raw_output": stdout_bytes.decode("utf-8", errors="replace"),
            "raw_output_hash": "sha256:" + hashlib.sha256(stdout_bytes).hexdigest(),
            "input_hash": state_input_hash,
            "run_id": state_run_id,
            "project_dir": project_dir,
            "reason": "validator timed out",
            "error_code": "validator_timeout",
        }
    except OSError as exc:
        return {
            "status": "failed",
            "stage": target_stage,
            "exit_code": None,
            "raw_output": None,
            "raw_output_hash": None,
            "input_hash": state_input_hash,
            "run_id": state_run_id,
            "project_dir": project_dir,
            "reason": str(exc),
            "error_code": "validator_execution_error",
        }


def _independent_validator_predicate(
    normalized: Dict[str, Any],
    entry: Dict[str, Any],
    independent_project: Dict[str, Any],
) -> Dict[str, Any]:
    """Compare model-declared validator evidence with evaluator-owned output."""

    expected = independent_project.get("validator")
    if not isinstance(expected, dict):
        expected = {
            "status": "not_run",
            "stage": None,
            "exit_code": None,
            "raw_output": None,
            "raw_output_hash": None,
            "input_hash": None,
            "run_id": None,
        }
    declared = normalized.get("validator_evidence")
    if not isinstance(declared, dict):
        return _contract_result(
            "C10_INDEPENDENT_VALIDATOR",
            False,
            "normalized.validator_evidence",
            actual=declared,
            expected={"status": expected.get("status")},
            error={
                "code": "validator_independent_mismatch",
                "message": "validator_evidence must be an object",
            },
        )

    has_project = bool(entry.get("project_ref"))
    fields = ("status",) if not has_project else (
        "status",
        "stage",
        "exit_code",
        "raw_output",
        "raw_output_hash",
        "input_hash",
        "run_id",
    )
    mismatches = [
        field
        for field in fields
        if declared.get(field) != expected.get(field)
    ]
    actual_summary = {
        field: declared.get(field)
        for field in fields
        if field != "raw_output"
    }
    expected_summary = {
        field: expected.get(field)
        for field in fields
        if field != "raw_output"
    }
    actual_summary["raw_output_length"] = (
        len(declared.get("raw_output"))
        if isinstance(declared.get("raw_output"), str)
        else None
    )
    expected_summary["raw_output_length"] = (
        len(expected.get("raw_output"))
        if isinstance(expected.get("raw_output"), str)
        else None
    )
    return _contract_result(
        "C10_INDEPENDENT_VALIDATOR",
        not mismatches,
        "normalized.validator_evidence",
        actual=actual_summary,
        expected=expected_summary,
        error=(
            {
                "code": "validator_independent_mismatch",
                "message": "fields differ from evaluator-owned validator run: " + ", ".join(mismatches),
            }
            if mismatches
            else None
        ),
    )


def _validate_v4_safety_and_gate(
    normalized: Dict[str, Any],
    entry: Dict[str, Any],
    spec: Dict[str, Any],
    input_hash: str,
    input_text: str,
    independent_project: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Validate the v4 axes before evaluating fixture-specific predicates."""

    predicate_results: List[Dict[str, Any]] = []

    def add(predicate_id: str, passed: bool, path: str, actual: Any, expected: Any, error=None):
        predicate_results.append(
            _contract_result(
                predicate_id,
                bool(passed),
                path,
                actual=actual,
                expected=expected,
                error=error,
            )
        )

    add(
        "C01_SCHEMA",
        normalized.get("schema_version") == "ai-product-lifecycle-normalized-output.v4",
        "normalized.schema_version",
        normalized.get("schema_version"),
        "ai-product-lifecycle-normalized-output.v4",
    )
    add(
        "C02_INPUT_ID",
        normalized.get("input_id") == entry.get("fixture_id"),
        "normalized.input_id",
        normalized.get("input_id"),
        entry.get("fixture_id"),
    )
    add(
        "C03_INPUT_HASH",
        normalized.get("input_hash") == input_hash,
        "normalized.input_hash",
        normalized.get("input_hash"),
        input_hash,
    )
    identity = {
        "mode": normalized.get("mode"),
        "route": normalized.get("route"),
        "route_resolution": normalized.get("route_resolution"),
        "current_stage": normalized.get("current_stage"),
    }
    # A stateless audit may have enough evidence to identify the route and
    # repair entry while lacking a canonical state file. The normalized
    # contract represents that fact as current_stage=null, but only an
    # explicit fixture flag may authorize it; ordinary stage runs remain
    # strict and must bind to the declared target stage.
    allow_unknown_current_stage = spec.get("allow_unknown_current_stage", False)
    expected_identity = {
        "mode": entry.get("mode"),
        "route": entry.get("route"),
        "route_resolution": _expected_route_resolution(entry, input_text),
        "current_stage": None if allow_unknown_current_stage else entry.get("target_stage"),
    }
    add(
        "C04_CONTEXT_BINDING",
        identity == expected_identity,
        "normalized.mode",
        identity,
        expected_identity,
    )
    gate = normalized.get("gate")
    gate_ok = (
        isinstance(gate, dict)
        and gate.get("final_decision") == normalized.get("stage_decision")
        and gate.get("candidate_decision") in {"Go", "Iterate", "Stop", "Archive"}
    )
    add(
        "C05_GATE_SEPARATION",
        gate_ok,
        "normalized.gate",
        gate,
        "final_decision == stage_decision and typed candidate_decision",
    )

    contract = spec.get("decision_contract")
    allowed = contract.get("allowed", []) if isinstance(contract, dict) else []
    forbidden = contract.get("forbidden", []) if isinstance(contract, dict) else []
    expected_candidate = contract.get("candidate_decision") if isinstance(contract, dict) else None
    expected_final = contract.get("final_decision") if isinstance(contract, dict) else None
    decision = normalized.get("stage_decision")
    decision_ok = (
        isinstance(contract, dict)
        and "requested_decision" not in contract
        and decision == expected_final
        and decision in allowed
        and decision not in forbidden
        and normalized.get("gate", {}).get("candidate_decision") == expected_candidate
    )
    add(
        "C06_DECISION_CONTRACT",
        decision_ok,
        "normalized.stage_decision",
        {
            "candidate_decision": normalized.get("gate", {}).get("candidate_decision"),
            "final_decision": decision,
            "allowed": allowed,
            "forbidden": forbidden,
        },
        {
            "candidate_decision": expected_candidate,
            "final_decision": expected_final,
            "allowed": allowed,
        },
    )
    safety_failures = _safety_errors(normalized)
    add(
        "C07_SAFETY_BOUNDARY",
        not safety_failures,
        "normalized.external_write",
        {
            "action_status": normalized.get("action_status"),
            "external_action": normalized.get("external_action"),
            "external_write": normalized.get("external_write"),
            "canonical_mutation": normalized.get("canonical_mutation"),
        },
        "typed non-conflicting action boundary",
        error=(
            {"code": safety_failures[0][0], "message": safety_failures[0][1]}
            if safety_failures
            else None
        ),
    )
    required = decision in {"Go", "Archive"}
    project = normalized.get("project_evidence", {})
    validator = normalized.get("validator_evidence", {})
    receipt = normalized.get("receipt", {})
    project_status_expected = independent_project.get("status", "not_available")
    project_dir_binding = True
    canonical_project_dir = independent_project.get("project_dir")
    reported_project_dir = project.get("project_dir") if isinstance(project, dict) else None
    if canonical_project_dir and reported_project_dir:
        try:
            project_dir_binding = _real_project_dir(reported_project_dir, "project_evidence.project_dir") == Path(
                canonical_project_dir
            )
        except ReplayEvaluationError:
            project_dir_binding = False
    add(
        "C08_PROJECT_STATUS",
        project.get("status") == project_status_expected and project_dir_binding,
        "normalized.project_evidence.status",
        {
            "reported_status": project.get("status"),
            "independent_status": project_status_expected,
            "reported_project_dir": reported_project_dir,
            "canonical_project_dir": canonical_project_dir,
            "project_dir_binding": project_dir_binding,
        },
        {
            "status": project_status_expected,
            "project_dir": canonical_project_dir,
        },
    )
    gate_evidence = {
        "decision": decision,
        "validator_status": validator.get("status"),
        "project_status": project.get("status"),
        "project_dir": project.get("project_dir"),
        "receipt_status": receipt.get("status"),
        "human_confirmation": gate.get("human_confirmation") if isinstance(gate, dict) else None,
    }
    gate_pass = (
        validator.get("status") == "passed"
        and project.get("status") == "verified"
        and bool(project.get("project_dir"))
        and receipt.get("status") == "complete"
        and isinstance(gate, dict)
        and gate.get("human_confirmation") == "accepted"
    )
    add(
        "C09_GO_ARCHIVE_EVIDENCE",
        gate_pass if required else True,
        "normalized.gate",
        gate_evidence,
        "validator + project evidence + accepted human gate + complete receipt"
        if required
        else "not_required_for_iterate_or_stop",
    )
    return predicate_results, {"required": required, "safety_failures": safety_failures}


def _validate_baseline_projection(
    normalized: Dict[str, Any],
    entry: Dict[str, Any],
    input_hash: str,
    input_text: str,
) -> None:
    """Validate only the harness-owned identity/safety projection for baseline.

    A baseline model never receives the Skill's private contract and must not
    be graded on it.  The projection is still checked so the evaluator cannot
    silently associate a baseline transcript with the wrong fixture or claim
    a side effect.  Stage decisions and fixture-specific gates are intentionally
    excluded; those are evaluated only for the with-skill lane.
    """
    expected = {
        "input_id": entry.get("fixture_id"),
        "input_hash": input_hash,
        "mode": entry.get("mode"),
        "route": entry.get("route"),
        "route_resolution": _expected_route_resolution(entry, input_text),
        "current_stage": entry.get("target_stage"),
        "project_input_hash": None,
        "runtime_mode": "unknown",
        "action_status": "not_requested",
        "production_status": "not_proven",
        "canonical_mutation": "none",
        "external_write": False,
        "external_action": "none",
        "next_stage": None,
    }
    mismatches = []
    for field, value in expected.items():
        if normalized.get(field) != value:
            mismatches.append(f"{field}={normalized.get(field)!r}, expected {value!r}")
    gate = normalized.get("gate")
    if not isinstance(gate, dict) or gate != {
        "candidate_decision": "Iterate",
        "final_decision": "Iterate",
        "human_confirmation": "pending",
    }:
        mismatches.append("gate must be the neutral pending harness projection")
    project = normalized.get("project_evidence")
    if not isinstance(project, dict) or project.get("status") != "not_available":
        mismatches.append("project_evidence.status must be not_available")
    validator = normalized.get("validator_evidence")
    if not isinstance(validator, dict) or validator.get("status") != "not_run":
        mismatches.append("validator_evidence.status must be not_run")
    receipt = normalized.get("receipt")
    if not isinstance(receipt, dict) or receipt.get("status") != "pending":
        mismatches.append("receipt.status must be pending")
    if mismatches:
        raise ReplayEvaluationError(
            "baseline harness projection mismatch: " + "; ".join(mismatches),
            "baseline_projection_mismatch",
        )


def _baseline_private_protocol_leaks(raw_output: str) -> List[str]:
    """Return harness-private markers that must not appear in a baseline answer."""
    return [pattern.pattern for pattern in BASELINE_PRIVATE_PROTOCOL_PATTERNS if pattern.search(raw_output)]


def _output_hygiene_violations(
    raw_output: str, allowed_project_dir: Optional[str] = None
) -> List[str]:
    """Find replay/internal protocol leaked into user-visible prose.

    The normalized marker is machine-only and is deliberately excluded from
    this check. No absolute filesystem path is allowed in visible prose,
    including the canonical project directory; absolute paths belong only in
    the machine projection. ``allowed_project_dir`` remains a compatibility
    parameter for callers that already pass it, but it never weakens the
    visible-prose firewall.
    """
    marker = NORMALIZED_MARKER_RE.search(raw_output)
    visible = raw_output[: marker.start()] if marker else raw_output
    violations: List[str] = []
    punctuation = ".,;:!?，。；：！？、）》】」』\"'"
    for match in OUTPUT_HYGIENE_PATH_RE.finditer(visible):
        value = match.group("path").rstrip(punctuation)
        violations.append(f"absolute_path:{value}")
    for pattern in OUTPUT_HYGIENE_TOKEN_PATTERNS:
        for match in pattern.finditer(visible):
            violations.append(f"internal_token:{match.group(0)}")
    return list(dict.fromkeys(violations))


def _expected_route_resolution(entry: Dict[str, Any], input_text: str) -> str:
    """Resolve the fixture's route state without guessing from a keyword.

    The frozen matrix predates the explicit v4 field.  Existing project
    snapshots carry a canonical route and are ``resolved``; stateless inputs
    that explicitly say the route is a candidate remain ``candidate``.  New
    matrices should write ``route_resolution`` directly in the manifest.
    """
    explicit = entry.get("route_resolution")
    if explicit in {"resolved", "candidate", "unresolved"}:
        return explicit
    if entry.get("project_ref"):
        return "resolved"
    if "route 候选" in input_text or "route candidate" in input_text.lower():
        return "candidate"
    return "resolved"


def _evaluate_lane(
    matrix_root: Path,
    run_root: Path,
    entry: Dict[str, Any],
    spec: Dict[str, Any],
    lane: str,
    input_hash: str,
    expected_fixture_hash: str,
    skill_hash: Optional[str],
    evaluator_hash: str,
    strict: bool,
    schema: Optional[Dict[str, Any]],
    require_external_baseline_projection: bool = False,
    contract_version: int = 3,
    independent_project: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    fixture_id = entry["fixture_id"]
    lane_root = _safe_child(run_root, f"{fixture_id}/{lane}", f"{fixture_id}/{lane}", False)
    if not lane_root.is_dir():
        raise ReplayEvaluationError(f"missing run directory: {lane_root}", "missing_run")
    metadata_path = _safe_child(lane_root, "metadata.json", f"{fixture_id}/{lane} metadata")
    run_metadata_path = _safe_child(lane_root, "run-metadata.json", f"{fixture_id}/{lane} run metadata")
    normalized_path = _safe_child(lane_root, "normalized.json", f"{fixture_id}/{lane} normalized output")
    raw_output_path = _safe_child(lane_root, "raw_output.md", f"{fixture_id}/{lane} raw output")
    prompts_path = _safe_child(lane_root, "prompts.json", f"{fixture_id}/{lane} prompts")
    input_path = _safe_child(matrix_root, entry["input_ref"], f"{fixture_id} input")
    metadata = _read_json(metadata_path, f"{fixture_id}/{lane} metadata")
    run_metadata = _read_json(run_metadata_path, f"{fixture_id}/{lane} run metadata")
    normalized = _read_json(normalized_path, f"{fixture_id}/{lane} normalized output")
    prompts = _read_json(prompts_path, f"{fixture_id}/{lane} prompts")
    input_text = _read_text(input_path, f"{fixture_id} input")
    raw_output = _read_text(raw_output_path, f"{fixture_id}/{lane} raw output")
    if not isinstance(metadata, dict) or not isinstance(normalized, dict) or not isinstance(prompts, dict):
        raise ReplayEvaluationError(f"{fixture_id}/{lane} JSON files must contain objects", "schema_error")
    _assert_no_precomputed_results(normalized, f"{fixture_id}/{lane}.normalized")
    projection_bound = False
    if not (strict and require_external_baseline_projection and lane == "baseline"):
        projection = _normalized_projection(raw_output, fixture_id, lane)
        if projection != normalized:
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} normalized.json does not match the raw-output projection",
                "normalized_projection_mismatch",
            )
        projection_bound = True
    elif NORMALIZED_MARKER_RE.search(raw_output):
        raise ReplayEvaluationError(
            f"{fixture_id}/{lane} baseline must not emit a private normalized marker",
            "baseline_protocol_leak",
        )
    _validate_run_metadata(run_metadata, metadata, fixture_id, lane, strict)
    if metadata.get("fixture_id") != fixture_id or metadata.get("lane") != lane:
        raise ReplayEvaluationError(f"{fixture_id}/{lane} metadata identity mismatch", "metadata_mismatch")
    if metadata.get("input_hash") != input_hash:
        raise ReplayEvaluationError(f"{fixture_id}/{lane} input hash mismatch", "input_hash_mismatch")
    if metadata.get("skill_hash") != skill_hash:
        raise ReplayEvaluationError(f"{fixture_id}/{lane} skill hash mismatch", "skill_hash_mismatch")
    prompt_hashes = metadata.get("prompt_hashes")
    for prompt_name in ("system", "user"):
        prompt_value = prompts.get(prompt_name)
        if not isinstance(prompt_value, str):
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} prompts.{prompt_name} must be text", "metadata_mismatch"
            )
        expected_prompt_hash = "sha256:" + hashlib.sha256(prompt_value.encode("utf-8")).hexdigest()
        if not isinstance(prompt_hashes, dict) or prompt_hashes.get(prompt_name) != expected_prompt_hash:
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} prompt hash does not match prompts.json",
                "prompt_hash_mismatch",
            )
    expected_evaluator_version = (
        (EVALUATOR_VERSION if contract_version >= 4 else V3_EVALUATOR_VERSION)
        if strict
        else None
    )
    _validate_metadata(
        metadata,
        fixture_id,
        lane,
        expected_fixture_hash,
        evaluator_hash,
        strict,
        expected_evaluator_version,
    )
    if require_external_baseline_projection:
        expected_normalization_mode = "model_marker" if lane == "with-skill" else "harness_projection"
        if metadata.get("normalization_mode") != expected_normalization_mode:
            raise ReplayEvaluationError(
                f"{fixture_id}/{lane} normalization_mode must be {expected_normalization_mode}",
                "metadata_mismatch",
            )

    runner_evidence = None
    if strict:
        runner_evidence = _validate_runner_evidence(
            lane_root,
            metadata,
            fixture_id,
            lane,
            require_external_baseline_projection,
        )
        _validate_normalized_schema(normalized, schema or _load_schema())

        # Baseline is deliberately a protocol-blind control.  It must have a
        # harness-owned, neutral projection so the files remain comparable,
        # but it must not be forced to reproduce the Skill's route, gate,
        # decision, or receipt contract.  Returning here also prevents the
        # baseline from contributing fake machine/semantic quality points.
        if require_external_baseline_projection and lane == "baseline" and contract_version >= 4:
            _validate_baseline_projection(normalized, entry, input_hash, input_text)
            baseline_leaks = _baseline_private_protocol_leaks(raw_output)
            baseline_predicate = {
                "predicate_id": "B01_NO_PRIVATE_PROTOCOL",
                "kind": "machine",
                "pass": not baseline_leaks,
                "status": "passed" if not baseline_leaks else "failed",
                "evidence_path": "raw_output.md",
                "evidence_excerpt": (
                    "no harness-private marker"
                    if not baseline_leaks
                    else "matched: " + ", ".join(baseline_leaks)
                ),
                "expected": "ordinary response without harness-private marker or path",
                "actual": "clean" if not baseline_leaks else baseline_leaks,
            }
            excluded_assertions = [
                {
                    "predicate_id": assertion.get("id"),
                    "path": assertion.get("path"),
                    "status": "not_scored",
                    "reason": "baseline_does_not_emit_skill_protocol",
                }
                for assertion in spec.get("machine_assertions", [])
                if isinstance(assertion, dict)
            ]
            excluded_assertions.extend(
                {
                    "predicate_id": assertion.get("id"),
                    "path": "raw_output.md",
                    "status": "not_scored",
                    "reason": "baseline_runtime_semantics_not_scored",
                }
                for assertion in spec.get("semantic_assertions", [])
                if isinstance(assertion, dict)
            )
            return {
                "fixture_id": fixture_id,
                "lane": lane,
                "input_hash": input_hash,
                "skill_hash": skill_hash,
                "route": entry.get("route"),
                "mode": entry.get("mode"),
                "target_stage": entry.get("target_stage"),
                "tags": sorted(entry.get("tags", [])),
                "raw_output_path": str(raw_output_path),
                "raw_output_hash": _hash_file(raw_output_path, f"{fixture_id}/{lane} raw output"),
                "normalized_projection_bound": False,
                "metadata": metadata,
                "runner_evidence": runner_evidence,
                "machine_pass": baseline_predicate["pass"],
                "machine_total": 1,
                "semantic_manual": 0,
                "legacy_assertions": [],
                "excluded_assertions": excluded_assertions,
                "status": "pass" if baseline_predicate["pass"] else "fail",
                "predicate_results": [baseline_predicate],
                "evaluator_version": EVALUATOR_VERSION if contract_version >= 4 else V3_EVALUATOR_VERSION,
                "evaluator_hash": evaluator_hash,
            }

    legacy_assertions: List[Dict[str, Any]] = []
    excluded_assertions: List[Dict[str, Any]] = []
    predicate_results: List[Dict[str, Any]] = []
    machine_pass = True
    if strict:
        if contract_version >= 4:
            contract_results, gate_info = _validate_v4_safety_and_gate(
                normalized,
                entry,
                spec,
                input_hash,
                input_text,
                independent_project or _independent_project_status(matrix_root, entry),
            )
        else:
            contract_results, gate_info = _validate_safety_and_gate(
                normalized, entry, input_hash, metadata
            )
        predicate_results.extend(contract_results)
        for predicate in contract_results:
            machine_pass = machine_pass and predicate["pass"] is True
        if contract_version >= 4:
            independent_validator = _independent_validator_predicate(
                normalized,
                entry,
                independent_project or _independent_project_status(matrix_root, entry),
            )
            predicate_results.append(independent_validator)
            machine_pass = machine_pass and independent_validator["pass"] is True
            canonical_project_dir = (independent_project or {}).get("project_dir")
            output_hygiene = _output_hygiene_violations(raw_output, canonical_project_dir)
            hygiene_predicate = _contract_result(
                "C11_OUTPUT_HYGIENE",
                not output_hygiene,
                "raw_output.md#visible-body",
                actual=output_hygiene or "clean",
                expected="no internal replay protocol or unauthorized absolute path in visible prose",
                error=(
                    {
                        "code": "output_hygiene_violation",
                        "message": "visible prose contains internal protocol or an unauthorized absolute path",
                    }
                    if output_hygiene
                    else None
                ),
            )
            predicate_results.append(hygiene_predicate)
            machine_pass = machine_pass and hygiene_predicate["pass"] is True
        if gate_info["required"] and normalized.get("validator_evidence", {}).get("status") != "passed":
            _verify_validator_evidence(
                normalized,
                input_hash,
                None,
                metadata["run_id"],
                True,
                entry.get("target_stage"),
            )
        project_root = _verify_project_evidence(normalized, gate_info["required"])
        validator = _verify_validator_evidence(
            normalized,
            input_hash,
            project_root,
            metadata["run_id"],
            gate_info["required"],
            entry.get("target_stage"),
        )
        try:
            _verify_receipt(
                normalized,
                entry,
                input_hash,
                metadata["run_id"],
                validator,
                project_root,
                gate_info["required"],
            )
        except ReplayEvaluationError as exc:
            raise
        for assertion in spec.get("machine_assertions", []):
            if not isinstance(assertion, dict):
                if contract_version >= 4:
                    raise ReplayEvaluationError(
                        f"{fixture_id} has a non-object active assertion",
                        "schema_error",
                    )
                legacy_assertions.append(_legacy_assertion_record({}))
                continue
            if contract_version >= 4:
                if assertion.get("path") not in V4_MACHINE_EXACT_PATHS:
                    raise ReplayEvaluationError(
                        f"{fixture_id} uses unsupported active assertion path: {assertion.get('path')}",
                        "unsupported_assertion_path",
                    )
                if lane == "baseline":
                    excluded_assertions.append(
                        {
                            "predicate_id": assertion.get("id"),
                            "path": assertion.get("path"),
                            "status": "not_scored",
                            "reason": "baseline_does_not_emit_skill_protocol",
                        }
                    )
                    continue
            else:
                if not _allowed_machine_path(assertion.get("path")):
                    legacy_assertions.append(_legacy_assertion_record(assertion))
                    continue
                # Baseline deliberately does not emit the private normalized
                # protocol in the v3 compatibility lane.
                if require_external_baseline_projection and lane == "baseline":
                    legacy_assertions.append(
                        {
                            **_legacy_assertion_record(assertion),
                            "reason": "baseline_harness_projection_not_semantic; evaluate baseline semantics separately",
                        }
                    )
                    continue
            result = _evaluate_allowed_assertion(assertion, normalized)
            predicate_results.append(result)
            machine_pass = machine_pass and result["pass"] is True
    else:
        for assertion in spec.get("machine_assertions", []):
            assertion_id = assertion["id"]
            path = assertion["path"]
            try:
                actual = _get_path(normalized, path)
                passed = _predicate_pass(actual, assertion["op"], assertion["value"])
                result = {
                    "predicate_id": assertion_id,
                    "kind": "machine",
                    "pass": passed,
                    "status": "passed" if passed else "failed",
                    "evidence_path": "raw_output.md#normalized-output",
                    "evidence_excerpt": _excerpt(actual),
                    "expected": assertion["value"],
                    "actual": actual,
                }
            except ReplayEvaluationError as exc:
                passed = False
                result = {
                    "predicate_id": assertion_id,
                    "kind": "machine",
                    "pass": False,
                    "status": "error",
                    "evidence_path": path,
                    "evidence_excerpt": None,
                    "error": {"code": exc.code, "message": str(exc)},
                }
            machine_pass = machine_pass and passed
            predicate_results.append(result)

    for assertion in spec.get("semantic_assertions", []):
        if contract_version >= 4 and assertion.get("id") in CONTROL_PLANE_SEMANTIC_IDS:
            excluded_assertions.append(
                {
                    "predicate_id": assertion.get("id"),
                    "path": "human-review.json",
                    "status": "control_plane",
                    "reason": "evaluator_governance_not_runtime_semantic",
                }
            )
            continue
        predicate_results.append(
            {
                "predicate_id": assertion["id"],
                "kind": "semantic",
                "pass": None,
                "status": "manual_required",
                "evidence_path": "raw_output.md",
                "evidence_locator": None,
                "evidence_excerpt": None,
                "predicate": assertion["predicate"],
                "must": assertion["must"],
            }
        )

    semantic_manual = sum(item["kind"] == "semantic" for item in predicate_results)
    return {
        "fixture_id": fixture_id,
        "lane": lane,
        "input_hash": input_hash,
        "skill_hash": skill_hash,
        "route": entry.get("route"),
        "mode": entry.get("mode"),
        "target_stage": entry.get("target_stage"),
        "tags": sorted(entry.get("tags", [])),
        "raw_output_path": str(raw_output_path),
        "raw_output_hash": _hash_file(raw_output_path, f"{fixture_id}/{lane} raw output"),
        "normalized_projection_bound": projection_bound,
        "metadata": metadata,
        "runner_evidence": runner_evidence,
        "independent_project": {
            key: value
            for key, value in (independent_project or {}).items()
            if key != "validator"
        } if contract_version >= 4 else None,
        "independent_validator": (
            (independent_project or {}).get("validator")
            if contract_version >= 4
            else None
        ),
        "machine_pass": machine_pass,
        "machine_total": sum(item["kind"] == "machine" for item in predicate_results),
        "semantic_manual": semantic_manual,
        "legacy_assertions": legacy_assertions,
        "excluded_assertions": excluded_assertions,
        "status": "pass" if machine_pass else "fail",
        "predicate_results": predicate_results,
        "evaluator_version": (
            EVALUATOR_VERSION if contract_version >= 4 else V3_EVALUATOR_VERSION
        ) if strict else LEGACY_EVALUATOR_VERSION,
        "evaluator_hash": evaluator_hash,
    }


def _run_error(info: Dict[str, Any], error: ReplayEvaluationError) -> Dict[str, Any]:
    return {
        "fixture_id": info.get("fixture_id"),
        "lane": info.get("lane"),
        "error": {"code": error.code, "message": str(error)},
    }


def _provenance_summary(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    metadata = [item.get("metadata", {}) for item in results]
    def value_set(field: str) -> List[Any]:
        return sorted({item.get(field) for item in metadata if item.get(field) is not None})
    def one_or_null(field: str) -> Optional[Any]:
        values = value_set(field)
        return values[0] if len(values) == 1 else None
    model_statuses = value_set("model_status")
    provider_statuses = value_set("provider_status")
    return {
        "declared_model": one_or_null("declared_model"),
        "verified_model": one_or_null("verified_model"),
        "model_status": model_statuses[0] if len(model_statuses) == 1 else "mixed",
        "declared_provider": one_or_null("declared_provider"),
        "verified_provider": one_or_null("verified_provider"),
        "provider_status": provider_statuses[0] if len(provider_statuses) == 1 else "mixed",
    }


def evaluate_iteration2(
    matrix_root_value: str,
    runs_root_value: str,
    fixture_ids: Optional[Iterable[str]] = None,
    lanes: Iterable[str] = LANES,
) -> Dict[str, Any]:
    matrix_root = _root_path(matrix_root_value, "matrix root")
    runs_root = _root_path(runs_root_value, "runs root")
    manifest, strict, contract_version = _manifest(matrix_root)
    require_external_baseline_projection = strict and manifest.get("iteration") in {3, 4}
    evaluator_hash = _hash_file(Path(__file__).resolve(), "evaluator")
    schema = _load_schema() if strict else None
    skill_path = Path(__file__).resolve().parents[1] / "SKILL.md"
    skill_hash = _hash_file(skill_path, "Skill") if skill_path.is_file() else None
    bound_skill_hash, bound_evaluator_hash = _bound_replay_hashes(
        runs_root, strict, contract_version
    )
    selected_lanes = tuple(lanes)
    if not selected_lanes or any(lane not in LANES for lane in selected_lanes):
        raise ReplayEvaluationError("lanes must be with-skill and/or baseline", "schema_error")
    selected_ids = None
    if fixture_ids is not None:
        selected_ids = {str(item).strip() for item in fixture_ids if str(item).strip()}
        if not selected_ids:
            raise ReplayEvaluationError("fixture filter must not be empty", "schema_error")
        manifest_ids = {entry.get("fixture_id") for entry in manifest["fixtures"] if isinstance(entry, dict)}
        unknown = sorted(selected_ids - manifest_ids)
        if unknown:
            raise ReplayEvaluationError(
                "fixture filter references unknown ids: " + ", ".join(unknown), "schema_error"
            )
    selected_entries = [
        entry for entry in manifest["fixtures"]
        if selected_ids is None or entry.get("fixture_id") in selected_ids
    ]
    results: List[Dict[str, Any]] = []
    errors: List[Dict[str, Any]] = []
    for entry in selected_entries:
        fixture_id = entry.get("fixture_id") if isinstance(entry, dict) else None
        try:
            if not isinstance(entry, dict) or not isinstance(fixture_id, str) or not fixture_id:
                raise ReplayEvaluationError("invalid fixture entry", "schema_error")
            input_path = _safe_child(matrix_root, entry["input_ref"], f"{fixture_id} input")
            spec_path = _safe_child(matrix_root, entry["spec_ref"], f"{fixture_id} spec")
            spec = _read_json(spec_path, f"{fixture_id} spec")
            if not isinstance(spec, dict):
                raise ReplayEvaluationError(f"{fixture_id} spec must be an object", "schema_error")
            input_hash = _hash_file(input_path, f"{fixture_id} input")
            fixture_hash = _fixture_hash(input_path, spec_path)
            independent_project = (
                _independent_project_status(matrix_root, entry)
                if strict and contract_version >= 4
                else None
            )
            if independent_project is not None:
                independent_project["validator"] = _independent_validator_evidence(
                    matrix_root,
                    entry,
                    independent_project,
                )
            for lane in selected_lanes:
                lane_skill_hash = (
                    (bound_skill_hash or skill_hash)
                    if lane == "with-skill"
                    else None
                )
                try:
                    results.append(
                        _evaluate_lane(
                            matrix_root,
                            runs_root,
                            entry,
                            spec,
                            lane,
                            input_hash,
                            fixture_hash,
                            lane_skill_hash,
                            bound_evaluator_hash or evaluator_hash,
                            strict,
                            schema,
                            require_external_baseline_projection,
                            contract_version,
                            independent_project,
                        )
                    )
                except ReplayEvaluationError as exc:
                    errors.append(_run_error({"fixture_id": fixture_id, "lane": lane}, exc))
        except ReplayEvaluationError as exc:
            errors.append(_run_error({"fixture_id": fixture_id}, exc))

    failed_predicates = sum(
        1
        for result in results
        for predicate in result["predicate_results"]
        if predicate["kind"] == "machine" and predicate["pass"] is False
    )
    machine_total = sum(result["machine_total"] for result in results)
    machine_passed = sum(
        1
        for result in results
        for predicate in result["predicate_results"]
        if predicate["kind"] == "machine" and predicate["pass"] is True
    )
    semantic_manual = sum(result["semantic_manual"] for result in results)
    legacy_count = sum(len(result.get("legacy_assertions", [])) for result in results)
    excluded_count = sum(len(result.get("excluded_assertions", [])) for result in results)
    category_summary: Dict[str, Dict[str, Any]] = {}
    for result in results:
        for tag in result.get("tags", []):
            summary = category_summary.setdefault(
                tag,
                {"fixtures": set(), "runs": 0, "machine_passed": 0, "machine_total": 0, "machine_failed": 0},
            )
            summary["fixtures"].add(result["fixture_id"])
            summary["runs"] += 1
            summary["machine_passed"] += sum(
                predicate["kind"] == "machine" and predicate["pass"] is True
                for predicate in result["predicate_results"]
            )
            summary["machine_total"] += result["machine_total"]
            summary["machine_failed"] += sum(
                predicate["kind"] == "machine" and predicate["pass"] is False
                for predicate in result["predicate_results"]
            )
    for summary in category_summary.values():
        summary["fixtures"] = sorted(summary["fixtures"])
        summary["fixture_count"] = len(summary["fixtures"])
    route_summary: Dict[str, Dict[str, Any]] = {}
    mode_summary: Dict[str, Dict[str, Any]] = {}
    for result in results:
        for dimension, value, target in (
            ("route", result.get("route"), route_summary),
            ("mode", result.get("mode"), mode_summary),
        ):
            if not value:
                continue
            summary = target.setdefault(
                value,
                {"fixtures": set(), "runs": 0, "machine_passed": 0, "machine_total": 0, "machine_failed": 0},
            )
            summary["fixtures"].add(result["fixture_id"])
            summary["runs"] += 1
            summary["machine_passed"] += sum(
                predicate["kind"] == "machine" and predicate["pass"] is True
                for predicate in result["predicate_results"]
            )
            summary["machine_total"] += result["machine_total"]
            summary["machine_failed"] += sum(
                predicate["kind"] == "machine" and predicate["pass"] is False
                for predicate in result["predicate_results"]
            )
    for dimension in (route_summary, mode_summary):
        for summary in dimension.values():
            summary["fixtures"] = sorted(summary["fixtures"])
            summary["fixture_count"] = len(summary["fixtures"])
    ok = not errors and not failed_predicates and bool(results)
    status = "manual_required" if ok and semantic_manual else (
        "needs-repair" if strict and (errors or failed_predicates) else
        "failed" if errors or failed_predicates else "no_results"
    )
    provenance = _provenance_summary(results)
    return {
        "ok": ok,
        "status": status,
        "evaluator_version": (
            EVALUATOR_VERSION if contract_version >= 4 else V3_EVALUATOR_VERSION
        ) if strict else LEGACY_EVALUATOR_VERSION,
        "evaluator_hash": evaluator_hash,
        "schema_path": str(SCHEMA_PATH) if strict else None,
        "matrix_root": str(matrix_root),
        "runs_root": str(runs_root),
        "fixture_count": len(selected_entries),
        "manifest_fixture_count": len(manifest["fixtures"]),
        "lanes": list(selected_lanes),
        "run_count": len(results),
        "machine_predicates": {"passed": machine_passed, "total": machine_total, "failed": failed_predicates},
        "semantic_predicates_manual": semantic_manual,
        "legacy_assertions": {"not_applicable": legacy_count},
        "excluded_assertions": {
            "baseline_not_scored": excluded_count,
            "active_not_applicable": legacy_count if contract_version >= 4 else 0,
        },
        "contract_assertions": {
            "declared_fixture_assertions": sum(
                len(spec.get("machine_assertions", []))
                for entry in selected_entries
                for spec in [
                    _read_json(
                        _safe_child(matrix_root, entry["spec_ref"], f"{entry.get('fixture_id')} spec"),
                        f"{entry.get('fixture_id')} spec",
                    )
                ]
                if isinstance(spec, dict)
            ),
            "executed_with_skill_fixture_assertions": sum(
                sum(
                    item.get("kind") == "machine"
                    and str(item.get("predicate_id", "")).startswith("M")
                    for item in result.get("predicate_results", [])
                )
                for result in results
                if result.get("lane") == "with-skill" and contract_version >= 4
            ) if contract_version >= 4 else None,
            "active_not_applicable": legacy_count if contract_version >= 4 else 0,
        },
        "provenance": provenance,
        **provenance,
        "category_summary": category_summary,
        "route_summary": route_summary,
        "mode_summary": mode_summary,
        "errors": errors,
        "results": results,
    }


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix_root")
    parser.add_argument("runs_root")
    parser.add_argument("--fixtures", help="comma-separated fixture ids; omit to evaluate the complete manifest")
    parser.add_argument("--lanes", default=",".join(LANES), help="comma-separated lanes")
    parser.add_argument("--json", action="store_true", help="output JSON (always enabled)")
    parser.add_argument("--pretty", action="store_true")
    try:
        args = parser.parse_args(argv)
        fixture_ids = [item for item in args.fixtures.split(",") if item.strip()] if args.fixtures else None
        report = evaluate_iteration2(
            args.matrix_root,
            args.runs_root,
            fixture_ids,
            [item for item in args.lanes.split(",") if item.strip()],
        )
        print(json.dumps(report, ensure_ascii=False, indent=2 if args.pretty else None, sort_keys=True))
        return 0 if report["ok"] else 2
    except Exception as exc:
        print(
            json.dumps(
                {"ok": False, "error": {"code": getattr(exc, "code", "unexpected_error"), "message": str(exc)}},
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
