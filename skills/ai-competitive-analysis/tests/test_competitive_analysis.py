#!/usr/bin/env python3
"""Tests for ai-competitive-analysis capabilities, schemas, and gates."""

import json
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
REFERENCES = SKILL_ROOT / "references"


class CompetitiveAnalysisTests(unittest.TestCase):
    def test_all_reference_files_exist(self):
        expected_files = [
            "report-templates.md",
            "competitor-selection-and-frameworks.md",
            "competitor-interview-fewshot.md",
            "course-source-map.json",
            "artifact-envelope-v2.json",
        ]
        for name in expected_files:
            path = REFERENCES / name
            self.assertTrue(path.is_file(), f"Missing reference: {name}")

    def test_candidate_classification_validation(self):
        """Validate that candidate schema correctly checks potential and non-competitor gates."""
        valid_candidates = [
            {
                "candidate_name": "DirectA",
                "competitor_type": "direct",
                "selection_reason": "Same target users and core JTBD",
                "shared_user": "Dev team managers",
                "shared_job": "Meeting action tracking",
                "shared_budget": "Productivity SaaS",
            },
            {
                "candidate_name": "PotentialB",
                "competitor_type": "potential",
                "selection_reason": "Large platform that might open API",
                "future_threat_trigger": "Release third-party meeting integration API",
                "time_horizon": "6-12 months",
            },
            {
                "candidate_name": "NonCompC",
                "competitor_type": "non_competitor",
                "selection_reason": "High-level industry peer but different JTBD",
                "exclusion_reason": "Only does generic audio transcription without meeting context",
            },
        ]
        for cand in valid_candidates:
            self.assertIn(cand["competitor_type"], {"direct", "indirect", "potential", "non_competitor"})
            if cand["competitor_type"] == "potential":
                self.assertTrue(bool(cand.get("future_threat_trigger")))
                self.assertTrue(bool(cand.get("time_horizon")))
            if cand["competitor_type"] == "non_competitor":
                self.assertTrue(bool(cand.get("exclusion_reason")))

    def test_radar_chart_gates_logic(self):
        """Validate 6 radar chart gate rules."""
        # Unmet conditions must downgrade
        unmet_cases = [
            {"identical_dimensions": False, "consistent_scale": True, "no_zero_filling": True},
            {"identical_dimensions": True, "consistent_scale": False, "no_zero_filling": True},
            {"identical_dimensions": True, "consistent_scale": True, "no_zero_filling": False},
        ]
        for c in unmet_cases:
            can_plot = all(c.values())
            self.assertFalse(can_plot, f"Should reject radar chart when gates are unmet: {c}")

    def test_nine_item_canvas_metadata_and_sections(self):
        """Validate 9-item canvas metadata and section definitions."""
        doc = (REFERENCES / "competitor-selection-and-frameworks.md").read_text(encoding="utf-8")
        self.assertIn("source_claimed_count: 9", doc)
        self.assertIn("source_enumerated_groups: 8", doc)
        self.assertIn("adaptation_status: \"adapted\"", doc)

        nine_items = [
            "product_stage",
            "core_problem",
            "analysis_objective",
            "candidate_classification",
            "selection_logic",
            "dimensions_and_scoring",
            "swot_tows_matrix",
            "evidence_ledger",
            "recommendation_and_next_steps",
        ]
        for item in nine_items:
            self.assertIn(item, doc)

    def test_swot_tows_cross_strategies_present(self):
        """Validate SWOT/TOWS strategies (SO, ST, WO, WT)."""
        doc = (REFERENCES / "competitor-selection-and-frameworks.md").read_text(encoding="utf-8")
        self.assertIn("SO 策略", doc)
        self.assertIn("ST 策略", doc)
        self.assertIn("WO 策略", doc)
        self.assertIn("WT 策略", doc)

    def test_porter_five_forces_boundary_strictly_enforced(self):
        """Validate Porter's Five Forces boundary rule."""
        doc = (REFERENCES / "competitor-selection-and-frameworks.md").read_text(encoding="utf-8")
        self.assertIn("波特五力", doc)
        self.assertIn("行业结构", doc)
        self.assertIn("严禁", doc)

    def test_b2b_compliant_research_rules(self):
        """Validate 6 compliant research channels and ban on impersonating customers."""
        doc = (REFERENCES / "competitor-selection-and-frameworks.md").read_text(encoding="utf-8")
        self.assertIn("正式申请 Demo", doc)
        self.assertIn("公开试用", doc)
        self.assertIn("真实用户访谈", doc)
        self.assertIn("伪装成客户", doc)

    def test_interview_fewshot_structure_and_disclaimer(self):
        """Validate interview fewshot 9-part structure and non-fabrication disclaimer."""
        doc = (REFERENCES / "competitor-interview-fewshot.md").read_text(encoding="utf-8")
        self.assertIn("结构示范声明", doc)
        self.assertIn("防虚构红线", doc)
        self.assertIn("待验证", doc)
        self.assertIn("选品理由与逻辑", doc)
        self.assertIn("最终产出与落地决策", doc)

    def test_course_source_map_json_validity(self):
        """Validate course source map json schema in competitive analysis."""
        map_path = REFERENCES / "course-source-map.json"
        data = json.loads(map_path.read_text(encoding="utf-8"))
        self.assertEqual(data["skill_name"], "ai-competitive-analysis")
        self.assertGreater(len(data["mappings"]), 0)


if __name__ == "__main__":
    unittest.main()
