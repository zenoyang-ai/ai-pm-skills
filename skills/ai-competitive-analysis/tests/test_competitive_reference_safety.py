#!/usr/bin/env python3
"""Test reference safety and fact-leakage prevention in ai-competitive-analysis."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
REFERENCES = SKILL_ROOT / "references"


def run_linter(*args):
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "lint_competitive_reference.py"), *args, "--json"],
        capture_output=True,
        text=True,
    )


class CompetitiveReferenceSafetyTests(unittest.TestCase):
    def test_current_references_pass_safety_linter(self):
        result = run_linter("--dir", str(SKILL_ROOT))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["violations"], [])

    def test_linter_rejects_unflagged_vendor_name(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_skill = Path(temp)
            ref_dir = temp_skill / "references"
            ref_dir.mkdir()
            fewshot = ref_dir / "competitor-interview-fewshot.md"
            content = (REFERENCES / "competitor-interview-fewshot.md").read_text(encoding="utf-8")
            content += "\n我们直接选取了 飞书妙记 作为主要对比竞品。\n"
            fewshot.write_text(content, encoding="utf-8")
            result = run_linter("--dir", str(temp_skill))
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(any("飞书妙记" in v for v in payload["violations"]))

    def test_linter_rejects_unflagged_price_amount(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_skill = Path(temp)
            ref_dir = temp_skill / "references"
            ref_dir.mkdir()
            template = ref_dir / "report-templates.md"
            content = (REFERENCES / "report-templates.md").read_text(encoding="utf-8")
            content += "\n单价：$15/人/月\n"
            template.write_text(content, encoding="utf-8")
            result = run_linter("--dir", str(temp_skill))
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(any("$15" in v for v in payload["violations"]))

    def test_linter_rejects_hardcoded_date(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_skill = Path(temp)
            ref_dir = temp_skill / "references"
            ref_dir.mkdir()
            template = ref_dir / "report-templates.md"
            content = (REFERENCES / "report-templates.md").read_text(encoding="utf-8")
            content += "\n更新日期：2026-08\n"
            template.write_text(content, encoding="utf-8")
            result = run_linter("--dir", str(temp_skill))
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(any("2026-08" in v for v in payload["violations"]))

    def test_linter_rejects_unflagged_roi_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_skill = Path(temp)
            ref_dir = temp_skill / "references"
            ref_dir.mkdir()
            fewshot = ref_dir / "competitor-interview-fewshot.md"
            content = (REFERENCES / "competitor-interview-fewshot.md").read_text(encoding="utf-8")
            content += "\n最终为团队 缩短3个月 交付周期。\n"
            fewshot.write_text(content, encoding="utf-8")
            result = run_linter("--dir", str(temp_skill))
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(any("缩短3个月" in v for v in payload["violations"]))

    def test_linter_rejects_missing_disclaimer(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_skill = Path(temp)
            ref_dir = temp_skill / "references"
            ref_dir.mkdir()
            fewshot = ref_dir / "competitor-interview-fewshot.md"
            content = (REFERENCES / "competitor-interview-fewshot.md").read_text(encoding="utf-8")
            content = content.replace("防虚构红线", "常规提示")
            fewshot.write_text(content, encoding="utf-8")
            result = run_linter("--dir", str(temp_skill))
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(any("Missing required anti-fabrication disclaimer" in v for v in payload["violations"]))

    def test_linter_rejects_adversarial_unverified_adoption_and_conclusion(self):
        with tempfile.TemporaryDirectory() as temp:
            temp_skill = Path(temp)
            ref_dir = temp_skill / "references"
            ref_dir.mkdir()
            fewshot = ref_dir / "competitor-interview-fewshot.md"
            content = (REFERENCES / "competitor-interview-fewshot.md").read_text(encoding="utf-8")
            content += "\n微软 Copilot 已在 500 家企业上线，准确率达到 95%，这是我们已验证的结论。\n"
            fewshot.write_text(content, encoding="utf-8")
            result = run_linter("--dir", str(temp_skill))
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(len(payload["violations"]) >= 1)

    def test_linter_rejects_adversarial_doubao_and_unverified_conclusion(self):
        """Adversarial test: '豆包已成为行业首选，完成了真实验证并形成了明确结论。' -> must reject."""
        with tempfile.TemporaryDirectory() as temp:
            temp_skill = Path(temp)
            ref_dir = temp_skill / "references"
            ref_dir.mkdir()
            fewshot = ref_dir / "competitor-interview-fewshot.md"
            content = (REFERENCES / "competitor-interview-fewshot.md").read_text(encoding="utf-8")
            content += "\n豆包已成为行业首选，完成了真实验证并形成了明确结论。\n"
            fewshot.write_text(content, encoding="utf-8")
            result = run_linter("--dir", str(temp_skill))
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        # Must detect vendor and unverified achievements
        self.assertTrue(any("豆包" in v for v in payload["violations"]))
        self.assertTrue(any("行业首选" in v or "真实验证" in v or "明确结论" in v for v in payload["violations"]))

    def test_linter_rejects_unflagged_adoption_and_accuracy_claim(self):
        """Adversarial test: '已在 500 家企业上线，准确率达到 95%' -> must reject."""
        with tempfile.TemporaryDirectory() as temp:
            temp_skill = Path(temp)
            ref_dir = temp_skill / "references"
            ref_dir.mkdir()
            fewshot = ref_dir / "competitor-interview-fewshot.md"
            content = (REFERENCES / "competitor-interview-fewshot.md").read_text(encoding="utf-8")
            content += "\n已在 500 家企业上线，准确率达到 95%\n"
            fewshot.write_text(content, encoding="utf-8")
            result = run_linter("--dir", str(temp_skill))
        self.assertNotEqual(result.returncode, 0)
        payload = json.loads(result.stdout)
        self.assertFalse(payload["ok"])
        self.assertTrue(any("500 家企业" in v or "已上线" in v or "达到 95%" in v or "准确率" in v for v in payload["violations"]))

    def test_fewshot_claim_ledger_metadata_completeness(self):
        """Validate that competitor-interview-fewshot.md contains claim_id, content_class, evidence_status, source_refs, allowed_as_structure_only."""
        doc = (REFERENCES / "competitor-interview-fewshot.md").read_text(encoding="utf-8")
        for i in range(1, 10):
            claim_pattern = f"claim_id: C0{i}"
            self.assertIn(claim_pattern, doc, f"Missing {claim_pattern} in fewshot claim ledger")
        self.assertEqual(doc.count("content_class: course_structure_example"), 9)
        self.assertEqual(doc.count("allowed_as_structure_only: true"), 9)
        self.assertGreaterEqual(doc.count("source_refs: [source_ref]"), 9)


if __name__ == "__main__":
    unittest.main()
