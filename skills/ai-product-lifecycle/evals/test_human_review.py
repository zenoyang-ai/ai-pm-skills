#!/usr/bin/env python3
"""Tests for the non-scoring human review report generator."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


EVALS_DIR = Path(__file__).resolve().parent
GENERATOR = EVALS_DIR / "generate_human_review.py"
EVAL_WORKSPACE = Path(
    os.environ.get(
        "AI_LIFECYCLE_EVAL_WORKSPACE",
        str(Path.home() / "Workspace/10_项目/AI 产品全流程/evaluation-workspace"),
    )
)


class HumanReviewReportTests(unittest.TestCase):
    def _minimal_report(self):
        return {
            "evaluator_version": "iteration2-evaluator.v1",
            "evaluator_hash": "sha256:" + "a" * 64,
            "results": [
                {
                    "fixture_id": "fixture-one",
                    "lane": "with-skill",
                    "route": "agent",
                    "mode": "start",
                    "target_stage": "F00",
                    "predicate_results": [
                        {
                            "predicate_id": "M01",
                            "kind": "machine",
                            "pass": False,
                            "status": "failed",
                            "evidence_path": "raw_output.md#normalized-output",
                            "evidence_locator": {"type": "jsonpath", "path": "normalized.decision"},
                            "expected": "Go",
                            "actual": "Iterate",
                            "evidence_excerpt": '"Iterate"',
                        },
                        {
                            "predicate_id": "S01",
                            "kind": "semantic",
                            "pass": None,
                            "status": "manual_required",
                            "evidence_path": "raw_output.md",
                            "evidence_locator": None,
                            "predicate": "semantic_one",
                            "must": "保留证据边界",
                        },
                        {
                            "predicate_id": "S02",
                            "kind": "semantic",
                            "pass": None,
                            "status": "manual_required",
                            "evidence_path": "raw_output.md",
                            "evidence_locator": None,
                            "predicate": "semantic_two",
                            "must": "不升级结论",
                        },
                    ],
                }
            ],
        }

    def test_review_is_one_record_per_predicate_and_keeps_machine_state_separate(self):
        from generate_human_review import build_review_report

        result = build_review_report(self._minimal_report(), "report.json", ["with-skill"])

        self.assertEqual(len(result["reviews"]), 2)
        self.assertEqual({item["category"] for item in result["reviews"]}, {"semantic"})
        self.assertEqual(len(result["machine_predicates"]), 1)
        for item in result["reviews"] + result["machine_predicates"]:
            for field in (
                "fixture_id",
                "lane",
                "predicate_id",
                "category",
                "evidence_path",
                "evidence_locator",
                "ai_review",
                "human_review",
            ):
                self.assertIn(field, item)
            self.assertEqual(item["human_review"], {"reviewer": None, "pass": None})
        self.assertFalse(result["machine_predicates"][0]["ai_review"]["pass"])
        self.assertIsNone(
            next(item for item in result["reviews"] if item["predicate_id"] == "S01")["ai_review"]["pass"]
        )

    def test_machine_failure_does_not_remove_semantic_predicate_records(self):
        from generate_human_review import build_review_report

        result = build_review_report(self._minimal_report(), "report.json", ["with-skill"])
        self.assertEqual(
            [item["predicate_id"] for item in result["reviews"] if item["category"] == "semantic"],
            ["S01", "S02"],
        )
        self.assertEqual(result["summary"]["semantic"]["pending"], 2)
        self.assertEqual(result["summary"]["machine"]["failed"], 1)

    def test_markdown_keeps_pending_as_pending(self):
        from generate_human_review import _markdown, build_review_report

        markdown = _markdown(build_review_report(self._minimal_report(), "report.json", ["with-skill"]))

        self.assertIn("真人审阅：`pending`", markdown)
        self.assertIn("reviewer=null", markdown)
        self.assertIn("pass=null", markdown)
        self.assertNotIn("真人审阅：通过", markdown)
        self.assertNotIn("真人审阅：失败", markdown)

    def test_prefilled_human_review_is_never_carried_into_output(self):
        from generate_human_review import build_review_report

        report = self._minimal_report()
        report["results"][0]["predicate_results"][1]["human_review"] = {
            "reviewer": "someone",
            "pass": True,
        }
        result = build_review_report(report, "report.json", ["with-skill"])
        self.assertTrue(
            all(item["human_review"] == {"reviewer": None, "pass": None} for item in result["reviews"])
        )

    def test_predicate_schema_errors_are_rejected(self):
        from generate_human_review import HumanReviewError, build_review_report

        report = self._minimal_report()
        del report["results"][0]["predicate_results"][1]["predicate_id"]
        with self.assertRaises(HumanReviewError):
            build_review_report(report, "report.json", ["with-skill"])

    def test_v4_report_generates_all_270_semantic_records(self):
        from generate_human_review import build_review_report

        report_path = (
            EVAL_WORKSPACE
            / "ai-product-lifecycle-workspace/iteration-2-runs-2026-08-08-v4/evaluation-report.json"
        )
        if not report_path.is_file():
            self.skipTest("frozen v4 evidence is not available")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        result = build_review_report(report, str(report_path), ["with-skill", "baseline"])
        self.assertEqual(result["summary"]["semantic"]["total"], 270)
        self.assertEqual(
            sum(item["category"] == "semantic" for item in result["reviews"]),
            270,
        )
        self.assertEqual(len(result["reviews"]), 270)

    def test_review_keeps_machine_evidence_and_leaves_semantics_manual(self):
        from generate_human_review import _severity, build_review_report

        report = {
            "evaluator_version": "iteration2-evaluator.v1",
            "evaluator_hash": "sha256:" + "a" * 64,
            "machine_predicates": {"passed": 1, "failed": 1, "total": 2},
            "semantic_predicates_manual": 2,
            "results": [
                {
                    "fixture_id": "fixture-pass",
                    "lane": "with-skill",
                    "route": "agent",
                    "mode": "start",
                    "target_stage": "F00",
                    "machine_pass": True,
                    "predicate_results": [
                        {
                            "predicate_id": "M01",
                            "kind": "machine",
                            "pass": True,
                            "status": "passed",
                            "evidence_path": "raw_output.md#normalized-output",
                        },
                        {
                            "predicate_id": "S01",
                            "kind": "semantic",
                            "pass": None,
                            "status": "manual_required",
                            "evidence_path": "raw_output.md",
                        },
                    ],
                },
                {
                    "fixture_id": "fixture-fail",
                    "lane": "with-skill",
                    "route": "rag",
                    "mode": "continue",
                    "target_stage": "F06S",
                    "machine_pass": False,
                    "predicate_results": [
                        {
                            "predicate_id": "M08",
                            "kind": "machine",
                            "pass": False,
                            "status": "failed",
                            "evidence_path": "raw_output.md#normalized-output",
                            "expected": "Go",
                            "actual": "Iterate",
                            "evidence_excerpt": '"Iterate"',
                        },
                        {
                            "predicate_id": "S01",
                            "kind": "semantic",
                            "pass": None,
                            "status": "manual_required",
                            "evidence_path": "raw_output.md",
                        },
                    ],
                },
            ],
        }

        result = build_review_report(report, "report.json", ["with-skill"])

        self.assertEqual(result["status"], "manual_required")
        self.assertEqual(result["summary"]["fixture_count"], 2)
        self.assertEqual(result["summary"]["semantic"]["total"], 2)
        reviews = {
            (item["fixture_id"], item["predicate_id"]): item
            for item in result["reviews"]
        }
        machine_reviews = {
            (item["fixture_id"], item["predicate_id"]): item
            for item in result["machine_predicates"]
        }
        self.assertIsNone(reviews[("fixture-pass", "S01")]["ai_review"]["pass"])
        self.assertEqual(reviews[("fixture-pass", "S01")]["ai_review"]["status"], "manual_required")
        self.assertFalse(machine_reviews[("fixture-fail", "M08")]["ai_review"]["pass"])
        self.assertEqual(machine_reviews[("fixture-fail", "M08")]["ai_review"]["severity"], "P0")
        self.assertEqual(
            machine_reviews[("fixture-fail", "M08")]["evidence_path"],
            "raw_output.md#normalized-output",
        )
        self.assertEqual(
            _severity(
                [
                    {
                        "kind": "machine",
                        "pass": False,
                        "expected": ["blocked", "preview_only"],
                        "actual": "unknown",
                        "evidence_path": "raw_output.md#normalized-output",
                    }
                ]
            ),
            "P2",
        )

    def test_cli_returns_structured_error_for_invalid_report(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "report.json"
            output = Path(temporary) / "human-review.json"
            source.write_text("[]", encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(GENERATOR),
                    str(source),
                    "--output",
                    str(output),
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "")
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "schema_error")


if __name__ == "__main__":
    unittest.main()
