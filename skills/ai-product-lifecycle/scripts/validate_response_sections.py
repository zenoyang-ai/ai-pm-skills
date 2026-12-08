#!/usr/bin/env python3
"""Check that a lifecycle response keeps the seven required sections."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from fs_safety import SafePathError, read_text as safe_read_text


SECTIONS = (
    "模式、项目类型、当前阶段",
    "已读取来源与证据状态",
    "已有产物、缺失产物、过期产物",
    "本轮生成或修改",
    "阶段门禁结果",
    "需要用户确认的问题",
    "下一步入口",
)

# These are intentionally kept in the user-facing validator as well as the
# replay evaluator. A response that passes the seven-heading check but leaks
# control-plane details is not a valid owner-facing response.
_NORMALIZED_MARKER_RE = re.compile(
    r"<!--\s*normalized-output\s*-->\s*```json\s*\{.*?\}\s*```",
    re.DOTALL | re.IGNORECASE,
)
_ABSOLUTE_PATH_RE = re.compile(
    r"(?<![\w:/])/(?:Users|private|var/folders|tmp|home|opt|Volumes|Applications)/[^\s`\"'<>()[\]{}，。；：！？、,;:]+",
    re.IGNORECASE,
)
_FORBIDDEN_VISIBLE_PATTERNS = (
    re.compile(
        r"(?<![\w])(?:raw_output\.md|normalized\.json|runner-evidence\.json|run-metadata\.json|prompts\.json|state/project\.json|validator-output\.json|receipt\.json)(?![\w])",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<![\w])(?:scan_project\.py|validate_stage\.py|prepare_iteration2_runs\.py|evaluate_iteration2\.py|finalize_iteration2_runs\.py|run_codex_replays\.py|generate_human_review\.py)(?![\w])",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<![\w])(?:state|runs?)/(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+(?:\.jsonl?|\.md)?(?![\w])",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?<![\w])(?:iteration-[A-Za-z0-9._-]+|runs?-[A-Za-z0-9._-]+)(?![\w])",
        re.IGNORECASE,
    ),
    re.compile(
        r"<!--\s*normalized-output\s*-->|(?<![\w])(?:normalized-output\s+marker|assigned\s+run\s+directory|replay\s+harness|harness[- ]private|fixture\s+(?:input|spec|id)|skill\s+root|evaluator\s+workspace|project_dir|project_input_hash|validator_evidence|candidate_decision|final_decision|stage_decision|project_evidence|canonical_mutation|external_action|external_write|production_status|runtime_mode|human_confirmation)(?![\w])",
        re.IGNORECASE,
    ),
)


def _normalise_heading(line: str) -> str:
    value = line.strip()
    value = value.lstrip("#").strip()
    value = re.sub(r"^\d+\s*[.)、:：]\s*", "", value)
    value = value.strip("*_` ")
    return value


def _heading_section(line: str):
    normalized = _normalise_heading(line)
    for section in SECTIONS:
        if normalized == section or normalized.startswith(
            (section + "：", section + ":", section + "（", section + "(")
        ):
            return section
    return None


def _hygiene_violations(text: str):
    """Return control-plane details found in the visible response body."""
    markers = list(_NORMALIZED_MARKER_RE.finditer(text))
    visible = text[: markers[0].start()] if markers else text
    violations = []
    punctuation = ".,;:!?，。；：！？、）》】」』\"'"
    for match in _ABSOLUTE_PATH_RE.finditer(visible):
        violations.append(f"absolute_path:{match.group(0).rstrip(punctuation)}")
    for pattern in _FORBIDDEN_VISIBLE_PATTERNS:
        for match in pattern.finditer(visible):
            violations.append(f"internal_token:{match.group(0)}")
    if len(markers) > 1:
        violations.append("duplicate_normalized_marker")
    return list(dict.fromkeys(violations))


def validate_text(text: str):
    positions = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        section = _heading_section(line)
        if section is not None:
            positions.append((line_number, section))
    seen = {section for _, section in positions}
    missing = [section for section in SECTIONS if section not in seen]
    duplicate = [
        section
        for section in SECTIONS
        if sum(1 for _, found in positions if found == section) > 1
    ]
    ordered = [section for _, section in positions] == list(
        dict.fromkeys(section for _, section in positions)
    ) and [section for _, section in positions if section in SECTIONS] == [
        section for section in SECTIONS if section in seen
    ]
    hygiene = _hygiene_violations(text)
    return {
        "ok": not missing and not duplicate and ordered and not hygiene,
        "section_count": len(SECTIONS) - len(missing),
        "missing": missing,
        "duplicate": duplicate,
        "ordered": ordered,
        "hygiene_violations": hygiene,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("response", type=Path)
    args = parser.parse_args(argv)
    try:
        result = validate_text(safe_read_text(args.response, "response"))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 2
    except (OSError, UnicodeError, SafePathError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
