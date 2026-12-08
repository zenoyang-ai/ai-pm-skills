#!/usr/bin/env python3
"""Migrate an older lifecycle project state to the 1.1 route/profile contract.

The command is dry-run by default. --apply writes a timestamped snapshot and
report before replacing only state/project.json. Artifact files, receipts,
gates and historical run records are never rewritten.
"""

from __future__ import annotations

import argparse
import json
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


VALID_ROUTES = {
    "general",
    "agent",
    "rag",
    "generation_workflow",
    "ai_workbench",
    "knowledge_graph",
    "sft",
}
VALID_OVERLAYS = {"retrieval", "generation", "agent_actions", "graph", "training", "workbench", "multimodal", "growth", "voice_realtime"}
VALID_PROFILES = {"personal-local", "team", "regulated"}
VALID_CONTEXT_TAGS = {
    "complex_tob",
    "document_intelligence",
    "compliance_review",
    "org_approval_chain",
    "async_workflow",
    "platform_release",
}


class MigrationError(ValueError):
    pass


def _utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _load(root):
    try:
        path = safe_child(root, Path("state") / "project.json", "project state", require_regular=True)
        payload = safe_read_json(path, "project state")
    except SafePathError as exc:
        raise MigrationError(str(exc)) from exc
    if not isinstance(payload, dict):
        raise MigrationError("state/project.json must contain an object")
    return path, payload


def _plan(state):
    planned = dict(state)
    changes = []
    legacy_route = state.get("route")
    primary_route = state.get("primary_route")
    if primary_route is None and isinstance(legacy_route, str) and legacy_route.strip().lower() in VALID_ROUTES:
        planned["primary_route"] = legacy_route.strip().lower()
        changes.append({"field": "primary_route", "from": None, "to": planned["primary_route"]})
    elif primary_route is not None and str(primary_route).strip().lower() not in VALID_ROUTES:
        raise MigrationError(f"invalid primary_route: {primary_route}")
    if planned.get("route") is None and planned.get("primary_route") in VALID_ROUTES:
        planned["route"] = planned["primary_route"]
        changes.append({"field": "route", "from": None, "to": planned["route"]})
    if planned.get("route") and planned.get("primary_route") and str(planned["route"]).strip().lower() != str(planned["primary_route"]).strip().lower():
        raise MigrationError("route and primary_route disagree; resolve manually")
    overlays = state.get("capability_overlays")
    if overlays is None:
        planned["capability_overlays"] = []
        changes.append({"field": "capability_overlays", "from": None, "to": []})
    elif not isinstance(overlays, list) or not all(isinstance(item, str) and item.strip().lower().replace("-", "_") in VALID_OVERLAYS for item in overlays):
        raise MigrationError("capability_overlays must be a list of known overlay names")
    else:
        normalized = sorted({item.strip().lower().replace("-", "_") for item in overlays})
        if normalized != overlays:
            planned["capability_overlays"] = normalized
            changes.append({"field": "capability_overlays", "from": overlays, "to": normalized})
    context_tags = state.get("context_tags")
    if context_tags is None:
        planned["context_tags"] = []
        changes.append({"field": "context_tags", "from": None, "to": []})
    elif not isinstance(context_tags, list) or not all(
        isinstance(item, str)
        and item.strip().lower().replace("-", "_") in VALID_CONTEXT_TAGS
        for item in context_tags
    ):
        raise MigrationError("context_tags must be a list of known context tags")
    else:
        normalized = sorted({item.strip().lower().replace("-", "_") for item in context_tags})
        if normalized != context_tags:
            planned["context_tags"] = normalized
            changes.append({"field": "context_tags", "from": context_tags, "to": normalized})
    profile = state.get("assurance_profile")
    if profile is None:
        planned["assurance_profile"] = "team"
        changes.append({"field": "assurance_profile", "from": None, "to": "team"})
    elif str(profile).strip().lower() not in VALID_PROFILES:
        raise MigrationError(f"invalid assurance_profile: {profile}")
    if planned.get("source_manifest") is None:
        planned["source_manifest"] = "state/source-manifest.json"
        changes.append({"field": "source_manifest", "from": None, "to": planned["source_manifest"]})
    if str(state.get("schema_version", "")).strip() != "1.1.0":
        planned["schema_version"] = "1.1.0"
        changes.append({"field": "schema_version", "from": state.get("schema_version"), "to": "1.1.0"})
    if changes:
        planned["updated_at"] = _utc_now()
    return planned, changes


def migrate_project(project_dir: str, apply: bool = False) -> dict:
    try:
        root = safe_validate_project_root(project_dir, allow_missing=False)
    except SafePathError as exc:
        raise MigrationError(str(exc)) from exc
    state_path, state = _load(root)
    planned, changes = _plan(state)
    result = {
        "schema_version": "ai-product-lifecycle-migration.v1",
        "project_dir": str(root),
        "dry_run": not apply,
        "changed": bool(changes),
        "changes": changes,
        "snapshot_path": None,
        "report_path": None,
    }
    if not apply or not changes:
        return result
    stamp = _stamp()
    state_written = False
    try:
        safe_ensure_directory(root, Path("state") / "migrations", "migration directory")
        snapshot_rel = Path("state") / "migrations" / f"project-{stamp}.json.bak"
        report_rel = Path("state") / "migrations" / f"report-{stamp}.json"
        snapshot = safe_child(root, snapshot_rel, "migration snapshot", allow_missing=True)
        report = safe_child(root, report_rel, "migration report", allow_missing=True)
        safe_write_text(snapshot, json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n", "migration snapshot")
        try:
            safe_write_text(state_path, json.dumps(planned, ensure_ascii=False, indent=2, sort_keys=True) + "\n", "project state")
            state_written = True
        except Exception:
            safe_write_text(state_path, json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n", "project state rollback")
            raise
        result["snapshot_path"] = snapshot_rel.as_posix()
        result["report_path"] = report_rel.as_posix()
        safe_write_text(report, json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", "migration report")
    except (OSError, SafePathError) as exc:
        if state_written:
            try:
                safe_write_text(
                    state_path,
                    json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    "project state rollback",
                )
            except SafePathError:
                pass
        raise MigrationError(str(exc)) from exc
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    try:
        payload = migrate_project(args.project_dir, args.apply)
    except (OSError, MigrationError) as exc:
        payload = {"error": str(exc)}
        print(json.dumps(payload, ensure_ascii=False))
        return 2
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
