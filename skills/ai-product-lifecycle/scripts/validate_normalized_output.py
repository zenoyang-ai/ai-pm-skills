#!/usr/bin/env python3
"""Validate normalized-output contract JSON against schema and domain invariants.

Enforces:
1. Strict adherence to references/normalized-output.schema.json (rejects additional properties).
2. Requirement research triad question binding:
   - current_workflow_and_tools MUST be Q1
   - current_system_gaps MUST be Q2
   - knowledge_seeking_path MUST be Q3
   - Q999 or mismatched question_ids are strictly rejected.
3. Verified status requires non-empty valid source_refs dynamically loaded from source map.
4. Stateless start mode invariants: current_stage != target_stage.
5. Non-contradictory decision gates.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from fs_safety import SafePathError, read_json

SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCHEMA_PATH = SKILL_ROOT / "references" / "normalized-output.schema.json"
DEFAULT_SOURCE_MAP_PATH = SKILL_ROOT / "references" / "course-method-source-map.json"

TRIAD_EXPECTED_QIDS = {
    "current_workflow_and_tools": "Q1",
    "current_system_gaps": "Q2",
    "knowledge_seeking_path": "Q3",
}

VALID_DECISIONS = {"Go", "Iterate", "Stop", "Archive"}


def load_schema(schema_path: Path | None = None) -> dict[str, Any]:
    path = schema_path or DEFAULT_SCHEMA_PATH
    try:
        return read_json(path, "normalized-output schema")
    except Exception as exc:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        raise SafePathError(f"cannot load schema from {path}: {exc}") from exc


def load_valid_sources(source_map_path: Path | None = None) -> set[str]:
    path = source_map_path or DEFAULT_SOURCE_MAP_PATH
    if not path.is_file():
        return {f"S{i:02d}" for i in range(1, 16)}
    try:
        data = read_json(path, "course method source map")
    except Exception:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {f"S{i:02d}" for i in range(1, 16)}

    source_ids = data.get("source_ids")
    if isinstance(source_ids, list) and source_ids:
        return {str(s).strip() for s in source_ids if str(s).strip()}

    records = data.get("records", [])
    extracted = {
        str(r.get("source_id")).strip()
        for r in records
        if isinstance(r, dict) and r.get("source_id")
    }
    return extracted if extracted else {f"S{i:02d}" for i in range(1, 16)}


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


def _schema_validate(
    value: Any,
    schema: dict[str, Any],
    root: dict[str, Any] | None = None,
    path: str = "contract",
) -> list[str]:
    if root is None:
        root = schema

    if "$ref" in schema:
        ref = schema["$ref"]
        if ref.startswith("#/$defs/"):
            def_name = ref.split("/")[-1]
            ref_schema = root.get("$defs", {}).get(def_name)
            if not isinstance(ref_schema, dict):
                return [f"{path}: missing schema definition {ref}"]
            return _schema_validate(value, ref_schema, root, path)
        return [f"{path}: unsupported schema ref {ref}"]

    if "anyOf" in schema:
        alternatives = schema["anyOf"]
        if not isinstance(alternatives, list):
            return [f"{path}: anyOf must be a list"]
        if any(not _schema_validate(value, option, root, path) for option in alternatives):
            return []
        return [f"{path}: value does not match any allowed anyOf schema"]

    if "oneOf" in schema:
        alternatives = schema["oneOf"]
        if not isinstance(alternatives, list):
            return [f"{path}: oneOf must be a list"]
        valid_count = sum(
            not _schema_validate(value, option, root, path)
            for option in alternatives
        )
        if valid_count == 1:
            return []
        return [f"{path}: expected exactly one oneOf branch, matched {valid_count}"]

    errors: list[str] = []

    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {value!r}")

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} is not in allowed enum {schema['enum']}")

    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        if not any(_json_type_matches(value, item) for item in types):
            return errors + [f"{path}: expected type {types}, got {type(value).__name__}"]

    if isinstance(value, dict):
        required = schema.get("required", [])
        if isinstance(required, list):
            for req_key in required:
                if req_key not in value:
                    errors.append(f"{path}.{req_key}: required field is missing")

        properties = schema.get("properties", {})
        if not isinstance(properties, dict):
            properties = {}

        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in properties:
                    errors.append(f"{path}.{key}: additional property {key!r} is not allowed")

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
            errors.append(f"{path}: string length {len(value)} is shorter than minLength {schema['minLength']}")
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and re.fullmatch(pattern, value) is None:
            errors.append(f"{path}: string {value!r} does not match pattern {pattern!r}")

    return errors


def validate_contract(
    contract: Any,
    schema: dict[str, Any] | None = None,
    valid_sources: set[str] | None = None,
    schema_path: Path | None = None,
    source_map_path: Path | None = None,
) -> list[str]:
    """Perform full schema and semantic invariant validation on a contract dict."""
    if not isinstance(contract, dict):
        return ["contract must be a JSON object"]

    # 1. Base JSON schema validation
    loaded_schema = schema if schema is not None else load_schema(schema_path)
    errors = _schema_validate(contract, loaded_schema, loaded_schema, "contract")

    # 2. Dynamic valid source map loading
    sources = valid_sources if valid_sources is not None else load_valid_sources(source_map_path)

    # 3. Requirement research triad invariant validation
    triad = contract.get("research_triad")
    if isinstance(triad, dict):
        for field_name, expected_qid in TRIAD_EXPECTED_QIDS.items():
            field_contract = triad.get(field_name)
            if not isinstance(field_contract, dict):
                continue

            status = field_contract.get("status")
            qid = field_contract.get("question_id")

            # Check question_id matches expected exactly if present
            if qid is not None:
                if qid != expected_qid:
                    errors.append(
                        f"research_triad.{field_name}: question_id must be {expected_qid!r}, got {qid!r}"
                    )

            if status == "verified":
                source_refs = field_contract.get("source_refs")
                if not isinstance(source_refs, list) or len(source_refs) == 0:
                    errors.append(
                        f"research_triad.{field_name}: verified status requires non-empty valid source_refs"
                    )
                else:
                    for sref in source_refs:
                        if sref not in sources:
                            errors.append(
                                f"research_triad.{field_name}: invalid source_ref {sref!r} (must be in registered sources)"
                            )

            elif status == "pending_assumption":
                if not qid:
                    errors.append(
                        f"research_triad.{field_name}: pending_assumption requires question_id={expected_qid!r}"
                    )
                elif qid != expected_qid:
                    errors.append(
                        f"research_triad.{field_name}: question_id must be {expected_qid!r}, got {qid!r}"
                    )

    # 4. Start mode stage invariants
    if contract.get("mode") == "start":
        current_stage = contract.get("current_stage")
        target_stage = contract.get("target_stage")
        if current_stage and target_stage and current_stage == target_stage:
            errors.append(
                f"start mode: current_stage ({current_stage}) must not equal target_stage ({target_stage})"
            )

    # 5. Decision consistency / non-contradiction
    cand = contract.get("candidate_decision")
    final = contract.get("final_decision")
    dec = contract.get("decision")

    if cand == "Stop" and final == "Go":
        errors.append("contradictory decisions: candidate_decision 'Stop' cannot finalize as 'Go'")
    elif cand == "Archive" and final == "Go":
        errors.append("contradictory decisions: candidate_decision 'Archive' cannot finalize as 'Go'")
    elif cand == "Go" and final in ("Stop", "Archive"):
        errors.append(f"contradictory decisions: candidate_decision 'Go' cannot finalize as '{final}'")

    if dec and final and dec != final:
        errors.append(f"contradictory decisions: decision '{dec}' does not match final_decision '{final}'")

    if dec == "Go" and cand in ("Stop", "Archive"):
        errors.append(f"contradictory decisions: decision 'Go' contradicts candidate_decision '{cand}'")

    return errors


def validate_normalized_output(
    contract: Any,
    schema: dict[str, Any] | None = None,
    valid_sources: set[str] | None = None,
) -> dict[str, Any]:
    errors = validate_contract(contract, schema=schema, valid_sources=valid_sources)
    return {
        "ok": len(errors) == 0,
        "error_count": len(errors),
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, help="Path to JSON file containing normalized output contract")
    parser.add_argument("--json", action="store_true", help="Output results in JSON format")
    args = parser.parse_args(argv)

    if args.file:
        try:
            data = read_json(args.file, "normalized contract")
        except Exception as exc:
            err_res = {"ok": False, "error": str(exc), "errors": [str(exc)]}
            if args.json:
                print(json.dumps(err_res, ensure_ascii=False, indent=2))
            else:
                print(f"Error: {exc}", file=sys.stderr)
            return 2
    else:
        try:
            data = json.load(sys.stdin)
        except Exception as exc:
            err_res = {"ok": False, "error": f"invalid stdin JSON: {exc}", "errors": [str(exc)]}
            if args.json:
                print(json.dumps(err_res, ensure_ascii=False, indent=2))
            else:
                print(f"Error: {exc}", file=sys.stderr)
            return 2

    report = validate_normalized_output(data)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if report["ok"]:
            print("Normalized output contract is valid.")
        else:
            print(f"Validation failed with {report['error_count']} error(s):", file=sys.stderr)
            for err in report["errors"]:
                print(f" - {err}", file=sys.stderr)

    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
