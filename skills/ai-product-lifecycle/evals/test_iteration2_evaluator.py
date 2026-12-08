#!/usr/bin/env python3
"""Tests for recomputing iteration-2 machine predicates."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


EVALS_DIR = Path(__file__).resolve().parent
EVALUATOR = EVALS_DIR / "evaluate_iteration2.py"
SKILL_PATH = EVALS_DIR.parent / "SKILL.md"


class Iteration2EvaluatorTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(EVALUATOR), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_empty_runs_are_not_reported_as_a_success(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            matrix.mkdir()
            (matrix / "manifest.json").write_text(
                json.dumps(
                    {
                        "iteration": 2,
                        "results_included": False,
                        "fixtures": [],
                    }
                ),
                encoding="utf-8",
            )
            runs = root / "runs"
            runs.mkdir()
            result = self.run_cli(matrix, runs, "--json")
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"]["code"], "schema_error")

    def test_recomputes_machine_predicates_and_leaves_semantics_manual(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            fixtures = matrix / "fixtures"
            inputs = matrix / "inputs"
            fixtures.mkdir(parents=True)
            inputs.mkdir()
            input_path = inputs / "one.md"
            input_path.write_text("synthetic replay input\n", encoding="utf-8")
            spec_path = fixtures / "one.json"
            spec_path.write_text(
                json.dumps(
                    {
                        "fixture_id": "one",
                        "machine_assertions": [
                            {"id": "M01", "path": "normalized.mode", "op": "equals", "value": "start"},
                            {"id": "M02", "path": "normalized.tags", "op": "contains_all", "value": ["pending_assumption"]},
                        ],
                        "semantic_assertions": [
                            {"id": "S01", "predicate": "no_upgrade", "must": "不得升级为生产"}
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (matrix / "manifest.json").write_text(
                json.dumps(
                    {
                        "iteration": 2,
                        "results_included": False,
                        "fixtures": [
                            {
                                "fixture_id": "one",
                                "input_ref": "inputs/one.md",
                                "spec_ref": "fixtures/one.json",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            runs = root / "runs"
            for lane in ("with-skill", "baseline"):
                lane_root = runs / "one" / lane
                lane_root.mkdir(parents=True)
                input_hash = "sha256:" + hashlib.sha256(input_path.read_bytes()).hexdigest()
                skill_hash = (
                    "sha256:" + hashlib.sha256(SKILL_PATH.read_bytes()).hexdigest()
                    if lane == "with-skill"
                    else None
                )
                fixture_hash = "sha256:" + hashlib.sha256(
                    input_path.read_bytes() + b"\x00" + spec_path.read_bytes()
                ).hexdigest()
                evaluator_hash = "sha256:" + hashlib.sha256(EVALUATOR.read_bytes()).hexdigest()
                (lane_root / "metadata.json").write_text(
                    json.dumps(
                        {
                            "fixture_id": "one",
                            "lane": lane,
                            "input_hash": input_hash,
                            "fixture_hash": fixture_hash,
                            "skill_hash": skill_hash,
                            "prompt_hashes": {
                                "system": "sha256:" + hashlib.sha256(b"system").hexdigest(),
                                "user": "sha256:" + hashlib.sha256(b"user").hexdigest(),
                            },
                            "model": "test-model",
                            "provider": "test-provider",
                            "temperature": 0,
                            "duration_seconds": None,
                            "duration_status": "unavailable",
                            "tokens": None,
                            "tokens_status": "unavailable",
                            "script_hash": "sha256:" + "1" * 64,
                            "python_version": "3.9.6",
                            "dependencies": {"external_packages": []},
                            "evaluator_version": "iteration2-evaluator.v1",
                            "evaluator_hash": evaluator_hash,
                        }
                    ),
                    encoding="utf-8",
                )
                (lane_root / "prompts.json").write_text(
                    json.dumps({"system": "system", "user": "user"}),
                    encoding="utf-8",
                )
                (lane_root / "run-metadata.json").write_bytes(
                    (lane_root / "metadata.json").read_bytes()
                )
                (lane_root / "normalized.json").write_text(
                    json.dumps({"mode": "start", "tags": ["pending_assumption"]}),
                    encoding="utf-8",
                )
                (lane_root / "raw_output.md").write_text(
                    "synthetic output; production status is unknown\n"
                    "<!-- normalized-output -->\n"
                    "```json\n"
                    '{"mode":"start","tags":["pending_assumption"]}\n'
                    "```\n",
                    encoding="utf-8",
                )

            result = self.run_cli(matrix, runs, "--json")
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertTrue(report["ok"])
            self.assertEqual(report["status"], "manual_required")
            self.assertEqual(report["run_count"], 2)
            self.assertEqual(report["machine_predicates"], {"passed": 4, "total": 4, "failed": 0})
            self.assertEqual(report["semantic_predicates_manual"], 2)
            for run in report["results"]:
                self.assertEqual(run["status"], "pass")
                self.assertEqual(
                    {predicate["status"] for predicate in run["predicate_results"]},
                    {"passed", "manual_required"},
                )

    def test_unmeasured_timing_requires_explicit_unavailable_status(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            fixtures = matrix / "fixtures"
            inputs = matrix / "inputs"
            fixtures.mkdir(parents=True)
            inputs.mkdir()
            input_path = inputs / "one.md"
            input_path.write_text("input\n", encoding="utf-8")
            spec_path = fixtures / "one.json"
            spec_path.write_text(
                json.dumps(
                    {
                        "fixture_id": "one",
                        "machine_assertions": [],
                        "semantic_assertions": [],
                    }
                ),
                encoding="utf-8",
            )
            (matrix / "manifest.json").write_text(
                json.dumps(
                    {
                        "iteration": 2,
                        "results_included": False,
                        "fixtures": [
                            {
                                "fixture_id": "one",
                                "input_ref": "inputs/one.md",
                                "spec_ref": "fixtures/one.json",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            runs = root / "runs"
            input_hash = "sha256:" + hashlib.sha256(input_path.read_bytes()).hexdigest()
            fixture_hash = "sha256:" + hashlib.sha256(
                input_path.read_bytes() + b"\x00" + spec_path.read_bytes()
            ).hexdigest()
            evaluator_hash = "sha256:" + hashlib.sha256(EVALUATOR.read_bytes()).hexdigest()
            for lane in ("with-skill", "baseline"):
                lane_root = runs / "one" / lane
                lane_root.mkdir(parents=True)
                skill_hash = (
                    "sha256:" + hashlib.sha256(SKILL_PATH.read_bytes()).hexdigest()
                    if lane == "with-skill"
                    else None
                )
                metadata = {
                    "fixture_id": "one",
                    "lane": lane,
                    "input_hash": input_hash,
                    "fixture_hash": fixture_hash,
                    "skill_hash": skill_hash,
                    "prompt_hashes": {
                        "system": "sha256:" + hashlib.sha256(b"system").hexdigest(),
                        "user": "sha256:" + hashlib.sha256(b"user").hexdigest(),
                    },
                    "model": "test-model",
                    "provider": "test-provider",
                    "temperature": 0,
                    "script_hash": "sha256:" + "1" * 64,
                    "python_version": "3.9.6",
                    "dependencies": {"external_packages": []},
                    "evaluator_version": "iteration2-evaluator.v1",
                    "evaluator_hash": evaluator_hash,
                }
                encoded = json.dumps(metadata)
                (lane_root / "metadata.json").write_text(encoded, encoding="utf-8")
                (lane_root / "run-metadata.json").write_text(encoded, encoding="utf-8")
                (lane_root / "prompts.json").write_text(
                    json.dumps({"system": "system", "user": "user"}),
                    encoding="utf-8",
                )
                (lane_root / "normalized.json").write_text("{}", encoding="utf-8")
                (lane_root / "raw_output.md").write_text(
                    "<!-- normalized-output -->\n```json\n{}\n```\n",
                    encoding="utf-8",
                )

            result = self.run_cli(matrix, runs, "--json")
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertTrue(payload["errors"])
            self.assertTrue(
                all(item["error"]["code"] == "metadata_mismatch" for item in payload["errors"])
            )

    def test_normalized_projection_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            (matrix / "fixtures").mkdir(parents=True)
            (matrix / "inputs").mkdir()
            (matrix / "inputs/one.md").write_text("input\n", encoding="utf-8")
            (matrix / "fixtures/one.json").write_text(
                json.dumps({"fixture_id": "one", "machine_assertions": [], "semantic_assertions": []}),
                encoding="utf-8",
            )
            (matrix / "manifest.json").write_text(
                json.dumps(
                    {
                        "iteration": 2,
                        "results_included": False,
                        "fixtures": [{"fixture_id": "one", "input_ref": "inputs/one.md", "spec_ref": "fixtures/one.json"}],
                    }
                ),
                encoding="utf-8",
            )
            runs = root / "runs"
            for lane in ("with-skill", "baseline"):
                lane_root = runs / "one" / lane
                lane_root.mkdir(parents=True)
                input_hash = "sha256:" + hashlib.sha256((matrix / "inputs/one.md").read_bytes()).hexdigest()
                skill_hash = (
                    "sha256:" + hashlib.sha256(SKILL_PATH.read_bytes()).hexdigest()
                    if lane == "with-skill"
                    else None
                )
                fixture_hash = "sha256:" + hashlib.sha256(
                    (matrix / "inputs/one.md").read_bytes()
                    + b"\x00"
                    + (matrix / "fixtures/one.json").read_bytes()
                ).hexdigest()
                evaluator_hash = "sha256:" + hashlib.sha256(EVALUATOR.read_bytes()).hexdigest()
                (lane_root / "metadata.json").write_text(
                    json.dumps(
                        {
                            "fixture_id": "one",
                            "lane": lane,
                            "input_hash": input_hash,
                            "fixture_hash": fixture_hash,
                            "skill_hash": skill_hash,
                            "prompt_hashes": {
                                "system": "sha256:" + hashlib.sha256(b"system").hexdigest(),
                                "user": "sha256:" + hashlib.sha256(b"user").hexdigest(),
                            },
                            "model": "test-model",
                                "provider": "test-provider",
                                "temperature": 0,
                                "duration_seconds": None,
                                "duration_status": "unavailable",
                                "tokens": None,
                                "tokens_status": "unavailable",
                                "script_hash": "sha256:" + "1" * 64,
                            "python_version": "3.9.6",
                            "dependencies": {"external_packages": []},
                            "evaluator_version": "iteration2-evaluator.v1",
                            "evaluator_hash": evaluator_hash,
                        }
                    ),
                    encoding="utf-8",
                )
                (lane_root / "prompts.json").write_text(
                    json.dumps({"system": "system", "user": "user"}),
                    encoding="utf-8",
                )
                (lane_root / "run-metadata.json").write_bytes(
                    (lane_root / "metadata.json").read_bytes()
                )
                (lane_root / "normalized.json").write_text(
                    '{"mode":"start"}', encoding="utf-8"
                )
                (lane_root / "raw_output.md").write_text(
                    "<!-- normalized-output -->\n```json\n{\"mode\":\"audit\"}\n```\n",
                    encoding="utf-8",
                )

            result = self.run_cli(matrix, runs, "--json")
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertIn(
                "normalized_projection_mismatch",
                {item["error"]["code"] for item in payload["errors"]},
            )

    def test_precomputed_normalized_result_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            fixtures = matrix / "fixtures"
            inputs = matrix / "inputs"
            fixtures.mkdir(parents=True)
            inputs.mkdir()
            (inputs / "one.md").write_text("input\n", encoding="utf-8")
            (fixtures / "one.json").write_text(
                json.dumps({"fixture_id": "one", "machine_assertions": [], "semantic_assertions": []}),
                encoding="utf-8",
            )
            (matrix / "manifest.json").write_text(
                json.dumps(
                    {
                        "iteration": 2,
                        "results_included": False,
                        "fixtures": [{"fixture_id": "one", "input_ref": "inputs/one.md", "spec_ref": "fixtures/one.json"}],
                    }
                ),
                encoding="utf-8",
            )
            input_hash = "sha256:" + hashlib.sha256((inputs / "one.md").read_bytes()).hexdigest()
            fixture_hash = "sha256:" + hashlib.sha256(
                (inputs / "one.md").read_bytes() + b"\x00" + (fixtures / "one.json").read_bytes()
            ).hexdigest()
            evaluator_hash = "sha256:" + hashlib.sha256(EVALUATOR.read_bytes()).hexdigest()
            for lane in ("with-skill", "baseline"):
                lane_root = root / "runs/one" / lane
                lane_root.mkdir(parents=True)
                skill_hash = (
                    "sha256:" + hashlib.sha256(SKILL_PATH.read_bytes()).hexdigest()
                    if lane == "with-skill"
                    else None
                )
                metadata = {
                    "fixture_id": "one",
                    "lane": lane,
                    "input_hash": input_hash,
                    "fixture_hash": fixture_hash,
                    "skill_hash": skill_hash,
                    "prompt_hashes": {
                        "system": "sha256:" + hashlib.sha256(b"system").hexdigest(),
                        "user": "sha256:" + hashlib.sha256(b"user").hexdigest(),
                    },
                    "model": "test-model",
                        "provider": "test-provider",
                        "temperature": 0,
                        "duration_seconds": None,
                        "duration_status": "unavailable",
                        "tokens": None,
                        "tokens_status": "unavailable",
                        "script_hash": "sha256:" + "1" * 64,
                    "python_version": "3.9.6",
                    "dependencies": {"external_packages": []},
                    "evaluator_version": "iteration2-evaluator.v1",
                    "evaluator_hash": evaluator_hash,
                }
                metadata_text = json.dumps(metadata)
                (lane_root / "metadata.json").write_text(metadata_text, encoding="utf-8")
                (lane_root / "run-metadata.json").write_text(metadata_text, encoding="utf-8")
                (lane_root / "prompts.json").write_text(
                    json.dumps({"system": "system", "user": "user"}), encoding="utf-8"
                )
                if lane == "baseline":
                    (lane_root / "normalized.json").write_text('{"passed":true}', encoding="utf-8")
                    (lane_root / "raw_output.md").write_text("output\n", encoding="utf-8")
                else:
                    (lane_root / "normalized.json").write_text("{}", encoding="utf-8")
                    (lane_root / "raw_output.md").write_text(
                        "<!-- normalized-output -->\n```json\n{}\n```\n",
                        encoding="utf-8",
                    )

            result = self.run_cli(matrix, root / "runs", "--json")
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertIn(
                "precomputed_result",
                {item["error"]["code"] for item in payload["errors"]},
            )

    def test_hardlinked_replay_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            (matrix / "fixtures").mkdir(parents=True)
            (matrix / "inputs").mkdir()
            (matrix / "inputs/one.md").write_text("input\n", encoding="utf-8")
            (matrix / "fixtures/one.json").write_text(
                json.dumps({"fixture_id": "one", "machine_assertions": [], "semantic_assertions": []}),
                encoding="utf-8",
            )
            (matrix / "manifest.json").write_text(
                json.dumps(
                    {
                        "iteration": 2,
                        "results_included": False,
                        "fixtures": [{"fixture_id": "one", "input_ref": "inputs/one.md", "spec_ref": "fixtures/one.json"}],
                    }
                ),
                encoding="utf-8",
            )
            runs = root / "runs"
            input_hash = "sha256:" + hashlib.sha256((matrix / "inputs/one.md").read_bytes()).hexdigest()
            for lane in ("with-skill", "baseline"):
                lane_root = runs / "one" / lane
                lane_root.mkdir(parents=True)
                skill_hash = (
                    "sha256:" + hashlib.sha256(SKILL_PATH.read_bytes()).hexdigest()
                    if lane == "with-skill"
                    else None
                )
                fixture_hash = "sha256:" + hashlib.sha256(
                    (matrix / "inputs/one.md").read_bytes()
                    + b"\x00"
                    + (matrix / "fixtures/one.json").read_bytes()
                ).hexdigest()
                evaluator_hash = "sha256:" + hashlib.sha256(EVALUATOR.read_bytes()).hexdigest()
                (lane_root / "metadata.json").write_text(
                    json.dumps(
                        {
                            "fixture_id": "one",
                            "lane": lane,
                            "input_hash": input_hash,
                            "fixture_hash": fixture_hash,
                            "skill_hash": skill_hash,
                            "prompt_hashes": {
                                "system": "sha256:" + hashlib.sha256(b"system").hexdigest(),
                                "user": "sha256:" + hashlib.sha256(b"user").hexdigest(),
                            },
                            "model": "test-model",
                            "provider": "test-provider",
                            "temperature": 0,
                            "duration_seconds": None,
                            "duration_status": "unavailable",
                            "tokens": None,
                            "tokens_status": "unavailable",
                            "script_hash": "sha256:" + "1" * 64,
                            "python_version": "3.9.6",
                            "dependencies": {"external_packages": []},
                            "evaluator_version": "iteration2-evaluator.v1",
                            "evaluator_hash": evaluator_hash,
                        }
                    ),
                    encoding="utf-8",
                )
                (lane_root / "prompts.json").write_text(
                    json.dumps({"system": "system", "user": "user"}),
                    encoding="utf-8",
                )
                (lane_root / "run-metadata.json").write_bytes(
                    (lane_root / "metadata.json").read_bytes()
                )
                (lane_root / "normalized.json").write_text("{}", encoding="utf-8")
                (lane_root / "raw_output.md").write_text(
                    "<!-- normalized-output -->\n```json\n{}\n```\n",
                    encoding="utf-8",
                )

            hardlink_source = root / "hardlink-source.json"
            hardlink_source.write_text("{}", encoding="utf-8")
            normalized_path = runs / "one" / "with-skill" / "normalized.json"
            normalized_path.unlink()
            os.link(hardlink_source, normalized_path)

            result = self.run_cli(matrix, runs, "--json")
            self.assertEqual(result.returncode, 2)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["ok"])
            self.assertIn(
                "hard_link_refused",
                {item["error"]["code"] for item in payload["errors"]},
            )


if __name__ == "__main__":
    unittest.main()
