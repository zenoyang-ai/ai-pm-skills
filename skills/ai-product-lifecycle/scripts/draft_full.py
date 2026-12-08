#!/usr/bin/env python3
"""Create a complete, editable 0-to-1 stage-dossier draft.

The script creates structure only. It never marks an artifact accepted and
never changes the canonical stage gate. A model or product owner must fill the
draft sections from project evidence and then run the normal validator.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

from fs_safety import (
    SafePathError,
    ensure_directory as safe_ensure_directory,
    read_json as safe_read_json,
    safe_child,
    validate_project_root as safe_validate_project_root,
    write_text as safe_write_text,
)

try:
    from scan_project import scan_project
except ImportError:  # pragma: no cover - direct library import fallback
    scan_project = None


VALID_ROUTES = {
    "agent",
    "ai_workbench",
    "general",
    "generation_workflow",
    "knowledge_graph",
    "rag",
    "sft",
}
VALID_CAPABILITY_OVERLAYS = {
    "retrieval",
    "generation",
    "agent_actions",
    "graph",
    "training",
    "workbench",
    "multimodal",
    "growth",
    "voice_realtime",
}
VALID_ASSURANCE_PROFILES = {"personal-local", "team", "regulated"}
VALID_CONTEXT_TAGS = {
    "complex_tob",
    "document_intelligence",
    "compliance_review",
    "org_approval_chain",
    "async_workflow",
    "platform_release",
}


class DraftFullError(ValueError):
    pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _regular_json(path: Path, label: str):
    try:
        return safe_read_json(path, label)
    except SafePathError as exc:
        raise DraftFullError(str(exc)) from exc


def _safe_write(root: Path, path: Path, content: str, force: bool):
    relative = path.relative_to(root)
    try:
        safe_path = safe_child(root, relative, path.as_posix(), allow_missing=True)
    except SafePathError as exc:
        raise DraftFullError(str(exc)) from exc
    if safe_path.exists() and not force:
        raise DraftFullError(f"draft exists; use --force to replace it: {safe_path}")
    try:
        safe_write_text(safe_path, content, path.as_posix())
    except SafePathError as exc:
        raise DraftFullError(str(exc)) from exc


def _artifact_types(
    stage,
    route,
    route_overrides,
    overlay_configs=None,
    overlays=None,
    profile_configs=None,
    profile=None,
    context_tags=None,
    conditional_artifacts=None,
):
    raw_base = stage.get("required_artifacts", [])
    if not isinstance(raw_base, list) or not all(
        isinstance(item, dict) and isinstance(item.get("type"), str) and item["type"].strip()
        for item in raw_base
    ):
        raise DraftFullError(f"stage {stage.get('id')} has invalid required_artifacts")
    base = [item["type"].strip() for item in raw_base]
    route_config = route_overrides.get(route, {})
    if not isinstance(route_config, dict):
        raise DraftFullError(f"route override for {route} must be an object")
    stage_config = route_config.get(stage["id"], {})
    if not isinstance(stage_config, dict):
        raise DraftFullError(f"route override for {route}/{stage['id']} must be an object")
    extra = stage_config.get("required_artifacts", [])
    if not isinstance(extra, list) or not all(isinstance(item, str) and item.strip() for item in extra):
        raise DraftFullError(f"route override for {route}/{stage['id']} has invalid required_artifacts")
    extra = [item.strip() for item in extra]
    merged = base + [item for item in extra if item not in base]
    for overlay in sorted(overlays or []):
        config = (overlay_configs or {}).get(overlay, {})
        stage_config = config.get(stage["id"], {}) if isinstance(config, dict) else {}
        values = stage_config.get("required_artifacts", []) if isinstance(stage_config, dict) else []
        if not isinstance(values, list):
            raise DraftFullError(
                f"capability overlay for {overlay}/{stage['id']} has invalid required_artifacts"
            )
        for item in values:
            item_type = item.get("type") if isinstance(item, dict) else item
            if isinstance(item_type, str) and item_type.strip() and item_type.strip() not in merged:
                merged.append(item_type.strip())
    profile_config = (profile_configs or {}).get(profile or "team", {})
    if isinstance(profile_config, dict):
        stage_config = profile_config.get("stage_overrides", {}).get(stage["id"], {})
        values = stage_config.get("required_artifacts", []) if isinstance(stage_config, dict) else []
        if not isinstance(values, list):
            raise DraftFullError(
                f"assurance profile for {profile}/{stage['id']} has invalid required_artifacts"
            )
        for item in values:
            item_type = item.get("type") if isinstance(item, dict) else item
            if isinstance(item_type, str) and item_type.strip() and item_type.strip() not in merged:
                merged.append(item_type.strip())
    conditional_configs = conditional_artifacts or {}
    if not isinstance(conditional_configs, dict):
        raise DraftFullError("stage registry conditional_artifacts must be an object")
    normalized_tags = set(context_tags or [])
    for artifact_name, definition in conditional_configs.items():
        if not isinstance(definition, dict) or str(definition.get("stage_id", "")).strip().upper() != stage["id"]:
            continue
        when = definition.get("when", {})
        if not isinstance(when, dict):
            raise DraftFullError(f"conditional artifact {artifact_name} has invalid when")
        tag_matches = bool(
            normalized_tags.intersection(
                {
                    str(item).strip().lower().replace("-", "_")
                    for item in when.get("context_tags_any", [])
                    if isinstance(item, str) and item.strip()
                }
            )
        )
        profile_matches = profile in {
            str(item).strip().lower()
            for item in when.get("assurance_profiles", [])
            if isinstance(item, str) and item.strip()
        }
        if not (tag_matches or profile_matches):
            continue
        values = definition.get("required_artifacts", [])
        if not isinstance(values, list):
            raise DraftFullError(f"conditional artifact {artifact_name} has invalid required_artifacts")
        for item in values:
            item_type = item.get("type") if isinstance(item, dict) else item
            if isinstance(item_type, str) and item_type.strip() and item_type.strip() not in merged:
                merged.append(item_type.strip())
    return merged


def _render_dossier(
    stage,
    route,
    artifact_types,
    project_name,
    mode="skeleton",
    overlays=None,
    assurance_profile="team",
    context_tags=None,
    context=None,
):
    required = "、".join(artifact_types) or "无"
    criteria = "\n".join(f"- [ ] {item}" for item in stage.get("gate", []))
    artifact_sections = []
    for artifact_type in artifact_types:
        artifact_sections.append(
            "\n".join(
                [
                    f"### {artifact_type}",
                    "- 状态：draft",
                    "- 证据标签：pending_assumption",
                    "- 来源：待绑定项目内来源；不得用本段文字充当事实证据",
                    "- 影响的决策：待填写",
                    "- 初稿内容：待根据已读取材料填写；缺证据处明确写 unknown",
                    "- 待确认问题：待填写",
                ]
            )
        )
    context = context or {}
    documents = context.get("documents", []) if isinstance(context, dict) else []
    source_lines = [
        f"- 已读取材料候选：{item.get('path')}（仅候选，不等于已验收产物）"
        for item in documents[:12]
        if isinstance(item, dict) and item.get("path")
    ]
    if not source_lines:
        source_lines = ["- 未发现可供本阶段引用的本地材料；保持 unknown，不补写事实"]
    return (
        f"---\nstage_id: {stage['id']}\nroute: {route}\n"
        f"primary_route: {route}\ncapability_overlays: {','.join(overlays or [])}\n"
        f"context_tags: {','.join(context_tags or [])}\nassurance_profile: {assurance_profile}\n"
        f"mode: {mode}\nstatus: draft\n"
        "evidence_tag: pending_assumption\n---\n\n"
        f"# {stage['id']} {stage['name']}｜阶段初稿\n\n"
        f"项目：{project_name}\n\n"
        "> 本文件是可编辑的全流程初稿，不是历史事实、验收结果或上线证明。\n"
        "> 任何事实都必须绑定来源；无法证明的内容保持 unknown 或 pending_assumption。\n\n"
        f"## 阶段目的\n\n{stage.get('purpose', '')}\n\n"
        "## 已知事实与来源\n\n"
        + "\n".join(source_lines)
        + "\n- [ ] 事实：必须从上述材料绑定；不能把候选材料当作已接受事实\n"
        "- [ ] 用户/团队角色：待填写；证据标签：pending_assumption\n\n"
        "## 当前任务与决策\n\n"
        "- 用户任务：待填写\n- 当前基线：待填写（必须说明分子、分母、窗口和样本）\n"
        "- 本阶段要做出的最小决策：待填写\n- 明确不做：待填写\n\n"
        "## 必交产物初稿\n\n"
        f"本阶段必须覆盖：{required}\n\n"
        + "\n\n".join(artifact_sections)
        + "\n\n## 风险、失败和边界\n\n"
        "- 缺证据时：保持 Iterate，不补写历史事实\n"
        "- 冲突、权限、隐私、外部副作用：记录阻断和人工升级路径\n"
        "- 其他风险：待填写\n\n"
        "## 阶段门禁\n\n"
        f"{criteria}\n\n"
        "## 待用户确认的问题\n\n- [ ] 待填写：只保留会改变本阶段决定的问题\n\n"
        "## 下一步\n\n"
        f"完成上述初稿后，补齐 {stage['id']} 的 artifact metadata，运行 validator，等待人工确认。\n"
    )


def create_draft_full(
    project_dir: str,
    route: str | None = None,
    force: bool = False,
    mode: str = "project",
):
    raw_root = Path(project_dir).expanduser()
    try:
        root = safe_validate_project_root(str(raw_root), allow_missing=False)
        state_path = safe_child(root, Path("state") / "project.json", "project state", require_regular=True)
        registry_path = safe_child(
            root,
            Path("references") / "stage-registry.json",
            "stage registry",
            require_regular=True,
        )
    except SafePathError as exc:
        raise DraftFullError(str(exc)) from exc
    state = _regular_json(state_path, "project state")
    if not isinstance(state, dict):
        raise DraftFullError("project state must be a JSON object")
    registry = _regular_json(registry_path, "stage registry")
    if not isinstance(registry, dict) or not isinstance(registry.get("stages"), list):
        raise DraftFullError("stage registry is incomplete")
    selected_route = (route or state.get("route") or "general").strip()
    if selected_route == "auto" or selected_route not in VALID_ROUTES:
        raise DraftFullError("draft-full requires a resolved route; run set-route first")
    mode = str(mode or "project").strip().lower()
    if mode not in {"skeleton", "project"}:
        raise DraftFullError("draft-full mode must be skeleton or project")
    overlays = state.get("capability_overlays", []) or []
    if not isinstance(overlays, list) or not all(isinstance(item, str) for item in overlays):
        raise DraftFullError("state capability_overlays must be a string list")
    overlays = sorted({item.strip().lower().replace("-", "_") for item in overlays if item.strip()})
    unknown_overlays = set(overlays) - VALID_CAPABILITY_OVERLAYS
    if unknown_overlays:
        raise DraftFullError("unknown capability overlay(s): " + ", ".join(sorted(unknown_overlays)))
    assurance_profile = str(state.get("assurance_profile", "team")).strip().lower()
    if assurance_profile not in VALID_ASSURANCE_PROFILES:
        raise DraftFullError(f"unknown assurance profile: {assurance_profile}")
    context_tags = state.get("context_tags", []) or []
    if not isinstance(context_tags, list) or not all(isinstance(item, str) and item.strip() for item in context_tags):
        raise DraftFullError("state context_tags must be a string list")
    context_tags = sorted({item.strip().lower().replace("-", "_") for item in context_tags if item.strip()})
    unknown_context_tags = set(context_tags) - VALID_CONTEXT_TAGS
    if unknown_context_tags:
        raise DraftFullError("unknown context tag(s): " + ", ".join(sorted(unknown_context_tags)))

    raw_stages = registry["stages"]
    if not isinstance(raw_stages, list) or not all(isinstance(item, dict) for item in raw_stages):
        raise DraftFullError("stage registry stages must be a list of objects")
    try:
        stages = sorted(raw_stages, key=lambda item: int(str(item.get("id", ""))[1:3]))
        stage_ids = [str(item.get("id", "")).strip().upper() for item in stages]
    except (TypeError, ValueError, IndexError) as exc:
        raise DraftFullError("stage registry contains an invalid stage id") from exc
    if stage_ids != [
        "F00", "F01", "F02", "F03", "F04", "F05", "F06", "F06S",
        "F07", "F08", "F09", "F10", "F11", "F12", "F13", "F14", "F15",
    ]:
        raise DraftFullError("stage registry must contain the canonical 17 stages")
    for stage, canonical_id in zip(stages, stage_ids):
        stage["id"] = canonical_id
        if not isinstance(stage.get("name"), str) or not stage["name"].strip():
            raise DraftFullError(f"stage {canonical_id} has no name")
        if not isinstance(stage.get("gate", []), list):
            raise DraftFullError(f"stage {canonical_id} has invalid gate")
    route_overrides = registry.get("route_overrides", {})
    if not isinstance(route_overrides, dict):
        raise DraftFullError("stage registry route_overrides must be an object")
    overlay_configs = registry.get("capability_overlays", {})
    if overlay_configs is not None and not isinstance(overlay_configs, dict):
        raise DraftFullError("stage registry capability_overlays must be an object")
    profile_configs = registry.get("assurance_profiles", {})
    if profile_configs is not None and not isinstance(profile_configs, dict):
        raise DraftFullError("stage registry assurance_profiles must be an object")
    context = {"documents": [], "source_manifest": None}
    if mode == "project" and scan_project is not None:
        try:
            scanned = scan_project(str(root))
            context = {
                "documents": scanned.get("documents", []),
                "source_manifest": scanned.get("source_manifest"),
                "route_candidates": scanned.get("stage_inference", {}).get("candidates", []),
            }
        except Exception as exc:
            context = {
                "documents": [],
                "source_manifest": {"status": "scan_failed", "error": str(exc)},
            }
    try:
        draft_dir = safe_ensure_directory(root, "drafts", "draft directory")
    except SafePathError as exc:
        raise DraftFullError(str(exc)) from exc

    project_name = str(state.get("name") or state.get("project_id") or root.name)
    manifest_stages = []
    for stage in stages:
        artifact_types = _artifact_types(
            stage,
            selected_route,
            route_overrides,
            overlay_configs=overlay_configs,
            overlays=overlays,
            profile_configs=profile_configs,
            profile=assurance_profile,
            context_tags=context_tags,
            conditional_artifacts=registry.get("conditional_artifacts", {}),
        )
        path = draft_dir / f"{stage['id']}-stage-dossier-v1.md"
        _safe_write(
            root,
            path,
            _render_dossier(
                stage,
                selected_route,
                artifact_types,
                project_name,
                mode=mode,
                overlays=overlays,
                assurance_profile=assurance_profile,
                context_tags=context_tags,
                context=context,
            ),
            force,
        )
        manifest_stages.append(
            {
                "stage_id": stage["id"],
                "status": "draft",
                "path": path.relative_to(root).as_posix(),
                "artifact_types": artifact_types,
            }
        )

    manifest = {
        "schema_version": "ai-product-lifecycle-draft-full.v1",
        "created_at": _utc_now(),
        "project_id": state.get("project_id"),
        "route": selected_route,
        "primary_route": selected_route,
        "capability_overlays": overlays,
        "context_tags": context_tags,
        "assurance_profile": assurance_profile,
        "mode": mode,
        "modifier": "draft-full",
        "accepted_count": 0,
        "stages": manifest_stages,
    }
    _safe_write(
        root,
        draft_dir / "manifest.json",
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        force,
    )
    return {
        "project_dir": str(root),
        "route": selected_route,
        "stage_count": len(manifest_stages),
        "accepted_count": 0,
        "manifest": "drafts/manifest.json",
        "stages": [item["path"] for item in manifest_stages],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir")
    parser.add_argument("--route")
    parser.add_argument("--mode", choices=("skeleton", "project"), default="project")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        print(
            json.dumps(
                create_draft_full(args.project_dir, args.route, args.force, args.mode),
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    except (OSError, DraftFullError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
