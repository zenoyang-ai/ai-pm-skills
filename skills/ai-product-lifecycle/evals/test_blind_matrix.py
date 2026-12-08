import re
import unittest

from blind_matrix import build_cases, model_prompt


class BlindMatrixTests(unittest.TestCase):
    def test_matrix_has_thirty_cases_and_full_route_mode_coverage(self):
        cases = build_cases()
        self.assertEqual(len(cases), 30)
        self.assertEqual({case["expected"]["route"] for case in cases}, {
            "agent", "rag", "generation_workflow", "ai_workbench", "knowledge_graph", "sft"
        })
        self.assertEqual({case["expected"]["mode"] for case in cases}, {
            "start", "continue", "audit", "repair", "lifecycle"
        })

    def test_model_visible_prompt_does_not_leak_route_mode_or_stage_answer(self):
        cases = build_cases()
        forbidden = re.compile(
            r"(?:\b(?:agent|rag|generation_workflow|ai_workbench|knowledge_graph|sft)\b|"
            r"\b(?:start|continue|audit|repair|lifecycle)\b|\bF(?:0\d|1[0-5])S?\b)",
            re.IGNORECASE,
        )
        for case in cases:
            prompt = model_prompt(case)
            self.assertIsNone(forbidden.search(prompt), case["id"])
            self.assertNotIn("expected", prompt)
            self.assertNotIn("decision_contract", prompt)

    def test_answer_key_is_not_returned_by_model_prompt_helper(self):
        case = build_cases()[0]
        self.assertEqual(model_prompt(case), case["prompt"])
        self.assertNotIn("route", model_prompt(case).lower())
        self.assertNotIn("mode", model_prompt(case).lower())


if __name__ == "__main__":
    unittest.main()
