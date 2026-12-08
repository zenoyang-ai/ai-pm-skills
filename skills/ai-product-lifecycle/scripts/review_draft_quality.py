#!/usr/bin/env python3
"""Produce a conservative quality signal for stage dossiers.

This is triage, not automatic acceptance. It reports missing sections and
placeholder density so a human can focus review; it never changes state.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
from pathlib import Path

from fs_safety import (
    SafePathError,
    read_json as safe_read_json,
    read_text as safe_read_text,
    safe_child,
    validate_project_root as safe_validate_project_root,
)


MARKERS = (
    "## 阶段目的",
    "## 已知事实与来源",
    "## 当前任务与决策",
    "## 必交产物初稿",
    "## 风险、失败和边界",
    "## 阶段门禁",
    "## 待用户确认的问题",
    "## 下一步",
)
CANONICAL_STAGES = [
    "F00", "F01", "F02", "F03", "F04", "F05", "F06", "F06S",
    "F07", "F08", "F09", "F10", "F11", "F12", "F13", "F14", "F15",
]
PLACEHOLDERS = ("待填写", "待确认", "unknown", "pending_assumption")


def _read(path: Path):
    try:
        return safe_read_text(path, f"dossier {path}")
    except SafePathError as exc:
        raise ValueError(str(exc)) from exc


def _score(text: str):
    missing = [marker for marker in MARKERS if marker not in text]
    placeholder_count = sum(text.count(value) for value in PLACEHOLDERS)
    substantive_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith(("#", "- [ ]"))
    ]
    if missing:
        score = 0
    elif len(substantive_lines) < 6:
        score = 1
    elif placeholder_count > 10:
        score = 2
    elif placeholder_count > 3:
        score = 3
    else:
        score = 4
    return {
        "score": score,
        "human_review_required": True,
        "missing_sections": missing,
        "placeholder_count": placeholder_count,
        "substantive_line_count": len(substantive_lines),
    }


def review(project_dir: str):
    raw = Path(project_dir).expanduser()
    try:
        root = safe_validate_project_root(str(raw), allow_missing=False)
        manifest_path = safe_child(
            root,
            Path("drafts") / "manifest.json",
            "draft manifest",
            require_regular=True,
        )
        manifest = safe_read_json(manifest_path, "draft manifest")
    except SafePathError as exc:
        raise ValueError(str(exc)) from exc
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "ai-product-lifecycle-draft-full.v1":
        raise ValueError("unsupported draft manifest schema")
    stages = manifest.get("stages")
    if not isinstance(stages, list) or not all(isinstance(item, dict) for item in stages):
        raise ValueError("draft manifest stages must be a list of objects")
    if [item.get("stage_id") for item in stages] != CANONICAL_STAGES:
        raise ValueError("draft manifest must contain canonical 17 stages in order")
    if manifest.get("accepted_count") != 0 or any(
        item.get("status") != "draft" for item in stages
    ):
        raise ValueError("draft manifest contains an automatic upgrade")
    results = []
    for item in stages:
        relative = item.get("path")
        if not isinstance(relative, str) or not relative.strip():
            raise ValueError(f"dossier {item.get('stage_id')} has an invalid path")
        try:
            path = safe_child(
                root,
                relative,
                f"dossier {item.get('stage_id')}",
                require_regular=True,
            )
        except SafePathError as exc:
            raise ValueError(str(exc)) from exc
        result = _score(_read(path))
        result.update({"stage_id": item.get("stage_id"), "path": relative})
        results.append(result)
    scores = [item["score"] for item in results]
    return {
        "schema_version": "ai-product-lifecycle-draft-quality.v1",
        "project_dir": str(root),
        "human_review_required": True,
        "stage_count": len(results),
        "mean_score": round(sum(scores) / len(scores), 2) if scores else None,
        "minimum_score": min(scores) if scores else None,
        "results": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(review(args.project_dir), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
