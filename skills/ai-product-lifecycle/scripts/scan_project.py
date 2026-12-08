#!/usr/bin/env python3
"""Scan project documents and emit a deterministic lifecycle evidence summary."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path


SUPPORTED_SUFFIXES = {".md", ".markdown", ".json", ".yaml", ".yml", ".txt", ".csv"}
SKIPPED_DIRECTORIES = {"state", "audits", "references"}
STAGE_RE = re.compile(
    r"(?<![A-Za-z0-9])F(?:0[0-9]|1[0-5])S?(?![A-Za-z0-9])", re.IGNORECASE
)
EVIDENCE_RE = re.compile(
    r"\b(?:evidence[_ -]?tags?|evidence)\b\s*[\"']?\s*[:=]\s*[\"']?"
    r"([A-Za-z][A-Za-z0-9_-]*)",
    re.IGNORECASE,
)
EVIDENCE_CONTEXT_RE = re.compile(
    r"\b(?:evidence[_ -]?tags?|evidence)\b.{0,100}", re.IGNORECASE | re.DOTALL
)
EVIDENCE_VALUE_RE = re.compile(
    r"\b(?:historical_fact|reconstruction|new_validation|pending_assumption|"
    r"result_claim|internal|local|replay|production|source_verified|observed|"
    r"replayed|live)\b",
    re.IGNORECASE,
)
ARTIFACT_VALUE_RE = re.compile(
    r"\b(?:artifact[_ -]?type|artifactType)\b\s*[\"']?\s*[:=]\s*"
    r"[\"']?([A-Za-z][A-Za-z0-9_-]*)",
    re.IGNORECASE,
)
CONFLICT_RE = re.compile(r"conflict|contradict|矛盾|冲突", re.IGNORECASE)
GAP_RE = re.compile(
    r"\bgap\b|\bmissing\b|\bunknown\b|\btodo\b|\btbd\b|缺口|缺失|待补充|未解决",
    re.IGNORECASE,
)

EVIDENCE_ALIASES = {
    "historical_fact": "historical_fact",
    "reconstruction": "reconstruction",
    "new_validation": "new_validation",
    "pending_assumption": "pending_assumption",
    "result_claim": "result_claim",
    "internal": "internal",
    "local": "local",
    "replay": "replay",
    "production": "production",
    "source_verified": "internal",
    "observed": "internal",
    "replayed": "replay",
    "live": "production",
}

ARTIFACT_KEYWORDS = {
    "ai_tech_package": ("ai tech package", "ai_tech_package"),
    "architecture": ("architecture", "架构"),
    "audit_report": ("audit report", "audit_report"),
    "data_flow": ("data flow", "data_flow"),
    "dataset": ("dataset", "data set"),
    "decision_log": ("decision log", "decision_log"),
    "design_spec": ("design spec", "design_spec"),
    "evaluation_plan": ("evaluation plan", "evaluation_plan"),
    "evaluation_report": ("evaluation report", "evaluation_report"),
    "experiment": ("experiment",),
    "journey_map": ("journey map", "journey_map"),
    "launch_plan": ("launch plan", "launch_plan"),
    "opportunity_brief": ("opportunity brief", "opportunity_brief"),
    "prd": ("prd", "product requirements document"),
    "problem_brief": ("problem brief", "problem_brief"),
    "prototype": ("prototype",),
    "release_note": ("release note", "release_note"),
    "requirements": ("requirements",),
    "risk_register": ("risk register", "risk_register"),
    "runbook": ("runbook",),
    "user_research": ("user research", "user_research"),
    "ux_spec": ("ux spec", "ux_spec"),
}

ROUTE_SIGNALS = {
    "agent": ("agent", "tool contract", "tool_contract", "intent", "slot", "工具契约", "意图", "槽位"),
    "rag": ("retrieval", "embedding", "chunk", "citation", "knowledge base", "召回", "向量", "引用", "知识库"),
    "generation_workflow": ("template", "variable", "platform rule", "模板", "变量", "平台规则"),
    "ai_workbench": ("artifact", "steprun", "step run", "coordinator", "replay", "export", "人工门禁"),
    "knowledge_graph": ("entity", "relation", "provenance", "graph traversal", "实体", "关系", "溯源", "图谱"),
    "sft": ("sft", "fine-tun", "fine tun", "checkpoint", "training set", "训练集", "微调", "checkpoint"),
}
OVERLAY_SIGNALS = {
    "retrieval": ("retrieval", "embedding", "chunk", "rerank", "召回", "向量", "检索"),
    "generation": ("generation", "template", "variable", "生成", "模板", "变量"),
    "agent_actions": ("tool call", "tool_contract", "agent", "工具调用", "工具契约"),
    "graph": ("entity", "relation", "provenance", "实体", "关系", "溯源"),
    "training": ("sft", "fine-tun", "checkpoint", "training set", "微调", "训练集"),
    "workbench": ("step run", "replay", "artifact", "replay", "工作台", "回放"),
    "multimodal": ("multimodal", "image", "audio", "video", "ocr", "cv", "多模态", "图片", "音频", "视频", "扫描件"),
    "growth": ("pricing", "subscription", "acquisition", "retention", "channel", "cac", "ltv", "定价", "订阅", "获客", "留存", "渠道", "漏斗"),
    "voice_realtime": ("voice", "speech", "realtime", "latency", "interrupt", "语音", "实时", "延迟", "打断", "流式", "通话", "对话延迟"),
}
VALID_ROUTES = set(ROUTE_SIGNALS) | {"general", "auto"}

ARTIFACT_ALIASES = {
    "architecture": ("architecture", "架构"),
    "data_flow": ("data flow", "data_flow", "数据流"),
    "product_structure": ("product structure", "product_structure", "产品结构"),
    "prd": ("prd", "product requirements document", "产品需求文档"),
    "prototype": ("prototype", "原型"),
    "evaluation_report": ("evaluation report", "evaluation_report", "评测报告", "评估报告"),
    "evaluation_set": ("evaluation set", "evaluation_set", "评测集", "评估集"),
    "user_research": ("user research", "user_research", "用户研究", "访谈", "问卷"),
    "requirements_backlog": ("requirements backlog", "需求池", "backlog"),
    "risk_register": ("risk register", "risk_register", "风险台账"),
    "rollout_plan": ("rollout plan", "灰度方案"),
    "monitoring_plan": ("monitoring plan", "监控方案"),
    "rollback_plan": ("rollback plan", "回滚方案"),
    "runtime_evidence": ("runtime evidence", "runtime_evidence", "运行证据", "部署证据"),
}


class ScanError(ValueError):
    """A project cannot be scanned."""


def _stage_sort_key(stage):
    number = int(stage[1:3])
    return number, 1 if stage.endswith("S") else 0, stage


def _normalise_evidence(value):
    return EVIDENCE_ALIASES.get(value.strip().lower().replace("-", "_"))


def _normalise_artifact(value):
    return value.strip().lower().replace("-", "_").replace(" ", "_")


def _extract_stages(text):
    stages = {match.group(0).upper() for match in STAGE_RE.finditer(text)}
    return sorted(stages, key=_stage_sort_key)


def _extract_evidence_tags(text):
    tags = set()
    for match in EVIDENCE_RE.finditer(text):
        canonical = _normalise_evidence(match.group(1))
        if canonical:
            tags.add(canonical)
    for context in EVIDENCE_CONTEXT_RE.finditer(text):
        for value_match in EVIDENCE_VALUE_RE.finditer(context.group(0)):
            canonical = _normalise_evidence(value_match.group(0))
            if canonical:
                tags.add(canonical)
    return sorted(tags)


def _extract_artifact_types(text):
    """Extract artifact candidates from text, not verified artifacts.

    The field remains for backwards compatibility. A keyword or metadata hit is
    only a lead for the model; stage completeness must use canonical records.
    """
    artifact_types = {
        _normalise_artifact(match.group(1)) for match in ARTIFACT_VALUE_RE.finditer(text)
    }
    lower_text = text.lower()
    for artifact_type, keywords in ARTIFACT_KEYWORDS.items():
        if any(keyword.lower() in lower_text for keyword in keywords):
            artifact_types.add(artifact_type)
    return sorted(artifact_types)


def _reject_duplicate_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_nonfinite_constant(value):
    """Reject non-standard JSON numbers before they enter evidence state."""
    raise ValueError(f"non-finite JSON number is not allowed: {value}")


def _safe_project_file(root, relative_path, unsafe_files):
    """Resolve one project-relative regular file without following links.

    The document walker already uses directory descriptors with O_NOFOLLOW,
    but state and registry files are read by direct path. Check every path
    component here so a symlinked parent directory cannot route evidence
    outside the project.
    """
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        _record_unsafe(unsafe_files, relative, "path_escape")
        return None
    current = root
    parts = [part for part in relative.parts if part not in ("", ".")]
    for index, part in enumerate(parts):
        current = current / part
        try:
            component = os.lstat(current)
        except FileNotFoundError:
            return None
        except OSError:
            _record_unsafe(unsafe_files, relative, "path_error")
            return None
        if stat.S_ISLNK(component.st_mode):
            _record_unsafe(unsafe_files, relative, "symlink")
            return None
        is_final = index == len(parts) - 1
        if not is_final:
            if not stat.S_ISDIR(component.st_mode):
                _record_unsafe(unsafe_files, relative, "non_directory")
                return None
            continue
        if not stat.S_ISREG(component.st_mode):
            _record_unsafe(unsafe_files, relative, _non_regular_reason(component))
            return None
        if component.st_nlink > 1:
            _record_unsafe(unsafe_files, relative, "hardlink")
            return None
    return current


def _safe_read_json(path, label, unsafe_files):
    """Read a regular JSON file without following links or hard links."""
    if path is None:
        return None
    file_descriptor = None
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        file_descriptor = os.open(path, flags)
        opened_stat = os.fstat(file_descriptor)
        if not stat.S_ISREG(opened_stat.st_mode):
            _record_unsafe(unsafe_files, Path(label), _non_regular_reason(opened_stat))
            return None
        if opened_stat.st_nlink > 1:
            _record_unsafe(unsafe_files, Path(label), "hardlink")
            return None
        with os.fdopen(file_descriptor, "r", encoding="utf-8") as handle:
            file_descriptor = None
            return json.load(
                handle,
                object_pairs_hook=_reject_duplicate_json_keys,
                parse_constant=_reject_nonfinite_constant,
            )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        _record_unsafe(unsafe_files, Path(label), "invalid_json")
        return None
    finally:
        if file_descriptor is not None:
            os.close(file_descriptor)


def _safe_sha256(path, label, unsafe_files):
    """Hash a regular project file without following a replaced symlink."""
    file_descriptor = None
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        file_descriptor = os.open(path, flags)
        opened_stat = os.fstat(file_descriptor)
        if not stat.S_ISREG(opened_stat.st_mode):
            _record_unsafe(unsafe_files, Path(label), _non_regular_reason(opened_stat))
            return None
        if opened_stat.st_nlink > 1:
            _record_unsafe(unsafe_files, Path(label), "hardlink")
            return None
        digest = hashlib.sha256()
        with os.fdopen(file_descriptor, "rb") as handle:
            file_descriptor = None
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        _record_unsafe(unsafe_files, Path(label), "read_error")
        return None
    finally:
        if file_descriptor is not None:
            os.close(file_descriptor)


def _artifact_source_path(root, reference, unsafe_files):
    """Return a safe local source path; external URIs remain unverified."""
    if not isinstance(reference, str) or not reference.strip():
        return None
    value = reference.strip()
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", value):
        return None
    source_token = re.split(r"[#:]", value, maxsplit=1)[0].strip()
    if not source_token:
        return None
    return _safe_project_file(root, source_token, unsafe_files)


def _record_invalid_artifact(invalid_artifacts, index, record, reason):
    invalid_artifacts.append(
        {
            "index": index,
            "artifact_id": record.get("artifact_id") if isinstance(record, dict) else None,
            "reason": reason,
        }
    )


def _dependency_cycle_ids(records):
    """Return IDs participating in self-references or dependency cycles."""
    graph = {
        record["artifact_id"]: list(record.get("input_artifacts", []))
        for record in records
    }
    cycle_ids = set()
    colors = {}
    stack = []

    def visit(artifact_id):
        color = colors.get(artifact_id, 0)
        if color == 1:
            cycle_ids.update(stack[stack.index(artifact_id) :])
            return
        if color == 2:
            return
        colors[artifact_id] = 1
        stack.append(artifact_id)
        for dependency_id in graph[artifact_id]:
            if dependency_id in graph:
                visit(dependency_id)
        stack.pop()
        colors[artifact_id] = 2

    for artifact_id in sorted(graph):
        visit(artifact_id)
    return cycle_ids


def _load_verified_artifacts(root, unsafe_files, registry):
    """Return only accepted artifact records whose files are safe and present.

    Documents discovered by keyword are intentionally not enough to satisfy a
    stage. This function is the canonical evidence path for stage inference.
    """
    artifacts_path = _safe_project_file(
        root, Path("state") / "artifacts.json", unsafe_files
    )
    payload = _safe_read_json(artifacts_path, "state/artifacts.json", unsafe_files)
    if not isinstance(payload, list):
        return [], []

    stage_entries = registry.get("stages", []) if isinstance(registry, dict) else []
    known_stage_ids = {
        str(stage.get("id", "")).strip().upper()
        for stage in stage_entries
        if isinstance(stage, dict) and str(stage.get("id", "")).strip()
    }
    raw_evidence_tags = registry.get("evidence_tags", []) if isinstance(registry, dict) else []
    valid_evidence_tags = {
        str(tag).strip().lower()
        for tag in raw_evidence_tags
        if isinstance(tag, str) and tag.strip()
    }

    # Pick only the latest stage/type version. A stale or malformed latest
    # version must not let an older accepted record bypass the gate.
    latest_by_stage_type = {}
    duplicate_ids = set()
    seen_ids = set()
    for record in payload:
        if not isinstance(record, dict):
            continue
        artifact_id = record.get("artifact_id")
        if isinstance(artifact_id, str) and artifact_id.strip():
            normalized_id = artifact_id.strip()
            if normalized_id in seen_ids:
                duplicate_ids.add(normalized_id)
            seen_ids.add(normalized_id)
        stage_id = record.get("stage_id")
        artifact_type = record.get("type")
        version = record.get("version")
        if (
            isinstance(stage_id, str)
            and isinstance(artifact_type, str)
            and isinstance(version, int)
            and not isinstance(version, bool)
            and version > 0
        ):
            key = (stage_id.strip().upper(), artifact_type.strip().lower())
            previous = latest_by_stage_type.get(key)
            if previous is None or version > previous[0]:
                latest_by_stage_type[key] = (version, record)

    invalid_artifacts = []
    verified = []
    for index, record in enumerate(payload):
        if not isinstance(record, dict):
            _record_invalid_artifact(invalid_artifacts, index, record, "record_not_object")
            continue
        if record.get("status") != "accepted":
            continue
        acceptance = record.get("acceptance")
        if not isinstance(acceptance, dict) or acceptance.get("result") != "accepted":
            _record_invalid_artifact(invalid_artifacts, index, record, "acceptance_not_accepted")
            continue
        stage_id = record.get("stage_id")
        artifact_type = record.get("type")
        relative = record.get("path")
        if not isinstance(stage_id, str) or stage_id.strip().upper() not in known_stage_ids:
            _record_invalid_artifact(invalid_artifacts, index, record, "unknown_stage")
            continue
        if not isinstance(artifact_type, str) or not artifact_type.strip():
            _record_invalid_artifact(invalid_artifacts, index, record, "missing_type")
            continue
        artifact_type = artifact_type.strip().lower()
        latest = latest_by_stage_type.get((stage_id.strip().upper(), artifact_type))
        if latest is None:
            _record_invalid_artifact(invalid_artifacts, index, record, "invalid_version")
            continue
        if latest[1] is not record:
            continue
        artifact_id = record.get("artifact_id")
        if not isinstance(artifact_id, str) or not artifact_id.strip():
            _record_invalid_artifact(invalid_artifacts, index, record, "missing_artifact_id")
            continue
        artifact_id = artifact_id.strip()
        if artifact_id in duplicate_ids:
            _record_invalid_artifact(invalid_artifacts, index, record, "duplicate_artifact_id")
            continue
        if not isinstance(record.get("title"), str) or not record["title"].strip():
            _record_invalid_artifact(invalid_artifacts, index, record, "missing_title")
            continue
        version = record.get("version")
        if not isinstance(version, int) or isinstance(version, bool) or version <= 0:
            _record_invalid_artifact(invalid_artifacts, index, record, "invalid_version")
            continue
        evidence_tag = record.get("evidence_tag")
        if not isinstance(evidence_tag, str) or evidence_tag.strip().lower() not in valid_evidence_tags:
            _record_invalid_artifact(invalid_artifacts, index, record, "invalid_evidence_tag")
            continue
        source_refs = record.get("source_refs")
        if not isinstance(source_refs, list) or not source_refs or not all(
            isinstance(reference, str) and reference.strip() for reference in source_refs
        ):
            _record_invalid_artifact(invalid_artifacts, index, record, "invalid_source_refs")
            continue
        local_source_count = sum(
            _artifact_source_path(root, reference, unsafe_files) is not None
            for reference in source_refs
        )
        if local_source_count == 0:
            _record_invalid_artifact(invalid_artifacts, index, record, "no_local_source_ref")
            continue
        input_artifacts = record.get("input_artifacts")
        if not isinstance(input_artifacts, list) or not all(
            isinstance(item, str) and item.strip() for item in input_artifacts
        ):
            _record_invalid_artifact(invalid_artifacts, index, record, "invalid_input_artifacts")
            continue
        input_artifacts = [item.strip() for item in input_artifacts]
        content_hash = record.get("content_hash")
        if (
            not isinstance(content_hash, str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", content_hash.strip().lower())
        ):
            _record_invalid_artifact(invalid_artifacts, index, record, "invalid_content_hash")
            continue
        if not isinstance(relative, str) or not relative.strip():
            _record_invalid_artifact(invalid_artifacts, index, record, "missing_path")
            continue
        candidate = Path(relative)
        if candidate.is_absolute() or ".." in candidate.parts:
            _record_invalid_artifact(invalid_artifacts, index, record, "path_escape")
            continue
        target = _safe_project_file(root, candidate, unsafe_files)
        if target is None:
            _record_invalid_artifact(invalid_artifacts, index, record, "unsafe_or_missing_path")
            continue
        actual_hash = _safe_sha256(target, candidate.as_posix(), unsafe_files)
        if actual_hash is None or content_hash.strip().lower() != f"sha256:{actual_hash}":
            _record_invalid_artifact(invalid_artifacts, index, record, "content_hash_mismatch")
            continue
        verified.append(
            {
                "_index": index,
                "stage_id": stage_id.strip().upper(),
                "type": artifact_type,
                "path": candidate.as_posix(),
                "artifact_id": artifact_id,
                "version": version,
                "input_artifacts": input_artifacts,
                "covered_requirements": record.get("covered_requirements", []),
            }
        )

    verified_by_id = {record["artifact_id"]: record for record in verified}
    dependency_invalid_ids = set()
    for record in verified:
        missing_dependencies = [
            dependency_id
            for dependency_id in record["input_artifacts"]
            if dependency_id not in verified_by_id
        ]
        if missing_dependencies:
            dependency_invalid_ids.add(record["artifact_id"])
            _record_invalid_artifact(
                invalid_artifacts,
                record["_index"],
                payload[record["_index"]],
                "unverified_dependency",
            )

    cycle_ids = _dependency_cycle_ids(verified)
    for record in verified:
        if record["artifact_id"] in cycle_ids:
            dependency_invalid_ids.add(record["artifact_id"])
            _record_invalid_artifact(
                invalid_artifacts,
                record["_index"],
                payload[record["_index"]],
                "cyclic_dependency",
            )

    public_verified = [
        {
            key: value
            for key, value in record.items()
            if not key.startswith("_") and key != "input_artifacts"
        }
        for record in verified
        if record["artifact_id"] not in dependency_invalid_ids
    ]
    return public_verified, invalid_artifacts


def _extract_findings(text, relative_path):
    conflicts = []
    gaps = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        finding = {"line": line_number, "path": relative_path, "text": stripped}
        if CONFLICT_RE.search(stripped):
            conflicts.append(finding)
        if GAP_RE.search(stripped):
            gaps.append(finding)
    return conflicts, gaps


def _load_stage_registry(root, unsafe_files):
    project_registry = _safe_project_file(
        root, Path("references") / "stage-registry.json", unsafe_files
    )
    candidates = [
        (project_registry, "references/stage-registry.json"),
        (Path(__file__).resolve().parents[1] / "references" / "stage-registry.json", "skill registry"),
    ]
    for candidate, label in candidates:
        registry = _safe_read_json(
            candidate,
            label,
            unsafe_files if candidate == project_registry else [],
        )
        if isinstance(registry, dict) and isinstance(registry.get("stages"), list):
            return registry, candidate
    return {"stages": []}, None


def _artifact_aliases(artifact_type, name):
    aliases = set(ARTIFACT_ALIASES.get(artifact_type, ()))
    aliases.add(artifact_type.replace("_", " "))
    aliases.add(name)
    return tuple(item.lower() for item in aliases if isinstance(item, str) and item.strip())


def _scan_requirement_items(raw_requirements):
    if not isinstance(raw_requirements, list):
        return []
    items = []
    for item in raw_requirements:
        if isinstance(item, str) and item.strip():
            items.append({"type": item.strip(), "name": item.strip()})
        elif isinstance(item, dict):
            artifact_type = item.get("type", item.get("artifact_type", item.get("artifactType")))
            if isinstance(artifact_type, str) and artifact_type.strip():
                items.append(
                    {
                        "type": artifact_type.strip(),
                        "name": str(item.get("name", artifact_type)).strip(),
                    }
                )
    return items


def _route_override_requirements(registry, route, stage_id):
    if not isinstance(registry, dict) or not isinstance(route, str):
        return []
    route_overrides = registry.get("route_overrides", {})
    if not isinstance(route_overrides, dict):
        return []
    route_config = route_overrides.get(route.strip().lower(), {})
    if not isinstance(route_config, dict):
        return []
    stage_config = route_config.get(stage_id, {})
    if not isinstance(stage_config, dict):
        return []
    return _scan_requirement_items(stage_config.get("required_artifacts", []))


def _overlay_override_requirements(registry, overlays, stage_id):
    requirements = []
    if not isinstance(registry, dict) or not isinstance(overlays, list):
        return requirements
    configs = registry.get("capability_overlays", {})
    if not isinstance(configs, dict):
        return requirements
    for overlay in sorted({str(item).strip().lower().replace("-", "_") for item in overlays if str(item).strip()}):
        config = configs.get(overlay, {})
        if not isinstance(config, dict):
            continue
        stage_config = config.get(stage_id, {})
        if isinstance(stage_config, dict):
            requirements.extend(_scan_requirement_items(stage_config.get("required_artifacts", [])))
    return requirements


def _conditional_override_requirements(registry, context_tags, assurance_profile, stage_id):
    requirements = []
    if not isinstance(registry, dict):
        return requirements
    configs = registry.get("conditional_artifacts", {})
    if not isinstance(configs, dict):
        return requirements
    normalized_tags = {
        str(item).strip().lower().replace("-", "_")
        for item in (context_tags or [])
        if isinstance(item, str) and item.strip()
    }
    profile = str(assurance_profile or "team").strip().lower()
    for definition in configs.values():
        if not isinstance(definition, dict):
            continue
        if str(definition.get("stage_id", "")).strip().upper() != str(stage_id).strip().upper():
            continue
        when = definition.get("when", {})
        if not isinstance(when, dict):
            continue
        tag_match = bool(
            normalized_tags.intersection(
                {
                    str(item).strip().lower().replace("-", "_")
                    for item in when.get("context_tags_any", [])
                    if isinstance(item, str) and item.strip()
                }
            )
        )
        profile_match = profile in {
            str(item).strip().lower()
            for item in when.get("assurance_profiles", [])
            if isinstance(item, str) and item.strip()
        }
        if tag_match or profile_match:
            requirements.extend(_scan_requirement_items(definition.get("required_artifacts", [])))
    return requirements


def _infer_stage_evidence(
    registry,
    documents,
    state,
    verified_artifacts,
    resolved_route=None,
    resolved_overlays=None,
):
    stage_entries = registry.get("stages", []) if isinstance(registry, dict) else []
    known_stage_ids = {
        str(stage.get("id", "")).strip().upper()
        for stage in stage_entries
        if isinstance(stage, dict) and str(stage.get("id", "")).strip()
    }
    evidence = []
    latest_supported = None
    latest_candidate = None
    support_chain_open = True
    context_tags = state.get("context_tags", []) if isinstance(state, dict) else []
    assurance_profile = state.get("assurance_profile", "team") if isinstance(state, dict) else "team"
    verified_by_stage = {}
    for record in verified_artifacts:
        verified_by_stage.setdefault(record["stage_id"], {}).setdefault(
            record["type"], []
        ).append(record["path"])
        for covered in record.get("covered_requirements", []):
            if isinstance(covered, dict):
                covered_stage = str(covered.get("stage_id", "")).strip().upper()
                covered_type = str(covered.get("type", "")).strip().lower()
                if covered_stage and covered_type:
                    verified_by_stage.setdefault(covered_stage, {}).setdefault(
                        covered_type, []
                    ).append(record["path"])
    for stage in stage_entries:
        stage_id = stage.get("id")
        required = _scan_requirement_items(stage.get("required_artifacts", []))
        required.extend(_route_override_requirements(registry, resolved_route, stage_id))
        required.extend(_overlay_override_requirements(registry, resolved_overlays, stage_id))
        required.extend(
            _conditional_override_requirements(
                registry, context_tags, assurance_profile, stage_id
            )
        )
        deduped = {}
        for requirement in required:
            deduped.setdefault(str(requirement.get("type", "")).strip().lower(), requirement)
        required = [deduped[key] for key in sorted(deduped)]
        if not isinstance(stage_id, str) or not isinstance(required, list):
            continue
        present = []
        missing = []
        candidates = []
        supporting_paths = set()
        for requirement in required:
            artifact_type = str(requirement.get("type", "")).strip().lower()
            artifact_name = str(requirement.get("name", "")).strip()
            aliases = _artifact_aliases(artifact_type, artifact_name)
            verified_paths = verified_by_stage.get(stage_id, {}).get(artifact_type, [])
            if verified_paths:
                present.append({"type": artifact_type, "name": artifact_name})
                supporting_paths.update(verified_paths)
                continue
            matched = []
            for document in documents:
                searchable = " ".join(
                    [
                        document.get("path", ""),
                        " ".join(document.get("artifact_types", [])),
                    ]
                ).lower()
                if any(alias in searchable for alias in aliases):
                    matched.append(document.get("path"))
            if matched:
                candidates.append(
                    {
                        "type": artifact_type,
                        "name": artifact_name,
                        "supporting_paths": sorted(path for path in matched if path),
                    }
                )
            else:
                missing.append({"type": artifact_type, "name": artifact_name})
        if present:
            status = "complete" if not missing else "partial"
        elif candidates:
            status = "candidate"
        else:
            status = "missing"
        if status == "complete" and support_chain_open:
            latest_supported = stage_id
        elif status != "complete":
            support_chain_open = False
        if status != "missing":
            latest_candidate = stage_id
        evidence.append(
            {
                "stage_id": stage_id,
                "name": stage.get("name"),
                "status": status,
                "present_artifacts": present,
                "missing_artifacts": missing,
                "candidate_artifacts": candidates,
                "supporting_paths": sorted(supporting_paths),
            }
        )

    earliest_unresolved = next(
        (item["stage_id"] for item in evidence if item["status"] != "complete"),
        None,
    )
    state_stage = state.get("current_stage") if isinstance(state, dict) else None
    invalid_state_stage = None
    if not isinstance(state_stage, str) or not state_stage.strip():
        state_stage = None
        current_stage_source = "unknown_without_canonical_state"
        confidence = "none"
    else:
        state_stage = state_stage.strip().upper()
        if state_stage not in known_stage_ids:
            invalid_state_stage = state_stage
            state_stage = None
            current_stage_source = "invalid_canonical_state"
            confidence = "none"
        else:
            current_stage_source = "canonical_state"
            confidence = "high"
    missing_artifacts = []
    for item in evidence:
        if item["stage_id"] == earliest_unresolved:
            missing_artifacts = item["missing_artifacts"]
            break
    return {
        "current_stage": state_stage,
        "current_stage_source": current_stage_source,
        "current_stage_confidence": confidence,
        "invalid_current_stage": invalid_state_stage,
        "earliest_unresolved_stage": earliest_unresolved,
        "repair_entry_stage": earliest_unresolved,
        "latest_supported_stage": latest_supported,
        "latest_candidate_stage": latest_candidate,
        "missing_artifacts": missing_artifacts,
        "context_tags": sorted(
            {
                str(item).strip().lower().replace("-", "_")
                for item in context_tags
                if isinstance(item, str) and item.strip()
            }
        ),
        "evidence": evidence,
    }


def _infer_route(documents, state=None):
    scores = {route: 0 for route in ROUTE_SIGNALS}
    paths = {route: set() for route in ROUTE_SIGNALS}
    for document in documents:
        searchable = " ".join(
            [
                document.get("path", ""),
                " ".join(document.get("artifact_types", [])),
                " ".join(document.get("route_signals", [])),
            ]
        ).lower()
        signal_map = document.get("route_signal_hits", {})
        for route, signals in ROUTE_SIGNALS.items():
            hits = signal_map.get(route) if isinstance(signal_map, dict) else None
            if not isinstance(hits, list):
                hits = [signal for signal in signals if signal.lower() in searchable]
            if hits:
                scores[route] += len(hits)
                paths[route].add(document.get("path"))
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    ranked_result = None
    if not ranked or ranked[0][1] == 0:
        ranked_result = {
            "route": "general",
            "confidence": "none",
            "route_resolved": False,
            "route_resolution": "unresolved",
            "candidates": [],
            "evidence_paths": [],
        }
    else:
        winner, score = ranked[0]
        second_score = ranked[1][1] if len(ranked) > 1 else 0
        confidence = "high" if score >= 3 and score > second_score else "medium"
        ranked_result = {
            "route": winner,
            "confidence": confidence,
            "route_resolved": confidence == "high",
            "route_resolution": "resolved" if confidence == "high" else "candidate",
            "candidates": [
                {"route": route, "score": value, "evidence_paths": sorted(paths[route])}
                for route, value in ranked
                if value > 0
            ],
            "evidence_paths": sorted(paths[winner]),
        }

    state_route = state.get("route") if isinstance(state, dict) else None
    if isinstance(state_route, str):
        normalized_state_route = state_route.strip().lower()
        if normalized_state_route in VALID_ROUTES and normalized_state_route != "auto":
            ranked_result.update(
                {
                    "route": normalized_state_route,
                    "confidence": "canonical_state",
                    "route_resolved": True,
                    "route_resolution": "resolved",
                    "route_source": "canonical_state",
                }
            )
        elif normalized_state_route not in {"", "auto"}:
            ranked_result.update(
                {
                    "route_state_invalid": normalized_state_route,
                    "route_source": "document_candidate_with_invalid_canonical_state",
                }
            )
    return ranked_result


def _infer_overlays(documents, state=None):
    scores = {overlay: 0 for overlay in OVERLAY_SIGNALS}
    paths = {overlay: set() for overlay in OVERLAY_SIGNALS}
    for document in documents:
        searchable = " ".join(
            [
                document.get("path", ""),
                " ".join(document.get("artifact_types", [])),
                " ".join(document.get("route_signals", [])),
            ]
        ).lower()
        for overlay, signals in OVERLAY_SIGNALS.items():
            hits = [signal for signal in signals if signal.lower() in searchable]
            if hits:
                scores[overlay] += len(hits)
                paths[overlay].add(document.get("path"))
    candidates = [
        {
            "overlay": overlay,
            "score": score,
            "evidence_paths": sorted(path for path in paths[overlay] if path),
        }
        for overlay, score in sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        if score > 0
    ]
    state_overlays = state.get("capability_overlays") if isinstance(state, dict) else None
    if isinstance(state_overlays, list) and all(isinstance(item, str) for item in state_overlays):
        selected = sorted({item.strip().lower().replace("-", "_") for item in state_overlays if item.strip()})
        if all(item in OVERLAY_SIGNALS for item in selected):
            return {
                "selected": selected,
                "resolution": "canonical_state",
                "candidates": candidates,
            }
    return {
        "selected": [],
        "resolution": "candidate" if candidates else "unresolved",
        "candidates": candidates,
    }


def _load_source_manifest(root, unsafe_files):
    path = _safe_project_file(root, Path("state") / "source-manifest.json", unsafe_files)
    if path is None:
        return {"status": "missing", "sources": [], "invalid_sources": []}
    payload = _safe_read_json(path, "state/source-manifest.json", unsafe_files)
    if not isinstance(payload, dict) or payload.get("schema_version") != "ai-product-lifecycle-source-manifest.v1":
        return {"status": "invalid", "sources": [], "invalid_sources": [{"reason": "unsupported_schema"}]}
    raw_sources = payload.get("sources")
    if not isinstance(raw_sources, list):
        return {"status": "invalid", "sources": [], "invalid_sources": [{"reason": "sources_not_list"}]}
    sources = []
    invalid_sources = []
    for index, source in enumerate(raw_sources):
        if not isinstance(source, dict):
            invalid_sources.append({"index": index, "reason": "source_not_object"})
            continue
        normalized = source.get("normalized_path")
        if normalized:
            target = _safe_project_file(root, normalized, unsafe_files)
            if target is None:
                invalid_sources.append({"index": index, "source_id": source.get("source_id"), "reason": "normalized_path_missing_or_unsafe"})
                continue
        sources.append(source)
    return {
        "status": "valid" if not invalid_sources else "invalid",
        "schema_version": payload.get("schema_version"),
        "updated_at": payload.get("updated_at"),
        "sources": sources,
        "invalid_sources": invalid_sources,
        "summary": payload.get("summary", {}),
    }


def _record_unsafe(unsafe_files, relative_path, reason):
    unsafe_files.append({"path": relative_path.as_posix(), "reason": reason})


def _non_regular_reason(file_stat):
    if stat.S_ISLNK(file_stat.st_mode):
        return "symlink"
    if stat.S_ISFIFO(file_stat.st_mode):
        return "fifo"
    if stat.S_ISCHR(file_stat.st_mode) or stat.S_ISBLK(file_stat.st_mode):
        return "device"
    if stat.S_ISSOCK(file_stat.st_mode):
        return "socket"
    return "non_regular"


def _validate_project_root(project_dir):
    raw_root = Path(project_dir).expanduser()
    try:
        root_stat = os.lstat(raw_root)
    except FileNotFoundError as exc:
        raise ScanError(f"project directory does not exist: {raw_root}") from exc
    except OSError as exc:
        raise ScanError(f"cannot inspect project directory: {raw_root}: {exc}") from exc

    if stat.S_ISLNK(root_stat.st_mode):
        raise ScanError(f"project directory must not be a symbolic link: {raw_root}")
    if not stat.S_ISDIR(root_stat.st_mode):
        raise ScanError(f"project path is not a directory: {raw_root}")

    try:
        root = raw_root.resolve(strict=True)
        resolved_stat = os.lstat(root)
    except (OSError, RuntimeError) as exc:
        raise ScanError(f"cannot resolve project directory: {raw_root}: {exc}") from exc
    if stat.S_ISLNK(resolved_stat.st_mode):
        raise ScanError(f"project directory must not be a symbolic link: {raw_root}")
    if not stat.S_ISDIR(resolved_stat.st_mode):
        raise ScanError(f"project path is not a directory: {root}")
    return root


def _open_directory(path, label):
    flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    file_descriptor = None
    try:
        file_descriptor = os.open(path, flags)
        directory_stat = os.fstat(file_descriptor)
        if not stat.S_ISDIR(directory_stat.st_mode):
            raise ScanError(f"{label} is not a directory: {path}")
        opened_directory = file_descriptor
        file_descriptor = None
        return opened_directory
    except ScanError:
        raise
    except OSError as exc:
        raise ScanError(f"cannot open {label}: {path}: {exc}") from exc
    finally:
        if file_descriptor is not None:
            os.close(file_descriptor)


def _record_open_failure(unsafe_files, directory_fd, name, relative_path):
    try:
        current_stat = os.lstat(name, dir_fd=directory_fd)
    except OSError:
        _record_unsafe(unsafe_files, relative_path, "path_error")
        return
    if stat.S_ISDIR(current_stat.st_mode):
        _record_unsafe(unsafe_files, relative_path, "directory_error")
        return
    if stat.S_ISREG(current_stat.st_mode) and current_stat.st_nlink > 1:
        _record_unsafe(unsafe_files, relative_path, "hardlink")
        return
    _record_unsafe(
        unsafe_files,
        relative_path,
        _non_regular_reason(current_stat)
        if not stat.S_ISREG(current_stat.st_mode)
        else "read_error",
    )


def _open_child_directory(directory_fd, name, relative_path, unsafe_files):
    flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        child_fd = os.open(name, flags, dir_fd=directory_fd)
    except OSError:
        _record_open_failure(unsafe_files, directory_fd, name, relative_path)
        return None

    try:
        child_stat = os.fstat(child_fd)
        if not stat.S_ISDIR(child_stat.st_mode):
            _record_unsafe(unsafe_files, relative_path, "directory_changed")
            os.close(child_fd)
            return None
        return child_fd
    except OSError:
        os.close(child_fd)
        _record_unsafe(unsafe_files, relative_path, "directory_error")
        return None


def _read_regular_file(directory_fd, name, relative_path, unsafe_files):
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    file_descriptor = None
    try:
        file_descriptor = os.open(name, flags, dir_fd=directory_fd)
        opened_stat = os.fstat(file_descriptor)
        if not stat.S_ISREG(opened_stat.st_mode):
            _record_unsafe(
                unsafe_files, relative_path, _non_regular_reason(opened_stat)
            )
            return None
        if opened_stat.st_nlink > 1:
            _record_unsafe(unsafe_files, relative_path, "hardlink")
            return None

        if not hasattr(os, "O_NOFOLLOW"):
            path_stat = os.lstat(name, dir_fd=directory_fd)
            if stat.S_ISLNK(path_stat.st_mode):
                _record_unsafe(unsafe_files, relative_path, "symlink")
                return None
            if (
                path_stat.st_dev != opened_stat.st_dev
                or path_stat.st_ino != opened_stat.st_ino
            ):
                _record_unsafe(unsafe_files, relative_path, "path_changed")
                return None

        with os.fdopen(file_descriptor, "rb") as handle:
            file_descriptor = None
            return handle.read().decode("utf-8", errors="replace")
    except OSError:
        _record_open_failure(unsafe_files, directory_fd, name, relative_path)
        return None
    finally:
        if file_descriptor is not None:
            os.close(file_descriptor)


def _walk_documents(directory_fd, relative_directory, unsafe_files):
    try:
        with os.scandir(directory_fd) as entries:
            names = sorted(entry.name for entry in entries)
    except OSError as exc:
        location = relative_directory.as_posix() or "."
        raise ScanError(f"cannot scan project directory: {location}: {exc}") from exc

    for name in names:
        relative_path = relative_directory / name
        try:
            entry_stat = os.lstat(name, dir_fd=directory_fd)
        except OSError:
            _record_unsafe(unsafe_files, relative_path, "stat_error")
            continue

        if stat.S_ISLNK(entry_stat.st_mode):
            _record_unsafe(unsafe_files, relative_path, "symlink")
            continue

        if stat.S_ISDIR(entry_stat.st_mode):
            if name.startswith(".") or name.lower() in SKIPPED_DIRECTORIES:
                continue
            child_fd = _open_child_directory(
                directory_fd, name, relative_path, unsafe_files
            )
            if child_fd is None:
                continue
            try:
                yield from _walk_documents(child_fd, relative_path, unsafe_files)
            finally:
                os.close(child_fd)
            continue

        if not stat.S_ISREG(entry_stat.st_mode):
            _record_unsafe(
                unsafe_files, relative_path, _non_regular_reason(entry_stat)
            )
            continue

        if entry_stat.st_nlink > 1:
            _record_unsafe(unsafe_files, relative_path, "hardlink")
            continue
        if Path(name).suffix.lower() not in SUPPORTED_SUFFIXES:
            continue

        text = _read_regular_file(
            directory_fd, name, relative_path, unsafe_files
        )
        if text is not None:
            yield relative_path, text


def _iter_documents(root, unsafe_files):
    root_fd = _open_directory(root, "project directory")
    try:
        yield from _walk_documents(root_fd, Path(), unsafe_files)
    finally:
        os.close(root_fd)


def scan_project(project_dir):
    root = _validate_project_root(project_dir)

    documents = []
    stages = set()
    artifact_types = set()
    evidence_tags = set()
    conflicts = []
    gaps = []
    unsafe_files = []
    registry, registry_path = _load_stage_registry(root, unsafe_files)
    canonical_state = {}
    source_manifest = _load_source_manifest(root, unsafe_files)
    state_path = _safe_project_file(root, Path("state") / "project.json", unsafe_files)
    candidate_state = _safe_read_json(state_path, "state/project.json", unsafe_files)
    if isinstance(candidate_state, dict):
        canonical_state = candidate_state

    for relative_path, text in _iter_documents(root, unsafe_files):
        extension = relative_path.suffix.lower().lstrip(".")
        relative_path = relative_path.as_posix()
        document_stages = _extract_stages(text)
        document_artifacts = _extract_artifact_types(text)
        document_evidence = _extract_evidence_tags(text)
        document_conflicts, document_gaps = _extract_findings(text, relative_path)
        lower_text = text.lower()
        route_signals = [
            route
            for route, signals in ROUTE_SIGNALS.items()
            if any(signal.lower() in lower_text for signal in signals)
        ]
        route_signal_hits = {
            route: [signal for signal in signals if signal.lower() in lower_text]
            for route, signals in ROUTE_SIGNALS.items()
            if any(signal.lower() in lower_text for signal in signals)
        }
        documents.append(
            {
                "artifact_types": document_artifacts,
                "artifact_evidence_status": "candidate",
                "evidence_tags": document_evidence,
                "extension": extension,
                "path": relative_path,
                "route_signals": route_signals,
                "route_signal_hits": route_signal_hits,
                "stages": document_stages,
            }
        )
        stages.update(document_stages)
        artifact_types.update(document_artifacts)
        evidence_tags.update(document_evidence)
        conflicts.extend(document_conflicts)
        gaps.extend(document_gaps)

    documents.sort(key=lambda item: item["path"])
    conflicts.sort(key=lambda item: (item["path"], item["line"], item["text"]))
    gaps.sort(key=lambda item: (item["path"], item["line"], item["text"]))
    unsafe_files.sort(key=lambda item: (item["path"], item["reason"]))
    ordered_stages = sorted(stages, key=_stage_sort_key)
    ordered_artifacts = sorted(artifact_types)
    ordered_evidence = sorted(evidence_tags)
    verified_artifacts, invalid_artifacts = _load_verified_artifacts(
        root, unsafe_files, registry
    )
    verified_artifact_types = sorted({item["type"] for item in verified_artifacts})
    route_info = _infer_route(documents, canonical_state)
    overlay_info = _infer_overlays(documents, canonical_state)
    resolved_route = route_info.get("route") if route_info.get("route_resolved") else None
    resolved_overlays = (
        overlay_info.get("selected", [])
        if overlay_info.get("resolution") == "canonical_state"
        else []
    )
    stage_inference = _infer_stage_evidence(
        registry,
        documents,
        canonical_state,
        verified_artifacts,
        resolved_route,
        resolved_overlays,
    )
    stage_inference.update(route_info)
    stage_inference["primary_route"] = route_info.get("route")
    stage_inference["primary_route_resolution"] = route_info.get("route_resolution")
    stage_inference["capability_overlays"] = overlay_info.get("selected", [])
    stage_inference["capability_overlay_resolution"] = overlay_info.get("resolution")
    stage_inference["capability_overlay_candidates"] = overlay_info.get("candidates", [])
    stage_inference["registry_path"] = (
        str(registry_path.relative_to(root).as_posix())
        if registry_path is not None and registry_path.is_relative_to(root)
        else str(registry_path) if registry_path is not None else None
    )
    return {
        "artifact_types": ordered_artifacts,
        "artifact_candidates": ordered_artifacts,
        "verified_artifact_types": verified_artifact_types,
        "verified_artifacts": verified_artifacts,
        "conflicts": conflicts,
        "documents": documents,
        "evidence_tags": ordered_evidence,
        "files": [document["path"] for document in documents],
        "gaps": gaps,
        "stages": ordered_stages,
        "stage_inference": stage_inference,
        "summary": {
            "artifact_type_count": len(ordered_artifacts),
            "verified_artifact_type_count": len(verified_artifact_types),
            "conflict_count": len(conflicts),
            "document_count": len(documents),
            "evidence_tag_count": len(ordered_evidence),
            "gap_count": len(gaps),
            "stage_count": len(ordered_stages),
            "unsafe_file_count": len(unsafe_files),
            "invalid_artifact_count": len(invalid_artifacts),
        },
        "unsafe_files": unsafe_files,
        "invalid_artifacts": invalid_artifacts,
        "source_manifest": source_manifest,
    }


def _build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir")
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        result = scan_project(args.project_dir)
    except (OSError, RuntimeError, ScanError, ValueError) as exc:
        if args.as_json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False, sort_keys=True))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
