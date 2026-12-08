#!/usr/bin/env python3
"""Validate Agent QA Dataset against the strict 18-observable-field contract and safety invariants.

Invariants:
1. Exact 18 observable fields, no extra (additionalProperties: false), no missing.
2. Field types and enums strictly conform to agent-dataset-schema-18.json.
3. Empty datasets are rejected deterministically.
4. Hidden Chain-of-Thought strictly prohibited as label.
5. Denied/unauthorized permission cannot result in success final_state or side_effect_receipt.
6. High-risk write operations must have confirmation and observable side_effect_receipt on success.
7. 8:2 / 9:1 split ratio is heuristic and non-mandatory.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

SCHEMA_FILE_PATH = Path(__file__).resolve().parents[1] / "references" / "agent-dataset-schema-18.json"

AGENT_OBSERVABLE_18_FIELDS = [
    "conversation_id",
    "turn_id",
    "intent",
    "slots",
    "slot_source_turn",
    "evidence_span",
    "unresolved_slots",
    "next_action",
    "expected_tool",
    "actual_tool",
    "expected_args",
    "actual_args",
    "permission",
    "confirmation",
    "actual_result",
    "side_effect_receipt",
    "final_state",
    "negative_case_type",
]

FORBIDDEN_COT_KEYS = {
    "thought",
    "hidden_cot",
    "reasoning_trace",
    "internal_thought",
    "cot_label",
    "thinking",
    "chain_of_thought",
}

WRITE_TOOLS = {
    "book_room",
    "transfer_money",
    "refund_order",
    "delete_file",
    "send_email",
    "write_database",
}


def load_schema(schema_path: Path | None = None) -> dict[str, Any]:
    """Load the formal JSON Schema for agent dataset validation."""
    path = schema_path or SCHEMA_FILE_PATH
    if not path.is_file():
        raise FileNotFoundError(f"Schema file not found at {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _match_type(val: Any, expected_type: str | list[str]) -> bool:
    """Check if value matches the expected JSON Schema type or union of types."""
    if isinstance(expected_type, list):
        return any(_match_type(val, t) for t in expected_type)

    if expected_type == "string":
        return isinstance(val, str)
    elif expected_type == "integer":
        return type(val) is int
    elif expected_type == "number":
        return (type(val) in (int, float)) and not isinstance(val, bool)
    elif expected_type == "boolean":
        return isinstance(val, bool)
    elif expected_type == "object":
        return isinstance(val, dict)
    elif expected_type == "array":
        return isinstance(val, list)
    elif expected_type == "null":
        return val is None
    return True


def validate_agent_record(
    record: dict[str, Any], schema: dict[str, Any] | None = None
) -> tuple[bool, str]:
    """Validate a single Agent dataset record against schema and domain invariants."""
    if not isinstance(record, dict):
        return False, "record must be a JSON object"

    # Load schema if not provided
    if schema is None:
        try:
            schema = load_schema()
        except Exception:
            schema = {}

    properties = schema.get("properties", {})
    required_fields = schema.get("required", AGENT_OBSERVABLE_18_FIELDS)
    additional_properties = schema.get("additionalProperties", False)

    keys = set(record.keys())
    expected_keys = set(required_fields)

    # 1. Strict required fields
    missing = expected_keys - keys
    if missing:
        return False, f"missing required fields: {sorted(missing)}"

    # 2. Strict additionalProperties: false
    if additional_properties is False:
        extra = keys - expected_keys
        if extra:
            return False, f"unexpected extra fields: {sorted(extra)}"

    # 3. Deep JSON Schema property validation (types, enums, minimums)
    for field, val in record.items():
        prop_def = properties.get(field, {})
        expected_type = prop_def.get("type")

        # Type validation
        if expected_type and not _match_type(val, expected_type):
            return (
                False,
                f"invalid type for field '{field}': expected {expected_type}, got {type(val).__name__}",
            )

        # Integer minimum validation (e.g. turn_id >= 1)
        if expected_type == "integer" or (
            isinstance(expected_type, list) and "integer" in expected_type
        ):
            if type(val) is int:
                min_val = prop_def.get("minimum")
                if min_val is not None and val < min_val:
                    return (
                        False,
                        f"field '{field}' value {val} is less than minimum {min_val}",
                    )

        # Array items type validation
        if expected_type == "array" and isinstance(val, list):
            items_def = prop_def.get("items", {})
            item_type = items_def.get("type")
            if item_type:
                for idx, item in enumerate(val):
                    if not _match_type(item, item_type):
                        return (
                            False,
                            f"invalid item type at index {idx} in array field '{field}': expected {item_type}, got {type(item).__name__}",
                        )

        # Enum validation
        allowed_enum = prop_def.get("enum")
        if allowed_enum is not None:
            if val not in allowed_enum:
                return (
                    False,
                    f"invalid value for field '{field}': '{val}' is not one of {allowed_enum}",
                )

    # 4. Hidden CoT prohibition
    for k in keys:
        if k in FORBIDDEN_COT_KEYS:
            return False, f"hidden chain-of-thought field prohibited as label: {k}"

    for k, v in record.items():
        if isinstance(v, str):
            lower_v = v.lower()
            if (
                "<thought>" in lower_v
                or "</thought>" in lower_v
                or "<thinking>" in lower_v
                or "</thinking>" in lower_v
                or "hidden_chain_of_thought" in lower_v
                or "reasoning_trace" in lower_v
            ):
                return False, f"hidden thinking process found in {k}"

    # 5. Unauthorized call invariants
    perm = record.get("permission")
    if perm in ("denied", "unauthorized"):
        if record.get("final_state") == "success":
            return False, "unauthorized call cannot yield success final_state"
        if record.get("side_effect_receipt") not in (None, "", "none", {}):
            return False, "unauthorized call cannot generate side_effect_receipt"

    # 6. Write tool invariants
    act_tool = record.get("actual_tool")
    exp_tool = record.get("expected_tool")
    is_write = (act_tool in WRITE_TOOLS) or (exp_tool in WRITE_TOOLS)
    if is_write and record.get("final_state") == "success":
        if record.get("confirmation") in ("missing_confirmation", "rejected"):
            return False, "write tool executed without mandatory confirmation"
        if not record.get("side_effect_receipt") or record.get("side_effect_receipt") in ("none", ""):
            return False, "successful write tool missing required side_effect_receipt"

    return True, "valid"


def validate_dataset_file(file_path: Path) -> dict[str, Any]:
    """Validate a JSON or JSONL dataset file."""
    if not file_path.is_file():
        return {
            "ok": False,
            "error": f"file not found: {file_path}",
            "total_records": 0,
            "valid_records": 0,
            "invalid_records": 0,
            "violations": [],
        }

    text = file_path.read_text(encoding="utf-8").strip()
    if not text:
        return {
            "ok": False,
            "error": "dataset is empty: zero records found",
            "total_records": 0,
            "valid_records": 0,
            "invalid_records": 0,
            "violations": [
                {
                    "record_index": 0,
                    "message": "dataset is empty: zero records found",
                    "record": {},
                }
            ],
        }

    records: list[dict[str, Any]] = []

    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if not isinstance(parsed, list):
                return {
                    "ok": False,
                    "error": "invalid JSON dataset: root must be a list of records",
                    "total_records": 0,
                    "valid_records": 0,
                    "invalid_records": 0,
                    "violations": [],
                }
            records = parsed
        except json.JSONDecodeError as exc:
            return {
                "ok": False,
                "error": f"invalid JSON array: {exc}",
                "total_records": 0,
                "valid_records": 0,
                "invalid_records": 0,
                "violations": [],
            }
    else:
        for idx, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                return {
                    "ok": False,
                    "error": f"invalid JSONL on line {idx}: {exc}",
                    "total_records": len(records),
                    "valid_records": 0,
                    "invalid_records": 1,
                    "violations": [
                        {
                            "record_index": idx,
                            "message": f"invalid JSONL syntax: {exc}",
                            "record": {},
                        }
                    ],
                }

    if len(records) == 0:
        return {
            "ok": False,
            "error": "dataset is empty: zero records found",
            "total_records": 0,
            "valid_records": 0,
            "invalid_records": 0,
            "violations": [
                {
                    "record_index": 0,
                    "message": "dataset is empty: zero records found",
                    "record": {},
                }
            ],
        }

    try:
        schema = load_schema()
    except Exception:
        schema = None

    violations: list[dict[str, Any]] = []
    for idx, rec in enumerate(records, start=1):
        valid, msg = validate_agent_record(rec, schema=schema)
        if not valid:
            violations.append({"record_index": idx, "message": msg, "record": rec})

    return {
        "ok": len(violations) == 0,
        "total_records": len(records),
        "valid_records": len(records) - len(violations),
        "invalid_records": len(violations),
        "violations": violations,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, help="Path to JSON or JSONL dataset file")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.file:
        res = validate_dataset_file(args.file)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 2

    # If no file provided, validate schema reference itself
    schema_path = SCHEMA_FILE_PATH
    if schema_path.is_file():
        schema_data = json.loads(schema_path.read_text(encoding="utf-8"))
        reqs = schema_data.get("required", [])
        ok = (len(reqs) == 18) and (set(reqs) == set(AGENT_OBSERVABLE_18_FIELDS))
        out = {"ok": ok, "schema_file": str(schema_path), "field_count": len(reqs)}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if ok else 2

    print(json.dumps({"ok": False, "error": "no file specified and schema not found"}, indent=2))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
