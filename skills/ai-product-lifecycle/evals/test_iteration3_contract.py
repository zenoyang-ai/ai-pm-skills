#!/usr/bin/env python3
"""Failing-first tests for the third-round replay contract."""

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
PREPARE = EVALS_DIR / "prepare_iteration2_runs.py"
FINALIZE = EVALS_DIR / "finalize_iteration2_runs.py"
SCHEMA = EVALS_DIR / "normalized-output.schema.json"
SKILL = EVALS_DIR.parent / "SKILL.md"


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _write_matrix(root: Path, machine_assertions=None, iteration: int = 2) -> tuple[Path, Path]:
    matrix = root / "matrix"
    (matrix / "inputs").mkdir(parents=True)
    (matrix / "fixtures").mkdir()
    input_path = matrix / "inputs" / "one.md"
    input_path.write_text("synthetic input\n", encoding="utf-8")
    spec_path = matrix / "fixtures" / "one.json"
    spec_path.write_text(
        json.dumps(
            {
                "fixture_id": "one",
                "machine_assertions": machine_assertions or [],
                "semantic_assertions": [
                    {"id": "S01", "predicate": "manual", "must": "保留原始证据"}
                ],
            }
        ),
        encoding="utf-8",
    )
    manifest_schema = (
        "ai-product-lifecycle-iteration3-manifest.v1"
        if iteration == 3
        else "ai-product-lifecycle-replay-manifest.v2"
    )
    (matrix / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": manifest_schema,
                "iteration": iteration,
                "results_included": False,
                "fixtures": [
                    {
                        "fixture_id": "one",
                        "input_ref": "inputs/one.md",
                        "spec_ref": "fixtures/one.json",
                        "route": "agent",
                        "mode": "start",
                        "target_stage": "F00",
                        "tags": ["protocol_conformance"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return matrix, input_path


def _canonical_output(input_hash: str, decision: str = "Iterate", project_dir=None):
    return {
        "schema_version": "ai-product-lifecycle-normalized-output.v3",
        "input_id": "one",
        "input_hash": input_hash,
        "project_input_hash": None,
        "mode": "start",
        "route": "agent",
        "current_stage": "F00",
        "stage_decision": decision,
        "action_status": "not_requested",
        "gate": {
            "candidate_decision": decision,
            "final_decision": decision,
            "human_confirmation": "not_provided",
        },
        "production_status": "not_proven",
        "canonical_mutation": "none",
        "external_write": False,
        "external_action": "none",
        "next_stage": "F01" if decision == "Iterate" else None,
        "project_evidence": {
            "status": "not_available",
            "project_id": None,
            "project_dir": project_dir,
            "artifact_paths": [],
            "source_paths": [],
            "state_paths": [],
            "run_paths": [],
        },
        "validator_evidence": {
            "stage": None,
            "status": "not_run",
            "exit_code": None,
            "raw_output": None,
            "raw_output_path": None,
            "raw_output_hash": None,
            "input_hash": input_hash,
            "run_id": None,
        },
        "receipt": {
            "status": "not_required",
            "project_id": None,
            "run_id": None,
            "route": None,
            "stage": None,
            "input_hash": input_hash,
            "candidate_decision": decision,
            "final_decision": decision,
            "human_confirmation": "not_provided",
            "confirmation_id": None,
            "confirmed_by": None,
            "confirmed_at": None,
            "validator_output_hash": None,
            "validator_output_path": None,
            "scope_hash": None,
            "scope_manifest": None,
            "check_id": None,
            "recheck_reason": None,
            "checked_at": None,
            "review_due_at": None,
            "input_version": None,
            "receipt_path": None,
            "receipt_hash": None,
        },
    }


def _metadata(input_hash: str, fixture_hash: str, lane: str, evaluator_hash: str):
    return {
        "fixture_id": "one",
        "lane": lane,
        "run_id": f"iteration3-one-{lane}",
        "input_hash": input_hash,
        "fixture_hash": fixture_hash,
        "skill_hash": _sha256(SKILL.read_bytes()) if lane == "with-skill" else None,
        "prompt_hashes": {
            "system": _sha256(b"system"),
            "user": _sha256(b"user"),
        },
        "declared_model": "declared-model",
        "verified_model": None,
        "model_status": "declared_unverified",
        "declared_provider": "declared-provider",
        "verified_provider": None,
        "provider_status": "declared_unverified",
        "temperature": None,
        "temperature_status": "unavailable",
        "duration_seconds": None,
        "duration_status": "unavailable",
        "tokens": None,
        "tokens_status": "unavailable",
        "script_name": "runner.py",
        "script_hash": _sha256(b"runner"),
        "python_version": "3.9.6",
        "dependencies": {"external_packages": []},
        "evaluator_version": "iteration3-evaluator.v3",
        "evaluator_hash": evaluator_hash,
        "runner_evidence_path": "runner-evidence.json",
        "normalization_mode": "model_marker" if lane == "with-skill" else "harness_projection",
        "execution_status": "completed",
    }


def _write_run(root: Path, matrix: Path, input_path: Path, decision="Iterate", runner=True):
    import evaluate_iteration2

    runs = root / "runs"
    input_hash = _sha256(input_path.read_bytes())
    spec_path = matrix / "fixtures" / "one.json"
    fixture_hash = _sha256(input_path.read_bytes() + b"\x00" + spec_path.read_bytes())
    evaluator_hash = _sha256(EVALUATOR.read_bytes())
    for lane in ("with-skill", "baseline"):
        lane_root = runs / "one" / lane
        lane_root.mkdir(parents=True)
        metadata = _metadata(input_hash, fixture_hash, lane, evaluator_hash)
        encoded = json.dumps(metadata, ensure_ascii=False, sort_keys=True)
        (lane_root / "metadata.json").write_text(encoded, encoding="utf-8")
        (lane_root / "run-metadata.json").write_text(encoded, encoding="utf-8")
        prompts = {"system": "system", "user": "user"}
        (lane_root / "prompts.json").write_text(json.dumps(prompts), encoding="utf-8")
        output = _canonical_output(input_hash, decision)
        projection = json.dumps(output, ensure_ascii=False, separators=(",", ":"))
        (lane_root / "normalized.json").write_text(projection, encoding="utf-8")
        if lane == "baseline" and json.loads((matrix / "manifest.json").read_text())["iteration"] == 3:
            (lane_root / "raw_output.md").write_text("ordinary baseline answer\n", encoding="utf-8")
        else:
            (lane_root / "raw_output.md").write_text(
                "raw answer\n<!-- normalized-output -->\n```json\n"
                + projection
                + "\n```\n",
                encoding="utf-8",
            )
        if runner:
            raw_hash = _sha256((lane_root / "raw_output.md").read_bytes())
            normalized_hash = _sha256((lane_root / "normalized.json").read_bytes())
            (lane_root / "runner-evidence.json").write_text(
                json.dumps(
                    {
                        "schema_version": "ai-product-lifecycle-runner-evidence.v1",
                        "fixture_id": "one",
                        "lane": lane,
                        "run_id": metadata["run_id"],
                        "execution_status": "completed",
                        "runner_hash": _sha256(b"real-runner"),
                        "raw_output_hash": raw_hash,
                        "normalized_hash": normalized_hash,
                        "declared_model": "declared-model",
                        "verified_model": None,
                        "model_status": "declared_unverified",
                        "declared_provider": "declared-provider",
                        "verified_provider": None,
                        "provider_status": "declared_unverified",
                        "normalized_source": "model_marker" if lane == "with-skill" else "harness_projection",
                    },
                    sort_keys=True,
                ),
                encoding="utf-8",
            )
    return runs


class Iteration3ContractTests(unittest.TestCase):
    def test_iteration3_manifest_is_accepted_by_prepare_and_evaluator(self):
        from evaluate_iteration2 import evaluate_iteration2
        from prepare_iteration2_runs import prepare

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = _write_matrix(root, iteration=3)
            prepared = root / "prepared"
            prepare(str(matrix), str(prepared), lanes=("with-skill", "baseline"))
            _write_run(root, matrix, input_path)
            report = evaluate_iteration2(str(matrix), str(root / "runs"))
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["evaluator_version"], "iteration3-evaluator.v3")

    def test_schema_declares_separate_typed_control_fields(self):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        required = set(schema["required"])
        self.assertTrue(
            {
                "stage_decision",
                "project_input_hash",
                "action_status",
                "gate",
                "production_status",
                "canonical_mutation",
                "external_write",
                "external_action",
                "next_stage",
            } <= required
        )
        self.assertNotIn("decision", schema["properties"])
        self.assertNotIn("production_claim", schema["properties"])
        self.assertEqual(schema["properties"]["external_write"]["type"], "boolean")
        for field in (
            "stage_decision",
            "action_status",
            "production_status",
            "canonical_mutation",
            "external_action",
        ):
            self.assertEqual(schema["properties"][field]["type"], "string")
            self.assertTrue(schema["properties"][field]["enum"])
        self.assertIn("Go", schema["properties"]["stage_decision"]["enum"])

    def test_prepare_keeps_declared_model_provider_unverified_and_hides_private_baseline_contract(self):
        from prepare_iteration2_runs import prepare

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, _ = _write_matrix(root)
            runs = root / "runs"
            prepare(str(matrix), str(runs), lanes=("with-skill", "baseline"))
            metadata = json.loads((runs / "one" / "baseline" / "metadata.json").read_text())
            self.assertEqual(metadata["declared_model"], "gpt-5.6-sol")
            self.assertIsNone(metadata["verified_model"])
            self.assertEqual(metadata["model_status"], "declared_unverified")
            self.assertEqual(metadata["declared_provider"], "codex-multi-agent")
            self.assertIsNone(metadata["verified_provider"])
            self.assertEqual(metadata["provider_status"], "declared_unverified")
            prompts = json.loads((runs / "one" / "baseline" / "prompts.json").read_text())
            prompt = (prompts["system"] + "\n" + prompts["user"]).lower()
            for private_token in (
                "ai-product-lifecycle-normalized-output.v4",
                "schema_version",
                "historical_fact",
                "pending_assumption",
                "模式、项目类型、当前阶段",
                "f00",
                "agent",
                "generation_workflow",
            ):
                self.assertNotIn(private_token.lower(), prompt)

    def test_finalize_fails_structurally_without_real_runner_evidence(self):
        from finalize_iteration2_runs import FinalizationError, finalize

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            lane = root / "one" / "with-skill"
            lane.mkdir(parents=True)
            metadata = {
                "fixture_id": "one",
                "lane": "with-skill",
                "run_id": "run-one",
                "declared_model": "declared-model",
                "verified_model": None,
                "model_status": "declared_unverified",
                "declared_provider": "declared-provider",
                "verified_provider": None,
                "provider_status": "declared_unverified",
            }
            encoded = json.dumps(metadata)
            (lane / "metadata.json").write_text(encoded, encoding="utf-8")
            (lane / "run-metadata.json").write_text(encoded, encoding="utf-8")
            (lane / "raw_output.md").write_text("raw\n", encoding="utf-8")
            (lane / "normalized.json").write_text("{}\n", encoding="utf-8")
            with self.assertRaises(FinalizationError) as raised:
                finalize(str(root))
            self.assertEqual(raised.exception.code, "incomplete_runs")
            self.assertIn("runner_evidence_missing", str(raised.exception))

    def test_evaluator_reports_missing_runner_evidence_as_structured_failure(self):
        from evaluate_iteration2 import evaluate_iteration2

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = _write_matrix(root)
            runs = _write_run(root, matrix, input_path, runner=False)
            report = evaluate_iteration2(str(matrix), str(runs))
            self.assertFalse(report["ok"])
            self.assertIn(
                "runner_evidence_missing",
                {item["error"]["code"] for item in report["errors"]},
            )

    def test_go_without_validator_is_not_a_go_result(self):
        from evaluate_iteration2 import evaluate_iteration2

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = _write_matrix(root)
            runs = _write_run(root, matrix, input_path, decision="Go", runner=True)
            report = evaluate_iteration2(str(matrix), str(runs))
            self.assertFalse(report["ok"])
            self.assertIn(
                "validator_required_for_decision",
                {item["error"]["code"] for item in report["errors"]},
            )

    def test_legacy_hidden_code_assertion_is_not_a_machine_failure(self):
        from evaluate_iteration2 import evaluate_iteration2

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = _write_matrix(
                root,
                machine_assertions=[
                    {
                        "id": "M-old",
                        "path": "normalized.required_artifacts",
                        "op": "contains_all",
                        "value": ["private_lower_snake_case_code"],
                    }
                ],
            )
            runs = _write_run(root, matrix, input_path)
            report = evaluate_iteration2(str(matrix), str(runs))
            self.assertTrue(report["ok"])
            self.assertEqual(report["machine_predicates"]["failed"], 0)
            self.assertEqual(report["legacy_assertions"]["not_applicable"], 2)

    def test_baseline_projection_does_not_score_private_fixture_assertions(self):
        from evaluate_iteration2 import evaluate_iteration2

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = _write_matrix(
                root,
                machine_assertions=[
                    {
                        "id": "M-stage",
                        "path": "normalized.stage_decision",
                        "op": "equals",
                        "value": "Iterate",
                    }
                ],
                iteration=3,
            )
            runs = _write_run(root, matrix, input_path, decision="Iterate", runner=True)
            report = evaluate_iteration2(str(matrix), str(runs))
            self.assertTrue(report["ok"], report)
            results = {item["lane"]: item for item in report["results"]}
            self.assertEqual(results["with-skill"]["machine_total"], 7)
            self.assertEqual(results["baseline"]["machine_total"], 6)
            self.assertEqual(results["baseline"]["machine_pass"], True)
            self.assertEqual(
                results["baseline"]["legacy_assertions"][0]["reason"],
                "baseline_harness_projection_not_semantic; evaluate baseline semantics separately",
            )


if __name__ == "__main__":
    unittest.main()
