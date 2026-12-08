import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_ROOT / "scripts"
REFERENCES = SKILL_ROOT / "references"

def run_cmd(*args):
    return subprocess.run(
        [sys.executable, *map(str, args)],
        capture_output=True,
        text=True,
    )

class TestPlatformReleaseGates(unittest.TestCase):
    def setUpProject(self, tmpdir, context_tags=None, artifacts=None, current_stage="F14"):
        project_dir = Path(tmpdir) / "test_proj"
        context_tags = context_tags or []
        artifacts = artifacts or []

        # 1. init_project
        cmd = [
            SCRIPTS / "init_project.py",
            project_dir,
            "--name", "Platform Gate Test",
            "--route", "agent",
        ]
        for tag in context_tags:
            cmd.extend(["--context-tag", tag])
        res = run_cmd(*cmd)
        self.assertEqual(res.returncode, 0, res.stderr)

        # 2. update project.json current_stage
        p_json_path = project_dir / "state" / "project.json"
        with open(p_json_path, "r", encoding="utf-8") as f:
            p_data = json.load(f)
        p_data["current_stage"] = current_stage
        p_data["stage_status"] = "in_progress"
        with open(p_json_path, "w", encoding="utf-8") as f:
            json.dump(p_data, f, ensure_ascii=False, indent=2)

        # 3. create source file
        src_path = project_dir / "sources" / "test-source.md"
        src_path.parent.mkdir(parents=True, exist_ok=True)
        src_path.write_text("Source document for test\n", encoding="utf-8")

        # 4. write artifacts
        art_json_path = project_dir / "state" / "artifacts.json"
        with open(art_json_path, "w", encoding="utf-8") as f:
            json.dump(artifacts, f, ensure_ascii=False, indent=2)

        return project_dir

    def make_artifact(self, project_dir, stage_id, art_type, version=1, input_artifacts=None, status="accepted"):
        art_id = f"{stage_id}-{art_type}-v{version}"
        file_path = f"artifacts/{art_id}.md"
        full_path = project_dir / file_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(f"# {art_id}\nContent for {art_type}\n", encoding="utf-8")
        return {
            "artifact_id": art_id,
            "stage_id": stage_id,
            "type": art_type,
            "version": version,
            "title": f"Title for {art_id}",
            "status": status,
            "evidence_tag": "new_validation",
            "path": file_path,
            "source_refs": ["sources/test-source.md"],
            "acceptance": {"result": "accepted"},
            "acceptance_result": "accepted",
            "metric_claim": {},
            "input_artifacts": input_artifacts or []
        }

    def test_missing_gate1_causes_f14_failure(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            project_dir = self.setUpProject(tmpdir, context_tags=["platform_release"], current_stage="F14")

            # Validate F14 without Gate 1 artifact
            res_val = run_cmd(
                SCRIPTS / "validate_stage.py",
                project_dir,
                "F14",
                "--json",
            )
            val_data = json.loads(res_val.stdout)
            self.assertNotEqual(val_data.get("candidate_decision"), "Go")
            missing_str = json.dumps(val_data.get("missing", []))
            self.assertIn("platform_admission_check", missing_str)

    def test_invalidation_from_gate1_propagates_to_gate2(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            project_dir = Path(tmpdir) / "test_proj"
            
            # Setup artifacts for F06S Gate 1 and F14 Gate 2
            gate1_id = "F06S-platform_admission_check-v1"
            gate2_id = "F14-platform_submission_readiness-v1"
            
            # init
            run_cmd(
                SCRIPTS / "init_project.py",
                project_dir,
                "--name", "Platform Invalidate Test",
                "--route", "agent",
                "--context-tag", "platform_release",
            )
            
            # create source
            src_path = project_dir / "sources" / "test-source.md"
            src_path.parent.mkdir(parents=True, exist_ok=True)
            src_path.write_text("Source document\n", encoding="utf-8")
            
            # create files
            (project_dir / f"artifacts/{gate1_id}.md").parent.mkdir(parents=True, exist_ok=True)
            (project_dir / f"artifacts/{gate1_id}.md").write_text("Gate 1 content", encoding="utf-8")
            (project_dir / f"artifacts/{gate2_id}.md").write_text("Gate 2 content", encoding="utf-8")
            
            artifacts = [
                {
                    "artifact_id": gate1_id,
                    "stage_id": "F06S",
                    "type": "platform_admission_check",
                    "version": 1,
                    "title": "Platform Admission Check",
                    "status": "accepted",
                    "evidence_tag": "new_validation",
                    "path": f"artifacts/{gate1_id}.md",
                    "source_refs": ["sources/test-source.md"],
                    "acceptance": {"result": "accepted"},
                    "acceptance_result": "accepted",
                    "metric_claim": {},
                    "input_artifacts": []
                },
                {
                    "artifact_id": gate2_id,
                    "stage_id": "F14",
                    "type": "platform_submission_readiness",
                    "version": 1,
                    "title": "Platform Submission Readiness",
                    "status": "accepted",
                    "evidence_tag": "new_validation",
                    "path": f"artifacts/{gate2_id}.md",
                    "source_refs": ["sources/test-source.md"],
                    "acceptance": {"result": "accepted"},
                    "acceptance_result": "accepted",
                    "metric_claim": {},
                    "input_artifacts": [gate1_id]
                }
            ]
            with open(project_dir / "state" / "artifacts.json", "w", encoding="utf-8") as f:
                json.dump(artifacts, f, ensure_ascii=False, indent=2)
                
            # Run invalidate from Gate 1
            res_inv = run_cmd(
                SCRIPTS / "validate_stage.py",
                project_dir,
                "--invalidate-from", gate1_id,
                "--json"
            )
            self.assertEqual(res_inv.returncode, 0, res_inv.stderr)
            
            # Read artifacts.json and verify Gate 2 is stale
            with open(project_dir / "state" / "artifacts.json", "r", encoding="utf-8") as f:
                updated_artifacts = json.load(f)
            
            gate2_art = next(a for a in updated_artifacts if a["artifact_id"] == gate2_id)
            self.assertEqual(gate2_art["status"], "stale")
            self.assertEqual(gate2_art.get("stale_from"), gate1_id)

if __name__ == "__main__":
    unittest.main()
