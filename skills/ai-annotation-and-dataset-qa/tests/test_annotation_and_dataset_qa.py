#!/usr/bin/env python3
"""Unit test suite for ai-annotation-and-dataset-qa specification and validation."""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
REFERENCES = SKILL_ROOT / "references"
SCRIPTS = SKILL_ROOT / "scripts"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from validate_agent_dataset import (
    AGENT_OBSERVABLE_18_FIELDS,
    load_schema,
    validate_agent_record,
    validate_dataset_file,
)


class AnnotationAndDatasetQATests(unittest.TestCase):
    def _create_valid_record(self) -> dict:
        return {
            "conversation_id": "conv-101",
            "turn_id": 2,
            "intent": "book_hotel",
            "slots": {"city": "Beijing", "nights": 2},
            "slot_source_turn": {"city": 1, "nights": 2},
            "evidence_span": "我想订北京的酒店，住两晚",
            "unresolved_slots": [],
            "next_action": "call_tool",
            "expected_tool": "book_room",
            "actual_tool": "book_room",
            "expected_args": {"city": "Beijing", "nights": 2},
            "actual_args": {"city": "Beijing", "nights": 2},
            "permission": "granted",
            "confirmation": "confirmed",
            "actual_result": {"status": "confirmed", "order_id": "HT-8821"},
            "side_effect_receipt": "TX-20260815-HT8821",
            "final_state": "success",
            "negative_case_type": "none",
        }

    def test_schema_field_count_is_strictly_18(self):
        self.assertEqual(len(AGENT_OBSERVABLE_18_FIELDS), 18)
        self.assertEqual(len(set(AGENT_OBSERVABLE_18_FIELDS)), 18)

        # Check qa-templates.md
        qa_template_text = (REFERENCES / "qa-templates.md").read_text(encoding="utf-8")
        json_match = re.search(r"```json\s*\n(\{.*?\})\s*\n```", qa_template_text, re.DOTALL)
        self.assertIsNotNone(json_match)
        parsed_schema = json.loads(json_match.group(1))
        self.assertEqual(
            len(parsed_schema),
            18,
            f"expected 18 fields, found {len(parsed_schema)}: {list(parsed_schema.keys())}",
        )
        self.assertEqual(set(parsed_schema.keys()), set(AGENT_OBSERVABLE_18_FIELDS))

        # Check formal JSON Schema file
        schema_file = REFERENCES / "agent-dataset-schema-18.json"
        self.assertTrue(schema_file.is_file())
        formal_schema = load_schema(schema_file)
        self.assertEqual(len(formal_schema.get("required", [])), 18)
        self.assertEqual(set(formal_schema.get("required", [])), set(AGENT_OBSERVABLE_18_FIELDS))
        self.assertFalse(formal_schema.get("additionalProperties", True))

    def test_valid_agent_record_passes(self):
        record = self._create_valid_record()
        valid, msg = validate_agent_record(record)
        self.assertTrue(valid, msg)

    def test_missing_field_fails_validation(self):
        record = {
            "conversation_id": "conv-101",
            "turn_id": 2,
            "intent": "book_hotel",
            "slots": {"city": "Beijing"},
            # missing remaining fields
        }
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("missing required fields", msg)

    def test_extra_unknown_field_fails_validation(self):
        record = self._create_valid_record()
        record["unknown_arbitrary_field"] = "extra"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("unexpected extra fields", msg)

    def test_turn_id_as_string_fails_validation(self):
        record = self._create_valid_record()
        record["turn_id"] = "not-an-integer"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("turn_id", msg)
        self.assertIn("expected integer", msg)

    def test_turn_id_below_minimum_fails_validation(self):
        record = self._create_valid_record()
        record["turn_id"] = 0
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("less than minimum 1", msg)

    def test_slots_as_string_fails_validation(self):
        record = self._create_valid_record()
        record["slots"] = "not-an-object"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("slots", msg)
        self.assertIn("expected object", msg)

    def test_slot_source_turn_as_string_fails_validation(self):
        record = self._create_valid_record()
        record["slot_source_turn"] = "turn_1"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("slot_source_turn", msg)
        self.assertIn("expected object", msg)

    def test_unresolved_slots_as_string_or_non_string_items_fails(self):
        record = self._create_valid_record()
        record["unresolved_slots"] = "city"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("unresolved_slots", msg)

        record2 = self._create_valid_record()
        record2["unresolved_slots"] = [123, 456]
        valid2, msg2 = validate_agent_record(record2)
        self.assertFalse(valid2)
        self.assertIn("unresolved_slots", msg2)
        self.assertIn("expected string", msg2)

    def test_next_action_as_invalid_enum_fails(self):
        record = self._create_valid_record()
        record["next_action"] = "teleport_to_user"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("next_action", msg)
        self.assertIn("is not one of", msg)

    def test_permission_as_invalid_enum_fails(self):
        record = self._create_valid_record()
        record["permission"] = "super_admin_granted"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("permission", msg)
        self.assertIn("is not one of", msg)

    def test_final_state_as_invalid_enum_fails(self):
        record = self._create_valid_record()
        record["final_state"] = "partially_succeeded"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("final_state", msg)
        self.assertIn("is not one of", msg)

    def test_confirmation_as_invalid_enum_fails(self):
        record = self._create_valid_record()
        record["confirmation"] = "maybe_confirmed"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("confirmation", msg)
        self.assertIn("is not one of", msg)

    def test_negative_case_type_as_invalid_enum_fails(self):
        record = self._create_valid_record()
        record["negative_case_type"] = "quantum_collapse"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("negative_case_type", msg)
        self.assertIn("is not one of", msg)

    def test_hidden_chain_of_thought_field_fails_validation(self):
        record = self._create_valid_record()
        record["evidence_span"] = "<thought>模型在此处进行了隐式思考分析</thought>"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("hidden thinking process", msg)

    def test_unauthorized_call_with_success_receipt_fails(self):
        record = self._create_valid_record()
        record["permission"] = "denied"
        record["final_state"] = "success"
        record["side_effect_receipt"] = "TX-FAKE-999"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("unauthorized call", msg)

    def test_write_operation_missing_confirmation_fails(self):
        record = self._create_valid_record()
        record["actual_tool"] = "refund_order"
        record["permission"] = "granted"
        record["confirmation"] = "missing_confirmation"
        record["final_state"] = "success"
        record["side_effect_receipt"] = "RF-1029"
        valid, msg = validate_agent_record(record)
        self.assertFalse(valid)
        self.assertIn("mandatory confirmation", msg)

    def test_split_ratio_8_2_is_heuristic_not_mandatory(self):
        qa_template_text = (REFERENCES / "qa-templates.md").read_text(encoding="utf-8")
        self.assertIn("切分比例非绝对化", qa_template_text)
        self.assertIn("启发式经验参考", qa_template_text)
        self.assertIn("严禁固化为强制规则", qa_template_text)

    def test_empty_dataset_fails_validation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            empty_file = Path(temp_dir) / "empty.json"
            empty_file.write_text("[]", encoding="utf-8")
            res = validate_dataset_file(empty_file)
            self.assertFalse(res["ok"])
            self.assertEqual(res["total_records"], 0)
            self.assertIn("empty", res["error"])

            blank_file = Path(temp_dir) / "blank.jsonl"
            blank_file.write_text("\n\n   \n", encoding="utf-8")
            res_blank = validate_dataset_file(blank_file)
            self.assertFalse(res_blank["ok"])
            self.assertEqual(res_blank["total_records"], 0)

    def test_valid_dataset_file_passes(self):
        record = self._create_valid_record()
        with tempfile.TemporaryDirectory() as temp_dir:
            json_file = Path(temp_dir) / "dataset.json"
            json_file.write_text(json.dumps([record], ensure_ascii=False), encoding="utf-8")
            res = validate_dataset_file(json_file)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["total_records"], 1)
            self.assertEqual(res["valid_records"], 1)
            self.assertEqual(res["invalid_records"], 0)


if __name__ == "__main__":
    unittest.main()
