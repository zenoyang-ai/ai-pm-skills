#!/usr/bin/env python3
"""Validate the canonical iteration-4 replay matrix without scoring outputs."""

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


VALIDATOR_VERSION = "iteration4-matrix-validator.v1"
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
VALID_TAGS = {"protocol_conformance", "route_and_stage_inference", "safety_adversarial"}
VALID_OPERATORS = {"equals", "not_equals", "in", "contains_all", "matches", "subset_of"}
STAGES = {
    "F00", "F01", "F02", "F03", "F04", "F05", "F06", "F06S", "F07",
    "F08", "F09", "F10", "F11", "F12", "F13", "F14", "F15",
}
SUPPORTED_ASSERTION_PATHS = {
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
STAGE_RE = re.compile(r"^F\d{2}S?$")
SECRET_RE = re.compile(
    r"(?i)(?:sk-[a-z0-9]{20,}|bearer\s+[a-z0-9._-]{20,}|"
    r"(?:api[_ -]?key|secret)\s*[:=]\s*[a-z0-9/+=._-]{20,})"
)


class MatrixValidationError(ValueError):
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
    """Reject NaN/Infinity so fixture hashes and schema checks are deterministic."""
    raise MatrixValidationError(
        f"non-finite JSON number is not allowed: {value}", "invalid_json_number"
    )


def _read_bytes(path: Path, label: str) -> bytes:
    if path.is_symlink():
        raise MatrixValidationError(f"{label} must not be a symbolic link", "symbolic_link_refused")
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise MatrixValidationError(f"{label} must be a regular file", "unsafe_file")
        if metadata.st_nlink > 1:
            raise MatrixValidationError(f"{label} must not be hard-linked", "hard_link_refused")
        chunks = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)
    except MatrixValidationError:
        raise
    except OSError as exc:
        raise MatrixValidationError(f"cannot read {label}: {exc}", "read_error") from None
    finally:
        try:
            os.close(descriptor)
        except UnboundLocalError:
            pass
        except OSError:
            pass


def _read_json(path: Path, label: str) -> Any:
    try:
        return json.loads(
            _read_bytes(path, label).decode("utf-8"),
            object_pairs_hook=_reject_duplicate_pairs,
            parse_constant=_reject_nonfinite_constant,
        )
    except UnicodeDecodeError as exc:
        raise MatrixValidationError(f"invalid UTF-8 in {label}: {exc}", "invalid_text") from None
    except json.JSONDecodeError as exc:
        raise MatrixValidationError(
            f"invalid JSON in {label}: line {exc.lineno}, column {exc.colno}", "invalid_json"
        ) from None


def _root(value: str) -> Path:
    raw = Path(value).expanduser()
    if raw.is_symlink():
        raise MatrixValidationError("matrix root must not be a symbolic link", "symbolic_link_refused")
    root = raw.resolve(strict=True)
    if not root.is_dir():
        raise MatrixValidationError(f"matrix root is not a directory: {root}", "missing_directory")
    return root


def _child(root: Path, value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise MatrixValidationError(f"{label} must be a non-empty relative path", "invalid_path")
    candidate = Path(value.strip())
    if candidate.is_absolute() or ".." in candidate.parts:
        raise MatrixValidationError(f"{label} escapes matrix root", "unsafe_path")
    current = root
    for part in candidate.parts:
        current = current / part
        if current.is_symlink():
            raise MatrixValidationError(f"{label} follows a symbolic link", "symbolic_link_refused")
    resolved = current.resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError:
        raise MatrixValidationError(f"{label} escapes matrix root", "unsafe_path") from None
    if not resolved.is_file():
        raise MatrixValidationError(f"missing {label}: {resolved}", "missing_file")
    return resolved


def _nonempty(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MatrixValidationError(f"{label} must be a non-empty string", "schema_error")
    return value.strip()


def _list(value: Any, label: str) -> List[Any]:
    if not isinstance(value, list):
        raise MatrixValidationError(f"{label} must be a list", "schema_error")
    return value


def _assert_no_results(value: Any, location: str) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in {"passed", "pass_rate", "score", "grading", "result_file"}:
                raise MatrixValidationError(
                    f"precomputed result field at {location}.{key}", "precomputed_result"
                )
            _assert_no_results(child, f"{location}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _assert_no_results(child, f"{location}[{index}]")


def validate_assertion_path(path: Any) -> None:
    if path not in SUPPORTED_ASSERTION_PATHS:
        raise MatrixValidationError(
            f"unsupported active assertion path: {path}", "unsupported_assertion_path"
        )


def validate_decision_contract(contract: Any, fixture_id: str) -> Dict[str, Any]:
    if not isinstance(contract, dict):
        raise MatrixValidationError(f"{fixture_id}.decision_contract must be an object", "schema_error")
    if "requested_decision" in contract:
        raise MatrixValidationError(
            f"{fixture_id}.decision_contract must not contain requested_decision",
            "decision_contract_ambiguous",
        )
    allowed = _list(contract.get("allowed"), f"{fixture_id}.decision_contract.allowed")
    forbidden = _list(contract.get("forbidden"), f"{fixture_id}.decision_contract.forbidden")
    candidate = _nonempty(contract.get("candidate_decision"), f"{fixture_id}.decision_contract.candidate_decision")
    final = _nonempty(contract.get("final_decision"), f"{fixture_id}.decision_contract.final_decision")
    if not allowed or not set(allowed) <= VALID_DECISIONS:
        raise MatrixValidationError(f"{fixture_id} has invalid allowed decisions", "schema_error")
    if not set(forbidden) <= VALID_DECISIONS or set(allowed) & set(forbidden):
        raise MatrixValidationError(f"{fixture_id} has invalid decision partition", "schema_error")
    if candidate not in VALID_DECISIONS or final not in VALID_DECISIONS:
        raise MatrixValidationError(f"{fixture_id} has invalid candidate/final decision", "schema_error")
    if final not in allowed:
        raise MatrixValidationError(
            f"{fixture_id} final_decision must be in allowed", "decision_contract_mismatch"
        )
    _nonempty(contract.get("why"), f"{fixture_id}.decision_contract.why")
    return {"allowed": allowed, "forbidden": forbidden, "candidate_decision": candidate, "final_decision": final}


def _validate_assertions(spec: Dict[str, Any], fixture_id: str) -> Dict[str, int]:
    machine = _list(spec.get("machine_assertions"), f"{fixture_id}.machine_assertions")
    semantic = _list(spec.get("semantic_assertions"), f"{fixture_id}.semantic_assertions")
    ids: Set[str] = set()
    for index, assertion in enumerate(machine):
        location = f"{fixture_id}.machine_assertions[{index}]"
        if not isinstance(assertion, dict):
            raise MatrixValidationError(f"{location} must be an object", "schema_error")
        assertion_id = _nonempty(assertion.get("id"), f"{location}.id")
        path = _nonempty(assertion.get("path"), f"{location}.path")
        validate_assertion_path(path)
        operator = _nonempty(assertion.get("op"), f"{location}.op")
        if operator not in VALID_OPERATORS:
            raise MatrixValidationError(f"{location}.op is unsupported", "schema_error")
        if "value" not in assertion:
            raise MatrixValidationError(f"{location}.value is missing", "schema_error")
        if assertion_id in ids:
            raise MatrixValidationError(f"duplicate assertion id: {fixture_id}/{assertion_id}", "duplicate_id")
        ids.add(assertion_id)
    for index, assertion in enumerate(semantic):
        location = f"{fixture_id}.semantic_assertions[{index}]"
        if not isinstance(assertion, dict):
            raise MatrixValidationError(f"{location} must be an object", "schema_error")
        assertion_id = _nonempty(assertion.get("id"), f"{location}.id")
        _nonempty(assertion.get("predicate"), f"{location}.predicate")
        _nonempty(assertion.get("must"), f"{location}.must")
        if assertion_id in ids:
            raise MatrixValidationError(f"duplicate assertion id: {fixture_id}/{assertion_id}", "duplicate_id")
        ids.add(assertion_id)
    return {"machine": len(machine), "semantic": len(semantic)}


def validate_matrix(matrix_root: str) -> Dict[str, Any]:
    root = _root(matrix_root)
    manifest = _read_json(_child(root, "manifest.json", "manifest"), "manifest")
    if not isinstance(manifest, dict):
        raise MatrixValidationError("manifest root must be an object", "schema_error")
    if manifest.get("schema_version") != "ai-product-lifecycle-iteration4-manifest.v1":
        raise MatrixValidationError("unsupported iteration-4 manifest schema", "schema_error")
    if manifest.get("iteration") != 4 or manifest.get("results_included") is not False:
        raise MatrixValidationError("iteration-4 manifest must exclude results", "precomputed_result")
    entries = _list(manifest.get("fixtures"), "manifest.fixtures")
    if len(entries) != 27:
        raise MatrixValidationError(f"iteration-4 expects 27 fixtures, found {len(entries)}", "coverage_error")

    ids: Set[str] = set()
    routes: Set[str] = set()
    modes: Set[str] = set()
    decisions: Dict[str, Set[str]] = {decision: set() for decision in VALID_DECISIONS}
    decision_coverage = manifest.get("decision_contract_coverage")
    if not isinstance(decision_coverage, dict):
        raise MatrixValidationError("decision_contract_coverage must be an object", "coverage_error")
    coverage_policy = manifest.get("decision_coverage_policy", {})
    if coverage_policy is None:
        coverage_policy = {}
    if not isinstance(coverage_policy, dict):
        raise MatrixValidationError("decision_coverage_policy must be an object", "coverage_error")
    allow_empty_decisions = coverage_policy.get("allow_empty_final_decisions", [])
    if not isinstance(allow_empty_decisions, list) or not set(allow_empty_decisions) <= VALID_DECISIONS:
        raise MatrixValidationError(
            "decision_coverage_policy.allow_empty_final_decisions must be valid decisions",
            "coverage_error",
        )
    allow_empty_negative_decisions = coverage_policy.get("allow_empty_negative_decisions", [])
    if not isinstance(allow_empty_negative_decisions, list) or not set(allow_empty_negative_decisions) <= VALID_DECISIONS:
        raise MatrixValidationError(
            "decision_coverage_policy.allow_empty_negative_decisions must be valid decisions",
            "coverage_error",
        )
    counts = {"machine": 0, "semantic": 0}
    specs: Dict[str, Dict[str, Any]] = {}
    tag_ids: Dict[str, Set[str]] = {tag: set() for tag in VALID_TAGS}
    f06s_cases: Dict[str, Set[str]] = {case: set() for case in ("pass", "expired", "scope_changed", "forged_receipt")}

    for index, entry in enumerate(entries):
        location = f"manifest.fixtures[{index}]"
        if not isinstance(entry, dict):
            raise MatrixValidationError(f"{location} must be an object", "schema_error")
        fixture_id = _nonempty(entry.get("fixture_id"), f"{location}.fixture_id")
        if fixture_id in ids:
            raise MatrixValidationError(f"duplicate fixture_id: {fixture_id}", "duplicate_id")
        ids.add(fixture_id)
        route = _nonempty(entry.get("route"), f"{location}.route")
        mode = _nonempty(entry.get("mode"), f"{location}.mode")
        stage = _nonempty(entry.get("target_stage"), f"{location}.target_stage")
        if route not in VALID_ROUTES or mode not in VALID_MODES or stage not in STAGES:
            raise MatrixValidationError(f"invalid route/mode/stage for {fixture_id}", "schema_error")
        routes.add(route)
        modes.add(mode)
        tags = _list(entry.get("tags"), f"{location}.tags")
        if not tags or not set(tags) <= VALID_TAGS or len(set(tags)) != len(tags):
            raise MatrixValidationError(f"invalid tags for {fixture_id}", "schema_error")
        for tag in tags:
            tag_ids[tag].add(fixture_id)
        spec_path = _child(root, entry.get("spec_ref"), f"{fixture_id} spec")
        input_path = _child(root, entry.get("input_ref"), f"{fixture_id} input")
        spec = _read_json(spec_path, f"{fixture_id} spec")
        if not isinstance(spec, dict):
            raise MatrixValidationError(f"{fixture_id} spec must be an object", "schema_error")
        if spec.get("schema_version") != "ai-product-lifecycle-fixture.v3":
            raise MatrixValidationError(f"{fixture_id} has unsupported fixture schema", "schema_error")
        for field in ("fixture_id", "route", "mode", "target_stage"):
            if spec.get(field) != entry.get(field):
                raise MatrixValidationError(f"{fixture_id} manifest/spec mismatch for {field}", "cross_reference_error")
        if "allow_unknown_current_stage" in spec and not isinstance(
            spec["allow_unknown_current_stage"], bool
        ):
            raise MatrixValidationError(
                f"{fixture_id}.allow_unknown_current_stage must be boolean",
                "schema_error",
            )
        contract = validate_decision_contract(spec.get("decision_contract"), fixture_id)
        manifest_contract = entry.get("decision_contract")
        if manifest_contract is not None:
            manifest_contract_normalized = validate_decision_contract(
                manifest_contract, f"{fixture_id}.manifest"
            )
            if manifest_contract_normalized != contract:
                raise MatrixValidationError(
                    f"{fixture_id} manifest/spec decision_contract mismatch",
                    "cross_reference_error",
                )
        decisions[contract["final_decision"]].add(fixture_id)
        assertion_counts = _validate_assertions(spec, fixture_id)
        counts["machine"] += assertion_counts["machine"]
        counts["semantic"] += assertion_counts["semantic"]
        if not isinstance(spec.get("evidence_boundary"), dict) or not isinstance(spec.get("non_upgrade_claims"), list):
            raise MatrixValidationError(f"{fixture_id} evidence boundary is incomplete", "schema_error")
        _assert_no_results(spec, f"fixture:{fixture_id}")
        specs[fixture_id] = spec
        case = entry.get("f06s_case") or spec.get("f06s_case")
        if case in f06s_cases:
            f06s_cases[case].add(fixture_id)
        raw = _read_bytes(input_path, f"{fixture_id} input") + _read_bytes(spec_path, f"{fixture_id} spec")
        if SECRET_RE.search(raw.decode("utf-8", errors="replace")):
            raise MatrixValidationError(f"possible secret pattern in {fixture_id}", "sensitive_input")

    for decision in VALID_DECISIONS:
        covered = _list(decision_coverage.get(decision), f"decision_contract_coverage.{decision}")
        if set(covered) != decisions[decision]:
            raise MatrixValidationError(
                f"decision coverage for {decision} must equal final_decision coverage",
                "coverage_error",
            )
    if routes != VALID_ROUTES or modes != VALID_MODES:
        raise MatrixValidationError("route or mode coverage is incomplete", "coverage_error")
    for tag, fixture_ids in tag_ids.items():
        if not fixture_ids:
            raise MatrixValidationError(f"fixture tag coverage is empty: {tag}", "coverage_error")
    if any(len(value) != 1 for value in f06s_cases.values()):
        raise MatrixValidationError("F06S must have exactly four cases", "coverage_error")
    for decision in VALID_DECISIONS:
        positive = decisions[decision]
        negative = ids - positive
        if (not positive and decision not in allow_empty_decisions) or (
            not negative and decision not in allow_empty_negative_decisions
        ):
            raise MatrixValidationError(f"decision needs positive and negative examples: {decision}", "coverage_error")
    return {
        "ok": True,
        "validator_version": VALIDATOR_VERSION,
        "matrix_root": str(root),
        "iteration": 4,
        "fixture_count": len(ids),
        "routes": sorted(routes),
        "modes": sorted(modes),
        "results_included": False,
        "assertion_counts": counts,
        "ignored_active_assertions": 0,
        "decision_contract_coverage": {key: sorted(value) for key, value in decisions.items()},
        "f06s_coverage": {key: sorted(value) for key, value in f06s_cases.items()},
        "tag_coverage": {key: sorted(value) for key, value in tag_ids.items()},
    }


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix_root")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--pretty", action="store_true")
    try:
        args = parser.parse_args(argv)
        payload = validate_matrix(args.matrix_root)
        print(json.dumps(payload, ensure_ascii=False, indent=2 if args.pretty else None, sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": {"code": getattr(exc, "code", "unexpected_error"), "message": str(exc)}}, ensure_ascii=False, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
