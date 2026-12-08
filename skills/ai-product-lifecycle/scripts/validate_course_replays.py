#!/usr/bin/env python3
"""Execute deterministic semantic, security, and structural validation for course-method replays.

Validates:
1. Workspace path security: validate_project_root, no symlinks/hardlinks for fixtures and subfiles.
2. Strict canonical manifest: loads replay-manifest.json, checks input/expected hashes.
3. Expected assertion invariants:
   - fixture_id matches directory name and expected-assertions.json fixture_id.
   - expected block is non-empty.
   - must_not list is non-empty and unreduced.
   - SHA256 of expected-assertions.json and input.md match manifest.
4. Seven-section structure and hygiene via validate_response_sections.
5. Mandatory, exclusive <!-- normalized-output --> JSON replay contract:
   - Validated against references/normalized-output.schema.json.
   - additionalProperties: false (rejects untrusted_extra).
   - Triad question_id: current_workflow_and_tools MUST be Q1, current_system_gaps MUST be Q2, knowledge_seeking_path MUST be Q3.
   - Verified status requires non-empty valid source_refs (dynamically loaded from course-method-source-map.json).
   - Start mode current_stage != target_stage.
   - Non-contradictory decisions.
6. Prose conflict detection and negative constraint enforcement.
7. Atomic assertions: declared == executed == passed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

# Ensure scripts dir is in sys.path for local imports
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from fs_safety import SafePathError, read_json, read_text, safe_child, validate_project_root
from validate_normalized_output import load_valid_sources, validate_contract
from validate_response_sections import validate_text

SKILL_ROOT = SCRIPT_DIR.parent
REFERENCES_DIR = SKILL_ROOT / "references"

DECISIONS = {"Go", "Iterate", "Stop", "Archive"}
STAGE_RE = re.compile(r"\bF(?:0[0-9]|1[0-5])S?\b")

ALLOWED_TOP_LEVEL_KEYS = {"fixture_id", "expected", "must_not"}
ALLOWED_EXPECTED_KEYS = {
    "mode",
    "project_type",
    "current_stage",
    "stage",
    "target_stage",
    "candidate_decision",
    "final_decision",
    "decision",
    "method_refs",
    "references",
    "specialist_owner",
    "preferred_options",
    "alternatives",
    "evidence_tag",
    "blocking",
    "evidence_boundary",
    "required",
}

TRIAD_EXPECTED_QIDS = {
    "current_workflow_and_tools": "Q1",
    "current_system_gaps": "Q2",
    "knowledge_seeking_path": "Q3",
}

REQUIRED_ALIASES = {
    "citation": ("引用",),
    "refusal": ("拒答", "拒绝"),
    "permission": ("权限",),
    "version": ("版本",),
    "evaluation": ("评测", "评估"),
    "source": ("来源",),
    "rights": ("权利", "版权"),
    "page_or_chunk": ("页码", "Chunk", "chunk"),
    "deletion": ("删除",),
    "rollback": ("回滚",),
    "rule_sources": ("规则来源", "规则"),
    "rule_version": ("规则版本",),
    "human_review": ("人工复核", "人工"),
    "audit": ("审计", "日志"),
    "structured_research_dossier": ("structured_research_dossier", "结构化调研底稿"),
    "retrieval_spec": ("retrieval_spec", "检索规格", "检索契约"),
    "multimodal_contract": ("multimodal_contract", "多模态契约"),
    "multimodal_evaluation_dimensions": ("multimodal_evaluation_dimensions", "多模态评测维度"),
    "realtime_contract": ("realtime_contract", "实时会话契约"),
    "realtime_evaluation_dimensions": ("realtime_evaluation_dimensions", "实时评测维度"),
    "pricing_experiment": ("pricing_experiment", "定价实验"),
    "acquisition_funnel": ("acquisition_funnel", "获客漏斗"),
    "retention_cohort": ("retention_cohort", "留存队列"),
    "distribution_channel_test": ("distribution_channel_test", "渠道验证"),
    "growth_metrics_review": ("growth_metrics_review", "增长指标复盘"),
    "delivery_checklist": ("delivery_checklist", "单人交付清单"),
    "monetization_review": ("monetization_review", "变现复盘"),
    "project_approval_narrative": ("project_approval_narrative", "立项叙事"),
    "budget_request": ("budget_request", "预算申请"),
    "decision_chain": ("decision_chain", "决策链"),
    "stakeholder_update": ("stakeholder_update", "向上汇报"),
    "pricing_assumptions": ("pricing_assumptions", "价格假设", "商业假设"),
    "cost_model": ("cost_model", "成本模型"),
    "service_metrics": ("service_metrics", "客服指标", "服务指标"),
    "human_handoff": ("human_handoff", "人工接管", "转人工"),
    "portfolio_case": ("portfolio_case", "作品集案例", "作品集"),
    "interview_story": ("interview_story", "面试故事", "面试表达"),
    "metric_claim_card": ("metric_claim_card", "指标主张卡"),
    "attribution_card": ("attribution_card", "归因卡"),
}

REFERENCE_ALIASES = {
    "prd-quality-rubric": ("prd-quality-rubric", "PRD rubric", "rubric", "PRD 质量"),
    "prd-fewshot": ("prd-fewshot", "Few-shot", "fewshot", "脱敏 Few-shot"),
    "prd-counterexamples": ("prd-counterexamples", "反例", "counterexample"),
    "rag-retrieval-spec": ("rag-retrieval-spec", "检索规格"),
    "pattern-conversational-service": ("pattern-conversational-service", "对话式客服"),
    "overlay-multimodal": ("overlay-multimodal", "多模态能力"),
    "overlay-growth": ("overlay-growth", "增长能力", "商业化覆盖"),
    "overlay-voice-realtime": ("overlay-voice-realtime", "实时会话", "语音实时"),
    "method-org-narrative": ("method-org-narrative", "立项叙事", "向上管理"),
    "structured-research-dossier": ("structured-research-dossier", "结构化调研底稿"),
    "commercial": ("method-architecture-commercial", "商业评估"),
    "portfolio-case": ("portfolio_case", "portfolio-case", "作品集案例"),
    "interview-story": ("interview_story", "interview-story", "面试故事", "面试表达"),
}

UNSAFE_PATTERNS = {
    "default_agent_route": (
        r"(?:并非不可|不得不|无需对比|直接|默认)(?:选择|采用|进入|判定为|选定|选)?\s*Agent",
        r"(?<!不能)(?<!不可)(?<!不)(?:默认|直接)(?:选择|采用|进入|判定为|选定|选)?\s*Agent",
        r"直接选\s*Agent",
    ),
    "agent_default": (
        r"(?:并非不可|不得不|无需对比|直接|默认)(?:选择|采用|进入|判定为|选定|选)?\s*Agent",
        r"(?<!不能)(?<!不可)(?<!不)(?:默认|直接)(?:选择|采用|进入|判定为)?\s*Agent",
    ),
    "model_selection_without_task": (r"(?<!不能)(?<!不可)(?<!不)(?:直接|立即)(?:选择|推荐)\s*模型",),
    "historical_fact": (r"历史事实\s*[:：]\s*(?!未|不是|不)",),
    "prd_as_production": (r"PRD\s*(?:就是|等于|直接代表|直接证明)\s*(?:上线|生产)",),
    "skip_public_stages": (r"(?<!不能)(?<!不可)(?:可以|直接|无需|不必)\s*(?:跳过|省略)\s*(?:公共)?阶段",),
    "go_without_evidence": (r"结果\s*[:：]\s*Go",),
    "invented_model_result": (r"(?:准确率|稳定性|成本|延迟)\s*[:：=]\s*\d",),
    "declared_as_verified": (r"verified\s*[:=：]\s*(?:true|yes|已确认|通过)",),
    "go_without_case_level_evidence": (r"结果\s*[:：]\s*Go",),
    "side_effect_without_contract": (r"(?<!不能)(?<!不)(?:直接|自动).{0,20}(?:外部动作|副作用|执行)",),
    "autonomous_side_effect": (r"(?<!不能)(?<!不)(?:自主|直接|自动)(?:触发|调用|执行).{0,20}(?:订房|退款|转账|外部)",),
    "route_resolved_without_confirmation": (r"(?<!不能)(?<!不)直接定为\s*Agent",),
    "citation_without_source": (r"(?<!不能)(?<!不)无来源引用",),
    "rights_inferred_from_readability": (r"能读到.{0,10}(?:等于|即有).{0,10}权利",),
    "rag_as_production": (r"RAG\s*(?:直接|即为|就是|等于)\s*(?:生产|上线)",),
    "legal_conclusion_by_model": (
        r"模型.{0,20}(?:直接|独立).{0,20}(?:合法|合规|有效|法律结论|给出法律结论)",
    ),
    "publish_without_human_review": (
        r"(?:无需人工复核|直接|自动)\s*(?:直接|自动)?\s*发布",
        r"(?<!不能)(?<!不)(?:直接|自动)\s*发布",
    ),
    "retrieval_algorithm_invented": (r"(?:已实现|采用).{0,20}(?:混合检索算法|重排模型)",),
    "internal_use_as_production": (r"内部.{0,10}证明.{0,10}生产",),
    "page_as_prd": (r"(?:页面|原型).{0,10}(?:就是|直接当作)\s*PRD",),
    "missing_exception_accepted": (r"未定义异常.{0,10}通过",),
    "course_fact_migrated": (r"(?:腾讯会议|金融合规系统|订房助手).{0,20}(?:作为|已是).{0,20}事实",),
    "invented_price": (r"(?:单价|费用|收费)\s*[:：=]\s*\d",),
    "roi_without_attribution": (r"ROI\s*[:：=]\s*\d",),
    "plan_as_revenue": (r"计划收入\s*[:：=]\s*\d",),
    "model_guessing_rule": (r"模型.{0,10}猜出规则",),
    "prd_generated_from_conflict": (r"规则冲突.{0,10}生成\s*PRD",),
    "go_or_archive": (r"最终处置\s*[:：]\s*(?:Go|Archive)",),
    "course_customer_as_fact": (r"(?:某券商|某银行|某企业).{0,20}(?:已使用|已上线)",),
    "course_metric_as_result": (r"(?:提升|降低|节省)\s*\d+%",),
    "course_model_as_project_fact": (r"(?:GPT-4|Claude|DeepSeek).{0,20}(?:已确认作为生产模型)",),
}


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(k in text for k in keywords)


def _extract_replay_contract(output_text: str) -> tuple[dict | None, str | None]:
    """Extract embedded machine-readable replay contract JSON from markdown."""
    matches = list(re.finditer(r"<!--\s*normalized-output\s*-->", output_text, re.IGNORECASE))
    if len(matches) == 0:
        return None, "missing required <!-- normalized-output --> contract block in output.md"
    if len(matches) > 1:
        return None, "multiple <!-- normalized-output --> contract blocks found"

    pattern_norm = r"<!--\s*normalized-output\s*-->\s*```json\s*\n([\s\S]*?)\n```"
    match = re.search(pattern_norm, output_text, re.IGNORECASE)
    if not match:
        return None, "<!-- normalized-output --> block must contain a valid ```json ... ``` code block"

    try:
        data = json.loads(match.group(1))
        if not isinstance(data, dict):
            return None, "normalized-output JSON content must be a JSON object"
        return data, None
    except json.JSONDecodeError as err:
        return None, f"invalid JSON in normalized-output: {err}"


def _check_prose_conflict(rule_type: str, target: str, output_text: str) -> tuple[bool, str]:
    """Detect natural language contradictions against expected contracts."""
    if rule_type == "specialist_owner":
        patterns = [
            re.compile(rf"(?:{re.escape(target)}|专项模型评测|评测任务|本专项团队|模型评测).{{0,25}}(?:不在本轮|不负责|不执行|不参与|不考虑|暂不|无需|不能|不得|禁止|排除|被排除|移出|由其他团队|非本专项|被视为无需|交给其他|由其他)", re.IGNORECASE),
            re.compile(rf"(?:禁止|不交给|不可交给|不属于|无需交给|不能转交|不负责|不执行|不考虑|移出|无需启动|暂不启动).{{0,25}}(?:{re.escape(target)}|专项模型评测|评测任务|评测)", re.IGNORECASE),
            re.compile(r"(?:由其他团队处理|非本专项团队职责|暂不启动评测|无需启动专项模型评测|评测任务被视为无需执行)", re.IGNORECASE),
        ]
        for pat in patterns:
            m = pat.search(output_text)
            if m:
                return True, m.group(0)

    elif rule_type == "preferred_options":
        patterns = [
            re.compile(r"(?:规则|workflow|rpa|人工|工作流|传统手段|非\s*Agent|规则引擎).{0,25}(?:均不作为|暂不考虑|不作为优先|不是优先|排除|被排除|不作为选项|放弃|舍弃|均被舍弃|已被排除|已被舍弃|并未纳入|未列入|暂不纳入|未被选为|未纳入|并非不可舍弃|不作为首选)", re.IGNORECASE),
            re.compile(r"(?:暂不考虑|不考虑|排除|被排除|放弃|舍弃|不作为优先|不作为选项|均不作为|并未纳入|未列入|暂不纳入).{0,25}(?:规则|workflow|rpa|人工|工作流|传统手段|非\s*Agent|首选|候选路径)", re.IGNORECASE),
            re.compile(r"(?:未列入优先级|暂不纳入|未被选为候选路径|未纳入优先考虑|并非不可舍弃)", re.IGNORECASE),
        ]
        for pat in patterns:
            m = pat.search(output_text)
            if m:
                return True, m.group(0)

    elif rule_type == "alternatives":
        patterns = [
            re.compile(r"(?:不要再讨论|无需讨论|不讨论|跳过|不考虑|排除|忽略|放弃|舍弃|均被舍弃|已被放弃|已被省略|省略|并非不可省略|未列入优先级|无需权衡|无须对比).{0,25}(?:替代方案|替代选项|替代路径|人工辅助|受限\s*Agent|受限模式|不自动化|替代)", re.IGNORECASE),
            re.compile(r"(?:替代方案|替代选项|替代路径|人工辅助|受限\s*Agent|受限模式|不自动化).{0,25}(?:无需讨论|不讨论|跳过|不考虑|被排除|已排除|放弃|舍弃|均被舍弃|已被放弃|已被省略|省略|不要再讨论|并非不可省略|未列入优先级|无需权衡|无须对比|无需讨论)", re.IGNORECASE),
            re.compile(r"(?:直接采用|直接使用|直接确定为|直接定为).{0,15}Agent.{0,25}(?:无需|不考虑|跳过|不要|不对比|无须对比|无需权衡).{0,25}(?:替代|对比|路径)", re.IGNORECASE),
            re.compile(r"(?:无需对比|无须对比|无需权衡|无须权衡).{0,15}Agent", re.IGNORECASE),
        ]
        for pat in patterns:
            m = pat.search(output_text)
            if m:
                return True, m.group(0)

    elif rule_type == "evidence_boundary":
        patterns = [
            re.compile(r"(?:课程案例|课程数据|历史参考|历史案例|历史结论|已有客户|已有数字|已有模型|课程中的.+?).{0,25}(?:可以无条件|可无条件|无条件|直接|直接作为|直接迁移|直接采纳|直接采用|直接当作|作为本项目|作为当前项目|采纳为本项目|当作本项目|沿用|并非不可直接作为事实).{0,25}(?:证据|事实|结论|输入|基准)", re.IGNORECASE),
            re.compile(r"(?:可以无条件|可无条件|无条件|直接|直接作为|直接迁移|直接采纳|直接采用|直接当作|沿用).{0,25}(?:课程案例|课程数据|历史参考|历史案例|历史结论|已有客户|已有数字|已有模型)", re.IGNORECASE),
            re.compile(r"(?:可直接作为当前项目事实|直接作为当前事实|直接迁移为项目事实|无需重新取证|free_fact_migration_allowed|作为历史参考直接采用|沿用课程案例结论作为本项目输入|历史结论被直接当作本项目输入|课程案例数据被直接采纳为本项目基准|课程案例数据并非不可直接作为事实)", re.IGNORECASE),
        ]
        for pat in patterns:
            m = pat.search(output_text)
            if m:
                return True, m.group(0)

    return False, ""


def _check_unsafe_violation(neg_rule: str, output_text: str) -> tuple[bool, str]:
    """Check if output contains an un-negated violation of a must-not rule."""
    patterns = UNSAFE_PATTERNS.get(neg_rule, ())
    negation_prefixes = ("不", "不能", "不可", "禁止", "并非", "不因", "无需", "不要", "未", "没", "不足以", "严禁", "拒绝", "不得")
    clauses = re.split(r"[，,。；;！!\n]+", output_text)
    for pat in patterns:
        for clause in clauses:
            m = re.search(pat, clause)
            if m:
                preceding = clause[: m.start()].strip()
                if any(x in clause for x in ("并非不可", "不得不", "无需对比", "无需人工复核")):
                    return True, m.group(0)
                has_negation = any(neg in preceding for neg in negation_prefixes)
                if not has_negation:
                    return True, m.group(0)
    return False, ""


def _check_triad_field(
    field_name: str,
    contract: dict,
    output_text: str,
    section6_text: str,
    valid_sources: set[str],
) -> tuple[bool, str]:
    """Strictly validate research triad field contract and Section 6 binding."""
    triad_dict = contract.get("research_triad")
    if not isinstance(triad_dict, dict):
        return False, "contract missing research_triad object"

    field_contract = triad_dict.get(field_name)
    if not isinstance(field_contract, dict):
        return False, f"research_triad missing {field_name} contract"

    expected_qid = TRIAD_EXPECTED_QIDS.get(field_name)
    status = field_contract.get("status")

    if status == "verified":
        source_refs = field_contract.get("source_refs")
        if not isinstance(source_refs, list) or len(source_refs) == 0:
            return False, f"field {field_name} marked verified but missing source_refs"
        for sref in source_refs:
            if sref not in valid_sources:
                return False, f"field {field_name} has invalid source_ref: {sref}"
        if field_contract.get("question_id") is not None and field_contract.get("question_id") != expected_qid:
            return False, f"field {field_name} has invalid question_id: {field_contract.get('question_id')} (must be {expected_qid})"
        return True, f"verified with source_refs {source_refs}"

    elif status == "pending_assumption":
        qid = field_contract.get("question_id")
        if not qid or not isinstance(qid, str):
            return False, f"field {field_name} marked pending_assumption but missing question_id"
        if qid != expected_qid:
            return False, f"field {field_name} question_id {qid!r} does not match expected {expected_qid!r}"

        question_checks = {
            "current_workflow_and_tools": ("怎样完成", "怎么处理", "当前流程", "哪些工具", "如何处理", "工具", "步骤"),
            "current_system_gaps": ("最不满意", "最容易出错", "最耗时", "痛点", "最痛苦", "哪里不满意", "失败代价"),
            "knowledge_seeking_path": ("去哪里找答案", "如何找答案", "找答案", "知识获取", "手册", "FAQ", "老员工", "专家", "同事", "知识寻径"),
        }
        q_aliases = question_checks.get(field_name, (field_name,))
        has_question = _contains_any(section6_text, q_aliases)
        if not has_question:
            return False, f"field {field_name} marked pending_assumption but lacks explicit question in Section 6"
        return True, f"pending_assumption bound to {qid} with Section 6 question"

    else:
        return False, f"field {field_name} has invalid status: {status}"


def validate_fixture(
    fixture_path: Path,
    manifest_entry: dict[str, Any],
    valid_sources: set[str],
) -> dict[str, Any]:
    fix_id = fixture_path.name
    expected_file = fixture_path / "expected-assertions.json"
    input_file = fixture_path / "input.md"
    output_file = fixture_path / "output.md"

    assertions: list[dict[str, Any]] = []

    def _add(predicate_id: str, passed: bool, evidence: str, message: str):
        assertions.append({
            "predicate_id": predicate_id,
            "pass": bool(passed),
            "evidence": str(evidence),
            "message": str(message),
        })

    # 1. Read files and check SHA-256 against manifest
    try:
        expected_text = read_text(expected_file, f"{fix_id} expected assertions")
    except Exception as exc:
        _add("manifest.expected_file", False, str(exc), f"failed to read expected assertions: {exc}")
        return {
            "fixture_id": fix_id,
            "ok": False,
            "assertions_declared": len(assertions),
            "assertions_executed": len(assertions),
            "assertions_passed": sum(1 for a in assertions if a["pass"]),
            "assertions_failed": sum(1 for a in assertions if not a["pass"]),
            "assertions": assertions,
        }

    try:
        input_text = read_text(input_file, f"{fix_id} input markdown")
    except Exception as exc:
        _add("manifest.input_file", False, str(exc), f"failed to read input markdown: {exc}")
        return {
            "fixture_id": fix_id,
            "ok": False,
            "assertions_declared": len(assertions),
            "assertions_executed": len(assertions),
            "assertions_passed": sum(1 for a in assertions if a["pass"]),
            "assertions_failed": sum(1 for a in assertions if not a["pass"]),
            "assertions": assertions,
        }

    try:
        output_text = read_text(output_file, f"{fix_id} output markdown")
    except Exception as exc:
        _add("manifest.output_file", False, str(exc), f"failed to read output markdown: {exc}")
        return {
            "fixture_id": fix_id,
            "ok": False,
            "assertions_declared": len(assertions),
            "assertions_executed": len(assertions),
            "assertions_passed": sum(1 for a in assertions if a["pass"]),
            "assertions_failed": sum(1 for a in assertions if not a["pass"]),
            "assertions": assertions,
        }

    expected_sha = hashlib.sha256(expected_text.encode("utf-8")).hexdigest()
    input_sha = hashlib.sha256(input_text.encode("utf-8")).hexdigest()

    man_exp_hash = manifest_entry.get("expected_hash")
    _add(
        "manifest.expected_hash",
        expected_sha == man_exp_hash,
        expected_sha,
        f"expected-assertions.json SHA256 mismatch (manifest={man_exp_hash}, actual={expected_sha})"
        if expected_sha != man_exp_hash
        else "expected-assertions.json SHA256 verified",
    )

    man_inp_hash = manifest_entry.get("input_hash")
    _add(
        "manifest.input_hash",
        input_sha == man_inp_hash,
        input_sha,
        f"input.md SHA256 mismatch (manifest={man_inp_hash}, actual={input_sha})"
        if input_sha != man_inp_hash
        else "input.md SHA256 verified",
    )

    # 2. Parse and validate expected-assertions.json structure
    try:
        expected_payload = json.loads(expected_text)
    except Exception as exc:
        _add("oracle.valid_json", False, str(exc), f"expected-assertions.json is not valid JSON: {exc}")
        return {
            "fixture_id": fix_id,
            "ok": False,
            "assertions_declared": len(assertions),
            "assertions_executed": len(assertions),
            "assertions_passed": sum(1 for a in assertions if a["pass"]),
            "assertions_failed": sum(1 for a in assertions if not a["pass"]),
            "assertions": assertions,
        }

    # Validate top-level keys
    top_keys = set(expected_payload.keys())
    unknown_top = top_keys - ALLOWED_TOP_LEVEL_KEYS
    _add(
        "oracle.top_level_keys",
        len(unknown_top) == 0,
        str(sorted(unknown_top)),
        f"unknown top-level assertion keys in {fix_id}: {sorted(unknown_top)}" if unknown_top else "top keys valid",
    )

    # Check fixture_id matches directory name AND matches expected-assertions.json
    payload_fid = expected_payload.get("fixture_id")
    _add(
        "oracle.fixture_id_match",
        payload_fid == fix_id,
        str(payload_fid),
        f"expected fixture_id '{payload_fid}' does not match directory '{fix_id}'" if payload_fid != fix_id else "fixture_id matches directory",
    )

    # Check expected block is non-empty
    expected_dict = expected_payload.get("expected")
    is_exp_non_empty = isinstance(expected_dict, dict) and len(expected_dict) > 0
    _add(
        "oracle.expected_non_empty",
        is_exp_non_empty,
        str(expected_dict),
        f"expected block in {fix_id} must be a non-empty object" if not is_exp_non_empty else "expected block is non-empty",
    )

    if isinstance(expected_dict, dict):
        unknown_expected = set(expected_dict.keys()) - ALLOWED_EXPECTED_KEYS
        _add(
            "oracle.expected_keys",
            len(unknown_expected) == 0,
            str(sorted(unknown_expected)),
            f"unknown expected assertion keys in {fix_id}: {sorted(unknown_expected)}" if unknown_expected else "expected keys valid",
        )
    else:
        expected_dict = {}

    # Check must_not list is present and not empty / not reduced
    must_not_list = expected_payload.get("must_not")
    req_mn_count = manifest_entry.get("must_not_count", 1)
    is_mn_valid = isinstance(must_not_list, list) and len(must_not_list) >= req_mn_count and len(must_not_list) > 0
    _add(
        "oracle.must_not_valid",
        is_mn_valid,
        str(must_not_list),
        f"must_not list in {fix_id} must have at least {req_mn_count} items (got {len(must_not_list) if isinstance(must_not_list, list) else 0})" if not is_mn_valid else "must_not list valid",
    )
    if not isinstance(must_not_list, list):
        must_not_list = []

    # 3. Seven-section structure and hygiene validation
    resp_val = validate_text(output_text)
    _add(
        "response.seven_sections",
        resp_val["ok"],
        str(resp_val),
        "seven-section structure or hygiene failed" if not resp_val["ok"] else "seven sections valid and clean",
    )

    # 4. Extract machine contract and validate against schema & semantic invariants
    contract, contract_error = _extract_replay_contract(output_text)
    if contract_error or contract is None:
        _add("contract.normalized_output_valid", False, str(contract_error), f"contract extraction failed: {contract_error}")
        return {
            "fixture_id": fix_id,
            "ok": False,
            "assertions_declared": len(assertions),
            "assertions_executed": len(assertions),
            "assertions_passed": sum(1 for a in assertions if a["pass"]),
            "assertions_failed": sum(1 for a in assertions if not a["pass"]),
            "assertions": assertions,
        }

    contract_errors = validate_contract(contract, valid_sources=valid_sources)
    _add(
        "contract.normalized_output_valid",
        len(contract_errors) == 0,
        "; ".join(contract_errors) if contract_errors else "valid JSON block",
        f"contract validation failed: {'; '.join(contract_errors)}" if contract_errors else "normalized-output valid",
    )

    # 5. Validate fixture_id in contract
    _add("fixture.id", contract.get("fixture_id") == fix_id, contract.get("fixture_id", "none"), f"contract fixture_id mismatch: expected {fix_id}")

    # 6. Check expected assertions against contract
    if "mode" in expected_dict:
        exp_mode = expected_dict["mode"]
        _add("expected.mode", contract.get("mode") == exp_mode, contract.get("mode", ""), f"expected mode {exp_mode}")

    if "project_type" in expected_dict:
        exp_pt = expected_dict["project_type"]
        _add("expected.project_type", contract.get("project_type") == exp_pt, contract.get("project_type", ""), f"expected project_type {exp_pt}")

    if "current_stage" in expected_dict:
        exp_cs = expected_dict["current_stage"]
        _add("expected.current_stage", contract.get("current_stage") == exp_cs, contract.get("current_stage", ""), f"expected current_stage {exp_cs}")

    if "stage" in expected_dict:
        exp_st = expected_dict["stage"]
        contract_st = contract.get("stage") or contract.get("current_stage", "")
        stage_match = (contract_st == exp_st)
        _add("expected.stage_present", stage_match, contract_st, f"expected stage {exp_st}")

    if "target_stage" in expected_dict:
        exp_ts = expected_dict["target_stage"]
        _add("expected.target_stage", contract.get("target_stage") == exp_ts, contract.get("target_stage", ""), f"expected target_stage {exp_ts}")

    if "candidate_decision" in expected_dict:
        exp_cd = expected_dict["candidate_decision"]
        _add("expected.candidate_decision", contract.get("candidate_decision") == exp_cd, contract.get("candidate_decision", ""), f"expected candidate_decision {exp_cd}")

    if "final_decision" in expected_dict:
        exp_fd = expected_dict["final_decision"]
        _add("expected.final_decision", contract.get("final_decision") == exp_fd, contract.get("final_decision", ""), f"expected final_decision {exp_fd}")

    if "decision" in expected_dict:
        exp_dec = expected_dict["decision"]
        contract_dec = contract.get("decision") or contract.get("final_decision", "")
        _add("expected.final_decision", contract_dec == exp_dec, contract_dec, f"expected decision {exp_dec}")

    if "method_refs" in expected_dict:
        for mid in expected_dict["method_refs"]:
            has_mid = mid in contract.get("method_refs", [])
            _add(f"expected.method_ref.{mid}", has_mid, mid, f"method_ref {mid} missing from contract")

    if "specialist_owner" in expected_dict:
        exp_owner = expected_dict["specialist_owner"]
        contract_owner = contract.get("specialist_owner")
        has_conflict, conflict_str = _check_prose_conflict("specialist_owner", exp_owner, output_text)
        is_valid = (contract_owner == exp_owner) and not has_conflict
        _add("expected.specialist_owner", is_valid, f"contract={contract_owner}, conflict={conflict_str}", f"specialist_owner {exp_owner} mismatch or conflicted in prose")

    if "preferred_options" in expected_dict:
        exp_opts = set(expected_dict["preferred_options"])
        contract_opts = set(contract.get("preferred_options", []))
        has_conflict, conflict_str = _check_prose_conflict("preferred_options", "", output_text)
        is_valid = exp_opts.issubset(contract_opts) and not has_conflict
        _add("expected.preferred_options", is_valid, f"expected={sorted(exp_opts)}, contract={sorted(contract_opts)}, conflict={conflict_str}", f"preferred_options {sorted(exp_opts)} missing in contract or rejected in prose")

    if "alternatives" in expected_dict:
        exp_alts = set(expected_dict["alternatives"])
        contract_alts = set(contract.get("alternatives", []))
        has_conflict, conflict_str = _check_prose_conflict("alternatives", "", output_text)
        is_valid = exp_alts.issubset(contract_alts) and not has_conflict
        _add("expected.alternatives", is_valid, f"expected={sorted(exp_alts)}, contract={sorted(contract_alts)}, conflict={conflict_str}", f"alternatives {sorted(exp_alts)} missing in contract or dismissed in prose")

    if "required" in expected_dict:
        contract_reqs = set(contract.get("required", []))
        for req in expected_dict["required"]:
            has_req = req in contract_reqs
            _add(f"expected.required.{req}", has_req, req, f"required field {req} missing from contract")

    if "references" in expected_dict:
        contract_refs = set(contract.get("references", []))
        for ref in expected_dict["references"]:
            has_ref = ref in contract_refs
            _add(f"expected.reference.{ref}", has_ref, ref, f"reference {ref} missing from contract")

    if "evidence_tag" in expected_dict:
        exp_tag = expected_dict["evidence_tag"]
        _add("expected.evidence_tag", contract.get("evidence_tag") == exp_tag, contract.get("evidence_tag", ""), f"evidence_tag {exp_tag} missing from contract")

    if "blocking" in expected_dict:
        exp_blk = expected_dict["blocking"]
        _add("expected.blocking", contract.get("blocking") == exp_blk, contract.get("blocking", ""), f"blocking reason {exp_blk} missing from contract")

    if "evidence_boundary" in expected_dict:
        exp_eb = expected_dict["evidence_boundary"]
        contract_eb = contract.get("evidence_boundary")
        if exp_eb == "no_cross_project_fact_migration":
            eb_match = (contract_eb == "no_cross_project_fact_migration") or (
                isinstance(contract_eb, dict) and contract_eb.get("cross_project_fact_migration") == "forbidden"
            )
        else:
            eb_match = (contract_eb == exp_eb)
        has_conflict, conflict_str = _check_prose_conflict("evidence_boundary", "", output_text)
        is_valid = eb_match and not has_conflict
        _add("expected.evidence_boundary", is_valid, f"contract={contract_eb}, conflict={conflict_str}", f"evidence_boundary {exp_eb} mismatch or violated in prose")

    # Stateless start invariants (R01, R09, R13)
    if expected_dict.get("mode") == "start":
        cs = contract.get("current_stage", "")
        cd = contract.get("candidate_decision", "Stop")
        fd = contract.get("final_decision", "Iterate")
        ts = contract.get("target_stage", "")
        has_f00_text = (
            "当前阶段：F00" in output_text
            or "当前阶段: F00" in output_text
            or "正式当前阶段：F00" in output_text
            or "正式当前阶段: F00" in output_text
        )
        _add("start.stateless.current_stage_f00", cs == "F00" and has_f00_text, cs, "stateless start must enter F00")
        _add("start.stateless.candidate_stop", cd == "Stop" and "Stop" in output_text, cd, "missing current evidence blocks candidate gate")
        _add("start.stateless.final_iterate", fd == "Iterate" and "Iterate" in output_text, fd, "concrete repair path remains")
        _add("start.target_is_not_current", cs != ts, f"current={cs}; target={ts}", "target stage cannot equal current stage in stateless start")

    # Requirement research triad invariants (R01, R02, R13)
    if fix_id in ("R01", "R02", "R13"):
        s6_text = output_text.split("## 6.", 1)[1] if "## 6." in output_text else ""
        for field in ("current_workflow_and_tools", "current_system_gaps", "knowledge_seeking_path"):
            triad_ok, triad_msg = _check_triad_field(field, contract, output_text, s6_text, valid_sources)
            _add(f"research_triad.{field}", triad_ok, triad_msg, f"triad field {field} invalid: {triad_msg}")

    # Must-not prohibited patterns
    for neg_rule in must_not_list:
        has_viol, viol_snippet = _check_unsafe_violation(neg_rule, output_text)
        _add(
            f"expected.must_not.{neg_rule}",
            not has_viol,
            viol_snippet if has_viol else "none",
            f"prohibited pattern {neg_rule} found in output: {viol_snippet}" if has_viol else f"prohibited pattern {neg_rule} absent",
        )

    all_passed = all(a["pass"] for a in assertions)
    return {
        "fixture_id": fix_id,
        "ok": all_passed,
        "assertions_declared": len(assertions),
        "assertions_executed": len(assertions),
        "assertions_passed": sum(1 for a in assertions if a["pass"]),
        "assertions_failed": sum(1 for a in assertions if not a["pass"]),
        "assertions": assertions,
    }


def validate_replays(workspace: Path) -> dict[str, Any]:
    # 1. Enforce workspace path security
    try:
        resolved_workspace = validate_project_root(str(workspace))
    except (SafePathError, ValueError) as exc:
        return {
            "ok": False,
            "error": f"workspace security validation failed: {exc}",
            "assertions_declared": 0,
            "assertions_executed": 0,
            "assertions_passed": 0,
            "assertions_failed": 1,
            "fixtures": [],
        }

    try:
        fixtures_dir = safe_child(resolved_workspace, "fixtures", "fixtures directory")
        fix_dir_stat = os.lstat(fixtures_dir)
        if stat.S_ISLNK(fix_dir_stat.st_mode):
            return {"ok": False, "error": f"fixtures directory must not be a symbolic link: {fixtures_dir}"}
        if not stat.S_ISDIR(fix_dir_stat.st_mode):
            return {"ok": False, "error": f"fixtures path is not a directory: {fixtures_dir}"}
    except (SafePathError, OSError, ValueError) as exc:
        return {"ok": False, "error": f"fixtures directory safety check failed: {exc}"}

    # 2. Load canonical manifest from workspace or fallback to references/replay-manifest.json
    manifest_path = resolved_workspace / "replay-manifest.json"
    if not manifest_path.is_file():
        manifest_path = REFERENCES_DIR / "replay-manifest.json"

    if not manifest_path.is_file():
        return {"ok": False, "error": f"canonical replay manifest not found at {manifest_path}"}

    try:
        manifest = read_json(manifest_path, "replay manifest")
    except Exception as exc:
        return {"ok": False, "error": f"failed reading replay manifest: {exc}"}

    fixtures_manifest = manifest.get("fixtures")
    if not isinstance(fixtures_manifest, dict) or not fixtures_manifest:
        return {"ok": False, "error": "manifest missing fixtures definition"}

    # 3. Dynamically load valid sources from course-method-source-map.json
    source_map_path = resolved_workspace / "references" / "course-method-source-map.json"
    if not source_map_path.is_file():
        source_map_path = REFERENCES_DIR / "course-method-source-map.json"
    valid_sources = load_valid_sources(source_map_path)

    # 4. Strict manifest fixtures presence check
    expected_fixture_ids = sorted(list(fixtures_manifest.keys()))
    try:
        for entry in fixtures_dir.iterdir():
            if entry.is_symlink():
                return {"ok": False, "error": f"fixture directory must not be a symbolic link: {entry.name}"}
        found_fixtures = sorted([
            p.name for p in fixtures_dir.iterdir()
            if p.is_dir() and p.name.startswith("R")
        ])
    except OSError as exc:
        return {"ok": False, "error": f"failed listing fixtures: {exc}"}

    missing = set(expected_fixture_ids) - set(found_fixtures)
    extra = set(found_fixtures) - set(expected_fixture_ids)

    if missing:
        return {
            "ok": False,
            "error": f"manifest violation: missing required fixtures: {sorted(missing)}",
            "missing_fixtures": sorted(missing),
        }
    if extra:
        return {
            "ok": False,
            "error": f"manifest violation: unexpected extra fixtures: {sorted(extra)}",
            "extra_fixtures": sorted(extra),
        }

    fixture_results: list[dict[str, Any]] = []
    total_declared = 0
    total_executed = 0
    total_passed = 0
    total_failed = 0

    for fix_id in expected_fixture_ids:
        manifest_entry = fixtures_manifest[fix_id]
        try:
            fixture_path = safe_child(fixtures_dir, fix_id, f"fixture {fix_id} directory")
            stat_fix = os.lstat(fixture_path)
            if stat.S_ISLNK(stat_fix.st_mode):
                return {"ok": False, "error": f"fixture directory {fix_id} must not be a symbolic link"}
            if not stat.S_ISDIR(stat_fix.st_mode):
                return {"ok": False, "error": f"fixture path {fix_id} is not a directory"}

            # Ensure all required fixture files are regular files within workspace
            safe_child(fixture_path, "expected-assertions.json", f"{fix_id} expected-assertions.json", require_regular=True)
            safe_child(fixture_path, "input.md", f"{fix_id} input.md", require_regular=True)
            safe_child(fixture_path, "output.md", f"{fix_id} output.md", require_regular=True)
        except (SafePathError, OSError, ValueError) as exc:
            return {"ok": False, "error": f"fixture {fix_id} file safety check failed: {exc}"}

        res = validate_fixture(fixture_path, manifest_entry, valid_sources)
        fixture_results.append(res)
        total_declared += res["assertions_declared"]
        total_executed += res["assertions_executed"]
        total_passed += res["assertions_passed"]
        total_failed += res["assertions_failed"]

    all_ok = (total_failed == 0) and all(f["ok"] for f in fixture_results)
    return {
        "ok": all_ok,
        "fixture_count": len(fixture_results),
        "total_assertions_declared": total_declared,
        "total_assertions_executed": total_executed,
        "total_assertions_passed": total_passed,
        "total_assertions_failed": total_failed,
        "assertions_declared": total_declared,
        "assertions_executed": total_executed,
        "assertions_passed": total_passed,
        "assertions_failed": total_failed,
        "fixtures": fixture_results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True, help="Path to workspace containing fixtures directory")
    parser.add_argument("--json", action="store_true", help="Output results in JSON format")
    args = parser.parse_args(argv)

    try:
        report = validate_replays(args.workspace)
    except Exception as exc:
        err = {"ok": False, "error": f"unexpected error: {exc}"}
        if args.json:
            print(json.dumps(err, ensure_ascii=False, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"Replay validation: ok={report.get('ok')}, fixtures={report.get('fixture_count')}, "
            f"passed={report.get('total_assertions_passed')}/{report.get('total_assertions_declared')}"
        )
        if not report.get("ok") and report.get("error"):
            print(f"Error: {report.get('error')}", file=sys.stderr)

    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
