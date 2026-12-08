import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
HANDOFF_VALIDATOR = SKILL_ROOT / "scripts" / "validate-handoff.py"
GEOMETRY_VALIDATOR = SKILL_ROOT / "scripts" / "validate-geometry.py"


def run_validator(script, target):
    return subprocess.run(
        ["python3", str(script), str(target), "--json"],
        check=False,
        capture_output=True,
        text=True,
    )


class HandoffValidatorTests(unittest.TestCase):
    def test_rejects_minimal_manifest_missing_standard_delivery(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "dist").mkdir()
            (root / "dist/index.html").write_text("<!doctype html>", encoding="utf-8")
            (root / "modao-checklist.md").write_text("handoff", encoding="utf-8")
            manifest = {
                "spec_version": "0.1.0",
                "input_mode": "requirement_first",
                "html_status": "passed",
                "figma_status": "unavailable",
                "modao_status": "handoff_only",
                "primary_flow": "passed",
            }
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            result = run_validator(HANDOFF_VALIDATOR, root)
            payload = json.loads(result.stdout)

            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(any("prototype-spec.yaml" in error for error in payload["errors"]))
            self.assertTrue(any("test-report.html" in error for error in payload["errors"]))

    def test_rejects_missing_manifest_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for path in ["source", "dist", "screenshots/reference", "screenshots/baseline", "screenshots/actual", "screenshots/diff"]:
                (root / path).mkdir(parents=True, exist_ok=True)
            files = {
                "prototype-spec.yaml": "spec_version: '0.1.0'",
                "screen-map.md": "screen",
                "decision-log.md": "decision",
                "source/index.html": "<!doctype html>",
                "dist/index.html": "<!doctype html>",
                "prototype.html": "<!doctype html>",
                "test-report.html": "report",
                "figma-handoff.md": "figma",
                "modao-checklist.md": "modao",
            }
            for name, contents in files.items():
                (root / name).write_text(contents, encoding="utf-8")
            html_hash = hashlib.sha256((root / "dist/index.html").read_bytes()).hexdigest()
            spec_hash = hashlib.sha256((root / "prototype-spec.yaml").read_bytes()).hexdigest()
            manifest = {
                "spec_version": "0.1.0",
                "input_mode": "requirement_first",
                "html_status": "passed",
                "figma_status": "unavailable",
                "modao_status": "handoff_only",
                "primary_flow": "passed",
                "lineage": {"sha256": {"dist/index.html": html_hash, "prototype-spec.yaml": spec_hash}},
                "evidence": {"artifacts": ["screenshots/actual/missing.png"]},
            }
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            result = run_validator(HANDOFF_VALIDATOR, root)
            payload = json.loads(result.stdout)

            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(any("screenshots/actual/missing.png" in error for error in payload["errors"]))


class GeometryValidatorTests(unittest.TestCase):
    def test_rejects_geometry_not_bound_to_current_html(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            html = root / "dist/index.html"
            html.parent.mkdir()
            html.write_text("<!doctype html><title>current</title>", encoding="utf-8")
            anchors = {
                "rail_width": 0.05,
                "workspace_sidebar_width": 0.16,
                "workspace_sidebar_right": 0.21,
                "feature_grid_left": 0.23,
                "feature_grid_right": 0.97,
                "hero_top": 0.13,
                "hero_height": 0.28,
                "compact_top": 0.44,
                "compact_height": 0.14,
                "records_top": 0.62,
                "rail_message_top": 0.15,
                "rail_create_top": 0.25,
                "rail_profile_top": 0.36,
            }
            horizontal = {"rail_width", "workspace_sidebar_width", "workspace_sidebar_right", "feature_grid_left", "feature_grid_right"}
            actual_px = {name: ratio * (1440 if name in horizontal else 900) for name, ratio in anchors.items()}
            payload = {
                "contract_viewport": {"width": 1440, "height": 900},
                "reference": {"image": {"width": 2048, "height": 1217}, "anchors_ratio": anchors},
                "actual": {"viewport_css": {"width": 1440, "height": 900}, "anchors_px": actual_px, "anchors_ratio": anchors},
                "measurement": {"source_html": "dist/index.html", "source_html_sha256": "0" * 64},
            }
            geometry = root / "geometry-audit.json"
            geometry.write_text(json.dumps(payload), encoding="utf-8")

            result = run_validator(GEOMETRY_VALIDATOR, geometry)

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("source HTML hash", result.stdout)


if __name__ == "__main__":
    unittest.main()
