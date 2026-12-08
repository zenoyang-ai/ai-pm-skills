#!/usr/bin/env python3
"""Comprehensive unit tests for normalized-output schema and invariant validation."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from validate_normalized_output import (
    load_schema,
    load_valid_sources,
    validate_contract,
    validate_normalized_output,
)


def _base_valid_contract() -> dict:
    return {
        "fixture_id": "R01",
        "mode": "start",
        "project_type": "general",
        "current_stage": "F00",
        "target_stage": "F01",
        "candidate_decision": "Stop",
        "final_decision": "Iterate",
        "method_refs": ["M01"],
        "research_triad": {
            "current_workflow_and_tools": {
                "status": "pending_assumption",
                "source_refs": [],
                "question_id": "Q1",
            },
            "current_system_gaps": {
                "status": "pending_assumption",
                "source_refs": [],
                "question_id": "Q2",
            },
            "knowledge_seeking_path": {
                "status": "pending_assumption",
                "source_refs": [],
                "question_id": "Q3",
            },
        },
    }


class NormalizedOutputSchemaTests(unittest.TestCase):
    def test_valid_minimal_contract_passes(self):
        contract = {
            "fixture_id": "R01",
            "mode": "start",
            "project_type": "general",
        }
        errors = validate_contract(contract)
        self.assertEqual(errors, [], f"expected valid, got: {errors}")

    def test_valid_full_contract_passes(self):
        contract = _base_valid_contract()
        errors = validate_contract(contract)
        self.assertEqual(errors, [], f"expected valid, got: {errors}")

    def test_missing_required_top_level_fields_fails(self):
        required_fields = ["fixture_id", "mode", "project_type"]
        for req in required_fields:
            contract = _base_valid_contract()
            del contract[req]
            errors = validate_contract(contract)
            self.assertTrue(any(req in err and "required" in err for err in errors), f"missing {req} should fail: {errors}")

    def test_unknown_top_level_fields_fail_additional_properties(self):
        contract = _base_valid_contract()
        contract["untrusted_extra"] = "injected_payload"
        contract["arbitrary_hack"] = 123
        errors = validate_contract(contract)
        self.assertTrue(any("untrusted_extra" in err for err in errors), f"expected untrusted_extra rejected: {errors}")
        self.assertTrue(any("additional property" in err for err in errors), f"expected additional property rejected: {errors}")

    def test_wrong_field_types_fail(self):
        # fixture_id as integer
        c1 = _base_valid_contract()
        c1["fixture_id"] = 123
        self.assertTrue(any("expected type" in err for err in validate_contract(c1)))

        # method_refs as string instead of list
        c2 = _base_valid_contract()
        c2["method_refs"] = "M01"
        self.assertTrue(any("expected type" in err for err in validate_contract(c2)))

        # research_triad as list
        c3 = _base_valid_contract()
        c3["research_triad"] = ["not", "an", "object"]
        self.assertTrue(any("expected type" in err for err in validate_contract(c3)))

        # preferred_options as dict
        c4 = _base_valid_contract()
        c4["preferred_options"] = {"opt": "rule"}
        self.assertTrue(any("expected type" in err for err in validate_contract(c4)))

    def test_invalid_enums_fail(self):
        # mode
        c = _base_valid_contract()
        c["mode"] = "invalid_mode"
        self.assertTrue(any("enum" in err for err in validate_contract(c)))

        # project_type
        c = _base_valid_contract()
        c["project_type"] = "quantum_crypto"
        self.assertTrue(any("enum" in err for err in validate_contract(c)))

        # candidate_decision
        c = _base_valid_contract()
        c["candidate_decision"] = "Maybe"
        self.assertTrue(any("enum" in err for err in validate_contract(c)))

        # specialist_owner
        c = _base_valid_contract()
        c["specialist_owner"] = "fake-specialist"
        self.assertTrue(any("enum" in err for err in validate_contract(c)))

        # preferred_options items
        c = _base_valid_contract()
        c["preferred_options"] = ["blockchain"]
        self.assertTrue(any("enum" in err for err in validate_contract(c)))

        # alternatives items
        c = _base_valid_contract()
        c["alternatives"] = ["magic"]
        self.assertTrue(any("enum" in err for err in validate_contract(c)))

        # blocking
        c = _base_valid_contract()
        c["blocking"] = "power_outage"
        self.assertTrue(any("enum" in err for err in validate_contract(c)))

        # evidence_tag
        c = _base_valid_contract()
        c["evidence_tag"] = "fabricated"
        self.assertTrue(any("enum" in err for err in validate_contract(c)))

    def test_pattern_mismatches_fail(self):
        # fixture_id pattern ^R[0-9]{2}$
        c = _base_valid_contract()
        c["fixture_id"] = "R1"
        self.assertTrue(any("pattern" in err for err in validate_contract(c)))

        c["fixture_id"] = "R001"
        self.assertTrue(any("pattern" in err for err in validate_contract(c)))

        # stage pattern
        c = _base_valid_contract()
        c["current_stage"] = "F99"
        self.assertTrue(any("pattern" in err for err in validate_contract(c)))

        # method_refs pattern
        c = _base_valid_contract()
        c["method_refs"] = ["M99"]
        self.assertTrue(any("pattern" in err for err in validate_contract(c)))

    def test_triad_q999_fails(self):
        for field in ("current_workflow_and_tools", "current_system_gaps", "knowledge_seeking_path"):
            c = _base_valid_contract()
            c["research_triad"][field]["question_id"] = "Q999"
            errors = validate_contract(c)
            self.assertTrue(
                any("Q999" in err or "question_id" in err for err in errors),
                f"setting Q999 on {field} should fail: {errors}",
            )

    def test_triad_wrong_question_id_fails(self):
        # current_workflow_and_tools must be Q1, not Q2
        c = _base_valid_contract()
        c["research_triad"]["current_workflow_and_tools"]["question_id"] = "Q2"
        errors = validate_contract(c)
        self.assertTrue(any("current_workflow_and_tools" in err and "Q1" in err for err in errors))

        # current_system_gaps must be Q2, not Q3
        c = _base_valid_contract()
        c["research_triad"]["current_system_gaps"]["question_id"] = "Q3"
        errors = validate_contract(c)
        self.assertTrue(any("current_system_gaps" in err and "Q2" in err for err in errors))

        # knowledge_seeking_path must be Q3, not Q1
        c = _base_valid_contract()
        c["research_triad"]["knowledge_seeking_path"]["question_id"] = "Q1"
        errors = validate_contract(c)
        self.assertTrue(any("knowledge_seeking_path" in err and "Q3" in err for err in errors))

    def test_triad_unknown_field_fails_additional_properties(self):
        c = _base_valid_contract()
        c["research_triad"]["untrusted_triad_field"] = {"status": "verified"}
        errors = validate_contract(c)
        self.assertTrue(any("untrusted_triad_field" in err for err in errors))

        c = _base_valid_contract()
        c["research_triad"]["current_workflow_and_tools"]["extra_field"] = "injected"
        errors = validate_contract(c)
        self.assertTrue(any("extra_field" in err for err in errors))

    def test_triad_verified_without_source_refs_fails(self):
        c = _base_valid_contract()
        c["research_triad"]["current_workflow_and_tools"] = {
            "status": "verified",
            "source_refs": [],
        }
        errors = validate_contract(c)
        self.assertTrue(any("verified status requires non-empty valid source_refs" in err for err in errors))

        c["research_triad"]["current_workflow_and_tools"] = {
            "status": "verified",
        }
        errors = validate_contract(c)
        self.assertTrue(any("verified status requires non-empty valid source_refs" in err for err in errors))

    def test_triad_verified_with_invalid_source_ref_fails(self):
        c = _base_valid_contract()
        c["research_triad"]["current_workflow_and_tools"] = {
            "status": "verified",
            "source_refs": ["S99"],
        }
        errors = validate_contract(c)
        self.assertTrue(any("S99" in err for err in errors))

    def test_triad_verified_with_valid_sources_passes(self):
        c = _base_valid_contract()
        c["research_triad"]["current_workflow_and_tools"] = {
            "status": "verified",
            "source_refs": ["S01", "S14"],
        }
        errors = validate_contract(c)
        self.assertEqual(errors, [])

    def test_start_mode_current_stage_equals_target_stage_fails(self):
        c = _base_valid_contract()
        c["mode"] = "start"
        c["current_stage"] = "F00"
        c["target_stage"] = "F00"
        errors = validate_contract(c)
        self.assertTrue(any("current_stage (F00) must not equal target_stage (F00)" in err for err in errors))

        c["current_stage"] = "F01"
        c["target_stage"] = "F01"
        errors = validate_contract(c)
        self.assertTrue(any("current_stage (F01) must not equal target_stage (F01)" in err for err in errors))

    def test_contradictory_decisions_fail(self):
        # Stop -> Go
        c = _base_valid_contract()
        c["candidate_decision"] = "Stop"
        c["final_decision"] = "Go"
        errors = validate_contract(c)
        self.assertTrue(any("contradictory decisions" in err for err in errors))

        # Archive -> Go
        c = _base_valid_contract()
        c["candidate_decision"] = "Archive"
        c["final_decision"] = "Go"
        errors = validate_contract(c)
        self.assertTrue(any("contradictory decisions" in err for err in errors))

        # Go -> Stop
        c = _base_valid_contract()
        c["candidate_decision"] = "Go"
        c["final_decision"] = "Stop"
        errors = validate_contract(c)
        self.assertTrue(any("contradictory decisions" in err for err in errors))

        # Decision != final_decision
        c = _base_valid_contract()
        c["candidate_decision"] = "Stop"
        c["final_decision"] = "Iterate"
        c["decision"] = "Go"
        errors = validate_contract(c)
        self.assertTrue(any("contradictory decisions" in err for err in errors))

    def test_dynamic_source_map_extension(self):
        valid_sources = {"S01", "S02", "S16"}
        c = _base_valid_contract()
        c["research_triad"]["current_workflow_and_tools"] = {
            "status": "verified",
            "source_refs": ["S16"],
        }
        errors = validate_contract(c, valid_sources=valid_sources)
        self.assertEqual(errors, [])

    def test_cli_execution_with_file_and_json_flag(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_file = Path(temp) / "contract.json"
            temp_file.write_text(json.dumps(_base_valid_contract()), encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(SCRIPTS / "validate_normalized_output.py"), "--file", str(temp_file), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            data = json.loads(res.stdout)
            self.assertTrue(data.get("ok"))


if __name__ == "__main__":
    unittest.main()
