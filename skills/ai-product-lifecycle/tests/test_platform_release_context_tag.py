import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent


class TestPlatformReleaseContextTag(unittest.TestCase):
    def test_platform_release_pipeline_throughput(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            project_dir = Path(tmpdir) / "test_proj"

            # 1. init_project with platform_release context tag
            cmd_init = [
                sys.executable,
                str(SKILL_ROOT / "scripts" / "init_project.py"),
                str(project_dir),
                "--name",
                "Platform Release Test Project",
                "--route",
                "agent",
                "--context-tag",
                "platform_release",
            ]
            res_init = subprocess.run(cmd_init, capture_output=True, text=True)
            self.assertEqual(
                res_init.returncode,
                0,
                f"init_project failed: {res_init.stderr}\n{res_init.stdout}",
            )

            # Check project.json contains platform_release
            project_json_path = project_dir / "state" / "project.json"
            self.assertTrue(project_json_path.exists())
            with open(project_json_path, "r", encoding="utf-8") as f:
                project_data = json.load(f)
            self.assertIn("platform_release", project_data.get("context_tags", []))

            # 2. migrate_project --dry-run
            cmd_migrate = [
                sys.executable,
                str(SKILL_ROOT / "scripts" / "migrate_project.py"),
                str(project_dir),
            ]
            res_migrate = subprocess.run(cmd_migrate, capture_output=True, text=True)
            self.assertEqual(
                res_migrate.returncode,
                0,
                f"migrate_project dry-run failed: {res_migrate.stderr}\n{res_migrate.stdout}",
            )

            # 3. validate_stage F00
            cmd_validate = [
                sys.executable,
                str(SKILL_ROOT / "scripts" / "validate_stage.py"),
                str(project_dir),
                "F00",
                "--json",
            ]
            res_validate = subprocess.run(cmd_validate, capture_output=True, text=True)
            self.assertEqual(
                res_validate.returncode,
                0,
                f"validate_stage F00 failed: {res_validate.stderr}\n{res_validate.stdout}",
            )
            val_data = json.loads(res_validate.stdout)
            self.assertEqual(val_data.get("stage_id"), "F00")


if __name__ == "__main__":
    unittest.main()
