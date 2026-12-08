#!/usr/bin/env python3
"""Classify archived replay manifests without launching a model."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Sequence

from run_codex_replays import RunnerError, _relocate_legacy_paths, _tree_hash


def _file_hash(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _read_manifest(path: Path) -> dict[str, Any]:
    if path.is_symlink():
        raise ValueError("manifest_symlink")
    st = os.stat(path, follow_symlinks=False)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
        raise ValueError("manifest_unsafe_file")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("manifest_not_object")
    return value


def _resolve_directory(value: Any) -> Optional[Path]:
    if not isinstance(value, str) or not value.strip():
        return None
    candidate = Path(_relocate_legacy_paths(value)).expanduser()
    try:
        resolved = candidate.resolve(strict=True)
    except OSError:
        return None
    return resolved if resolved.is_dir() and not candidate.is_symlink() else None


def _classify(path: Path, root: Path) -> dict[str, Any]:
    entry = {
        "manifest_ref": path.relative_to(root).as_posix(),
        "manifest_hash": _file_hash(path),
        "status": "archive_only",
        "reasons": [],
        "matrix_root": None,
        "skill_snapshot_path": None,
    }
    try:
        manifest = _read_manifest(path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        entry["reasons"] = [str(exc) or "invalid_manifest"]
        return entry

    matrix = _resolve_directory(manifest.get("matrix_root"))
    snapshot = _resolve_directory(manifest.get("skill_snapshot_path"))
    expected_matrix_hash = manifest.get("matrix_tree_hash")
    expected_snapshot_hash = manifest.get("skill_snapshot_hash")
    if matrix is None or not isinstance(expected_matrix_hash, str):
        entry["reasons"].append("historical_matrix_snapshot_unavailable")
    else:
        entry["matrix_root"] = str(matrix)
        try:
            if _tree_hash(matrix) != expected_matrix_hash:
                entry["reasons"].append("historical_matrix_hash_mismatch")
        except RunnerError:
            entry["reasons"].append("historical_matrix_snapshot_unreadable")
    if snapshot is None or not isinstance(expected_snapshot_hash, str):
        entry["reasons"].append("historical_snapshot_unavailable")
    else:
        entry["skill_snapshot_path"] = str(snapshot)
        try:
            if _tree_hash(snapshot) != expected_snapshot_hash:
                entry["reasons"].append("historical_snapshot_hash_mismatch")
        except RunnerError:
            entry["reasons"].append("historical_snapshot_unreadable")
    if not entry["reasons"]:
        entry["status"] = "replayable"
    return entry


def build_index(workspace: Path) -> dict[str, Any]:
    root = workspace.expanduser().resolve(strict=True)
    if not root.is_dir() or workspace.is_symlink():
        raise ValueError("workspace must be a non-symlink directory")
    manifests = sorted(root.rglob("run-manifest.json"))
    entries = [_classify(path, root) for path in manifests]
    return {
        "schema_version": "ai-product-lifecycle-replay-compat-index.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "workspace": str(root),
        "manifest_count": len(entries),
        "replayable_count": sum(item["status"] == "replayable" for item in entries),
        "archive_only_count": sum(item["status"] == "archive_only" for item in entries),
        "entries": entries,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace")
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    try:
        result = build_index(Path(args.workspace))
        encoded = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() or output.is_symlink():
                raise ValueError(f"refusing to overwrite: {output}")
            output.write_text(encoded, encoding="utf-8")
        print(encoded, end="")
        return 0
    except (OSError, ValueError) as exc:
        print(
            json.dumps(
                {"ok": False, "error": {"code": "compat_index_error", "detail": str(exc)}},
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
