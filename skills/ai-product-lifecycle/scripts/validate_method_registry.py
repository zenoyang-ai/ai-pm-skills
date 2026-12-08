#!/usr/bin/env python3
"""Validate the lifecycle method registry and its local references."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fs_safety import SafePathError, read_json, safe_child, validate_project_root


SPECIALIST_OWNERS = {
    "lifecycle",
    "ai-evaluation",
    "ai-competitive-analysis",
    "ai-annotation-and-dataset-qa",
}
REQUIRED_FIELDS = {
    "method_id",
    "name",
    "category",
    "triggers",
    "non_triggers",
    "stages",
    "routes",
    "capability_overlays",
    "assurance_profiles",
    "input_artifacts",
    "procedure",
    "output_contract",
    "acceptance_checks",
    "failure_states",
    "specialist_owner",
    "source_ids",
    "example_refs",
}


def _default_skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _strings(value, label: str, errors: list[str], *, non_empty: bool = True) -> list[str]:
    if not isinstance(value, list) or (non_empty and not value) or not all(isinstance(item, str) and item.strip() for item in value):
        errors.append(f"{label} must be a non-empty string list")
        return []
    return value


def _declared_ids(value, label: str, errors: list[str]) -> list[str]:
    result = _strings(value, label, errors)
    if len(result) != len(set(result)):
        errors.append(f"{label} contains duplicate ids")
    return result


def validate_registry(skill_root: Path, registry_path: Path, source_map_path: Path | None = None) -> dict:
    errors: list[str] = []
    registry = read_json(registry_path, "method registry")
    stage_registry = read_json(skill_root / "references/stage-registry.json", "stage registry")
    source_map = read_json(source_map_path or skill_root / "references/course-method-source-map.json", "source map")
    if not isinstance(registry, dict):
        return {"ok": False, "errors": ["method registry must be an object"]}
    if not isinstance(source_map, dict):
        return {"ok": False, "errors": ["source map must be an object"]}

    stages = stage_registry.get("stages", [])
    stage_ids = {item.get("id") for item in stages if isinstance(item, dict)}
    routes = set(stage_registry.get("project_types", []))
    overlays = set(stage_registry.get("capability_overlays", {}).keys())
    profiles = set(stage_registry.get("assurance_profiles", {}).keys())
    source_ids = set(
        _declared_ids(source_map.get("source_ids"), "source map source_ids", errors)
    )
    declared_method_ids = _declared_ids(registry.get("method_ids"), "method_ids", errors)

    methods = registry.get("methods")
    if not isinstance(methods, list):
        return {"ok": False, "errors": ["methods must be a list"]}
    seen: set[str] = set()
    for index, method in enumerate(methods):
        prefix = f"methods[{index}]"
        if not isinstance(method, dict):
            errors.append(f"{prefix} must be an object")
            continue
        errors.extend(f"{prefix} missing {field}" for field in sorted(REQUIRED_FIELDS - set(method)))
        method_id = method.get("method_id")
        if not isinstance(method_id, str) or not method_id.strip():
            errors.append(f"{prefix} method_id must be non-empty")
        elif method_id in seen:
            errors.append(f"duplicate method_id: {method_id}")
        else:
            seen.add(method_id)
        for field in ("triggers", "non_triggers", "stages", "routes", "assurance_profiles", "input_artifacts", "procedure", "output_contract", "acceptance_checks", "failure_states", "source_ids", "example_refs"):
            _strings(method.get(field), f"{prefix}.{field}", errors)
        _strings(method.get("capability_overlays"), f"{prefix}.capability_overlays", errors, non_empty=False)
        for stage_id in method.get("stages", []) if isinstance(method.get("stages"), list) else []:
            if stage_id not in stage_ids:
                errors.append(f"{prefix} unknown stage: {stage_id}")
        for route in method.get("routes", []) if isinstance(method.get("routes"), list) else []:
            if route not in routes:
                errors.append(f"{prefix} unknown route: {route}")
        for overlay in method.get("capability_overlays", []) if isinstance(method.get("capability_overlays"), list) else []:
            if overlay not in overlays:
                errors.append(f"{prefix} unknown capability overlay: {overlay}")
        for profile in method.get("assurance_profiles", []) if isinstance(method.get("assurance_profiles"), list) else []:
            if profile not in profiles:
                errors.append(f"{prefix} unknown assurance profile: {profile}")
        for source_id in method.get("source_ids", []) if isinstance(method.get("source_ids"), list) else []:
            if source_id not in source_ids:
                errors.append(f"{prefix} unknown source_id: {source_id}")
        owner = method.get("specialist_owner")
        if owner not in SPECIALIST_OWNERS:
            errors.append(f"{prefix} invalid specialist_owner: {owner!r}")
        for example_ref in method.get("example_refs", []) if isinstance(method.get("example_refs"), list) else []:
            if not isinstance(example_ref, str) or not example_ref.strip():
                errors.append(f"{prefix} example_ref must be non-empty")
                continue
            try:
                safe_child(skill_root, example_ref, "example_ref", require_regular=True)
            except SafePathError as exc:
                errors.append(f"{prefix} example_ref invalid: {exc}")

    # Bidirectional check: method source_ids must match source_map records
    map_method_sources: dict[str, set[str]] = {}
    records = source_map.get("records", []) if isinstance(source_map, dict) else []
    for r in records:
        if isinstance(r, dict) and "method_id" in r and "source_id" in r:
            map_method_sources.setdefault(r["method_id"], set()).add(r["source_id"])

    for index, method in enumerate(methods):
        if not isinstance(method, dict):
            continue
        mid = method.get("method_id")
        declared_sources = set(method.get("source_ids", [])) if isinstance(method.get("source_ids"), list) else set()
        expected_sources = map_method_sources.get(mid, set())
        if declared_sources != expected_sources:
            errors.append(
                f"methods[{index}] ({mid}) source_ids {sorted(declared_sources)} does not match source_map records {sorted(expected_sources)}"
            )

    declared_set = set(declared_method_ids)
    errors.extend(f"method_ids declares missing method: {method_id}" for method_id in sorted(declared_set - seen))
    errors.extend(f"method missing from method_ids: {method_id}" for method_id in sorted(seen - declared_set))
    return {"ok": not errors, "method_count": len(methods), "errors": errors}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-root", type=Path, default=_default_skill_root())
    parser.add_argument("--registry", dest="registry_path", type=Path)
    parser.add_argument("--source-map", dest="source_map_path", type=Path)
    parser.add_argument("--json", action="store_true", help="kept for a stable script interface")
    args = parser.parse_args(argv)
    try:
        skill_root = validate_project_root(str(args.skill_root))
        registry_path = args.registry_path or skill_root / "references/method-registry.json"
        result = validate_registry(skill_root, registry_path, args.source_map_path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 2
    except Exception as exc:
        print(json.dumps({"ok": False, "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
