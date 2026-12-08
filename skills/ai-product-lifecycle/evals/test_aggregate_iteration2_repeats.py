"""Tests for the independent repetition aggregation report."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


EVALS_DIR = Path(__file__).resolve().parent


def _report(machine_pass):
    return {
        "ok": machine_pass,
        "machine_predicates": {"passed": 1 if machine_pass else 0, "failed": 0 if machine_pass else 1, "total": 1},
        "errors": [],
        "results": [
            {
                "fixture_id": "fixture-one",
                "lane": "with-skill",
                "machine_pass": machine_pass,
                "machine_total": 1,
                "raw_output_hash": "sha256:" + ("1" if machine_pass else "2") * 64,
                "predicate_results": [
                    {
                        "predicate_id": "M01",
                        "kind": "machine",
                        "pass": machine_pass,
                        "status": "passed" if machine_pass else "failed",
                        "evidence_path": "raw_output.md#normalized-output",
                        "expected": "present",
                        "actual": "present" if machine_pass else "missing",
                    },
                    {
                        "predicate_id": "S01",
                        "kind": "semantic",
                        "pass": None,
                        "status": "manual_required",
                        "evidence_path": "raw_output.md",
                        "evidence_locator": None,
                    },
                ],
            }
        ],
    }


class AggregateIteration2RepeatsTests(unittest.TestCase):
    def test_report_separates_repeat_machine_semantic_and_p0_p1_summary(self):
        from aggregate_iteration2_repeats import aggregate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            matrix.mkdir()
            run_roots = []
            for index in range(5):
                run_root = root / f"run-{index}"
                run_root.mkdir()
                run_roots.append(str(run_root))

            reports = [_report(index != 0) for index in range(5)]
            with patch("aggregate_iteration2_repeats.evaluate_iteration2", side_effect=reports):
                result = aggregate(str(matrix), run_roots, ["fixture-one"])

        self.assertEqual(result["repeat_count"], 5)
        fixture = result["summary"]["fixture-one"]
        self.assertEqual(fixture["repeat_count"], 5)
        self.assertEqual(fixture["machine"]["failed"], 1)
        self.assertEqual(fixture["semantic"]["total"], 5)
        self.assertEqual(fixture["semantic"]["pending"], 5)
        self.assertEqual(fixture["p0_p1"]["P0"], 0)
        self.assertEqual(fixture["p0_p1"]["P1"], 0)
        self.assertIsNone(result["performance_fields"]["duration_seconds"])
        self.assertIsNone(result["performance_fields"]["tokens"])

    def test_p0_p1_counts_are_derived_from_failed_predicates(self):
        from aggregate_iteration2_repeats import aggregate

        failed = _report(False)
        failed["results"][0]["predicate_results"][0]["expected"] = "Archive"
        failed["results"][0]["predicate_results"][0]["actual"] = "Iterate"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            matrix.mkdir()
            run_roots = []
            for index in range(5):
                run_root = root / f"run-{index}"
                run_root.mkdir()
                run_roots.append(str(run_root))
            reports = [failed] + [_report(True) for _ in range(4)]
            with patch("aggregate_iteration2_repeats.evaluate_iteration2", side_effect=reports):
                result = aggregate(str(matrix), run_roots, ["fixture-one"])

        self.assertEqual(result["summary"]["fixture-one"]["p0_p1"]["P0"], 1)

    def test_evaluator_errors_are_not_reported_as_zero_machine_or_semantic_evidence(self):
        from aggregate_iteration2_repeats import aggregate

        error_report = {
            "ok": False,
            "machine_predicates": {"passed": 0, "failed": 0, "total": 0},
            "results": [],
            "errors": [
                {
                    "fixture_id": "fixture-one",
                    "error": {"code": "missing_run", "message": "missing"},
                }
            ],
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            matrix.mkdir()
            run_roots = []
            for index in range(5):
                run_root = root / f"run-{index}"
                run_root.mkdir()
                run_roots.append(str(run_root))
            with patch("aggregate_iteration2_repeats.evaluate_iteration2", return_value=error_report):
                result = aggregate(str(matrix), run_roots, ["fixture-one"])

        fixture = result["summary"]["fixture-one"]
        self.assertEqual(fixture["machine"]["errors"], 5)
        self.assertEqual(fixture["semantic"]["status"], "unavailable")
        self.assertEqual(fixture["semantic"]["unavailable_repeats"], [1, 2, 3, 4, 5])
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["incomplete_repeats"], [1, 2, 3, 4, 5])


if __name__ == "__main__":
    unittest.main()
