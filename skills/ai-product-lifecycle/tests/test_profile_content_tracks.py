"""Verify assurance-profile content tracks: covered_requirements merge for
personal-local F12, and org_approval_chain conditional artifacts for team."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_ROOT / "scripts"
VALID_CHECKED_AT = "2026-08-17T00:00:00Z"
HUMAN_RECEIPT = {
    "confirmation_id": "human-confirmation-fixture-23",
    "confirmed_by": "human-reviewer-fixture-23",
    "confirmed_at": VALID_CHECKED_AT,
}


def run_script(script_name, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script_name), *map(str, args)],
        capture_output=True,
        text=True,
    )


class ProfileContentTrackTests(unittest.TestCase):
    def install_registry(self, project_dir):
        registry_path = project_dir / "references" / "stage-registry.json"
        registry_path.parent.mkdir(parents=True, exist_ok=True)
        registry_path.write_text(
            (SKILL_ROOT / "references/stage-registry.json").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )

    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def write_project_state(self, project_dir, **overrides):
        state = {
            "schema_version": "1.0.0",
            "project_id": "profile-track-fixture",
            "name": "Profile track fixture",
            "primary_route": "general",
            "route": "general",
            "assurance_profile": "personal-local",
            "current_stage": "F12",
            "stage_status": "in_progress",
            "run_mode": "local_reconstruction",
            "input_version": "input-v1",
            "human_gate_required": True,
            "stage_gates": {},
            "stage_history": {},
        }
        state.update(overrides)
        self.write_json(project_dir / "state/project.json", state)

    def artifact(
        self,
        project_dir,
        stage_id,
        artifact_type,
        *,
        covered_requirements=None,
    ):
        artifact_id = f"{stage_id}-{artifact_type}-v1"
        path = f"artifacts/{artifact_id}.md"
        target = project_dir / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"fixture for {artifact_id}\n", encoding="utf-8")
        source = project_dir / "fixture-source.md"
        source.parent.mkdir(parents=True, exist_ok=True)
        if not source.exists():
            source.write_text("fixture source\n", encoding="utf-8")
        record = {
            "artifact_id": artifact_id,
            "stage_id": stage_id,
            "type": artifact_type,
            "title": artifact_type,
            "path": path,
            "version": 1,
            "status": "accepted",
            "evidence_tag": "new_validation",
            "source_refs": ["fixture-source.md:1"],
            "input_artifacts": [],
            "acceptance": {
                "required": True,
                "result": "accepted",
                "checked_at": VALID_CHECKED_AT,
            },
        }
        if covered_requirements is not None:
            record["covered_requirements"] = covered_requirements
        return record

    def make_f12_project(self, covered_requirements=None):
        project_dir = Path(tempfile.mkdtemp()) / "f12-project"
        project_dir.mkdir(parents=True, exist_ok=True)
        self.install_registry(project_dir)
        artifacts = [
            self.artifact(project_dir, "F12", "delivery_checklist", covered_requirements=covered_requirements),
            self.artifact(project_dir, "F12", "bug_log"),
        ]
        self.write_project_state(project_dir)
        self.write_json(project_dir / "state/artifacts.json", artifacts)
        return project_dir

    def missing_list(self, project_dir, stage_id):
        result = run_script("validate_stage.py", project_dir, stage_id, "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        return payload.get("missing", [])

    def test_personal_local_delivery_checklist_merges_heavy_artifacts(self):
        """A delivery_checklist declaring covered_requirements satisfies the
        five heavy F12 artifacts; bug_log stays independently required."""
        covered = [
            {"stage_id": "F12", "type": "wbs"},
            {"stage_id": "F12", "type": "raci"},
            {"stage_id": "F12", "type": "milestones"},
            {"stage_id": "F12", "type": "risk_register"},
            {"stage_id": "F12", "type": "test_cases"},
        ]
        project_dir = self.make_f12_project(covered_requirements=covered)
        try:
            missing = self.missing_list(project_dir, "F12")
            self.assertNotIn("required:wbs", missing)
            self.assertNotIn("required:raci", missing)
            self.assertNotIn("required:milestones", missing)
            self.assertNotIn("required:risk_register", missing)
            self.assertNotIn("required:test_cases", missing)
            self.assertNotIn("required:delivery_checklist", missing)
            self.assertNotIn("required:bug_log", missing)
        finally:
            import shutil

            shutil.rmtree(str(project_dir))

    def test_personal_local_without_covered_requirement_still_requires_wbs(self):
        """Without covered_requirements, the heavy artifacts stay required."""
        project_dir = self.make_f12_project(covered_requirements=None)
        try:
            missing = self.missing_list(project_dir, "F12")
            self.assertIn("required:wbs", missing)
            self.assertIn("required:test_cases", missing)
            self.assertIn("required:raci", missing)
            # delivery_checklist itself was delivered -> not missing
            self.assertNotIn("required:delivery_checklist", missing)
        finally:
            import shutil

            shutil.rmtree(str(project_dir))

    def test_team_without_tag_does_not_force_m15_artifacts(self):
        """Default team profile, no org_approval_chain tag: F01 requires the
        original artifacts but not project_approval_narrative/budget_request."""
        project_dir = Path(tempfile.mkdtemp()) / "team-project"
        project_dir.mkdir(parents=True, exist_ok=True)
        self.install_registry(project_dir)
        state = {
            "schema_version": "1.0.0",
            "project_id": "team-fixture",
            "name": "Team fixture",
            "primary_route": "general",
            "route": "general",
            "assurance_profile": "team",
            "context_tags": [],
            "current_stage": "F01",
            "stage_status": "in_progress",
            "run_mode": "local_reconstruction",
            "input_version": "input-v1",
            "human_gate_required": True,
            "stage_gates": {},
            "stage_history": {},
        }
        self.write_json(project_dir / "state/project.json", state)
        self.write_json(project_dir / "state/artifacts.json", [])
        try:
            result = run_script("validate_stage.py", project_dir, "F01", "--json")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            missing = json.loads(result.stdout).get("missing", [])
            self.assertNotIn("required:project_approval_narrative", missing)
            self.assertNotIn("required:budget_request", missing)
        finally:
            import shutil

            shutil.rmtree(str(project_dir))

    def test_team_with_tag_forces_m15_artifacts(self):
        """team profile + org_approval_chain tag: F01 forces the two M15
        approval artifacts, and F02 forces decision_chain."""
        project_dir = Path(tempfile.mkdtemp()) / "team-tag-project"
        project_dir.mkdir(parents=True, exist_ok=True)
        self.install_registry(project_dir)
        state = {
            "schema_version": "1.0.0",
            "project_id": "team-tag-fixture",
            "name": "Team tag fixture",
            "primary_route": "general",
            "route": "general",
            "assurance_profile": "team",
            "context_tags": ["org_approval_chain"],
            "current_stage": "F01",
            "stage_status": "in_progress",
            "run_mode": "local_reconstruction",
            "input_version": "input-v1",
            "human_gate_required": True,
            "stage_gates": {},
            "stage_history": {},
        }
        self.write_json(project_dir / "state/project.json", state)
        self.write_json(project_dir / "state/artifacts.json", [])
        try:
            result = run_script("validate_stage.py", project_dir, "F01", "--json")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            missing = json.loads(result.stdout).get("missing", [])
            self.assertIn("required:project_approval_narrative", missing)
            self.assertIn("required:budget_request", missing)

            state["current_stage"] = "F02"
            self.write_json(project_dir / "state/project.json", state)
            result = run_script("validate_stage.py", project_dir, "F02", "--json")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            missing = json.loads(result.stdout).get("missing", [])
            self.assertIn("required:decision_chain", missing)
        finally:
            import shutil

            shutil.rmtree(str(project_dir))

    def test_async_workflow_tag_requires_async_task_contract(self):
        """Async context is an additive F10 contract, not a prose-only hint."""
        project_dir = Path(tempfile.mkdtemp()) / "async-project"
        try:
            result = run_script(
                "init_project.py",
                project_dir,
                "Async fixture",
                "--route",
                "general",
                "--context-tag",
                "async_workflow",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = run_script("draft_full.py", project_dir, "--mode", "skeleton")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            manifest = json.loads((project_dir / payload["manifest"]).read_text(encoding="utf-8"))
            f10 = next(stage for stage in manifest["stages"] if stage["stage_id"] == "F10")
            self.assertIn("async_task_contract", f10["artifact_types"])
        finally:
            import shutil

            shutil.rmtree(str(project_dir))


if __name__ == "__main__":
    unittest.main()
