import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"


def run_script(name, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *map(str, args)],
        capture_output=True,
        text=True,
    )


class RepairContractTests(unittest.TestCase):
    def json_ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_material_normalization_tracks_local_and_external_without_fetching(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            (root / "inputs").mkdir()
            (root / "inputs" / "brief.md").write_text(
                "# F00\n evidence_tag: reconstruction\n", encoding="utf-8"
            )
            self.json_ok(run_script("init_project.py", root, "Materials", "--route", "agent"))
            payload = self.json_ok(
                run_script(
                    "normalize_materials.py",
                    root,
                    "--source",
                    "inputs/brief.md",
                    "--source",
                    "codex://threads/example",
                    "--force",
                    "--json",
                )
            )
            self.assertEqual(payload["summary"]["extracted_count"], 1)
            self.assertEqual(payload["summary"]["external_unverified_count"], 1)
            manifest = json.loads((root / "state/source-manifest.json").read_text())
            self.assertEqual(manifest["schema_version"], "ai-product-lifecycle-source-manifest.v1")
            self.assertEqual(len(manifest["sources"]), 2)
            local = next(item for item in manifest["sources"] if item["origin_type"] == "local_file")
            self.assertTrue((root / local["normalized_path"]).is_file())
            external = next(item for item in manifest["sources"] if item["origin_type"] == "external_uri")
            self.assertIsNone(external["normalized_path"])

            scanned = self.json_ok(run_script("scan_project.py", root, "--json"))
            self.assertEqual(scanned["source_manifest"]["status"], "valid")
            self.assertIn(local["normalized_path"], scanned["files"])

    def test_material_normalization_rejects_source_symlink(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            (root / "outside.md").write_text("F00", encoding="utf-8")
            (root / "link.md").symlink_to(root / "outside.md")
            self.json_ok(run_script("init_project.py", root, "Materials", "--route", "general"))
            result = run_script(
                "normalize_materials.py", root, "--source", "link.md", "--json"
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("symbolic link", result.stdout.lower())

    def test_material_normalization_handles_external_source_as_first_input(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            self.json_ok(run_script("init_project.py", root, "External", "--route", "general"))
            payload = self.json_ok(
                run_script(
                    "normalize_materials.py",
                    root,
                    "--source",
                    "codex://threads/only-external",
                    "--json",
                )
            )
            self.assertEqual(payload["summary"]["source_count"], 1)
            self.assertEqual(payload["summary"]["external_unverified_count"], 1)
            manifest = json.loads((root / "state/source-manifest.json").read_text())
            self.assertEqual(manifest["sources"][0]["original_locator"], "codex://threads/only-external")
            self.assertEqual(manifest["sources"][0]["extraction_status"], "external_unverified")

    def test_material_normalization_handles_external_before_local_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            root.mkdir()
            (root / "brief.md").write_text("# F00\n", encoding="utf-8")
            self.json_ok(run_script("init_project.py", root, "Mixed order", "--route", "general"))
            payload = self.json_ok(
                run_script(
                    "normalize_materials.py",
                    root,
                    "--source",
                    "codex://threads/first",
                    "--source",
                    "brief.md",
                    "--json",
                )
            )
            self.assertEqual(payload["summary"]["source_count"], 2)
            self.assertEqual(payload["summary"]["extracted_count"], 1)
            self.assertEqual(payload["summary"]["external_unverified_count"], 1)
            manifest = json.loads((root / "state/source-manifest.json").read_text())
            external = next(item for item in manifest["sources"] if item["origin_type"] == "external_uri")
            local = next(item for item in manifest["sources"] if item["origin_type"] == "local_file")
            self.assertEqual(external["original_locator"], "codex://threads/first")
            self.assertTrue((root / local["normalized_path"]).is_file())

    def test_runtime_examples_use_python3(self):
        runtime_docs = [
            SKILL_ROOT / "SKILL.md",
            SKILL_ROOT / "references" / "artifact-contract.md",
            SKILL_ROOT / "references" / "specialist-artifact-contract.md",
        ]
        for path in runtime_docs:
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(?m)(?<!python3)\bpython\s+<")

    def test_init_draft_and_scan_preserve_overlay_contract(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            self.json_ok(
                run_script(
                    "init_project.py",
                    root,
                    "Mixed",
                    "--route",
                    "agent",
                    "--overlay",
                    "retrieval",
                    "--overlay",
                    "agent_actions",
                    "--assurance-profile",
                    "team",
                )
            )
            draft = self.json_ok(run_script("draft_full.py", root, "--mode", "skeleton"))
            manifest = json.loads((root / draft["manifest"]).read_text())
            self.assertEqual(manifest["capability_overlays"], ["agent_actions", "retrieval"])
            types = {item for stage in manifest["stages"] for item in stage["artifact_types"]}
            self.assertTrue({"retrieval_spec", "agent_execution_contract"} <= types)
            text = (root / "drafts/F10-stage-dossier-v1.md").read_text()
            self.assertIn("capability_overlays: agent_actions,retrieval", text)
            scan = self.json_ok(run_script("scan_project.py", root, "--json"))
            inference = scan["stage_inference"]
            self.assertEqual(inference["capability_overlay_resolution"], "canonical_state")
            self.assertEqual(inference["capability_overlays"], ["agent_actions", "retrieval"])

    def _write_minimal_registry(self, root):
        registry = {
            "schema_version": "1.1.0",
            "artifact_statuses": ["accepted", "not_applicable", "draft", "stale", "rejected", "archived"],
            "evidence_tags": ["reconstruction", "pending_assumption", "historical_fact", "new_validation", "result_claim"],
            "runtime_modes": ["local_reconstruction"],
            "stage_statuses": ["in_progress", "passed"],
            "assurance_profiles": {
                "personal-local": {"allow_not_applicable": True},
                "team": {"allow_not_applicable": True},
                "regulated": {"allow_not_applicable": False},
            },
            "route_overrides": {},
            "capability_overlays": {},
            "stages": [
                {
                    "id": "F00",
                    "sequence": 0,
                    "required_inputs": [],
                    "required_artifacts": [{"type": "foo"}],
                    "gate": [],
                    "depends_on": [],
                }
            ],
        }
        (root / "references").mkdir(parents=True)
        (root / "state").mkdir(parents=True)
        (root / "references/stage-registry.json").write_text(
            json.dumps(registry), encoding="utf-8"
        )
        source = root / "source.md"
        artifact = root / "artifacts/foo.md"
        artifact.parent.mkdir()
        source.write_text("source", encoding="utf-8")
        artifact.write_text("foo", encoding="utf-8")
        state = {
            "project_id": "na-fixture",
            "name": "NA fixture",
            "current_stage": "F00",
            "stage_status": "in_progress",
            "route": "agent",
            "primary_route": "agent",
            "assurance_profile": "team",
            "capability_overlays": [],
            "run_mode": "local_reconstruction",
            "input_version": "input-v1",
            "human_gate_required": True,
            "stage_gates": {},
            "stage_history": {},
        }
        (root / "state/project.json").write_text(json.dumps(state), encoding="utf-8")
        record = {
            "artifact_id": "foo-na-v1",
            "stage_id": "F00",
            "type": "foo",
            "title": "foo",
            "path": "artifacts/foo.md",
            "version": 1,
            "status": "not_applicable",
            "evidence_tag": "reconstruction",
            "source_refs": ["source.md"],
            "input_artifacts": [],
            "acceptance": {"result": "accepted"},
            "content_hash": "sha256:" + hashlib.sha256(b"foo").hexdigest(),
            "not_applicable": {
                "reason": "not part of this project",
                "confirmed_by": "reviewer",
                "confirmation_id": "receipt-1",
                "impact": "no impact on this gate",
                "reopen_when": "scope changes",
                "blocking": False,
            },
        }
        (root / "state/artifacts.json").write_text(json.dumps([record]), encoding="utf-8")
        (root / "state/runs.jsonl").write_text("", encoding="utf-8")

    def test_not_applicable_requires_receipt_and_profile_policy(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            self._write_minimal_registry(root)
            result = self.json_ok(run_script("validate_stage.py", root, "F00", "--json"))
            self.assertEqual(result["candidate_decision"], "Go")
            self.assertEqual(result["decision"], "Iterate")
            self.assertTrue(any("human_confirmation" in item for item in result["missing"]))
            state_path = root / "state/project.json"
            state = json.loads(state_path.read_text())
            state["assurance_profile"] = "regulated"
            state_path.write_text(json.dumps(state), encoding="utf-8")
            result = self.json_ok(run_script("validate_stage.py", root, "F00", "--json"))
            self.assertEqual(result["candidate_decision"], "Iterate")
            self.assertTrue(any("not_applicable" in item for item in result["missing"]))

    def test_merged_artifact_must_declare_stage_and_type_coverage(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            self._write_minimal_registry(root)
            artifacts_path = root / "state/artifacts.json"
            record = json.loads(artifacts_path.read_text())[0]
            record.update(
                {
                    "artifact_id": "bundle-v1",
                    "type": "merged_bundle",
                    "status": "accepted",
                    "not_applicable": None,
                    "covered_requirements": [{"stage_id": "F00", "type": "foo"}],
                }
            )
            artifacts_path.write_text(json.dumps([record]), encoding="utf-8")
            result = self.json_ok(run_script("validate_stage.py", root, "F00", "--json"))
            self.assertEqual(result["candidate_decision"], "Go")
            record["covered_requirements"] = []
            artifacts_path.write_text(json.dumps([record]), encoding="utf-8")
            result = self.json_ok(run_script("validate_stage.py", root, "F00", "--json"))
            self.assertEqual(result["candidate_decision"], "Iterate")
            self.assertTrue(any("foo" in item for item in result["missing"]))

    def test_migration_dry_run_then_apply_keeps_snapshot(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "project"
            self.json_ok(run_script("init_project.py", root, "Legacy", "--route", "agent"))
            state_path = root / "state/project.json"
            state = json.loads(state_path.read_text())
            for field in ("primary_route", "capability_overlays", "assurance_profile", "source_manifest"):
                state.pop(field, None)
            state["schema_version"] = "1.0.0"
            state_path.write_text(json.dumps(state), encoding="utf-8")
            dry = self.json_ok(run_script("migrate_project.py", root, "--json"))
            self.assertTrue(dry["dry_run"])
            self.assertTrue(dry["changed"])
            self.assertIsNone(dry["snapshot_path"])
            applied = self.json_ok(run_script("migrate_project.py", root, "--apply", "--json"))
            self.assertFalse(applied["dry_run"])
            self.assertTrue((root / applied["snapshot_path"]).is_file())
            self.assertTrue((root / applied["report_path"]).is_file())
            migrated = json.loads(state_path.read_text())
            self.assertEqual(migrated["primary_route"], "agent")
            self.assertEqual(migrated["capability_overlays"], [])
            self.assertEqual(migrated["assurance_profile"], "team")
            self.assertEqual(migrated["schema_version"], "1.1.0")


if __name__ == "__main__":
    unittest.main()
