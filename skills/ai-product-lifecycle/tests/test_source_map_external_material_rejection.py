import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = SKILL_ROOT / "scripts"
REFERENCES = SKILL_ROOT / "references"

def run_script(name, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / name), *map(str, args)],
        capture_output=True,
        text=True,
    )

class TestSourceMapMaterialRejection(unittest.TestCase):
    def test_unregistered_non_external_material_rejected(self):
        source_map_path = REFERENCES / "course-method-source-map.json"
        with open(source_map_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        test_data = json.loads(json.dumps(data))
        test_data["records"].append({
            "source_id": "S26",
            "source_locator": "https://example.com/test",
            "source_location": "关卡 1 调研流程场景",
            "method_id": "M16",
            "content_class": "normative_method",
            "adoption": "adapt",
            "target_stages": ["F03"],
            "target_artifacts": ["research_findings"],
            "reason": "测试非法普通material_id",
            "evidence_boundary": "测试边界",
            "freshness_requirement": "每次测定",
            "material_ids": ["invalid-internal-material-id"]
        })

        with tempfile.TemporaryDirectory() as temp:
            temp_map = Path(temp) / "map.json"
            temp_map.write_text(json.dumps(test_data, ensure_ascii=False, indent=2), encoding="utf-8")
            result = run_script("validate_source_map.py", "--map", str(temp_map))

        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(any("invalid-internal-material-id" in err or "material" in err.lower() for err in payload["errors"]))

    def test_valid_external_material_accepted(self):
        result = run_script("validate_source_map.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(len(payload["errors"]), 0)

if __name__ == "__main__":
    unittest.main()
