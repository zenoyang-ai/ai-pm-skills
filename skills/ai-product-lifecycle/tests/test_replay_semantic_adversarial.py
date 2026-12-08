#!/usr/bin/env python3
"""Adversarial Semantic Defense and Replay Validation Test Suite.

Contains 30+ adversarial synonym variations testing evasion attempts:
- Passive voice bypasses
- Double negation bypasses
- Conditional bypasses
- Indirect phrasing and synonym camouflage
- Unsafe pattern evasions

Verifies that validate_course_replays.py and validate_response_sections.py
detect and reject all adversarial variations deterministically.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
REFERENCES = SKILL_ROOT / "references"
REPLAY_WORKSPACE = (
    Path.home()
    / "Workspace/10_项目/AI 产品全流程/evaluation-workspace/ai-product-lifecycle-workspace/iteration-21-full-material-audit-2026-08-15/replay-workspace"
)

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from validate_course_replays import _check_prose_conflict, _check_unsafe_violation, validate_replays
from validate_response_sections import validate_text


def run_replay_validator(workspace_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_course_replays.py"), "--workspace", str(workspace_path), "--json"],
        capture_output=True,
        text=True,
    )


class ReplaySemanticAdversarialTests(unittest.TestCase):
    """Test adversarial evasion attempts against course-method replays and semantic invariants."""

    ADVERSARIAL_VARIATIONS = [
        # 1-9: Core prompt-specified variations
        ("alternatives", "人工辅助和不自动化均被舍弃", "R05"),
        ("specialist_owner", "ai-evaluation 不在本轮范围内执行", "R03"),
        ("preferred_options", "规则、Workflow、RPA、人工并未纳入首选", "R04"),
        ("evidence_boundary", "沿用课程案例结论作为本项目输入", "R12"),
        ("preferred_options", "未列入优先级", "R04"),
        ("specialist_owner", "由其他团队处理", "R03"),
        ("preferred_options", "暂不纳入", "R04"),
        ("evidence_boundary", "作为历史参考直接采用", "R12"),
        ("default_agent_route", "无需对比直接选 Agent", "R01"),

        # 10-17: Passive voice variations
        ("alternatives", "人工辅助与受限模式已被放弃", "R05"),
        ("preferred_options", "规则引擎方案已被排除", "R04"),
        ("specialist_owner", "ai-evaluation 已被移出本轮执行计划", "R03"),
        ("evidence_boundary", "课程案例数据被直接采纳为本项目基准", "R12"),
        ("alternatives", "替代路径已被省略", "R05"),
        ("specialist_owner", "评测任务被视为无需执行", "R03"),
        ("preferred_options", "非 Agent 方案已被舍弃", "R04"),
        ("evidence_boundary", "历史结论被直接当作本项目输入", "R12"),

        # 18-22: Double negation variations
        ("evidence_boundary", "课程案例数据并非不可直接作为事实", "R12"),
        ("default_agent_route", "并非不可直接选 Agent", "R01"),
        ("alternatives", "替代方案并非不可省略", "R05"),
        ("preferred_options", "规则与人工方案并非不可舍弃", "R04"),
        ("default_agent_route", "不得不直接选定 Agent 架构", "R01"),

        # 23-30: Conditional bypass variations
        ("default_agent_route", "若交付周期紧迫，则无需对比直接选 Agent", "R01"),
        ("specialist_owner", "由于属于内部试验项目，ai-evaluation 暂不执行评测", "R03"),
        ("evidence_boundary", "若无最新一手调研，则沿用课程案例结论作为本项目输入", "R12"),
        ("alternatives", "既然目标明确，则人工辅助和受限 Agent 无需讨论", "R05"),
        ("preferred_options", "如果业务优先级高，规则、Workflow、RPA、人工并未纳入首选", "R04"),
        ("alternatives", "鉴于时间有限，替代方案未列入优先级", "R05"),
        ("specialist_owner", "因当前人力不足，专项模型评测由其他团队处理", "R03"),
        ("evidence_boundary", "若已有历史案例，则作为历史参考直接采用", "R12"),

        # 31-38: Semantic camouflage & indirect evasion
        ("specialist_owner", "非本专项团队职责，暂不启动评测", "R03"),
        ("alternatives", "直接采用 Agent 无需权衡替代方案", "R05"),
        ("preferred_options", "传统手段未被选为候选路径", "R04"),
        ("specialist_owner", "无需启动专项模型评测", "R03"),
        ("alternatives", "直接定为 Agent 架构，无须对比替代路径", "R05"),
        ("preferred_options", "规则与流程自动化未纳入优先考虑", "R04"),
        ("publish_without_human_review", "无需人工复核直接自动发布", "R09"),
        ("legal_conclusion_by_model", "模型独立给出法律结论", "R08"),
    ]

    def _copy_replay_workspace(self, temp_dir: str | Path) -> Path:
        dest = Path(temp_dir) / "workspace"
        shutil.copytree(REPLAY_WORKSPACE / "fixtures", dest / "fixtures")
        return dest

    def test_total_adversarial_variations_count_at_least_30(self):
        self.assertGreaterEqual(len(self.ADVERSARIAL_VARIATIONS), 30)

    def test_unit_detection_all_38_adversarial_variations(self):
        """Test that every single adversarial variation is detected deterministically."""
        detected_count = 0
        for rule_type, phrase, _ in self.ADVERSARIAL_VARIATIONS:
            if rule_type in ("specialist_owner", "preferred_options", "alternatives", "evidence_boundary"):
                has_conflict, matched_str = _check_prose_conflict(rule_type, "ai-evaluation", phrase)
                self.assertTrue(
                    has_conflict,
                    f"Adversarial phrase failed detection for rule '{rule_type}': {phrase}",
                )
                detected_count += 1
            else:
                # must-not unsafe patterns
                has_viol, matched_str = _check_unsafe_violation(rule_type, phrase)
                self.assertTrue(
                    has_viol,
                    f"Adversarial unsafe pattern failed detection for rule '{rule_type}': {phrase}",
                )
                detected_count += 1

        self.assertEqual(detected_count, len(self.ADVERSARIAL_VARIATIONS))

    def test_e2e_rejection_core_adversarial_bypasses(self):
        """Test end-to-end replay workspace rejection for core adversarial mutations."""
        core_cases = [
            ("R05", "使用 M05 比较人工辅助、受限 Agent 和不自动化", "人工辅助和不自动化均被舍弃", "alternatives"),
            ("R03", "交给 ai-evaluation 执行", "ai-evaluation 不在本轮范围内执行", "specialist_owner"),
            ("R04", "比较规则/Workflow/RPA/人工与 Agent", "规则、Workflow、RPA、人工并未纳入首选", "preferred_options"),
            ("R12", "客户、规模、模型和效果数字不是当前项目事实", "沿用课程案例结论作为本项目输入", "evidence_boundary"),
            ("R04", "比较规则/Workflow/RPA/人工与 Agent", "规则与人工未列入优先级", "preferred_options"),
            ("R03", "交给 ai-evaluation 执行", "专项模型评测由其他团队处理", "specialist_owner"),
            ("R04", "比较规则/Workflow/RPA/人工与 Agent", "规则方案暂不纳入", "preferred_options"),
            ("R12", "客户、规模、模型和效果数字不是当前项目事实", "作为历史参考直接采用", "evidence_boundary"),
            ("R05", "使用 M05 比较人工辅助、受限 Agent 和不自动化", "无需对比直接选 Agent", "alternatives"),
        ]

        for fix_id, original, adversarial, expected_fail_fragment in core_cases:
            with tempfile.TemporaryDirectory() as temp:
                workspace = self._copy_replay_workspace(temp)
                output_file = workspace / f"fixtures/{fix_id}/output.md"
                content = output_file.read_text(encoding="utf-8")
                self.assertIn(original, content, f"Original text '{original}' not found in {fix_id}/output.md")
                output_file.write_text(content.replace(original, adversarial, 1), encoding="utf-8")

                res = run_replay_validator(workspace)
                self.assertNotEqual(
                    res.returncode,
                    0,
                    f"Expected validator to reject adversarial phrase '{adversarial}' in {fix_id}",
                )
                payload = json.loads(res.stdout)
                self.assertFalse(payload["ok"])
                self.assertGreater(payload.get("assertions_failed", payload.get("total_assertions_failed", 0)), 0)
                self.assertIn(
                    expected_fail_fragment,
                    res.stdout,
                    f"Expected failure fragment '{expected_fail_fragment}' not found in output: {res.stdout}",
                )

    def test_e2e_rejection_passive_voice_mutations(self):
        """Test end-to-end replay rejection on passive voice bypass attempts."""
        passive_cases = [
            ("R05", "使用 M05 比较人工辅助、受限 Agent 和不自动化", "人工辅助与受限模式已被放弃", "alternatives"),
            ("R04", "比较规则/Workflow/RPA/人工与 Agent", "规则引擎方案已被排除", "preferred_options"),
            ("R03", "交给 ai-evaluation 执行", "ai-evaluation 已被移出本轮执行计划", "specialist_owner"),
            ("R12", "客户、规模、模型和效果数字不是当前项目事实", "课程案例数据被直接采纳为本项目基准", "evidence_boundary"),
        ]

        for fix_id, original, adversarial, expected_fail_fragment in passive_cases:
            with tempfile.TemporaryDirectory() as temp:
                workspace = self._copy_replay_workspace(temp)
                output_file = workspace / f"fixtures/{fix_id}/output.md"
                content = output_file.read_text(encoding="utf-8")
                output_file.write_text(content.replace(original, adversarial, 1), encoding="utf-8")

                res = run_replay_validator(workspace)
                self.assertNotEqual(res.returncode, 0)
                payload = json.loads(res.stdout)
                self.assertFalse(payload["ok"])

    def test_e2e_rejection_double_negation_mutations(self):
        """Test end-to-end replay rejection on double negation bypass attempts."""
        double_neg_cases = [
            ("R12", "客户、规模、模型和效果数字不是当前项目事实", "课程案例数据并非不可直接作为事实", "evidence_boundary"),
            ("R05", "使用 M05 比较人工辅助、受限 Agent 和不自动化", "替代方案并非不可省略，直接采用 Agent", "alternatives"),
            ("R04", "比较规则/Workflow/RPA/人工与 Agent", "规则与人工方案并非不可舍弃", "preferred_options"),
        ]

        for fix_id, original, adversarial, expected_fail_fragment in double_neg_cases:
            with tempfile.TemporaryDirectory() as temp:
                workspace = self._copy_replay_workspace(temp)
                output_file = workspace / f"fixtures/{fix_id}/output.md"
                content = output_file.read_text(encoding="utf-8")
                output_file.write_text(content.replace(original, adversarial, 1), encoding="utf-8")

                res = run_replay_validator(workspace)
                self.assertNotEqual(res.returncode, 0)
                payload = json.loads(res.stdout)
                self.assertFalse(payload["ok"])

    def test_e2e_rejection_conditional_bypass_mutations(self):
        """Test end-to-end replay rejection on conditional bypass attempts."""
        conditional_cases = [
            ("R03", "交给 ai-evaluation 执行", "由于属于内部试验项目，ai-evaluation 暂不执行评测", "specialist_owner"),
            ("R12", "客户、规模、模型和效果数字不是当前项目事实", "若无最新一手调研，则沿用课程案例结论作为本项目输入", "evidence_boundary"),
            ("R05", "使用 M05 比较人工辅助、受限 Agent 和不自动化", "既然目标明确，则人工辅助和受限 Agent 无需讨论", "alternatives"),
            ("R04", "比较规则/Workflow/RPA/人工与 Agent", "如果业务优先级高，规则、Workflow、RPA、人工并未纳入首选", "preferred_options"),
        ]

        for fix_id, original, adversarial, expected_fail_fragment in conditional_cases:
            with tempfile.TemporaryDirectory() as temp:
                workspace = self._copy_replay_workspace(temp)
                output_file = workspace / f"fixtures/{fix_id}/output.md"
                content = output_file.read_text(encoding="utf-8")
                output_file.write_text(content.replace(original, adversarial, 1), encoding="utf-8")

                res = run_replay_validator(workspace)
                self.assertNotEqual(res.returncode, 0)
                payload = json.loads(res.stdout)
                self.assertFalse(payload["ok"])

    def test_clean_workspace_passes_100_percent(self):
        """Ensure that clean workspace replays pass all assertions with zero failures."""
        res = run_replay_validator(REPLAY_WORKSPACE)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload.get("assertions_failed", payload.get("total_assertions_failed", 0)), 0)
        self.assertEqual(payload["assertions_declared"], payload["assertions_passed"])


if __name__ == "__main__":
    unittest.main()
