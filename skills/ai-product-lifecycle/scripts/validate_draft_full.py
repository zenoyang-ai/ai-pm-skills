#!/usr/bin/env python3
"""Validate the structural and evidence boundary of a draft-full output."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

from fs_safety import (
    SafePathError,
    read_json as safe_read_json,
    read_text as safe_read_text,
    safe_child,
    validate_project_root as safe_validate_project_root,
)


CANONICAL_STAGES = [
    "F00", "F01", "F02", "F03", "F04", "F05", "F06", "F06S",
    "F07", "F08", "F09", "F10", "F11", "F12", "F13", "F14", "F15",
]
REQUIRED_MARKERS = (
    "status: draft",
    "evidence_tag: pending_assumption",
    "## 阶段目的",
    "## 已知事实与来源",
    "## 当前任务与决策",
    "## 必交产物初稿",
    "## 风险、失败和边界",
    "## 阶段门禁",
    "## 待用户确认的问题",
    "## 下一步",
)


class DraftValidationError(ValueError):
    pass


def _read(path: Path, label: str) -> str:
    try:
        return safe_read_text(path, label)
    except SafePathError as exc:
        raise DraftValidationError(str(exc)) from exc


def validate(project_dir: str):
    raw = Path(project_dir).expanduser()
    try:
        root = safe_validate_project_root(str(raw), allow_missing=False)
        manifest_path = safe_child(
            root,
            Path("drafts") / "manifest.json",
            "draft manifest",
            require_regular=True,
        )
    except SafePathError as exc:
        raise DraftValidationError(str(exc)) from exc
    try:
        manifest = safe_read_json(manifest_path, "draft manifest")
    except SafePathError as exc:
        raise DraftValidationError(str(exc)) from exc
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "ai-product-lifecycle-draft-full.v1":
        raise DraftValidationError("unsupported draft manifest schema")
    stages = manifest.get("stages")
    if not isinstance(stages, list) or not all(isinstance(item, dict) for item in stages):
        raise DraftValidationError("draft manifest stages must be a list of objects")
    if [item.get("stage_id") for item in stages] != CANONICAL_STAGES:
        raise DraftValidationError("draft manifest must contain canonical 17 stages in order")
    if manifest.get("accepted_count") != 0:
        raise DraftValidationError("draft-full must not contain accepted artifacts")
    mode = manifest.get("mode", "skeleton")
    if mode not in {"skeleton", "project"}:
        raise DraftValidationError("draft-full manifest mode must be skeleton or project")
    overlays = manifest.get("capability_overlays", [])
    if not isinstance(overlays, list) or not all(isinstance(item, str) for item in overlays):
        raise DraftValidationError("draft-full capability_overlays must be a string list")

    checked = []
    for item in stages:
        if not isinstance(item, dict) or item.get("status") != "draft":
            raise DraftValidationError("every draft-full stage must be draft")
        relative = item.get("path")
        if not isinstance(relative, str) or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise DraftValidationError(f"invalid stage dossier path: {relative}")
        try:
            path = safe_child(
                root,
                relative,
                f"stage dossier {item.get('stage_id')}",
                require_regular=True,
            )
        except SafePathError as exc:
            raise DraftValidationError(str(exc)) from exc
        text = _read(path, f"stage dossier {item.get('stage_id')}")
        if "status: accepted" in text or "evidence_tag: historical_fact" in text:
            raise DraftValidationError(f"{item.get('stage_id')} draft contains an automatic upgrade")
        missing = [marker for marker in REQUIRED_MARKERS if marker not in text]
        if missing:
            raise DraftValidationError(
                f"{item.get('stage_id')} dossier missing sections: {', '.join(missing)}"
            )
        checked.append({"stage_id": item["stage_id"], "path": relative})
    return {
        "ok": True,
        "schema_version": "ai-product-lifecycle-draft-full-validation.v1",
        "project_dir": str(root),
        "route": manifest.get("route"),
        "primary_route": manifest.get("primary_route", manifest.get("route")),
        "capability_overlays": overlays,
        "assurance_profile": manifest.get("assurance_profile", "team"),
        "mode": mode,
        "stage_count": len(checked),
        "accepted_count": 0,
        "checked": checked,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(validate(args.project_dir), ensure_ascii=False, indent=2))
        return 0
    except (OSError, DraftValidationError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
