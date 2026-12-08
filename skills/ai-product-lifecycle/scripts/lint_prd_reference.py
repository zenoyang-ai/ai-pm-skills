#!/usr/bin/env python3
"""Run deterministic structural and evidence-boundary checks on a PRD reference."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
from collections import Counter
from pathlib import Path


REQUIRED_CHECKS = {
    "source_boundary": ("来源边界与证据标签",),
    "revision_record": ("修订记录", "文档信息与修订记录"),
    "user_scene": ("用户与场景",),
    "problem": ("业务问题与目标", "背景与问题"),
    "as_is": ("As-Is 流程", "As-Is"),
    "scope": ("范围与条件章节", "目标、非目标与范围"),
    "requirements": ("本期需求清单", "需求清单"),
    "product_judgment": ("产品判断与 To-Be", "To-Be"),
    "function": ("功能结构", "功能需求"),
    "fields_state_permission": ("字段、状态、权限与可编辑性",),
    "ai_rule_human": ("AI、规则与人工职责",),
    "exception_degradation": ("异常、降级与人工接管",),
    "acceptance": ("验收标准、评测与埋点",),
    "nfr": ("非功能需求", "验收与 NFR"),
    "release_rollback": ("发布、监控、灰度与回滚", "发布与回滚责任"),
    "timeline": ("资源与时间线",),
    "non_goals": ("非目标、风险与版本边界", "需求追溯与版本边界"),
    "traceability": ("需求追溯",),
}

CONDITIONAL_SECTION_TERMS = (
    "竞品",
    "替代方案",
    "产品定义",
    "产品架构",
    "系统架构",
    "第三方集成",
    "RAG",
    "Agent 工具",
    "合规",
    "多模态",
    "数据集",
    "Prompt",
    "商业模式",
    "客户服务指标",
    "career handoff",
    "异步任务",
    "定时任务",
    "自动任务",
    "通知任务",
    "提醒任务",
)

PROHIBITED_MIGRATION_PATTERNS = (
    re.compile(r"腾讯会议|DeepSeek|ChatGPT|GPT[- ]?4|金融智能文档"),
    re.compile(r"日均\s*\d+"),
    re.compile(r"(?:准确率|召回率|节省|提升|降低|处理量)\s*\d+(?:\.\d+)?%"),
    re.compile(r"历史客户\s*[:：]"),
)

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _heading_title(line: str) -> str | None:
    match = HEADING_RE.match(line)
    if not match:
        return None
    return re.sub(r"\s+#+\s*$", "", match.group(2)).strip()


def _title_matches(title: str, alternative: str) -> bool:
    """Match a canonical heading, allowing only a trailing note/qualifier."""

    return title == alternative or title.startswith(
        (alternative + "（", alternative + "(", alternative + "：", alternative + ":")
    )


def _safe_read(path: Path) -> str:
    metadata = os.lstat(path)
    if stat.S_ISLNK(metadata.st_mode):
        raise ValueError(f"reference must not be a symbolic link: {path}")
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError(f"reference must be a regular file: {path}")
    if metadata.st_nlink > 1:
        raise ValueError(f"reference must not be hard-linked: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        current = os.fstat(descriptor)
        if not stat.S_ISREG(current.st_mode) or current.st_nlink > 1:
            raise ValueError(f"reference changed to an unsafe file: {path}")
        return os.read(descriptor, max(current.st_size, 1) + 1).decode("utf-8")
    finally:
        os.close(descriptor)


def _section_content(text: str, alternatives: tuple[str, ...]) -> str:
    lines = text.splitlines()
    for index, line in enumerate(lines):
        title = _heading_title(line)
        if title is None or not any(_title_matches(title, alternative) for alternative in alternatives):
            continue
        heading = HEADING_RE.match(line)
        level = len(heading.group(1))
        content: list[str] = []
        for candidate in lines[index + 1 :]:
            candidate_heading = HEADING_RE.match(candidate)
            if candidate_heading and len(candidate_heading.group(1)) <= level:
                break
            content.append(candidate)
        return "\n".join(content)
    return ""


def _has_body(content: str) -> bool:
    """Return whether a section has a non-heading, non-blank body line."""

    return any(
        line.strip() and _heading_title(line) is None
        for line in content.splitlines()
    )


def _has_any(content: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pattern, content, flags=re.IGNORECASE) for pattern in patterns)


def _split_table_row(line: str) -> list[str] | None:
    stripped = line.strip()
    if not (stripped.startswith("|") and stripped.endswith("|")):
        return None
    return [cell.strip() for cell in stripped[1:-1].split("|")]


def _is_table_separator(row: list[str] | None) -> bool:
    return bool(row) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in row)


def _markdown_tables(content: str) -> list[tuple[list[str], list[list[str]]]]:
    """Extract simple Markdown tables without trying to be a full Markdown parser."""

    lines = content.splitlines()
    tables: list[tuple[list[str], list[list[str]]]] = []
    index = 0
    while index + 1 < len(lines):
        headers = _split_table_row(lines[index])
        separator = _split_table_row(lines[index + 1])
        if headers is None or not _is_table_separator(separator):
            index += 1
            continue
        rows: list[list[str]] = []
        index += 2
        while index < len(lines):
            row = _split_table_row(lines[index])
            if row is None:
                break
            rows.append(row)
            index += 1
        tables.append((headers, rows))
    return tables


def _header_index(headers: list[str], patterns: tuple[str, ...]) -> int | None:
    """Return the first column whose heading expresses one of the concepts."""

    for index, header in enumerate(headers):
        if _has_any(header, patterns):
            return index
    return None


def _cell(row: list[str], index: int | None) -> str:
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def _ids_from_cell(value: str, prefix: str) -> set[str]:
    return set(re.findall(rf"\b{re.escape(prefix)}-\d+\b", value))


def _row_id(row: list[str], prefix: str) -> str:
    return next(iter(sorted(_ids_from_cell(" ".join(row), prefix))), "unknown")


def _has_concrete_nfr_signal(value: str) -> bool:
    """Reject adjective-only NFR rows while allowing operational controls."""

    return bool(
        re.search(
            r"(?:"
            r"\d+(?:\.\d+)?\s*(?:%|秒|毫秒|分钟|小时|天|次|个|条|元|倍)"
            r"|[<>≤≥]=?\s*\d"
            r"|\bP(?:50|75|90|95|99)\b"
            r"|零容忍|不得|必须|禁止|不允许|保留期|删除流程|字段审查"
            r"|故障注入|状态机|回读|抽样|固定环境|按.+统计|分层|阈值"
            r"|逐项|文案|下一步|阻断|安全扫描|负向|越权"
            r"|版本|责任|告警|熔断|回滚|权限隔离|最小化|脱敏|可复算|审计"
            r")",
            value,
            flags=re.IGNORECASE,
        )
    )


def _validate_prd_table_semantics(
    section_contents: dict[str, str],
    requirement_ids: set[str],
    acceptance_ids: set[str],
    errors: list[str],
) -> None:
    """Check row-level binding that heading-presence checks cannot prove."""

    requirement_tables = _markdown_tables(section_contents.get("requirements", ""))
    for headers, rows in requirement_tables:
        id_index = _header_index(headers, (r"\bID\b", r"需求\s*ID", r"requirement"))
        if id_index is None or not any(_ids_from_cell(_cell(row, id_index), "REQ") for row in rows):
            continue
        semantic_columns = {
            "priority/basis": _header_index(headers, (r"优先级", r"priority", r"依据")),
            "scope/status": _header_index(headers, (r"本期", r"范围", r"状态", r"scope", r"status")),
            "dependency": _header_index(headers, (r"依赖", r"dependenc")),
            "source/evidence": _header_index(headers, (r"来源", r"证据", r"source", r"evidence")),
        }
        seen: set[str] = set()
        for row in rows:
            row_ids = _ids_from_cell(_cell(row, id_index), "REQ")
            if not row_ids:
                continue
            identifier = sorted(row_ids)[0]
            for item in sorted(row_ids):
                if item in seen:
                    errors.append(f"requirements table contains duplicate ID: {item}")
                seen.add(item)
            for label, column in semantic_columns.items():
                if column is not None and not _cell(row, column):
                    errors.append(f"requirements row {identifier} is missing {label}")

    acceptance_map: dict[str, set[str]] = {}
    acceptance_tables = _markdown_tables(section_contents.get("acceptance", ""))
    for headers, rows in acceptance_tables:
        ac_index = _header_index(headers, (r"\bAC\b", r"验收\s*ID", r"acceptance"))
        if ac_index is None or not any(_ids_from_cell(_cell(row, ac_index), "AC") for row in rows):
            continue
        relation_index = _header_index(headers, (r"关联需求", r"需求", r"requirement", r"relation"))
        for row in rows:
            ac_ids = _ids_from_cell(_cell(row, ac_index), "AC")
            if not ac_ids:
                continue
            related = _ids_from_cell(_cell(row, relation_index), "REQ")
            for ac_id in ac_ids:
                acceptance_map[ac_id] = related
                unknown = sorted(related - requirement_ids)
                if unknown:
                    errors.append(
                        f"acceptance row {ac_id} references unknown requirements: {', '.join(unknown)}"
                    )

    ai_tables = _markdown_tables(section_contents.get("ai_rule_human", ""))
    for headers, rows in ai_tables:
        node_index = _header_index(headers, (r"节点", r"node", r"环节"))
        if node_index is None or not rows:
            continue
        semantic_columns = {
            "input": _header_index(headers, (r"输入", r"input")),
            "output": _header_index(headers, (r"输出", r"output")),
            "failure": _header_index(headers, (r"失败", r"异常", r"failure", r"error")),
            "version": _header_index(headers, (r"版本", r"version")),
            "permission": _header_index(headers, (r"权限", r"permission")),
            "human": _header_index(headers, (r"人工", r"human")),
        }
        for row in rows:
            if not _cell(row, node_index):
                continue
            node = _cell(row, node_index)
            for label, column in semantic_columns.items():
                if column is not None and not _cell(row, column):
                    errors.append(f"AI contract row {node} is missing {label}")

    nfr_tables = _markdown_tables(section_contents.get("nfr", ""))
    for headers, rows in nfr_tables:
        nfr_index = _header_index(headers, (r"NFR", r"非功能", r"维度", r"dimension"))
        if nfr_index is None or not rows:
            continue
        for row in rows:
            identifier = _row_id(row, "NFR")
            if identifier == "unknown":
                identifier = _cell(row, nfr_index) or "unknown NFR"
            if not _cell(row, nfr_index):
                continue
            semantic = " ".join(
                cell for index, cell in enumerate(row) if index != nfr_index
            )
            if not _has_concrete_nfr_signal(semantic):
                errors.append(
                    f"NFR row {identifier} must contain a measurable or operational signal"
                )

    release_tables = _markdown_tables(section_contents.get("release_rollback", ""))
    for headers, rows in release_tables:
        trigger_index = _header_index(headers, (r"触发", r"trigger"))
        action_index = _header_index(headers, (r"动作", r"action", r"回滚", r"rollback"))
        owner_index = _header_index(headers, (r"责任", r"负责人", r"owner"))
        if trigger_index is None and action_index is None and owner_index is None:
            continue
        for row in rows:
            if not any(row):
                continue
            trigger = _cell(row, trigger_index)
            action = _cell(row, action_index)
            owner = _cell(row, owner_index)
            if trigger_index is not None and (
                not trigger or re.fullmatch(r"(?:出现问题|有问题|发生异常|异常时|按需处理)", trigger)
            ):
                errors.append("release row must define a concrete trigger")
            if action_index is not None and (
                not action or re.fullmatch(r"(?:处理问题|及时处理|按需处理|采取措施)", action)
            ):
                errors.append("release row must define a concrete action or rollback")
            if owner_index is not None and not owner:
                errors.append("release row must define an owner")

    trace_tables = _markdown_tables(section_contents.get("traceability", ""))
    for headers, rows in trace_tables:
        req_index = _header_index(headers, (r"\bREQ\b", r"需求\s*ID", r"requirement"))
        ac_index = _header_index(headers, (r"\bAC\b", r"验收", r"acceptance"))
        if req_index is None or ac_index is None:
            continue
        for row in rows:
            trace_reqs = _ids_from_cell(_cell(row, req_index), "REQ")
            trace_acs = _ids_from_cell(_cell(row, ac_index), "AC")
            unknown_reqs = sorted(trace_reqs - requirement_ids)
            unknown_acs = sorted(trace_acs - acceptance_ids)
            if unknown_reqs:
                errors.append(f"traceability references unknown requirements: {', '.join(unknown_reqs)}")
            if unknown_acs:
                errors.append(f"traceability references unknown acceptance IDs: {', '.join(unknown_acs)}")
            for ac_id in sorted(trace_acs):
                related = acceptance_map.get(ac_id)
                if related and not related.intersection(trace_reqs):
                    errors.append(
                        f"traceability row for {ac_id} does not include its linked requirement"
                    )


def lint_text(text: str) -> dict:
    errors: list[str] = []
    checks: dict[str, bool] = {}
    section_contents: dict[str, str] = {}
    for check_id, alternatives in REQUIRED_CHECKS.items():
        present = any(
            _heading_title(line) is not None
            and any(_title_matches(_heading_title(line), alternative) for alternative in alternatives)
            for line in text.splitlines()
        )
        checks[check_id] = present
        if not present:
            label = check_id.replace("_", " ")
            errors.append(f"{label} section is missing")
        else:
            content = _section_content(text, alternatives)
            section_contents[check_id] = content
            if not _has_body(content):
                errors.append(f"{check_id.replace('_', ' ')} section has no body")

    source_content = section_contents.get("source_boundary", "")
    for token in ("historical_fact", "reconstruction", "new_validation", "pending_assumption", "result_claim"):
        if token not in source_content:
            errors.append(f"source boundary is missing evidence tag: {token}")
    if not _has_any(source_content, (r"source_refs", r"来源定位", r"来源引用")):
        errors.append("source boundary must define source_refs or a source locator")
    revision_content = section_contents.get("revision_record", "")
    for label, patterns in {
        "version": (r"版本", r"version"),
        "status": (r"状态", r"status"),
        "change summary": (r"变更", r"change"),
        "owner": (r"责任人", r"负责人", r"owner"),
    }.items():
        if not _has_any(revision_content, patterns):
            errors.append(f"revision record must include {label}")

    requirements_content = section_contents.get("requirements", "")
    requirement_ids = set(re.findall(r"\bREQ-\d+\b", requirements_content))
    if not requirement_ids:
        errors.append("requirements list must contain REQ- identifiers")
    elif len(re.findall(r"\bREQ-\d+\b", requirements_content)) != len(requirement_ids):
        duplicates = sorted(
            identifier
            for identifier, count in Counter(re.findall(r"\bREQ-\d+\b", requirements_content)).items()
            if count > 1
        )
        errors.append(f"requirements list contains duplicate IDs: {', '.join(duplicates)}")
    for label, patterns in {
        "priority basis": (r"优先级", r"priority"),
        "dependency": (r"依赖", r"dependenc"),
        "scope or status": (r"本期", r"范围", r"状态", r"scope", r"status"),
    }.items():
        if not _has_any(requirements_content, patterns):
            errors.append(f"requirements list must include {label}")

    scope_content = section_contents.get("scope", "")
    if not _has_any(scope_content, (r"非目标", r"不在范围", r"不做", r"non-goal")):
        errors.append("scope must state non-goals or out-of-scope items")
    if not _has_any(scope_content, (r"重开", r"重新评估", r"重新确认", r"reopen")):
        errors.append("scope must state reopening or re-evaluation conditions")

    field_content = section_contents.get("fields_state_permission", "")
    for label, patterns in {
        "fields": (r"字段", r"field"),
        "state": (r"状态", r"state"),
        "permission": (r"权限", r"permission"),
        "editability": (r"可编辑", r"编辑性", r"edit"),
    }.items():
        if not _has_any(field_content, patterns):
            errors.append(f"fields/state/permission section must include {label}")

    ai_content = section_contents.get("ai_rule_human", "")
    for label, patterns in {
        "input": (r"输入", r"input"),
        "output": (r"输出", r"output"),
        "failure": (r"失败", r"failure", r"error"),
        "human takeover": (r"人工", r"human"),
        "version": (r"版本", r"version"),
        "permission": (r"权限", r"permission"),
    }.items():
        if not _has_any(ai_content, patterns):
            errors.append(f"AI responsibility contract missing: {label}")

    acceptance_content = section_contents.get("acceptance", "")
    for label, patterns in {
        "condition": (r"条件", r"前置", r"given"),
        "action": (r"动作", r"操作", r"when"),
        "expected result": (r"预期", r"expected"),
        "failure handling": (r"失败", r"异常", r"failure"),
        "owner": (r"责任", r"负责人", r"owner"),
    }.items():
        if not _has_any(acceptance_content, patterns):
            errors.append(f"acceptance must include {label}")
    for headers, rows in _markdown_tables(acceptance_content):
        header_indexes: dict[str, int | None] = {}
        for label, patterns in {
            "condition": (r"条件", r"前置", r"given"),
            "action": (r"动作", r"操作", r"when"),
            "expected result": (r"预期", r"expected"),
            "failure handling": (r"失败", r"异常", r"failure"),
            "owner": (r"责任", r"负责人", r"owner"),
        }.items():
            header_indexes[label] = next(
                (index for index, header in enumerate(headers) if _has_any(header, patterns)),
                None,
            )
        for row in rows:
            if not any(re.search(r"\bAC-\d+\b", cell) for cell in row):
                continue
            for label, index in header_indexes.items():
                if index is None or index >= len(row) or not row[index]:
                    identifier = next(
                        (cell for cell in row if re.search(r"\bAC-\d+\b", cell)),
                        "unknown AC",
                    )
                    errors.append(f"acceptance row {identifier} is missing {label}")

    nfr_content = section_contents.get("nfr", "")
    if not _has_any(nfr_content, (r"性能", r"可靠性", r"安全", r"权限", r"审计", r"可观察性", r"降级")):
        errors.append("NFR must include an executable quality dimension")
    if not _has_any(nfr_content, (r"责任", r"验证", r"测量", r"阈值", r"分位", r"口径", r"环境", r"验收", r"trigger")):
        errors.append("NFR must include measurement, validation, threshold, or ownership details")

    release_content = section_contents.get("release_rollback", "")
    release_requirements = {
        "triggers": (r"触发", r"trigger"),
        "ownership": (r"责任", r"负责人", r"owner"),
        "rollback": (r"回滚", r"rollback"),
        "receipt": (r"回执", r"receipt"),
    }
    for label, patterns in release_requirements.items():
        if not _has_any(release_content, patterns):
            errors.append(f"release plan must define {label}")

    traceability_content = section_contents.get("traceability", "")
    trace_requirement_ids = set(re.findall(r"\bREQ-\d+\b", traceability_content))
    trace_acceptance_ids = set(re.findall(r"\bAC-\d+\b", traceability_content))
    acceptance_ids = set(re.findall(r"\bAC-\d+\b", acceptance_content))
    if not trace_requirement_ids or not trace_acceptance_ids:
        errors.append("traceability must contain REQ- and AC- identifiers")
    if requirement_ids and not requirement_ids.issubset(trace_requirement_ids):
        missing = sorted(requirement_ids - trace_requirement_ids)
        errors.append(f"traceability is missing requirements: {', '.join(missing)}")
    if acceptance_ids and not acceptance_ids.issubset(trace_acceptance_ids):
        missing = sorted(acceptance_ids - trace_acceptance_ids)
        errors.append(f"traceability is missing acceptance IDs: {', '.join(missing)}")
    if trace_requirement_ids and not trace_requirement_ids.issubset(requirement_ids):
        unknown = sorted(trace_requirement_ids - requirement_ids)
        errors.append(f"traceability references unknown requirements: {', '.join(unknown)}")
    if trace_acceptance_ids and not trace_acceptance_ids.issubset(acceptance_ids):
        unknown = sorted(trace_acceptance_ids - acceptance_ids)
        errors.append(f"traceability references unknown acceptance IDs: {', '.join(unknown)}")
    _validate_prd_table_semantics(
        section_contents,
        requirement_ids,
        acceptance_ids,
        errors,
    )
    for label, patterns in {
        "function mapping": (r"功能", r"页面", r"function"),
        "event or evaluation mapping": (r"埋点", r"评测", r"event", r"eval"),
        "release/version mapping": (r"发布", r"版本", r"回滚", r"release", r"rollback"),
        "feedback or regression mapping": (r"反馈", r"回归", r"feedback", r"regression"),
    }.items():
        if not _has_any(traceability_content, patterns):
            errors.append(f"traceability must include {label}")

    conditional_content = "\n".join(
        _section_content(text, alternatives)
        for alternatives in (("核心章节与条件声明",), ("范围与条件章节",))
    )
    for term in CONDITIONAL_SECTION_TERMS:
        if term in text and term not in conditional_content:
            errors.append(f"conditional section requires applicability declaration: {term}")
    if any(term in text for term in CONDITIONAL_SECTION_TERMS) and not _has_any(
        conditional_content,
        (r"适用", r"不适用", r"原因", r"条件"),
    ):
        errors.append("conditional section must state applicability or non-applicability reasons")
    if "合规" in text and not re.search(r"人工(?:复核|审核|接管|审批)", text):
        errors.append("human review is required for compliance references")
    for line_number, line in enumerate(text.splitlines(), start=1):
        if re.search(r"(?:大于|超过|不少于|至少)[^\n<>]{0,24}<\s*\d", line) or re.search(r"(?:小于|低于|不超过)[^\n<>]{0,24}>\s*\d", line):
            errors.append(f"contradictory comparison wording/operator at line {line_number}")
    for pattern in PROHIBITED_MIGRATION_PATTERNS:
        match = pattern.search(text)
        if match:
            errors.append(f"prohibited migration fact: {match.group(0)}")
    if "思维链" in text or "chain of thought" in text.lower():
        errors.append("hidden reasoning must not be included in a Few-shot reference")

    return {"ok": not errors, "checks": checks, "errors": errors}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--file", dest="file_path", type=Path)
    parser.add_argument("--json", action="store_true", help="kept for a stable script interface")
    args = parser.parse_args(argv)
    try:
        path = args.file_path or args.skill_root / "references/prd-fewshot-intelligent-document-platform.md"
        result = lint_text(_safe_read(path))
        result["file"] = str(path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 2
    except Exception as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
