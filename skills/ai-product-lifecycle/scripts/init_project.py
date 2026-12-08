#!/usr/bin/env python3
"""Create the deterministic filesystem skeleton for an AI product project."""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from fs_safety import (
    SafePathError,
    ensure_directory as safe_ensure_directory,
    read_json as safe_read_json,
    read_text as safe_read_text,
    safe_child,
    validate_project_root as safe_validate_project_root,
    write_text as safe_write_text,
)


TRAVERSAL_RE = re.compile(r"(?:^|[/\\])\.\.(?:[/\\]|$)")
GENERATED_DIRECTORIES = (
    "state",
    "artifacts",
    "diagrams",
    "evaluations",
    "audits",
    "references",
)
VALID_ROUTES = {
    "agent",
    "ai_workbench",
    "auto",
    "general",
    "generation_workflow",
    "knowledge_graph",
    "rag",
    "sft",
}
VALID_PRIMARY_ROUTES = VALID_ROUTES - {"auto"}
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
REGISTRY_FILENAME = "stage-registry.json"


class ProjectInitError(ValueError):
    """An input or filesystem condition prevents project initialization."""


def _validate_label(value, label):
    if not value or not value.strip():
        raise ProjectInitError(f"{label} must not be empty")
    if "\x00" in value or "\n" in value or "\r" in value:
        raise ProjectInitError(f"{label} contains an invalid control character")
    if value in {".", ".."} or "/" in value or "\\" in value:
        raise ProjectInitError(f"{label} must be a single path-safe label")
    return value.strip()


def _validate_project_dir(value):
    if not value or not value.strip():
        raise ProjectInitError("project directory must not be empty")
    if "\x00" in value or TRAVERSAL_RE.search(value):
        raise ProjectInitError("project directory contains a path traversal component")

    raw_path = Path(value).expanduser()
    if raw_path.name in {"", ".", ".."}:
        raise ProjectInitError("project directory must name a concrete directory")
    try:
        return safe_validate_project_root(str(raw_path), allow_missing=True)
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc


def _project_id(name, root):
    candidate = re.sub(r"[^A-Za-z0-9]+", "-", name.lower()).strip("-")
    return candidate or root.name


def _utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _validate_overlays(values):
    if values is None:
        return []
    if isinstance(values, str):
        values = [values]
    overlays = []
    for value in values:
        normalized = _validate_label(str(value), "capability overlay").lower().replace("-", "_")
        if normalized not in VALID_CAPABILITY_OVERLAYS:
            raise ProjectInitError(
                "capability overlay must be one of: "
                + ", ".join(sorted(VALID_CAPABILITY_OVERLAYS))
            )
        if normalized not in overlays:
            overlays.append(normalized)
    return sorted(overlays)


def _validate_profile(value):
    normalized = _validate_label(str(value), "assurance profile").lower()
    if normalized not in VALID_ASSURANCE_PROFILES:
        raise ProjectInitError(
            "assurance profile must be one of: "
            + ", ".join(sorted(VALID_ASSURANCE_PROFILES))
        )
    return normalized


def _validate_context_tags(values):
    if values is None:
        return []
    if isinstance(values, str):
        values = [values]
    tags = []
    for value in values:
        normalized = _validate_label(str(value), "context tag").lower().replace("-", "_")
        if normalized not in VALID_CONTEXT_TAGS:
            raise ProjectInitError(
                "context tag must be one of: " + ", ".join(sorted(VALID_CONTEXT_TAGS))
            )
        if normalized not in tags:
            tags.append(normalized)
    return sorted(tags)


def _ensure_directory(path, root, created):
    relative = path.relative_to(root)
    existed = path.exists()
    try:
        safe_ensure_directory(root, relative, path.as_posix())
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc
    if not existed:
        created.append(relative.as_posix())


def _write_file(path, content, root, force, created, skipped):
    relative = path.relative_to(root)
    try:
        safe_path = safe_child(
            root, relative, path.as_posix(), allow_missing=True, require_regular=False
        )
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc
    if safe_path.exists():
        if not safe_path.is_file():
            raise ProjectInitError(f"expected file but found a directory: {safe_path}")
        if not force:
            skipped.append(relative.as_posix())
            return
    try:
        safe_write_text(safe_path, content, path.as_posix())
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc
    created.append(relative.as_posix())


def initialize_project(
    project_dir,
    project_name,
    route="auto",
    force=False,
    capability_overlays=None,
    assurance_profile="team",
    context_tags=None,
):
    root = _validate_project_dir(str(project_dir))
    name = _validate_label(str(project_name), "project name")
    selected_route = _validate_label(str(route), "route")
    if selected_route not in VALID_ROUTES:
        raise ProjectInitError(
            f"route must be one of: {', '.join(sorted(VALID_ROUTES))}"
        )
    overlays = _validate_overlays(capability_overlays)
    profile = _validate_profile(assurance_profile)
    normalized_context_tags = _validate_context_tags(context_tags)

    if not root.exists():
        root.mkdir(parents=True, exist_ok=True)

    created = []
    skipped = []
    for directory in GENERATED_DIRECTORIES:
        _ensure_directory(root / directory, root, created)

    now = _utc_now()
    project_state = {
        "created_at": now,
        "current_stage": "F00",
        "evidence_status": "missing",
        "human_gate_required": True,
        "input_version": "input-v1",
        "primary_route": None if selected_route == "auto" else selected_route,
        "capability_overlays": overlays,
        "assurance_profile": profile,
        "context_tags": normalized_context_tags,
        "source_manifest": "state/source-manifest.json",
        "security_scope": None,
        "last_run_id": None,
        "lifecycle_status": "not_started",
        "name": name,
        "project_id": _project_id(name, root),
        "route": selected_route,
        "run_mode": "local_reconstruction",
        "schema_version": "1.1.0",
        "source_version_status": "unchecked",
        "stage_status": "not_started",
        "stage_gates": {},
        "stage_history": {},
        "status": "initialized",
        "strict_experiment_status": "not_started",
        "real_user_value_status": "not_proven",
        "reconstruction_status": "partial",
        "updated_at": now,
    }
    registry_source = Path(__file__).resolve().parent.parent / "references" / REGISTRY_FILENAME
    if not registry_source.is_file():
        raise ProjectInitError(f"bundled registry is missing: {registry_source}")
    files = {
        "MASTER.md": (
            f"# {name}\n\n- Route: {selected_route}\n"
            f"- Primary route: {project_state['primary_route'] or 'candidate'}\n"
            f"- Capability overlays: {', '.join(overlays) or 'none'}\n"
            f"- Context tags: {', '.join(normalized_context_tags) or 'none'}\n"
            f"- Assurance profile: {profile}\n- Status: initialized\n"
        ),
        "state/project.json": json.dumps(
            project_state, ensure_ascii=False, indent=2, sort_keys=True
        )
        + "\n",
        "state/artifacts.json": "[]\n",
        "state/runs.jsonl": "",
        "state/decisions.md": "# Decisions\n\n",
        "references/stage-registry.json": registry_source.read_text(encoding="utf-8"),
    }
    for relative_path, content in files.items():
        _write_file(root / relative_path, content, root, force, created, skipped)

    return {
        "project_dir": str(root),
        "created": sorted(created),
        "skipped": sorted(skipped),
    }


def update_project_route(project_dir, route):
    """Persist a model-selected route without recreating the project."""
    root = _validate_project_dir(str(project_dir))
    selected_route = _validate_label(str(route), "route")
    if selected_route == "auto" or selected_route not in VALID_ROUTES:
        raise ProjectInitError(
            "set-route requires a resolved route; auto is only valid during initialization"
        )

    try:
        state_path = safe_child(
            root,
            Path("state") / "project.json",
            "project state",
            require_regular=True,
        )
        state = safe_read_json(state_path, "project state")
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc
    if not isinstance(state, dict):
        raise ProjectInitError(f"project state must be a JSON object: {state_path}")

    previous_route = state.get("route")
    state["route"] = selected_route
    state["primary_route"] = selected_route
    state["updated_at"] = _utc_now()
    try:
        safe_write_text(
            state_path,
            json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            "project state",
        )
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc

    master_updated = False
    try:
        master_path = safe_child(root, "MASTER.md", "MASTER.md", allow_missing=True)
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc
    if master_path.exists():
        try:
            master = safe_read_text(master_path, "MASTER.md")
        except SafePathError as exc:
            raise ProjectInitError(str(exc)) from exc
        updated_master, count = re.subn(
            r"(?m)^- Route: [^\r\n]*$",
            f"- Route: {selected_route}",
            master,
            count=1,
        )
        if count:
            try:
                safe_write_text(master_path, updated_master, "MASTER.md")
            except SafePathError as exc:
                raise ProjectInitError(str(exc)) from exc
            master_updated = True

    return {
        "project_dir": str(root),
        "previous_route": previous_route,
        "route": selected_route,
        "master_updated": master_updated,
    }


def update_project_capabilities(project_dir, overlays=None, assurance_profile=None):
    """Update overlays/profile without changing canonical stage evidence."""
    root = _validate_project_dir(str(project_dir))
    try:
        state_path = safe_child(
            root, Path("state") / "project.json", "project state", require_regular=True
        )
        state = safe_read_json(state_path, "project state")
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc
    if not isinstance(state, dict):
        raise ProjectInitError(f"project state must be a JSON object: {state_path}")
    if overlays is not None:
        state["capability_overlays"] = _validate_overlays(overlays)
    if assurance_profile is not None:
        state["assurance_profile"] = _validate_profile(assurance_profile)
    state["schema_version"] = state.get("schema_version") or "1.1.0"
    state["updated_at"] = _utc_now()
    try:
        safe_write_text(
            state_path,
            json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            "project state",
        )
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc
    return {
        "project_dir": str(root),
        "capability_overlays": state.get("capability_overlays", []),
        "assurance_profile": state.get("assurance_profile", "team"),
    }


def _bump_input_version(version: str) -> str:
    match = re.search(r"(\d+)$", str(version))
    if match:
        next_num = int(match.group(1)) + 1
        return re.sub(r"(\d+)$", str(next_num), str(version))
    return f"{version}-v2"


def update_project_context_tags(project_dir, tags):
    """Update context tags, bump input_version, and update MASTER.md."""
    root = _validate_project_dir(str(project_dir))
    normalized_tags = _validate_context_tags(tags)

    try:
        state_path = safe_child(
            root, Path("state") / "project.json", "project state", require_regular=True
        )
        state = safe_read_json(state_path, "project state")
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc
    if not isinstance(state, dict):
        raise ProjectInitError(f"project state must be a JSON object: {state_path}")

    previous_tags = state.get("context_tags", [])
    if not isinstance(previous_tags, list):
        previous_tags = []

    current_version = state.get("input_version", "input-v1")
    if normalized_tags != sorted(previous_tags):
        state["input_version"] = _bump_input_version(current_version)

    state["context_tags"] = normalized_tags
    state["schema_version"] = state.get("schema_version") or "1.1.0"
    state["updated_at"] = _utc_now()

    try:
        safe_write_text(
            state_path,
            json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            "project state",
        )
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc

    master_updated = False
    try:
        master_path = safe_child(root, "MASTER.md", "MASTER.md", allow_missing=True)
    except SafePathError as exc:
        raise ProjectInitError(str(exc)) from exc
    if master_path.exists():
        try:
            master = safe_read_text(master_path, "MASTER.md")
        except SafePathError as exc:
            raise ProjectInitError(str(exc)) from exc
        tags_str = ", ".join(normalized_tags) if normalized_tags else "none"
        if re.search(r"(?m)^- Context tags: [^\r\n]*$", master):
            updated_master, count = re.subn(
                r"(?m)^- Context tags: [^\r\n]*$",
                f"- Context tags: {tags_str}",
                master,
                count=1,
            )
        else:
            updated_master, count = re.subn(
                r"(?m)(^- Assurance profile: [^\r\n]*$)",
                f"- Context tags: {tags_str}\n\\1",
                master,
                count=1,
            )
            if not count:
                updated_master, count = re.subn(
                    r"(?m)(^- Status: [^\r\n]*$)",
                    f"- Context tags: {tags_str}\n\\1",
                    master,
                    count=1,
                )
        if count:
            try:
                safe_write_text(master_path, updated_master, "MASTER.md")
            except SafePathError as exc:
                raise ProjectInitError(str(exc)) from exc
            master_updated = True

    return {
        "project_dir": str(root),
        "previous_context_tags": previous_tags,
        "context_tags": normalized_tags,
        "input_version": state.get("input_version"),
        "master_updated": master_updated,
    }


def _build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir", nargs="?")
    parser.add_argument("project_name", nargs="?")
    parser.add_argument("--project-dir", dest="project_dir_option")
    parser.add_argument("--project-name", "--name", dest="project_name_option")
    parser.add_argument("--route", default="auto")
    parser.add_argument("--overlay", action="append", default=[])
    parser.add_argument("--context-tag", action="append", default=[])
    parser.add_argument("--assurance-profile", default="team")
    parser.add_argument("--set-route")
    parser.add_argument("--set-overlays", nargs="*")
    parser.add_argument("--set-assurance-profile")
    parser.add_argument("--set-context-tags", nargs="*", dest="set_context_tags")
    parser.add_argument("--force", action="store_true")
    return parser


def _select_argument(positional, option, label):
    if positional and option and positional != option:
        raise ProjectInitError(f"conflicting {label} arguments")
    selected = option or positional
    if not selected:
        raise ProjectInitError(f"{label} is required")
    return selected


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        project_dir = _select_argument(args.project_dir, args.project_dir_option, "project directory")
        if args.set_route is not None:
            if args.project_name or args.project_name_option or args.set_overlays is not None or args.set_assurance_profile or args.set_context_tags is not None:
                raise ProjectInitError("project name is not used with --set-route")
            result = update_project_route(project_dir, args.set_route)
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        if args.set_overlays is not None or args.set_assurance_profile is not None:
            if args.project_name or args.project_name_option or args.set_context_tags is not None:
                raise ProjectInitError("project name is not used with capability updates")
            result = update_project_capabilities(
                project_dir,
                overlays=args.set_overlays,
                assurance_profile=args.set_assurance_profile,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        if args.set_context_tags is not None:
            if args.project_name or args.project_name_option:
                raise ProjectInitError("project name is not used with --set-context-tags")
            result = update_project_context_tags(project_dir, args.set_context_tags)
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
            return 0
        project_name = _select_argument(args.project_name, args.project_name_option, "project name")
        result = initialize_project(
            project_dir,
            project_name,
            route=args.route,
            force=args.force,
            capability_overlays=args.overlay,
            assurance_profile=args.assurance_profile,
            context_tags=args.context_tag,
        )
    except (OSError, ProjectInitError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
