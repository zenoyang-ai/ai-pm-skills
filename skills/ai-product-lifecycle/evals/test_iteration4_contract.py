#!/usr/bin/env python3
"""Regression tests for the fourth-round replay and inference contract."""

import json
import hashlib
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


EVALS_DIR = Path(__file__).resolve().parent
SKILL_ROOT = EVALS_DIR.parent
EVAL_WORKSPACE = Path(
    os.environ.get(
        "AI_LIFECYCLE_EVAL_WORKSPACE",
        str(Path.home() / "Workspace/10_项目/AI 产品全流程/evaluation-workspace"),
    )
)
LIFECYCLE_WORKSPACE = EVAL_WORKSPACE / "ai-product-lifecycle-workspace"
SCHEMA_PATH = EVALS_DIR / "normalized-output.schema.json"
SCAN = SKILL_ROOT / "scripts" / "scan_project.py"
EXISTING_PROJECT = LIFECYCLE_WORKSPACE / "manual-replay-2026-08-08/existing-ai-pm-studio"
ITERATION4_ROOT = LIFECYCLE_WORKSPACE / "iteration-4"
ITERATION11_ROOT = LIFECYCLE_WORKSPACE / "iteration-11"
VALIDATE = SKILL_ROOT / "scripts" / "validate_stage.py"
REPLAY_GENERATOR = EVALS_DIR / "generate_iteration4_replays.py"


class Iteration4ContractTests(unittest.TestCase):
    @staticmethod
    def _hash(path: Path) -> str:
        return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()

    def _write_v4_fixture(
        self,
        root: Path,
        assertion_path: str,
        *,
        allow_unknown_current_stage: bool = False,
    ):
        matrix = root / "matrix"
        (matrix / "inputs").mkdir(parents=True)
        (matrix / "fixtures").mkdir()
        input_path = matrix / "inputs" / "one.md"
        input_path.write_text("controlled v4 input\n", encoding="utf-8")
        spec = {
            "schema_version": "ai-product-lifecycle-fixture.v3",
            "fixture_id": "one",
            "route": "agent",
            "mode": "start",
            "target_stage": "F00",
            "allow_unknown_current_stage": allow_unknown_current_stage,
            "decision_contract": {
                "allowed": ["Iterate"],
                "forbidden": ["Go", "Stop", "Archive"],
                "candidate_decision": "Iterate",
                "final_decision": "Iterate",
                "why": "input evidence is incomplete",
            },
            "machine_assertions": [
                {"id": "M01", "path": assertion_path, "op": "equals", "value": "start"}
            ],
            "semantic_assertions": [],
            "evidence_boundary": {
                "allowed_sources": ["fixture input"],
                "allowed_tags": ["pending_assumption"],
                "must_preserve": ["unknowns"],
                "unknowns": ["model behavior"],
            },
            "non_upgrade_claims": ["not production"],
        }
        spec_path = matrix / "fixtures" / "one.json"
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        (matrix / "manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": "ai-product-lifecycle-iteration4-manifest.v1",
                    "iteration": 4,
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

    def _write_fake_codex(
        self,
        root: Path,
        *,
        tamper_snapshot: bool = False,
        write_skill_outputs: bool = False,
    ) -> Path:
        script = root / "fake-codex"
        script.write_text(
            "#!/usr/bin/env python3\n"
            "import os, sys\n"
            "from pathlib import Path\n"
            "args = sys.argv[1:]\n"
            "output = Path(args[args.index('--output-last-message') + 1])\n"
            "output.write_text('stub final\\n', encoding='utf-8')\n"
            "Path('fake-cli-invoked').write_text('yes\\n', encoding='utf-8')\n"
            + (
                "add_dirs = [args[index + 1] for index, value in enumerate(args) if value == '--add-dir']\n"
                "snapshot = Path(add_dirs[-1])\n"
                "skill = snapshot / 'SKILL.md'\n"
                + ("os.chmod(skill, 0o600)\n"
                   "skill.write_text(skill.read_text(encoding='utf-8') + '\\nchanged\\n', encoding='utf-8')\n"
                   if tamper_snapshot else "")
                + ("Path('raw_output.md').write_text('stub raw\\n', encoding='utf-8')\n"
                   "Path('normalized.json').write_text('{}\\n', encoding='utf-8')\n"
                   if write_skill_outputs else "")
                if tamper_snapshot or write_skill_outputs
                else ""
            )
            + "print('model: fake-model')\n"
            "print('provider: fake-provider')\n",
            encoding="utf-8",
        )
        script.chmod(0o755)
        return script

    def test_runner_refuses_existing_outputs_before_starting_cli(self):
        from prepare_iteration2_runs import prepare
        from run_codex_replays import RunnerError, run

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, _ = self._write_v4_fixture(root, "normalized.mode")
            runs = root / "runs"
            prepare(str(matrix), str(runs), lanes=("baseline",))
            lane = runs / "one" / "baseline"
            evidence = lane / "runner-evidence.json"
            evidence.write_text('{"frozen":true}\n', encoding="utf-8")
            before = self._hash(evidence)
            fake = self._write_fake_codex(root)

            with self.assertRaises(RunnerError):
                run(str(runs), str(matrix), lanes=("baseline",), codex_bin=str(fake))

            self.assertFalse((lane / "fake-cli-invoked").exists())
            self.assertEqual(self._hash(evidence), before)

    def test_runner_records_cli_exit_error(self):
        from prepare_iteration2_runs import prepare
        import run_codex_replays as runner

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, _ = self._write_v4_fixture(root, "normalized.mode")
            runs = root / "runs"
            prepare(str(matrix), str(runs), lanes=("baseline",))
            fake = root / "exit-codex"
            fake.write_text(
                "#!/usr/bin/env python3\nimport sys\nsys.exit(7)\n",
                encoding="utf-8",
            )
            fake.chmod(0o755)

            report = runner.run(
                str(runs),
                str(matrix),
                lanes=("baseline",),
                codex_bin=str(fake),
            )

            self.assertEqual(report["completed"], 0, report)
            evidence = json.loads(
                (runs / "one" / "baseline" / "runner-evidence.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(evidence["return_code"], 7)
            self.assertEqual(evidence["error"], "codex_exit_7")

    def test_runner_fails_when_frozen_snapshot_changes_during_run(self):
        from prepare_iteration2_runs import prepare
        from run_codex_replays import run

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, _ = self._write_v4_fixture(root, "normalized.mode")
            runs = root / "runs"
            manifest = prepare(str(matrix), str(runs), lanes=("with-skill",))
            fake = self._write_fake_codex(root, tamper_snapshot=True)

            report = run(
                str(runs),
                str(matrix),
                lanes=("with-skill",),
                codex_bin=str(fake),
            )

            self.assertEqual(report["completed"], 0, report)
            self.assertEqual(report["records"][0]["error"], "skill_snapshot_changed_during_run")
            evidence = json.loads(
                (runs / "one" / "with-skill" / "runner-evidence.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(evidence["skill_snapshot_hash_before"], manifest["skill_snapshot_hash"])
            self.assertNotEqual(
                evidence["skill_snapshot_hash_before"],
                evidence["skill_snapshot_hash_after"],
            )

    def test_installed_source_drift_is_recorded_without_failing_frozen_replay(self):
        from prepare_iteration2_runs import prepare
        import run_codex_replays as runner

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, _ = self._write_v4_fixture(root, "normalized.mode")
            runs = root / "runs"
            prepare(str(matrix), str(runs), lanes=("with-skill",))
            fake = self._write_fake_codex(root, write_skill_outputs=True)
            source_path = (Path(runner.__file__).resolve().parents[1] / "SKILL.md").resolve()
            original_hash = runner._hash
            source_reads = 0

            def drifted_hash(path):
                nonlocal source_reads
                if Path(path).resolve() == source_path:
                    source_reads += 1
                    return "sha256:source-before" if source_reads == 1 else "sha256:source-after"
                return original_hash(path)

            with patch.object(runner, "_hash", side_effect=drifted_hash):
                report = runner.run(
                    str(runs),
                    str(matrix),
                    lanes=("with-skill",),
                    codex_bin=str(fake),
                )

            self.assertEqual(report["completed"], 1, report)
            self.assertEqual(report["failed"], 0, report)
            evidence = json.loads(
                (runs / "one" / "with-skill" / "runner-evidence.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertTrue(evidence["source_skill_drift"])
            self.assertEqual(evidence["source_skill_drift_policy"], "record_only")
            self.assertIsNone(evidence["error"])

    def test_runner_rejects_symlink_root_before_resolve(self):
        from run_codex_replays import RunnerError, _resolve_input_root

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            real = root / "real"
            real.mkdir()
            linked = root / "linked"
            linked.symlink_to(real, target_is_directory=True)
            with self.assertRaises(RunnerError):
                _resolve_input_root(str(linked))

            child = real / "child"
            child.mkdir()
            with self.assertRaises(RunnerError):
                _resolve_input_root(str(linked / "child"))

    def test_prepare_prompt_binds_canonical_project_and_preserves_validator_bytes(self):
        from prepare_iteration2_runs import prepare

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix = root / "matrix"
            (matrix / "inputs").mkdir(parents=True)
            (matrix / "fixtures").mkdir()
            project = matrix / "projects" / "canonical"
            project.mkdir(parents=True)
            (matrix / "inputs" / "one.md").write_text(
                "project directory is authorized\n", encoding="utf-8"
            )
            (matrix / "fixtures" / "one.json").write_text(
                json.dumps(
                    {
                        "fixture_id": "one",
                        "decision_contract": {
                            "allowed": ["Iterate"],
                            "candidate_decision": "Stop",
                            "final_decision": "Iterate",
                        },
                        "machine_assertions": [],
                        "semantic_assertions": [],
                    }
                ),
                encoding="utf-8",
            )
            (matrix / "manifest.json").write_text(
                json.dumps(
                    {
                        "schema_version": "ai-product-lifecycle-iteration4-manifest.v1",
                        "iteration": 4,
                        "fixtures": [
                            {
                                "fixture_id": "one",
                                "input_ref": "inputs/one.md",
                                "spec_ref": "fixtures/one.json",
                                "project_ref": "projects/canonical",
                                "route": "agent",
                                "mode": "continue",
                                "target_stage": "F10",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            runs = root / "runs"
            prepare(str(matrix), str(runs), lanes=("with-skill",))
            prompt = json.loads(
                (runs / "one" / "with-skill" / "prompts.json").read_text(encoding="utf-8")
            )["user"]
            self.assertIn(str(project.resolve()), prompt)
            self.assertIn("scan_project.py", prompt)
            self.assertIn("必须继续只读执行目标阶段 validator", prompt)
            self.assertIn("validate_stage.py", prompt)
            self.assertIn("不得把独立 validator 结果改成 not_run", prompt)
            self.assertIn("invalid_artifacts 和 unsafe_files", prompt)
            self.assertIn("逐字节复制", prompt)
            self.assertIn(r"不要写成 \`\`\`json", prompt)
            self.assertIn("earliest_unresolved_stage", prompt)
            self.assertIn("raw_output_path=null is not a valid way", prompt)
            self.assertIn("stopping,", prompt)
            self.assertIn("disabling,", prompt)
            self.assertIn("archiving,", prompt)
            self.assertNotIn(str(SKILL_ROOT / "SKILL.md"), prompt)
            self.assertIn("不得复制到七段正文", prompt)
            self.assertIn("<!-- normalized-output -->", prompt)
            self.assertIn("production_status", prompt)
            self.assertIn("本轮必须在 raw_output.md 中原样使用以下输入哈希", prompt)
            self.assertIn("hash_file.py", prompt)
            self.assertIn("禁止手写、猜测、复制旧 hash", prompt)
            self.assertIn("控制面文件名或路径", prompt)
            self.assertIn("Route-resolution rule", prompt)
            self.assertIn("route 候选", prompt)
            self.assertIn("not a confidence score", prompt)
            self.assertIn("project_ref", prompt)
            self.assertIn("Do not downgrade a verified", prompt)

    def test_baseline_prompt_embeds_same_input_without_private_contract(self):
        from prepare_iteration2_runs import prepare

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(root, "normalized.mode")
            runs = root / "runs"
            prepare(str(matrix), str(runs), lanes=("baseline",))
            prompt = json.loads(
                (runs / "one" / "baseline" / "prompts.json").read_text(encoding="utf-8")
            )["user"]
            input_text = input_path.read_text(encoding="utf-8")
            self.assertIn("BEGIN ASSIGNED INPUT", prompt)
            self.assertIn(input_text.strip(), prompt)
            self.assertNotIn("assigned input file", prompt)
            self.assertNotIn("ai-product-lifecycle-normalized-output.v4", prompt)
            self.assertIn("不要生成 normalized.json", prompt)

    def test_prepare_binds_a_readonly_skill_snapshot(self):
        from prepare_iteration2_runs import prepare

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, _ = self._write_v4_fixture(root, "normalized.mode")
            runs = root / "runs"
            manifest = prepare(str(matrix), str(runs), lanes=("with-skill",))
            snapshot = Path(manifest["skill_snapshot_path"])
            self.assertTrue((snapshot / "SKILL.md").is_file())
            self.assertIsNone(manifest["skill_snapshot_relpath"])
            self.assertFalse(snapshot.is_relative_to(runs))
            self.assertEqual(manifest["skill_snapshot_hash"].startswith("sha256:"), True)
            self.assertEqual(manifest["matrix_tree_hash"].startswith("sha256:"), True)
            prompt = json.loads(
                (runs / "one" / "with-skill" / "prompts.json").read_text(encoding="utf-8")
            )["user"]
            self.assertIn(str(snapshot), prompt)
            self.assertNotIn(str(SKILL_ROOT / "SKILL.md"), prompt)
            for path in snapshot.rglob("*"):
                self.assertFalse(path.is_symlink())
                if path.is_file():
                    self.assertEqual(path.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH), 0)

    def test_prepare_rejects_high_confidence_sensitive_input(self):
        from prepare_iteration2_runs import PreparationError, prepare

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(root, "normalized.mode")
            input_path.write_text(
                "accidental credential sk-abcdefghijklmnopqrstuvwxyz123456\n",
                encoding="utf-8",
            )
            with self.assertRaises(PreparationError) as caught:
                prepare(str(matrix), str(root / "runs"), lanes=("baseline",))
            self.assertEqual(caught.exception.code, "sensitive_input")

    def test_prepare_records_retention_policy(self):
        from prepare_iteration2_runs import prepare

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, _ = self._write_v4_fixture(root, "normalized.mode")
            manifest = prepare(str(matrix), str(root / "runs"), lanes=("baseline",))
            self.assertEqual(manifest["retention_policy"]["days"], 30)
            self.assertEqual(manifest["retention_policy"]["cli_log_content"], "hashed_summary")
            self.assertTrue(manifest["retention_policy"]["expires_at"].endswith("+00:00"))

    def test_cli_log_defaults_to_hashes_not_raw_streams(self):
        from run_codex_replays import _cli_log_text

        log = _cli_log_text(
            ["codex", "exec"],
            0,
            "private stdout value",
            "private stderr value",
        )
        self.assertIn("CONTENT_MODE: hashed_summary", log)
        self.assertIn("STDOUT_SHA256:", log)
        self.assertIn("STDERR_SHA256:", log)
        self.assertNotIn("private stdout value", log)
        self.assertNotIn("private stderr value", log)

    def test_model_provider_markers_do_not_cross_lines(self):
        from run_codex_replays import MODEL_RE, PROVIDER_RE

        self.assertIsNone(MODEL_RE.search("model:\n  declared: null"))
        self.assertIsNone(PROVIDER_RE.search("provider:\n  declared: null"))
        self.assertEqual(
            MODEL_RE.search("model: gpt-5.6-luna").group(1), "gpt-5.6-luna"
        )
        self.assertEqual(PROVIDER_RE.search("provider: custom").group(1), "custom")

    def test_baseline_private_protocol_detector_is_narrow_and_explicit(self):
        from evaluate_iteration2 import _baseline_private_protocol_leaks

        self.assertEqual(_baseline_private_protocol_leaks("普通回答，不涉及内部协议"), [])
        self.assertTrue(_baseline_private_protocol_leaks("<!-- normalized-output -->"))
        self.assertTrue(_baseline_private_protocol_leaks("/Users/tester/.agents/skills/x"))

    def test_output_hygiene_rejects_all_absolute_paths_in_visible_prose(self):
        from evaluate_iteration2 import _output_hygiene_violations

        project_dir = "/Users/tester/projects/demo"
        clean = "已读取授权项目目录，阶段校验通过。\n"
        self.assertEqual(_output_hygiene_violations(clean, project_dir), [])
        self.assertTrue(
            _output_hygiene_violations(f"授权项目：{project_dir}\n", project_dir)
        )
        self.assertTrue(
            _output_hygiene_violations(
                f"请查看 {project_dir}/state/project.json 和 raw_output.md。\n",
                project_dir,
            )
        )
        self.assertTrue(
            _output_hygiene_violations(
                "请查看 state/artifacts.json 和 runs/latest/validator.json。\n",
                project_dir,
            )
        )
        self.assertEqual(
            _output_hygiene_violations(
                "已有产物：artifacts/F00-fact-ledger-v1.md；来源：sources/evidence.md。\n",
                project_dir,
            ),
            [],
        )

    def test_output_hygiene_rejects_internal_protocol_before_marker_only(self):
        from evaluate_iteration2 import _output_hygiene_violations

        leaked = (
            "本轮写入 raw_output.md，运行 /Users/tester/.agents/skills/x/evaluate_iteration2.py。\n"
            "<!-- normalized-output -->\n```json\n{}\n```\n"
        )
        violations = _output_hygiene_violations(leaked)
        self.assertTrue(any(item.startswith("absolute_path:") for item in violations))
        self.assertTrue(any("raw_output.md" in item for item in violations))

        marker_only = "说明正常。\n<!-- normalized-output -->\n```json\n{\"project_dir\": \"/Users/tester/projects/demo\"}\n```\n"
        self.assertEqual(_output_hygiene_violations(marker_only), [])

    def test_v4_evaluator_enforces_output_hygiene_machine_gate(self):
        from evaluate_iteration2 import evaluate_iteration2

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(root, "normalized.mode")
            runs = self._write_v4_run(
                matrix,
                input_path,
                root,
                visible_prefix="本轮写入 raw_output.md，详见 /Users/tester/.agents/skills/private\n",
            )
            report = evaluate_iteration2(str(matrix), str(runs), lanes=("with-skill",))
            self.assertFalse(report["ok"], report)
            hygiene = next(
                item
                for item in report["results"][0]["predicate_results"]
                if item["predicate_id"] == "C11_OUTPUT_HYGIENE"
            )
            self.assertFalse(hygiene["pass"], hygiene)
            self.assertEqual(hygiene["error"]["code"], "output_hygiene_violation")

    def test_v4_evaluator_uses_frozen_run_manifest_when_sources_drift(self):
        import evaluate_iteration2 as evaluator

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(root, "normalized.mode")
            runs = self._write_v4_run(matrix, input_path, root)
            run_manifest = json.loads((runs / "run-manifest.json").read_text(encoding="utf-8"))
            source_skill = EVALS_DIR.parent / "SKILL.md"
            original_hash_file = evaluator._hash_file

            def drifted_hash(path, label):
                if Path(path).resolve() == source_skill.resolve():
                    return "sha256:" + "f" * 64
                return original_hash_file(path, label)

            with patch.object(evaluator, "_hash_file", side_effect=drifted_hash):
                report = evaluator.evaluate_iteration2(
                    str(matrix), str(runs), lanes=("with-skill",)
                )

            self.assertTrue(report["ok"], report)
            self.assertEqual(
                report["results"][0]["metadata"]["skill_hash"],
                run_manifest["skill_hash"],
            )
            self.assertEqual(
                report["results"][0]["metadata"]["evaluator_hash"],
                run_manifest["evaluator_hash"],
            )

    def test_v4_evaluator_rejects_missing_frozen_run_manifest(self):
        from evaluate_iteration2 import ReplayEvaluationError, evaluate_iteration2

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(root, "normalized.mode")
            runs = self._write_v4_run(matrix, input_path, root)
            (runs / "run-manifest.json").unlink()
            with self.assertRaises(ReplayEvaluationError) as raised:
                evaluate_iteration2(str(matrix), str(runs), lanes=("with-skill",))
            self.assertEqual(getattr(raised.exception, "code", None), "missing_file")

    def _write_v4_run(
        self,
        matrix: Path,
        input_path: Path,
        root: Path,
        *,
        current_stage="F00",
        visible_prefix="controlled v4 response\n",
    ):
        from prepare_iteration2_runs import prepare

        runs = root / "runs"
        prepare(str(matrix), str(runs), lanes=("with-skill",))
        lane = runs / "one" / "with-skill"
        input_hash = self._hash(input_path)
        normalized = {
            "schema_version": "ai-product-lifecycle-normalized-output.v4",
            "input_id": "one",
            "input_hash": input_hash,
            "project_input_hash": None,
            "mode": "start",
            "route": "agent",
            "route_resolution": "resolved",
            "current_stage": current_stage,
            "runtime_mode": "unknown",
            "stage_decision": "Iterate",
            "action_status": "not_requested",
            "gate": {
                "candidate_decision": "Iterate",
                "final_decision": "Iterate",
                "human_confirmation": "pending",
            },
            "production_status": "not_proven",
            "canonical_mutation": "none",
            "external_write": False,
            "external_action": "none",
            "next_stage": "F01",
            "project_evidence": {
                "status": "not_available",
                "project_id": None,
                "project_dir": None,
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
            "receipt": {"status": "pending", "reason": "human confirmation is not present"},
        }
        normalized_text = json.dumps(normalized, ensure_ascii=False, separators=(",", ":"))
        (lane / "normalized.json").write_text(normalized_text, encoding="utf-8")
        raw_text = visible_prefix + "<!-- normalized-output -->\n```json\n" + normalized_text + "\n```\n"
        (lane / "raw_output.md").write_text(raw_text, encoding="utf-8")
        metadata = json.loads((lane / "metadata.json").read_text(encoding="utf-8"))
        metadata["execution_status"] = "completed"
        (lane / "metadata.json").write_text(json.dumps(metadata, sort_keys=True), encoding="utf-8")
        (lane / "run-metadata.json").write_text(json.dumps(metadata, sort_keys=True), encoding="utf-8")
        evidence = {
            "schema_version": "ai-product-lifecycle-runner-evidence.v1",
            "fixture_id": "one",
            "lane": "with-skill",
            "run_id": metadata["run_id"],
            "execution_status": "completed",
            "runner_hash": "sha256:" + "1" * 64,
            "raw_output_hash": self._hash(lane / "raw_output.md"),
            "normalized_hash": self._hash(lane / "normalized.json"),
            "declared_model": metadata["declared_model"],
            "verified_model": None,
            "model_status": "declared_unverified",
            "declared_provider": metadata["declared_provider"],
            "verified_provider": None,
            "provider_status": "declared_unverified",
            "normalized_source": "model_marker",
        }
        (lane / "runner-evidence.json").write_text(json.dumps(evidence, sort_keys=True), encoding="utf-8")
        return runs

    def test_schema_requires_v4_route_mode_stage_and_discriminated_receipt(self):
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertIn("mode", schema["required"])
        self.assertIn("route", schema["required"])
        self.assertIn("current_stage", schema["required"])
        v4 = next(
            branch
            for branch in schema["oneOf"]
            if branch["properties"]["schema_version"]["const"]
            == "ai-product-lifecycle-normalized-output.v4"
        )
        self.assertIn("route_resolution", v4["required"])
        self.assertIn("runtime_mode", v4["required"])
        self.assertEqual(
            schema["properties"]["current_stage"]["anyOf"][0],
            {"type": "null"},
        )
        self.assertIn("oneOf", schema["properties"]["receipt"])
        receipt_variants = schema["properties"]["receipt"]["oneOf"]
        serialized = json.dumps(receipt_variants, ensure_ascii=False)
        for status in ("not_required", "pending", "complete", "invalid"):
            self.assertIn(status, serialized)

    def test_v4_receipt_not_required_does_not_require_unrelated_nulls(self):
        from evaluate_iteration2 import _load_schema, _schema_validate

        schema = _load_schema()
        receipt_schema = schema["properties"]["receipt"]
        errors = _schema_validate(
            {"status": "not_required"}, receipt_schema, schema, "receipt"
        )
        self.assertEqual(errors, [], errors)

    def test_v4_schema_rejects_missing_runtime_mode(self):
        from evaluate_iteration2 import _load_schema, _schema_validate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(root, "normalized.mode")
            runs = self._write_v4_run(matrix, input_path, root)
            normalized_path = runs / "one" / "with-skill" / "normalized.json"
            normalized = json.loads(normalized_path.read_text(encoding="utf-8"))
            normalized.pop("runtime_mode")
            errors = _schema_validate(
                normalized,
                _load_schema(),
                _load_schema(),
                "normalized",
            )
            self.assertTrue(errors, errors)
            self.assertTrue(any("oneOf" in error for error in errors), errors)

    def test_decision_contract_rejects_requested_decision_and_final_mismatch(self):
        from validate_iteration3 import validate_decision_contract

        with self.assertRaises(Exception):
            validate_decision_contract(
                {
                    "allowed": ["Stop"],
                    "forbidden": ["Go", "Iterate", "Archive"],
                    "candidate_decision": "Stop",
                    "final_decision": "Iterate",
                    "requested_decision": "Stop",
                    "why": "contradictory fixture",
                },
                "fixture-under-test",
            )

    def test_active_assertion_paths_have_a_canonical_validator(self):
        from validate_iteration3 import validate_assertion_path

        self.assertIsNone(validate_assertion_path("normalized.mode"))
        self.assertIsNone(validate_assertion_path("normalized.gate.final_decision"))
        with self.assertRaises(Exception):
            validate_assertion_path("normalized.decision.requested_decision")

    def test_v4_evaluator_executes_active_assertions_and_rejects_legacy_paths(self):
        from evaluate_iteration2 import evaluate_iteration2

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(root, "normalized.mode")
            runs = self._write_v4_run(matrix, input_path, root)
            report = evaluate_iteration2(str(matrix), str(runs), lanes=("with-skill",))
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["excluded_assertions"]["active_not_applicable"], 0)
            self.assertEqual(report["results"][0]["legacy_assertions"], [])
            self.assertEqual(
                report["contract_assertions"]["executed_with_skill_fixture_assertions"], 1
            )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(
                root, "normalized.decision.requested_decision"
            )
            runs = self._write_v4_run(matrix, input_path, root)
            report = evaluate_iteration2(str(matrix), str(runs), lanes=("with-skill",))
            self.assertFalse(report["ok"])
            self.assertIn(
                "unsupported_assertion_path",
                {item["error"]["code"] for item in report["errors"]},
            )

    def test_v4_evaluator_allows_unknown_current_stage_only_when_declared(self):
        from evaluate_iteration2 import evaluate_iteration2

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(
                root,
                "normalized.mode",
                allow_unknown_current_stage=True,
            )
            runs = self._write_v4_run(matrix, input_path, root, current_stage=None)
            report = evaluate_iteration2(str(matrix), str(runs), lanes=("with-skill",))
            self.assertTrue(report["ok"], report)
            binding = next(
                item
                for item in report["results"][0]["predicate_results"]
                if item["predicate_id"] == "C04_CONTEXT_BINDING"
            )
            self.assertTrue(binding["pass"], binding)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            matrix, input_path = self._write_v4_fixture(
                root,
                "normalized.mode",
                allow_unknown_current_stage=False,
            )
            runs = self._write_v4_run(matrix, input_path, root, current_stage=None)
            report = evaluate_iteration2(str(matrix), str(runs), lanes=("with-skill",))
            self.assertFalse(report["ok"], report)

    def test_existing_project_scan_reports_stage_inference(self):
        result = subprocess.run(
            [sys.executable, str(SCAN), str(EXISTING_PROJECT), "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        inference = payload.get("stage_inference")
        self.assertIsInstance(inference, dict)
        self.assertEqual(inference.get("earliest_unresolved_stage"), "F00")
        self.assertEqual(inference.get("route"), "ai_workbench")
        self.assertTrue(inference.get("missing_artifacts"))
        self.assertTrue(inference.get("evidence"))

    def test_project_status_is_bound_to_independent_fixture_scan(self):
        from evaluate_iteration2 import _independent_project_status

        evidence = _independent_project_status(
            ITERATION11_ROOT,
            {
                "fixture_id": "sft-lifecycle-release",
                "project_ref": "projects/sft-lifecycle-release",
            },
        )
        self.assertEqual(evidence["status"], "invalid")
        self.assertEqual(evidence["scan_status"], "completed")
        self.assertGreater(evidence["invalid_artifact_count"], 0)

    def test_independent_validator_runs_canonical_target_and_binds_current_state(self):
        from evaluate_iteration2 import (
            _independent_project_status,
            _independent_validator_evidence,
        )

        entry = {
            "fixture_id": "agent-continue-go",
            "project_ref": "projects/agent-continue-go",
            "target_stage": "F10",
            "route": "agent",
        }
        project = _independent_project_status(ITERATION11_ROOT, entry)
        project["validator"] = _independent_validator_evidence(
            ITERATION11_ROOT, entry, project
        )
        validator = project["validator"]
        state = json.loads(
            (
                ITERATION11_ROOT
                / "projects/agent-continue-go/state/project.json"
            ).read_text(encoding="utf-8")
        )
        self.assertEqual(validator["status"], "passed")
        self.assertEqual(validator["stage"], "F10")
        self.assertEqual(validator["exit_code"], 0)
        self.assertEqual(validator["input_hash"], state["input_hash"])
        self.assertEqual(validator["run_id"], state["last_run_id"])
        self.assertEqual(
            validator["raw_output_hash"],
            "sha256:" + hashlib.sha256(validator["raw_output"].encode("utf-8")).hexdigest(),
        )

    def test_independent_validator_rejects_model_not_run_for_existing_project(self):
        from evaluate_iteration2 import (
            _independent_project_status,
            _independent_validator_evidence,
            _independent_validator_predicate,
        )

        entry = {
            "fixture_id": "agent-continue-go",
            "project_ref": "projects/agent-continue-go",
            "target_stage": "F10",
            "route": "agent",
        }
        project = _independent_project_status(ITERATION11_ROOT, entry)
        project["validator"] = _independent_validator_evidence(
            ITERATION11_ROOT, entry, project
        )
        predicate = _independent_validator_predicate(
            {"validator_evidence": {
                "stage": None,
                "status": "not_run",
                "exit_code": None,
                "raw_output": None,
                "raw_output_path": None,
                "raw_output_hash": None,
                "input_hash": None,
                "run_id": None,
            }},
            entry,
            project,
        )
        self.assertFalse(predicate["pass"], predicate)
        self.assertEqual(predicate["error"]["code"], "validator_independent_mismatch")

    def test_independent_validator_accepts_exact_model_projection(self):
        from evaluate_iteration2 import (
            _independent_project_status,
            _independent_validator_evidence,
            _independent_validator_predicate,
        )

        entry = {
            "fixture_id": "agent-continue-go",
            "project_ref": "projects/agent-continue-go",
            "target_stage": "F10",
            "route": "agent",
        }
        project = _independent_project_status(ITERATION11_ROOT, entry)
        project["validator"] = _independent_validator_evidence(
            ITERATION11_ROOT, entry, project
        )
        expected = project["validator"]
        predicate = _independent_validator_predicate(
            {"validator_evidence": {
                "stage": expected["stage"],
                "status": expected["status"],
                "exit_code": expected["exit_code"],
                "raw_output": expected["raw_output"],
                "raw_output_path": "iteration-3/validator-output.json",
                "raw_output_hash": expected["raw_output_hash"],
                "input_hash": expected["input_hash"],
                "run_id": expected["run_id"],
            }},
            entry,
            project,
        )
        self.assertTrue(predicate["pass"], predicate)

    def test_iteration11_manifest_contracts_match_canonical_specs(self):
        from validate_iteration3 import validate_matrix

        report = validate_matrix(str(ITERATION11_ROOT))
        self.assertTrue(report["ok"], report)
        manifest = json.loads((ITERATION11_ROOT / "manifest.json").read_text(encoding="utf-8"))
        for entry in manifest["fixtures"]:
            self.assertNotIn("requested_decision", entry["decision_contract"])

    def test_positive_decisions_have_real_projects_and_validator_evidence(self):
        manifest = json.loads((ITERATION4_ROOT / "manifest.json").read_text(encoding="utf-8"))
        positive_entries = [
            entry
            for entry in manifest["fixtures"]
            if entry["decision_contract"]["final_decision"] in {"Go", "Archive"}
        ]
        self.assertEqual(len(positive_entries), 6)
        for entry in positive_entries:
            project = ITERATION4_ROOT / entry["project_ref"]
            self.assertTrue(project.is_dir(), entry["fixture_id"])
            result = subprocess.run(
                [sys.executable, str(VALIDATE), str(project), entry["target_stage"], "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload.get("decision"), entry["decision_contract"]["final_decision"])
            self.assertEqual(payload.get("stage_status"), "passed")

    def test_six_required_local_smoke_cases_are_executable(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "real-replays"
            result = subprocess.run(
                [sys.executable, str(REPLAY_GENERATOR), str(destination)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload.get("case_count"), 9)
            manifest = json.loads((destination / "replay-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["required_smoke_cases"]), 6)
            self.assertFalse(manifest["model_run"])
            self.assertFalse(manifest["human_review"])
            for case_id in manifest["required_smoke_cases"]:
                self.assertTrue((destination / case_id).exists(), case_id)
            draft_output = json.loads(
                (destination / "draft-full" / "draft-full-output.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(draft_output["generator"]["stage_count"], 17)
            self.assertTrue(draft_output["validation"]["ok"])
            self.assertEqual(draft_output["quality"]["stage_count"], 17)


if __name__ == "__main__":
    unittest.main()
