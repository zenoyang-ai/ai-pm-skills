import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCAN_SCRIPT = SKILL_ROOT / "scripts" / "scan_project.py"


def run_scan(project_dir):
    return subprocess.run(
        [sys.executable, str(SCAN_SCRIPT), str(project_dir), "--json"],
        capture_output=True,
        text=True,
    )


class ScanProjectSecurityRegressionTests(unittest.TestCase):
    def assert_json(self, result):
        self.assertEqual(result.stderr, "", result.stderr)
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"expected JSON stdout: {exc}: {result.stdout!r}")
        self.assertIsInstance(payload, dict, payload)
        return payload

    def assert_scan_success(self, project_dir):
        result = run_scan(project_dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.assert_json(result)

    def unsafe_paths(self, payload):
        return {item["path"] for item in payload["unsafe_files"]}

    def test_file_symlink_is_reported_and_not_scanned(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            outside = Path(temp_dir) / "outside.md"
            outside.write_text("F15\nevidence_tag: production\n", encoding="utf-8")
            (root / "linked.md").symlink_to(outside)

            payload = self.assert_scan_success(root)

            self.assertIn("linked.md", self.unsafe_paths(payload))
            self.assertNotIn("linked.md", payload["files"])
            self.assertNotIn("F15", payload["stages"])
            self.assertNotIn("production", payload["evidence_tags"])

    def test_directory_symlink_is_reported_and_not_traversed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            outside_dir = Path(temp_dir) / "outside-docs"
            outside_dir.mkdir()
            (outside_dir / "hidden.md").write_text("F14\n", encoding="utf-8")
            (root / "linked-docs").symlink_to(outside_dir, target_is_directory=True)

            payload = self.assert_scan_success(root)

            self.assertIn("linked-docs", self.unsafe_paths(payload))
            self.assertNotIn("linked-docs/hidden.md", payload["files"])
            self.assertNotIn("F14", payload["stages"])

    def test_external_hardlink_is_reported_and_not_scanned(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            outside = Path(temp_dir) / "outside.md"
            outside.write_text("F13\nevidence_tag: result_claim\n", encoding="utf-8")
            os.link(outside, root / "hardlinked.md")

            payload = self.assert_scan_success(root)

            self.assertIn("hardlinked.md", self.unsafe_paths(payload))
            self.assertNotIn("hardlinked.md", payload["files"])
            self.assertNotIn("F13", payload["stages"])
            self.assertNotIn("result_claim", payload["evidence_tags"])

    def test_symlinked_state_directory_is_not_used_for_stage_inference(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            outside_state = Path(temp_dir) / "outside-state"
            outside_state.mkdir()
            (outside_state / "project.json").write_text(
                json.dumps({"current_stage": "F15"}), encoding="utf-8"
            )
            (root / "state").symlink_to(outside_state, target_is_directory=True)

            payload = self.assert_scan_success(root)

            inference = payload["stage_inference"]
            self.assertIsNone(inference["current_stage"])
            self.assertEqual(
                inference["current_stage_source"],
                "unknown_without_canonical_state",
            )
            self.assertIn(
                {"path": "state/project.json", "reason": "symlink"},
                payload["unsafe_files"],
            )

    def test_symlinked_state_file_is_not_used_for_stage_inference(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            outside = Path(temp_dir) / "outside-project.json"
            outside.write_text(json.dumps({"current_stage": "F15"}), encoding="utf-8")
            (root / "state" / "project.json").symlink_to(outside)

            payload = self.assert_scan_success(root)

            self.assertIsNone(payload["stage_inference"]["current_stage"])
            self.assertIn(
                {"path": "state/project.json", "reason": "symlink"},
                payload["unsafe_files"],
            )

    def test_symlinked_project_registry_is_not_read(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            outside_registry = Path(temp_dir) / "stage-registry.json"
            outside_registry.write_text(
                json.dumps({"stages": [{"id": "F15", "required_artifacts": []}]}),
                encoding="utf-8",
            )
            (root / "references").symlink_to(
                outside_registry.parent, target_is_directory=True
            )

            payload = self.assert_scan_success(root)

            self.assertNotEqual(payload["stage_inference"]["evidence"][0]["stage_id"], "F15")
            self.assertIn(
                {"path": "references/stage-registry.json", "reason": "symlink"},
                payload["unsafe_files"],
            )

    def test_symlinked_artifact_path_is_not_verified(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "artifacts").mkdir()
            outside = Path(temp_dir) / "outside.md"
            outside.write_text("# external artifact\n", encoding="utf-8")
            linked = root / "artifacts" / "F00-fact-ledger-v1.md"
            linked.symlink_to(outside)
            record = {
                "artifact_id": "F00-fact-ledger-v1",
                "stage_id": "F00",
                "type": "fact_ledger",
                "title": "fact ledger",
                "path": "artifacts/F00-fact-ledger-v1.md",
                "version": 1,
                "status": "accepted",
                "evidence_tag": "reconstruction",
                "source_refs": ["outside.md:1"],
                "acceptance": {"result": "accepted"},
            }
            (root / "state" / "artifacts.json").write_text(
                json.dumps([record]), encoding="utf-8"
            )

            payload = self.assert_scan_success(root)

            self.assertNotIn(
                record["artifact_id"],
                {item["artifact_id"] for item in payload["verified_artifacts"]},
            )
            self.assertIn(
                {"path": "artifacts/F00-fact-ledger-v1.md", "reason": "symlink"},
                payload["unsafe_files"],
            )

    def test_fifo_is_reported_without_being_opened(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            os.mkfifo(root / "pipe.md")

            payload = self.assert_scan_success(root)

            self.assertIn("pipe.md", self.unsafe_paths(payload))
            self.assertNotIn("pipe.md", payload["files"])

    def test_root_symlink_is_rejected_as_structured_json_without_traceback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            real_root = Path(temp_dir) / "real-project"
            real_root.mkdir()
            root_link = Path(temp_dir) / "project-link"
            root_link.symlink_to(real_root, target_is_directory=True)

            result = run_scan(root_link)

            self.assertNotEqual(result.returncode, 0)
            payload = self.assert_json(result)
            self.assertIsInstance(payload.get("error"), str, payload)
            self.assertIn("symbolic", payload["error"].lower())
            self.assertNotIn("traceback", json.dumps(payload).lower())

    def test_normal_markdown_scan_is_unchanged(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "docs").mkdir(parents=True)
            (root / "docs" / "overview.md").write_text(
                "F02\nartifact_type: prd\nevidence_tag: reconstruction\n",
                encoding="utf-8",
            )

            payload = self.assert_scan_success(root)

            self.assertEqual(payload["files"], ["docs/overview.md"])
            self.assertEqual(payload["stages"], ["F02"])
            self.assertEqual(payload["evidence_tags"], ["reconstruction"])
            self.assertIn("prd", payload["artifact_types"])
            self.assertEqual(payload["unsafe_files"], [])
            self.assertEqual(payload["summary"]["document_count"], 1)

    def test_keyword_hits_are_candidates_not_verified_stage_evidence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            (root / "notes.md").write_text(
                "这份复盘提到 PRD、架构和原型，但没有正式产物登记。\n",
                encoding="utf-8",
            )

            payload = self.assert_scan_success(root)
            inference = payload["stage_inference"]

            self.assertEqual(payload["verified_artifacts"], [])
            self.assertIn("prd", payload["artifact_candidates"])
            self.assertEqual(inference["current_stage"], None)
            self.assertEqual(
                inference["current_stage_source"],
                "unknown_without_canonical_state",
            )
            self.assertIsNone(inference["latest_supported_stage"])
            self.assertIsNotNone(inference["latest_candidate_stage"])
            self.assertTrue(
                any(item["status"] == "candidate" for item in inference["evidence"])
            )

    def test_unknown_canonical_stage_is_not_reported_as_current_stage(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "state" / "project.json").write_text(
                json.dumps({"current_stage": "F99"}), encoding="utf-8"
            )

            payload = self.assert_scan_success(root)
            inference = payload["stage_inference"]

            self.assertIsNone(inference["current_stage"])
            self.assertEqual(inference["current_stage_source"], "invalid_canonical_state")
            self.assertEqual(inference["invalid_current_stage"], "F99")
            self.assertEqual(inference["repair_entry_stage"], "F00")

    def test_tied_route_signals_remain_a_candidate_not_a_resolved_route(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            (root / "agent.md").write_text("agent tool contract\n", encoding="utf-8")
            (root / "rag.md").write_text("retrieval embedding\n", encoding="utf-8")

            payload = self.assert_scan_success(root)
            inference = payload["stage_inference"]

            self.assertEqual(inference["confidence"], "medium")
            self.assertFalse(inference["route_resolved"])
            self.assertEqual(inference["route_resolution"], "candidate")

    def test_valid_canonical_route_overrides_ambiguous_document_signals(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "state" / "project.json").write_text(
                json.dumps({"route": "rag"}), encoding="utf-8"
            )
            (root / "agent.md").write_text("agent tool contract\n", encoding="utf-8")
            (root / "rag.md").write_text("retrieval embedding\n", encoding="utf-8")

            payload = self.assert_scan_success(root)
            inference = payload["stage_inference"]

            self.assertEqual(inference["route"], "rag")
            self.assertTrue(inference["route_resolved"])
            self.assertEqual(inference["route_source"], "canonical_state")

    def test_resolved_rag_route_includes_route_specific_stage_requirements(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "artifacts").mkdir()
            (root / "state" / "project.json").write_text(
                json.dumps({"route": "rag"}), encoding="utf-8"
            )
            source = root / "artifacts" / "source.md"
            source.write_text("# source\n", encoding="utf-8")
            records = []
            for artifact_type in (
                "intent_slot_design",
                "prompt_spec",
                "tool_contract",
                "permission_spec",
                "state_machine",
                "exception_fallback",
            ):
                relative = f"artifacts/F10-{artifact_type}-v1.md"
                content = f"# {artifact_type}\n"
                (root / relative).write_text(content, encoding="utf-8")
                records.append(
                    {
                        "artifact_id": f"F10-{artifact_type}-v1",
                        "stage_id": "F10",
                        "type": artifact_type,
                        "title": artifact_type,
                        "path": relative,
                        "version": 1,
                        "status": "accepted",
                        "evidence_tag": "reconstruction",
                        "source_refs": ["artifacts/source.md:1"],
                        "input_artifacts": [],
                        "content_hash": f"sha256:{hashlib.sha256(content.encode()).hexdigest()}",
                        "acceptance": {"result": "accepted"},
                    }
                )
            (root / "state" / "artifacts.json").write_text(
                json.dumps(records), encoding="utf-8"
            )

            payload = self.assert_scan_success(root)

            inference = payload["stage_inference"]
            self.assertEqual(inference["route"], "rag")
            self.assertTrue(inference["route_resolved"])
            f10 = next(item for item in inference["evidence"] if item["stage_id"] == "F10")
            self.assertEqual(f10["status"], "partial")
            self.assertEqual(
                f10["missing_artifacts"],
                [{"type": "retrieval_spec", "name": "retrieval_spec"}],
            )

    def test_accepted_artifact_records_are_the_only_verified_stage_evidence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "artifacts").mkdir()
            (root / "artifacts" / "source.md").write_text(
                "# source\n", encoding="utf-8"
            )
            records = []
            for artifact_type in ("fact_ledger", "evidence_map", "timeline", "role_boundary"):
                relative = f"artifacts/F00-{artifact_type}-v1.md"
                content = f"# {artifact_type}\nartifact_type: {artifact_type}\n"
                (root / relative).write_text(content, encoding="utf-8")
                records.append(
                    {
                        "artifact_id": f"F00-{artifact_type}-v1",
                        "stage_id": "F00",
                        "type": artifact_type,
                        "title": artifact_type,
                        "path": relative,
                        "version": 1,
                        "status": "accepted",
                        "evidence_tag": "reconstruction",
                        "source_refs": ["artifacts/source.md:1"],
                        "input_artifacts": [],
                        "content_hash": f"sha256:{hashlib.sha256(content.encode()).hexdigest()}",
                        "acceptance": {"result": "accepted"},
                    }
                )
            (root / "state" / "artifacts.json").write_text(
                json.dumps(records), encoding="utf-8"
            )

            payload = self.assert_scan_success(root)
            inference = payload["stage_inference"]
            self.assertEqual(
                set(payload["verified_artifact_types"]),
                {"fact_ledger", "evidence_map", "timeline", "role_boundary"},
            )
            f00 = next(item for item in inference["evidence"] if item["stage_id"] == "F00")
            self.assertEqual(f00["status"], "complete")
            self.assertEqual(inference["latest_supported_stage"], "F00")

    def test_cyclic_canonical_artifact_dependencies_are_not_verified(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "artifacts").mkdir()
            source = root / "artifacts" / "source.md"
            source.write_text("# source\n", encoding="utf-8")
            records = []
            for artifact_type in ("fact_ledger", "evidence_map", "timeline", "role_boundary"):
                relative = f"artifacts/F00-{artifact_type}-v1.md"
                content = f"# {artifact_type}\n"
                (root / relative).write_text(content, encoding="utf-8")
                records.append(
                    {
                        "artifact_id": f"F00-{artifact_type}-v1",
                        "stage_id": "F00",
                        "type": artifact_type,
                        "title": artifact_type,
                        "path": relative,
                        "version": 1,
                        "status": "accepted",
                        "evidence_tag": "reconstruction",
                        "source_refs": ["artifacts/source.md:1"],
                        "input_artifacts": [],
                        "content_hash": f"sha256:{hashlib.sha256(content.encode()).hexdigest()}",
                        "acceptance": {"result": "accepted"},
                    }
                )
            records[0]["input_artifacts"] = [records[0]["artifact_id"]]
            (root / "state" / "artifacts.json").write_text(
                json.dumps(records), encoding="utf-8"
            )

            payload = self.assert_scan_success(root)
            self.assertNotIn(records[0]["artifact_id"], {
                item["artifact_id"] for item in payload["verified_artifacts"]
            })
            self.assertTrue(
                any(item["reason"] == "cyclic_dependency" for item in payload["invalid_artifacts"])
            )

    def test_non_string_canonical_dependency_is_invalid_without_traceback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "artifacts").mkdir()
            source = root / "artifacts" / "source.md"
            source.write_text("# source\n", encoding="utf-8")
            records = []
            for artifact_type in ("fact_ledger", "evidence_map", "timeline", "role_boundary"):
                relative = f"artifacts/F00-{artifact_type}-v1.md"
                content = f"# {artifact_type}\n"
                (root / relative).write_text(content, encoding="utf-8")
                records.append(
                    {
                        "artifact_id": f"F00-{artifact_type}-v1",
                        "stage_id": "F00",
                        "type": artifact_type,
                        "title": artifact_type,
                        "path": relative,
                        "version": 1,
                        "status": "accepted",
                        "evidence_tag": "reconstruction",
                        "source_refs": ["artifacts/source.md:1"],
                        "input_artifacts": [],
                        "content_hash": f"sha256:{hashlib.sha256(content.encode()).hexdigest()}",
                        "acceptance": {"result": "accepted"},
                    }
                )
            records[0]["input_artifacts"] = [123]
            (root / "state" / "artifacts.json").write_text(
                json.dumps(records), encoding="utf-8"
            )

            payload = self.assert_scan_success(root)
            self.assertNotIn(
                records[0]["artifact_id"],
                {item["artifact_id"] for item in payload["verified_artifacts"]},
            )
            self.assertTrue(
                any(item["reason"] == "invalid_input_artifacts" for item in payload["invalid_artifacts"])
            )

    def test_latest_supported_stage_cannot_skip_an_earlier_missing_stage(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "references").mkdir()
            (root / "artifacts").mkdir()
            (root / "references" / "stage-registry.json").write_text(
                json.dumps(
                    {
                        "stages": [
                            {"id": "F00", "required_artifacts": [{"type": "facts"}]},
                            {"id": "F01", "required_artifacts": [{"type": "prd"}]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            artifact_path = root / "artifacts" / "F01-prd-v1.md"
            artifact_path.write_text("# prd\n", encoding="utf-8")
            (root / "state" / "artifacts.json").write_text(
                json.dumps(
                    [
                        {
                            "artifact_id": "F01-prd-v1",
                            "stage_id": "F01",
                            "type": "prd",
                            "path": "artifacts/F01-prd-v1.md",
                            "status": "accepted",
                            "acceptance": {"result": "accepted"},
                        }
                    ]
                ),
                encoding="utf-8",
            )

            payload = self.assert_scan_success(root)
            inference = payload["stage_inference"]

            self.assertEqual(inference["earliest_unresolved_stage"], "F00")
            self.assertIsNone(inference["latest_supported_stage"])
            self.assertEqual(inference["latest_candidate_stage"], "F01")

    def test_incomplete_accepted_metadata_is_not_verified_stage_evidence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "artifacts").mkdir()
            records = []
            for artifact_type in ("fact_ledger", "evidence_map", "timeline", "role_boundary"):
                relative = f"artifacts/F00-{artifact_type}-v1.md"
                (root / relative).write_text(f"# {artifact_type}\n", encoding="utf-8")
                records.append(
                    {
                        "stage_id": "F00",
                        "type": artifact_type,
                        "path": relative,
                        "status": "accepted",
                        "acceptance": {"result": "accepted"},
                    }
                )
            (root / "state" / "artifacts.json").write_text(
                json.dumps(records), encoding="utf-8"
            )

            payload = self.assert_scan_success(root)

            self.assertEqual(payload["verified_artifacts"], [])
            self.assertGreater(payload["summary"]["invalid_artifact_count"], 0)
            f00 = next(item for item in payload["stage_inference"]["evidence"] if item["stage_id"] == "F00")
            self.assertNotEqual(f00["status"], "complete")

    def test_newer_stale_record_blocks_older_accepted_record(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            (root / "state").mkdir(parents=True)
            (root / "artifacts").mkdir()
            source = root / "artifacts" / "source.md"
            source.write_text("# source\n", encoding="utf-8")
            relative = "artifacts/F00-fact-ledger-v1.md"
            content = "# fact ledger\n"
            (root / relative).write_text(content, encoding="utf-8")
            old_record = {
                "artifact_id": "F00-fact-ledger-v1",
                "stage_id": "F00",
                "type": "fact_ledger",
                "title": "事实台账",
                "path": relative,
                "version": 1,
                "status": "accepted",
                "evidence_tag": "reconstruction",
                "source_refs": ["artifacts/source.md:1"],
                "input_artifacts": [],
                "content_hash": f"sha256:{hashlib.sha256(content.encode()).hexdigest()}",
                "acceptance": {"result": "accepted"},
            }
            newer_stale = {
                "artifact_id": "F00-fact-ledger-v2",
                "stage_id": "F00",
                "type": "fact_ledger",
                "version": 2,
                "status": "stale",
            }
            (root / "state" / "artifacts.json").write_text(
                json.dumps([old_record, newer_stale]), encoding="utf-8"
            )

            payload = self.assert_scan_success(root)

            self.assertEqual(payload["verified_artifacts"], [])
            f00 = next(item for item in payload["stage_inference"]["evidence"] if item["stage_id"] == "F00")
            self.assertNotEqual(f00["status"], "complete")


if __name__ == "__main__":
    unittest.main()
