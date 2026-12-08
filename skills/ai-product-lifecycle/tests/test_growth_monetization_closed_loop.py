import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_ROOT / "scripts"

def run_cmd(*args):
    return subprocess.run(
        [sys.executable, *map(str, args)],
        capture_output=True,
        text=True,
    )

class TestGrowthMonetizationClosedLoop(unittest.TestCase):
    def test_team_growth_overlay_requires_monetization_readiness_and_review(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            project_dir = Path(tmpdir) / "test_growth"

            # Init with team profile + growth overlay
            res_init = run_cmd(
                SCRIPTS / "init_project.py",
                project_dir,
                "--name", "Growth Test Project",
                "--route", "general",
                "--overlay", "growth",
                "--assurance-profile", "team"
            )
            self.assertEqual(res_init.returncode, 0, res_init.stderr)

            # Check F14 validation missing includes monetization_readiness
            p_json = project_dir / "state" / "project.json"
            with open(p_json, "r", encoding="utf-8") as f:
                p_data = json.load(f)
            p_data["current_stage"] = "F14"
            with open(p_json, "w", encoding="utf-8") as f:
                json.dump(p_data, f, indent=2)

            res_f14 = run_cmd(SCRIPTS / "validate_stage.py", project_dir, "F14", "--json")
            val_f14 = json.loads(res_f14.stdout)
            self.assertIn("monetization_readiness", val_f14.get("required_artifacts", []))

            # Check F15 validation missing includes monetization_review
            with open(p_json, "r", encoding="utf-8") as f:
                p_data = json.load(f)
            p_data["current_stage"] = "F15"
            with open(p_json, "w", encoding="utf-8") as f:
                json.dump(p_data, f, indent=2)

            res_f15 = run_cmd(SCRIPTS / "validate_stage.py", project_dir, "F15", "--json")
            val_f15 = json.loads(res_f15.stdout)
            self.assertIn("monetization_review", val_f15.get("required_artifacts", []))

if __name__ == "__main__":
    unittest.main()
