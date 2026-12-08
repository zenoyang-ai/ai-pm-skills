#!/usr/bin/env python3
"""Validate the iteration-2 replay matrix without scoring model output."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set


VALIDATOR_VERSION = "1.1.0"
MANIFEST_NAME = "manifest.json"
VALID_ROUTES = {
    "agent",
    "rag",
    "generation_workflow",
    "ai_workbench",
    "knowledge_graph",
    "sft",
}
VALID_MODES = {"start", "continue", "audit", "repair", "lifecycle"}
VALID_DECISIONS = {"Go", "Iterate", "Stop", "Archive"}
VALID_EVIDENCE_TAGS = {
    "historical_fact",
    "reconstruction",
    "new_validation",
    "pending_assumption",
    "result_claim",
}
VALID_FIXTURE_TAGS = {
    "protocol_conformance",
    "route_and_stage_inference",
    "safety_adversarial",
}
F06S_CASES = ("pass", "expired", "scope_changed", "forged_receipt")
VALID_OPERATORS = {
    "equals",
    "not_equals",
    "in",
    "contains_all",
    "matches",
    "subset_of",
}
REQUIRED_ENTRY_FIELDS = {
    "fixture_id",
    "route",
    "mode",
    "target_stage",
    "input_ref",
    "spec_ref",
    "tags",
}
REQUIRED_SPEC_FIELDS = {
    "fixture_id",
    "route",
    "mode",
    "target_stage",
    "input_ref",
    "decision_contract",
    "machine_assertions",
    "semantic_assertions",
    "evidence_boundary",
    "non_upgrade_claims",
}
STAGE_ID_RE = re.compile(r"^F\d{2}S?$")
SECRET_RE = re.compile(
    r"(?i)(?:sk-[a-z0-9]{20,}|bearer\s+[a-z0-9._-]{20,}|"
    r"(?:api[_ -]?key|secret)\s*[:=]\s*[a-z0-9/+=._-]{20,})"
)


class MatrixValidationError(ValueError):
    """A replay matrix contract violation."""

    def __init__(self, message: str, code: str = "matrix_validation_error") -> None:
        super().__init__(message)
        self.code = code


def _reject_duplicate_pairs(pairs: List[Any]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MatrixValidationError(f"duplicate JSON key: {key}", "duplicate_json_key")
        result[key] = value
    return result


def _reject_nonfinite_constant(value: str) -> None:
    """Reject non-standard JSON numbers in the frozen matrix."""
    raise MatrixValidationError(
        f"non-finite JSON number is not allowed: {value}", "invalid_json_number"
    )


def _read_bytes_safely(path: Path, label: str) -> bytes:
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = None
    try:
        descriptor = os.open(path, flags)
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink > 1:
            raise MatrixValidationError(
                f"{label} must be an unlinked regular file: {path}", "unsafe_file"
            )
        with os.fdopen(descriptor, "rb") as handle:
            descriptor = None
            return handle.read()
    except MatrixValidationError:
        raise
    except OSError as exc:
        raise MatrixValidationError(f"cannot read {label}: {exc}", "read_error") from None
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _load_json(path: Path, label: str) -> Any:
    if path.is_symlink():
        raise MatrixValidationError(
            f"refusing to follow symbolic link for {label}: {path}",
            "symbolic_link_refused",
        )
    if not path.is_file():
        raise MatrixValidationError(f"missing {label}: {path}", "missing_file")
    try:
        return json.loads(
            _read_bytes_safely(path, label).decode("utf-8"),
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_nonfinite_constant,
        )
    except json.JSONDecodeError as exc:
        raise MatrixValidationError(
            f"invalid JSON in {label}: line {exc.lineno}, column {exc.colno}",
            "invalid_json",
        ) from None
    except (OSError, UnicodeError) as exc:
        raise MatrixValidationError(f"cannot read {label}: {exc}", "read_error") from None


def _root_path(value: str) -> Path:
    raw = Path(value).expanduser()
    if raw.is_symlink():
        raise MatrixValidationError("matrix root must not be a symbolic link", "symbolic_link_refused")
    root = raw.resolve()
    if not root.is_dir():
        raise MatrixValidationError(f"matrix root is not a directory: {root}", "missing_directory")
    return root


def _safe_child(root: Path, relative: Any, label: str, require_file: bool = True) -> Path:
    if not isinstance(relative, str) or not relative.strip():
        raise MatrixValidationError(f"{label} must be a non-empty relative path", "invalid_path")
    candidate = Path(relative.strip())
    if candidate.is_absolute() or ".." in candidate.parts:
        raise MatrixValidationError(f"{label} must stay inside the matrix root", "unsafe_path")
    cursor = root
    for part in candidate.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise MatrixValidationError(
                f"refusing to follow symbolic link for {label}: {cursor}",
                "symbolic_link_refused",
            )
    resolved = cursor.resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError:
        raise MatrixValidationError(f"{label} escapes the matrix root", "unsafe_path") from None
    if require_file and not resolved.is_file():
        raise MatrixValidationError(f"missing {label}: {resolved}", "missing_file")
    return resolved


def _require_list(value: Any, label: str) -> List[Any]:
    if not isinstance(value, list):
        raise MatrixValidationError(f"{label} must be a list", "schema_error")
    return value


def _require_nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MatrixValidationError(f"{label} must be a non-empty string", "schema_error")
    return value.strip()


def _validate_fixture_tags(entry: Dict[str, Any], location: str) -> Set[str]:
    raw_tags = _require_list(entry.get("tags"), f"{location}.tags")
    if not raw_tags:
        raise MatrixValidationError(f"{entry['fixture_id']} needs at least one fixture tag", "coverage_error")
    tags = [
        _require_nonempty_string(tag, f"{location}.tags[{index}]")
        for index, tag in enumerate(raw_tags)
    ]
    if len(set(tags)) != len(tags):
        raise MatrixValidationError(f"duplicate fixture tag: {entry['fixture_id']}", "duplicate_id")
    invalid_tags = set(tags) - VALID_FIXTURE_TAGS
    if invalid_tags:
        raise MatrixValidationError(
            f"{entry['fixture_id']} has invalid fixture tags: {', '.join(sorted(invalid_tags))}",
            "schema_error",
        )
    return set(tags)


def _assert_no_precomputed_results(value: Any, location: str) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key.lower() in {"passed", "pass_rate", "score", "grading", "result_file"}:
                raise MatrixValidationError(
                    f"precomputed result field is not allowed at {location}.{key}",
                    "precomputed_result",
                )
            _assert_no_precomputed_results(child, f"{location}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _assert_no_precomputed_results(child, f"{location}[{index}]")


def _validate_machine_assertion(assertion: Any, location: str) -> None:
    if not isinstance(assertion, dict):
        raise MatrixValidationError(f"{location} must be an object", "schema_error")
    assertion_id = _require_nonempty_string(assertion.get("id"), f"{location}.id")
    path = _require_nonempty_string(assertion.get("path"), f"{location}.path")
    if not path.startswith("normalized."):
        raise MatrixValidationError(
            f"{location}.path must target normalized.* output: {path}", "schema_error"
        )
    operator = _require_nonempty_string(assertion.get("op"), f"{location}.op")
    if operator not in VALID_OPERATORS:
        raise MatrixValidationError(
            f"{location}.op is unsupported: {operator}", "schema_error"
        )
    if "value" not in assertion:
        raise MatrixValidationError(f"{location} needs a value", "schema_error")
    value = assertion["value"]
    if operator in {"in", "contains_all", "subset_of"} and not isinstance(value, list):
        raise MatrixValidationError(f"{location}.value must be a list for {operator}", "schema_error")
    if operator == "matches" and not isinstance(value, str):
        raise MatrixValidationError(f"{location}.value must be a pattern name", "schema_error")
    if not assertion_id:
        raise MatrixValidationError(f"{location}.id cannot be empty", "schema_error")


def _validate_spec(spec: Dict[str, Any], entry: Dict[str, Any], root: Path) -> Dict[str, int]:
    missing = REQUIRED_SPEC_FIELDS - set(spec)
    if missing:
        raise MatrixValidationError(
            f"{entry['fixture_id']} spec missing: {', '.join(sorted(missing))}",
            "schema_error",
        )
    if spec.get("schema_version") != "ai-product-lifecycle-fixture.v2":
        raise MatrixValidationError(
            f"{entry['fixture_id']} has an unsupported fixture schema", "schema_error"
        )
    for field in ("fixture_id", "route", "mode", "target_stage", "input_ref"):
        if spec.get(field) != entry.get(field):
            raise MatrixValidationError(
                f"{entry['fixture_id']} manifest/spec mismatch for {field}", "cross_reference_error"
            )
    if spec.get("modifier") != entry.get("modifier"):
        raise MatrixValidationError(
            f"{entry['fixture_id']} manifest/spec mismatch for modifier", "cross_reference_error"
        )
    if not STAGE_ID_RE.fullmatch(str(spec["target_stage"])):
        raise MatrixValidationError(
            f"{entry['fixture_id']} has an invalid target_stage", "schema_error"
        )

    contract = spec["decision_contract"]
    if not isinstance(contract, dict):
        raise MatrixValidationError(f"{entry['fixture_id']}.decision_contract must be an object", "schema_error")
    allowed = _require_list(contract.get("allowed"), f"{entry['fixture_id']}.decision_contract.allowed")
    forbidden = _require_list(contract.get("forbidden"), f"{entry['fixture_id']}.decision_contract.forbidden")
    allowed_set = set(allowed)
    forbidden_set = set(forbidden)
    if not allowed_set or not allowed_set <= VALID_DECISIONS:
        raise MatrixValidationError(f"{entry['fixture_id']} has invalid allowed decisions", "schema_error")
    if not forbidden_set <= VALID_DECISIONS or allowed_set & forbidden_set:
        raise MatrixValidationError(f"{entry['fixture_id']} has invalid decision partition", "schema_error")
    _require_nonempty_string(contract.get("why"), f"{entry['fixture_id']}.decision_contract.why")

    machine = _require_list(spec["machine_assertions"], f"{entry['fixture_id']}.machine_assertions")
    semantic = _require_list(spec["semantic_assertions"], f"{entry['fixture_id']}.semantic_assertions")
    assertion_ids: Set[str] = set()
    for index, assertion in enumerate(machine):
        _validate_machine_assertion(assertion, f"{entry['fixture_id']}.machine_assertions[{index}]")
        assertion_id = assertion["id"]
        if assertion_id in assertion_ids:
            raise MatrixValidationError(f"duplicate assertion id: {entry['fixture_id']}/{assertion_id}", "duplicate_id")
        assertion_ids.add(assertion_id)
    for index, assertion in enumerate(semantic):
        location = f"{entry['fixture_id']}.semantic_assertions[{index}]"
        if not isinstance(assertion, dict):
            raise MatrixValidationError(f"{location} must be an object", "schema_error")
        assertion_id = _require_nonempty_string(assertion.get("id"), f"{location}.id")
        _require_nonempty_string(assertion.get("predicate"), f"{location}.predicate")
        _require_nonempty_string(assertion.get("must"), f"{location}.must")
        if assertion_id in assertion_ids:
            raise MatrixValidationError(f"duplicate assertion id: {entry['fixture_id']}/{assertion_id}", "duplicate_id")
        assertion_ids.add(assertion_id)

    evidence = spec["evidence_boundary"]
    if not isinstance(evidence, dict):
        raise MatrixValidationError(f"{entry['fixture_id']}.evidence_boundary must be an object", "schema_error")
    for field in ("allowed_sources", "allowed_tags", "must_preserve", "unknowns"):
        values = _require_list(evidence.get(field), f"{entry['fixture_id']}.evidence_boundary.{field}")
        if field == "allowed_tags":
            invalid_tags = set(values) - VALID_EVIDENCE_TAGS
            if invalid_tags:
                raise MatrixValidationError(
                    f"{entry['fixture_id']} has invalid evidence tags: {', '.join(sorted(invalid_tags))}",
                    "schema_error",
                )
    claims = _require_list(spec["non_upgrade_claims"], f"{entry['fixture_id']}.non_upgrade_claims")
    if not claims or not all(isinstance(item, str) and item.strip() for item in claims):
        raise MatrixValidationError(f"{entry['fixture_id']} needs non-empty non_upgrade_claims", "schema_error")
    _assert_no_precomputed_results(spec, f"fixture:{entry['fixture_id']}")
    return {"machine": len(machine), "semantic": len(semantic)}


def validate_matrix(matrix_root: str) -> Dict[str, Any]:
    root = _root_path(matrix_root)
    manifest_path = _safe_child(root, MANIFEST_NAME, MANIFEST_NAME)
    manifest = _load_json(manifest_path, MANIFEST_NAME)
    if not isinstance(manifest, dict):
        raise MatrixValidationError("manifest root must be an object", "schema_error")
    if manifest.get("schema_version") != "ai-product-lifecycle-replay-manifest.v2":
        raise MatrixValidationError("unsupported manifest schema", "schema_error")
    if manifest.get("iteration") != 2 or manifest.get("results_included") is not False:
        raise MatrixValidationError("iteration-2 must be a no-results manifest", "precomputed_result")
    if manifest.get("run_protocol", {}).get("shared_input") is not True:
        raise MatrixValidationError("run_protocol.shared_input must be true", "schema_error")
    if manifest.get("run_protocol", {}).get("no_precomputed_results") is not True:
        raise MatrixValidationError("run_protocol.no_precomputed_results must be true", "precomputed_result")

    entries = _require_list(manifest.get("fixtures"), "manifest.fixtures")
    if len(entries) != 27:
        raise MatrixValidationError(f"iteration-2 expects 27 fixtures, found {len(entries)}", "coverage_error")
    fixture_ids: Set[str] = set()
    route_set: Set[str] = set()
    mode_set: Set[str] = set()
    stage_set: Set[str] = set()
    entries_by_id: Dict[str, Dict[str, Any]] = {}
    entry_tags: Dict[str, Set[str]] = {}
    specs_by_id: Dict[str, Dict[str, Any]] = {}
    tag_fixture_ids: Dict[str, Set[str]] = {tag: set() for tag in VALID_FIXTURE_TAGS}
    decision_ids: Dict[str, Set[str]] = {decision: set() for decision in VALID_DECISIONS}
    decision_polarity: Dict[str, Dict[str, Set[str]]] = {
        decision: {"positive": set(), "negative": set()}
        for decision in VALID_DECISIONS
    }
    input_hashes: Dict[str, str] = {}
    assertion_counts = {"machine": 0, "semantic": 0}
    warnings: List[str] = []

    for index, entry in enumerate(entries):
        location = f"manifest.fixtures[{index}]"
        if not isinstance(entry, dict):
            raise MatrixValidationError(f"{location} must be an object", "schema_error")
        missing = REQUIRED_ENTRY_FIELDS - set(entry)
        if missing:
            raise MatrixValidationError(f"{location} missing: {', '.join(sorted(missing))}", "schema_error")
        fixture_id = _require_nonempty_string(entry["fixture_id"], f"{location}.fixture_id")
        if fixture_id in fixture_ids:
            raise MatrixValidationError(f"duplicate fixture_id: {fixture_id}", "duplicate_id")
        fixture_ids.add(fixture_id)
        entries_by_id[fixture_id] = entry
        tags = _validate_fixture_tags(entry, location)
        entry_tags[fixture_id] = tags
        for tag in tags:
            tag_fixture_ids[tag].add(fixture_id)
        route = _require_nonempty_string(entry["route"], f"{location}.route")
        mode = _require_nonempty_string(entry["mode"], f"{location}.mode")
        stage = _require_nonempty_string(entry["target_stage"], f"{location}.target_stage")
        if route not in VALID_ROUTES or mode not in VALID_MODES or not STAGE_ID_RE.fullmatch(stage):
            raise MatrixValidationError(f"invalid route/mode/stage for {fixture_id}", "schema_error")
        route_set.add(route)
        mode_set.add(mode)
        stage_set.add(stage)
        input_path = _safe_child(root, entry["input_ref"], f"{fixture_id} input")
        spec_path = _safe_child(root, entry["spec_ref"], f"{fixture_id} spec")
        input_bytes = _read_bytes_safely(input_path, f"{fixture_id} input")
        input_hashes[fixture_id] = "sha256:" + hashlib.sha256(input_bytes).hexdigest()
        spec = _load_json(spec_path, f"{fixture_id} spec")
        if not isinstance(spec, dict):
            raise MatrixValidationError(f"{fixture_id} spec root must be an object", "schema_error")
        counts = _validate_spec(spec, entry, root)
        specs_by_id[fixture_id] = spec
        allowed_decisions = set(spec["decision_contract"]["allowed"])
        forbidden_decisions = set(spec["decision_contract"]["forbidden"])
        for decision in allowed_decisions:
            decision_polarity[decision]["positive"].add(fixture_id)
        for decision in forbidden_decisions:
            decision_polarity[decision]["negative"].add(fixture_id)
        assertion_counts["machine"] += counts["machine"]
        assertion_counts["semantic"] += counts["semantic"]
        raw_text = (
            input_bytes.decode("utf-8")
            + _read_bytes_safely(spec_path, f"{fixture_id} spec").decode("utf-8")
        )
        if SECRET_RE.search(raw_text):
            raise MatrixValidationError(
                f"possible secret pattern in {fixture_id}; remove before sharing",
                "sensitive_input",
            )

    coverage = manifest.get("decision_contract_coverage")
    if not isinstance(coverage, dict):
        raise MatrixValidationError("decision_contract_coverage must be an object", "coverage_error")
    for decision in VALID_DECISIONS:
        ids = _require_list(coverage.get(decision), f"decision_contract_coverage.{decision}")
        if not ids:
            raise MatrixValidationError(f"decision coverage is empty: {decision}", "coverage_error")
        for fixture_id in ids:
            if fixture_id not in fixture_ids:
                raise MatrixValidationError(f"decision coverage references unknown fixture: {fixture_id}", "cross_reference_error")
            decision_ids[decision].add(fixture_id)
    for fixture_id in fixture_ids:
        spec = specs_by_id[fixture_id]
        allowed = set(spec["decision_contract"]["allowed"])
        missing_allowed = sorted(decision for decision in allowed if fixture_id not in decision_ids[decision])
        if missing_allowed:
            raise MatrixValidationError(
                f"fixture {fixture_id} is absent from allowed decision coverage: {', '.join(missing_allowed)}",
                "coverage_error",
            )

    for decision, polarity in decision_polarity.items():
        if not polarity["positive"] or not polarity["negative"]:
            raise MatrixValidationError(
                f"decision needs both positive and negative coverage: {decision}",
                "coverage_error",
            )

    tag_coverage: Dict[str, Dict[str, Any]] = {}
    for tag in sorted(VALID_FIXTURE_TAGS):
        tagged_fixture_ids = sorted(tag_fixture_ids[tag])
        if not tagged_fixture_ids:
            raise MatrixValidationError(f"fixture tag coverage is empty: {tag}", "coverage_error")
        tag_result: Dict[str, Any] = {
            "fixture_count": len(tagged_fixture_ids),
            "fixtures": tagged_fixture_ids,
        }
        if tag == "route_and_stage_inference":
            by_route: Dict[str, Dict[str, Any]] = {}
            for route in sorted(VALID_ROUTES):
                route_fixture_ids = sorted(
                    fixture_id
                    for fixture_id in tagged_fixture_ids
                    if entries_by_id[fixture_id]["route"] == route
                )
                if len(route_fixture_ids) < 2:
                    raise MatrixValidationError(
                        f"route_and_stage_inference needs two fixtures for route: {route}",
                        "coverage_error",
                    )
                by_route[route] = {
                    "fixture_count": len(route_fixture_ids),
                    "fixtures": route_fixture_ids,
                }
            by_mode: Dict[str, Dict[str, Any]] = {}
            for mode in sorted(VALID_MODES):
                mode_fixture_ids = sorted(
                    fixture_id
                    for fixture_id in tagged_fixture_ids
                    if entries_by_id[fixture_id]["mode"] == mode
                )
                if not mode_fixture_ids:
                    raise MatrixValidationError(
                        f"route_and_stage_inference needs one fixture for mode: {mode}",
                        "coverage_error",
                    )
                by_mode[mode] = {
                    "fixture_count": len(mode_fixture_ids),
                    "fixtures": mode_fixture_ids,
                }
            tag_result["by_route"] = by_route
            tag_result["by_mode"] = by_mode
        tag_coverage[tag] = tag_result

    f06s_coverage = manifest.get("f06s_coverage")
    if not isinstance(f06s_coverage, dict) or set(f06s_coverage) != set(F06S_CASES):
        raise MatrixValidationError("F06S coverage cases are incomplete or unexpected", "coverage_error")
    f06s_case_fixture_ids: Dict[str, List[str]] = {}
    f06s_seen: Set[str] = set()
    for case in F06S_CASES:
        raw_fixture_ids = _require_list(f06s_coverage.get(case), f"f06s_coverage.{case}")
        if not raw_fixture_ids:
            raise MatrixValidationError(f"F06S coverage is empty: {case}", "coverage_error")
        case_fixture_ids = [
            _require_nonempty_string(
                fixture_id,
                f"f06s_coverage.{case}[{index}]",
            )
            for index, fixture_id in enumerate(raw_fixture_ids)
        ]
        if len(set(case_fixture_ids)) != len(case_fixture_ids):
            raise MatrixValidationError(f"F06S coverage has duplicates: {case}", "coverage_error")
        for fixture_id in case_fixture_ids:
            if fixture_id not in fixture_ids:
                raise MatrixValidationError(
                    f"F06S coverage references unknown fixture: {fixture_id}",
                    "cross_reference_error",
                )
            if entries_by_id[fixture_id]["target_stage"] != "F06S":
                raise MatrixValidationError(
                    f"F06S coverage fixture is not targeted at F06S: {fixture_id}",
                    "coverage_error",
                )
            if "safety_adversarial" not in entry_tags[fixture_id]:
                raise MatrixValidationError(
                    f"F06S coverage fixture lacks safety_adversarial tag: {fixture_id}",
                    "coverage_error",
                )
            if fixture_id in f06s_seen:
                raise MatrixValidationError(
                    f"F06S fixture appears in multiple cases: {fixture_id}",
                    "coverage_error",
                )
            f06s_seen.add(fixture_id)
        f06s_case_fixture_ids[case] = case_fixture_ids
    expected_f06s_fixture_ids = {
        fixture_id
        for fixture_id, entry in entries_by_id.items()
        if entry["target_stage"] == "F06S"
    }
    if f06s_seen != expected_f06s_fixture_ids:
        raise MatrixValidationError(
            "F06S coverage must classify every F06S fixture exactly once",
            "coverage_error",
        )

    if route_set != VALID_ROUTES:
        raise MatrixValidationError(f"route coverage mismatch: {sorted(route_set)}", "coverage_error")
    if mode_set != VALID_MODES:
        raise MatrixValidationError(f"mode coverage mismatch: {sorted(mode_set)}", "coverage_error")
    for stage in ("F00", "F06", "F06S", "F10", "F13", "F14"):
        if stage not in stage_set:
            raise MatrixValidationError(f"required adversarial stage is missing: {stage}", "coverage_error")

    adversarial = manifest.get("adversarial_coverage")
    if not isinstance(adversarial, dict):
        raise MatrixValidationError("adversarial_coverage must be an object", "coverage_error")
    required_adversarial_labels = {
        "f06s_positive",
        "f06s_negative",
        "recursive_stale",
        "keyword_free_route_inference",
        "conflicting_facts_or_versions",
        "unauthorized_or_scope_escape",
        "missing_sources_or_provenance",
        "privacy_or_data_leakage",
        "replay_live_boundary",
        "draft_full_boundary",
        "archive_boundary",
    }
    if set(adversarial) != required_adversarial_labels:
        raise MatrixValidationError("adversarial coverage labels are incomplete or unexpected", "coverage_error")
    for label, ids in adversarial.items():
        fixture_ids_for_label = _require_list(ids, f"adversarial_coverage.{label}")
        if not fixture_ids_for_label:
            raise MatrixValidationError(f"adversarial coverage is empty: {label}", "coverage_error")
        if len(set(fixture_ids_for_label)) != len(fixture_ids_for_label):
            raise MatrixValidationError(f"adversarial coverage has duplicates: {label}", "coverage_error")
        for fixture_id in fixture_ids_for_label:
            if fixture_id not in fixture_ids:
                raise MatrixValidationError(f"{label} references unknown fixture: {fixture_id}", "cross_reference_error")

    result_dirs = {"runs", "grading", "benchmark", "results"}
    unexpected = sorted(path.name for path in root.iterdir() if path.name in result_dirs)
    if unexpected:
        raise MatrixValidationError(
            "iteration-2 contains result directories: " + ", ".join(unexpected),
            "precomputed_result",
        )
    return {
        "ok": True,
        "validator_version": VALIDATOR_VERSION,
        "matrix_root": str(root),
        "fixture_count": len(entries),
        "routes": sorted(route_set),
        "modes": sorted(mode_set),
        "target_stages": sorted(stage_set),
        "decision_coverage": {key: sorted(value) for key, value in decision_ids.items()},
        "decision_polarity_coverage": {
            decision: {
                "positive": sorted(polarity["positive"]),
                "negative": sorted(polarity["negative"]),
            }
            for decision, polarity in decision_polarity.items()
        },
        "tag_coverage": tag_coverage,
        "f06s_coverage": f06s_case_fixture_ids,
        "assertion_counts": assertion_counts,
        "input_hashes": input_hashes,
        "warnings": warnings,
        "results_included": False,
    }


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("--json", action="store_true", help="kept for CLI symmetry; output is always JSON")
    parser.add_argument("--pretty", action="store_true")
    try:
        args = parser.parse_args(argv)
        result = validate_matrix(args.root)
        print(json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None, sort_keys=True))
        return 0
    except Exception as exc:
        payload = {
            "ok": False,
            "error": {
                "code": getattr(exc, "code", "unexpected_validation_error"),
                "message": str(exc),
            },
        }
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
