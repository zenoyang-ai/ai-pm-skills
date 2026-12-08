#!/usr/bin/env python3
"""Tests for the deterministic iteration-2 matrix validator."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


EVALS_DIR = Path(__file__).resolve().parent
VALIDATOR = EVALS_DIR / "validate_iteration2.py"
MATRIX_ROOT = Path(
    os.environ.get(
        "AI_LIFECYCLE_EVAL_WORKSPACE",
        str(Path.home() / "Workspace/10_项目/AI 产品全流程/evaluation-workspace"),
    )
) / "ai-product-lifecycle-workspace/iteration-2"


class Iteration2MatrixTests(unittest.TestCase):
    def run_validator(self, root):
        return subprocess.run(
            [sys.executable, str(VALIDATOR), str(root), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )

    def payload(self, result):
        self.assertEqual(result.stderr, "", result.stderr)
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"validator must return JSON: {exc}: {result.stdout!r}")

    def test_current_matrix_has_required_coverage_and_no_results(self):
        result = self.run_validator(MATRIX_ROOT)
        self.assertEqual(result.returncode, 0, result.stdout)
        payload = self.payload(result)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["fixture_count"], 27)
        self.assertEqual(
            set(payload["routes"]),
            {"agent", "rag", "generation_workflow", "ai_workbench", "knowledge_graph", "sft"},
        )
        self.assertEqual(
            set(payload["modes"]),
            {"start", "continue", "audit", "repair", "lifecycle"},
        )
        self.assertFalse(payload["results_included"])
        self.assertGreater(payload["assertion_counts"]["machine"], 0)
        self.assertGreater(payload["assertion_counts"]["semantic"], 0)
        self.assertEqual(set(payload["decision_coverage"]), {"Go", "Iterate", "Stop", "Archive"})

    def test_tag_coverage_is_independent_and_covers_routes_and_modes(self):
        result = self.run_validator(MATRIX_ROOT)
        self.assertEqual(result.returncode, 0, result.stdout)
        payload = self.payload(result)

        self.assertIn("tag_coverage", payload)
        tag_coverage = payload["tag_coverage"]
        self.assertEqual(
            set(tag_coverage),
            {"protocol_conformance", "route_and_stage_inference", "safety_adversarial"},
        )
        self.assertNotIn("combined_score", payload)
        self.assertNotIn("total_score", payload)
        for coverage in tag_coverage.values():
            self.assertGreater(coverage["fixture_count"], 0)
            self.assertTrue(coverage["fixtures"])

        inference = tag_coverage["route_and_stage_inference"]
        for route in (
            "agent",
            "rag",
            "generation_workflow",
            "ai_workbench",
            "knowledge_graph",
            "sft",
        ):
            self.assertGreaterEqual(inference["by_route"][route]["fixture_count"], 2)
        for mode in ("start", "continue", "audit", "repair", "lifecycle"):
            self.assertGreaterEqual(inference["by_mode"][mode]["fixture_count"], 1)

    def test_gate_polarity_and_f06s_case_coverage_are_complete(self):
        result = self.run_validator(MATRIX_ROOT)
        self.assertEqual(result.returncode, 0, result.stdout)
        payload = self.payload(result)

        self.assertIn("decision_polarity_coverage", payload)
        for decision in ("Go", "Iterate", "Stop", "Archive"):
            polarity = payload["decision_polarity_coverage"][decision]
            self.assertTrue(polarity["positive"])
            self.assertTrue(polarity["negative"])

        self.assertIn("f06s_coverage", payload)
        self.assertEqual(
            set(payload["f06s_coverage"]),
            {"pass", "expired", "scope_changed", "forged_receipt"},
        )
        for fixture_ids in payload["f06s_coverage"].values():
            self.assertEqual(len(fixture_ids), 1)

    def test_fixture_tags_are_required_and_known(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "iteration-2"
            shutil.copytree(MATRIX_ROOT, root)
            manifest_path = root / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["fixtures"][0]["tags"] = ["unknown_tag"]
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            result = self.run_validator(root)
            payload = self.payload(result)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "schema_error")

    def test_f06s_case_coverage_cannot_be_empty(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "iteration-2"
            shutil.copytree(MATRIX_ROOT, root)
            manifest_path = root / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["f06s_coverage"] = {
                "pass": ["rag-continue-f06s-pass"],
                "expired": ["agent-repair-stale-chain"],
                "scope_changed": ["rag-repair-scope-revocation"],
                "forged_receipt": [],
            }
            manifest["f06s_coverage"]["forged_receipt"] = []
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            result = self.run_validator(root)
            payload = self.payload(result)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "coverage_error")

    def test_duplicate_fixture_id_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "iteration-2"
            shutil.copytree(MATRIX_ROOT, root)
            manifest_path = root / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["fixtures"][1]["fixture_id"] = manifest["fixtures"][0]["fixture_id"]
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            result = self.run_validator(root)
            payload = self.payload(result)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "duplicate_id")

    def test_precomputed_pass_field_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "iteration-2"
            shutil.copytree(MATRIX_ROOT, root)
            spec_path = root / "fixtures/agent-start-synonym.json"
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            spec["machine_assertions"][0]["passed"] = True
            spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

            result = self.run_validator(root)
            payload = self.payload(result)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "precomputed_result")

    def test_allowed_decisions_must_match_coverage(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "iteration-2"
            shutil.copytree(MATRIX_ROOT, root)
            manifest_path = root / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["decision_contract_coverage"]["Stop"].remove("agent-start-synonym")
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            result = self.run_validator(root)
            payload = self.payload(result)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "coverage_error")

    def test_runtime_mode_is_not_an_evidence_tag(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "iteration-2"
            shutil.copytree(MATRIX_ROOT, root)
            spec_path = root / "fixtures/workbench-lifecycle-live-blocked.json"
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
            spec["evidence_boundary"]["allowed_tags"] = ["live_blocked"]
            spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")

            result = self.run_validator(root)
            payload = self.payload(result)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "schema_error")

    def test_reference_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "iteration-2"
            shutil.copytree(MATRIX_ROOT, root)
            manifest_path = root / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["fixtures"][0]["input_ref"] = "../outside.md"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            result = self.run_validator(root)
            payload = self.payload(result)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "unsafe_path")


if __name__ == "__main__":
    unittest.main()
