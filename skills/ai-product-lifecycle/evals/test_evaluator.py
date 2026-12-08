#!/usr/bin/env python3
"""Contract tests for the independent lifecycle eval evaluator."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


EVALS_DIR = Path(__file__).resolve().parent
EVALUATOR = EVALS_DIR / "evaluator.py"
LEGACY_ROOT = Path(
    os.environ.get(
        "AI_LIFECYCLE_EVAL_WORKSPACE",
        str(Path.home() / "Workspace/10_项目/AI 产品全流程/evaluation-workspace"),
    )
) / "ai-product-lifecycle-workspace/iteration-1"
SPEC = EVALS_DIR / "evals.json"


class EvaluatorContractTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(EVALUATOR), *args],
            check=False,
            capture_output=True,
            text=True,
        )

    def test_recomputes_legacy_outputs_without_trusting_grading(self):
        result = self.run_cli(
            "--root",
            str(LEGACY_ROOT),
            "--spec",
            str(SPEC),
            "--json",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(len(report["runs"]), 6)
        self.assertIn("comparative_effect", report)
        self.assertIsNone(report["comparative_effect"])

        for run in report["runs"]:
            self.assertEqual(run["status"], "scored")
            self.assertTrue(run["grading_ignored"])
            self.assertIn("semantic_quality", run["scores"])
            self.assertIn("machine_protocol", run["scores"])
            self.assertNotIn("overall", run["scores"])
            self.assertIn("skill_hash", run["metadata"])
            self.assertIn("script_hash", run["metadata"])
            self.assertIn("evaluator_hash", run["metadata"])
            self.assertIn("python_version", run["metadata"])
            self.assertIsNone(run["metadata"]["timing"]["duration_seconds"])
            self.assertIsNone(run["metadata"]["timing"]["tokens"])
            self.assertIsNone(run["metadata"]["model"])
            self.assertIsNone(run["metadata"]["provider"])
            self.assertGreater(len(run["predicates"]), 0)
            for predicate in run["predicates"]:
                for field in (
                    "predicate_id",
                    "category",
                    "pass",
                    "evidence_path",
                    "evidence_locator",
                    "evidence_excerpt",
                    "evaluator_version",
                    "evaluator_hash",
                ):
                    self.assertIn(field, predicate)

    def test_tampered_grading_cannot_turn_empty_output_into_pass(self):
        spec_data = json.loads(SPEC.read_text(encoding="utf-8"))
        eval_spec = next(item for item in spec_data["evals"] if item["id"] == 1)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            run_root = root / "eval-1-tampered"
            config_root = run_root / "with_skill"
            output_root = config_root / "outputs"
            output_root.mkdir(parents=True)
            (run_root / "eval_metadata.json").write_text(
                json.dumps(
                    {
                        "eval_id": 1,
                        "eval_name": eval_spec["name"],
                        "prompt": eval_spec["prompt"],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (output_root / "result.md").write_text("", encoding="utf-8")
            (config_root / "grading.json").write_text(
                json.dumps(
                    {
                        "result": {"passed": 999, "failed": 0, "total": 999},
                        "expectations": [],
                    }
                ),
                encoding="utf-8",
            )

            result = self.run_cli(
                "--root",
                str(root),
                "--spec",
                str(SPEC),
                "--json",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            run = report["runs"][0]
            self.assertTrue(run["grading_ignored"])
            self.assertLess(
                run["scores"]["semantic_quality"]["passed"],
                run["scores"]["semantic_quality"]["total"],
            )
            self.assertEqual(run["scores"]["machine_protocol"]["passed"], 0)

    def test_unapproved_spec_path_returns_structured_error_without_traceback(self):
        with tempfile.TemporaryDirectory() as temporary:
            bad_spec = Path(temporary) / "bad.json"
            bad_spec.write_text("{not-json", encoding="utf-8")
            result = self.run_cli(
                "--root",
                str(LEGACY_ROOT),
                "--spec",
                str(bad_spec),
                "--json",
            )
            self.assertNotEqual(result.returncode, 0)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "uncanonical_spec")
            self.assertNotIn("Traceback", result.stdout)
            self.assertNotIn("Traceback", result.stderr)

    def test_input_snapshot_mismatch_is_a_structured_run_error(self):
        spec_data = json.loads(SPEC.read_text(encoding="utf-8"))
        eval_spec = next(item for item in spec_data["evals"] if item["id"] == 1)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            run_root = root / "eval-1-mismatch"
            output_root = run_root / "with_skill" / "outputs"
            output_root.mkdir(parents=True)
            (run_root / "eval_metadata.json").write_text(
                json.dumps(
                    {
                        "eval_id": 1,
                        "eval_name": eval_spec["name"],
                        "prompt": "a different prompt",
                    }
                ),
                encoding="utf-8",
            )
            (output_root / "result.md").write_text("some output", encoding="utf-8")

            result = self.run_cli(
                "--root",
                str(root),
                "--spec",
                str(SPEC),
                "--json",
            )
            self.assertEqual(result.returncode, 2, result.stderr)
            report = json.loads(result.stdout)
            run = report["runs"][0]
            self.assertFalse(report["ok"])
            self.assertEqual(run["status"], "error")
            self.assertEqual(run["error"]["code"], "input_snapshot_mismatch")
            self.assertIn("path", run["error"])

    def test_unapproved_catalog_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            catalog_copy = Path(temporary) / "catalog.json"
            catalog_copy.write_bytes((EVALS_DIR / "predicate_catalog.json").read_bytes())
            result = self.run_cli(
                "--root",
                str(LEGACY_ROOT),
                "--spec",
                str(SPEC),
                "--catalog",
                str(catalog_copy),
                "--json",
            )
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "uncanonical_catalog")

    def test_unapproved_spec_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            spec_copy = Path(temporary) / "evals.json"
            spec_copy.write_bytes(SPEC.read_bytes())
            result = self.run_cli(
                "--root",
                str(LEGACY_ROOT),
                "--spec",
                str(spec_copy),
                "--json",
            )
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "uncanonical_spec")

    def test_symlinked_runs_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            eval_root = root / "eval-1"
            config_root = eval_root / "with_skill"
            config_root.mkdir(parents=True)
            real_runs = root / "real-runs"
            real_runs.mkdir()
            (config_root / "runs").symlink_to(real_runs, target_is_directory=True)
            (eval_root / "eval_metadata.json").write_text(
                json.dumps({"eval_id": 1, "prompt": "x"}), encoding="utf-8"
            )

            result = self.run_cli(
                "--root",
                str(root),
                "--spec",
                str(SPEC),
                "--json",
            )
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "unsafe_path")


if __name__ == "__main__":
    unittest.main()
