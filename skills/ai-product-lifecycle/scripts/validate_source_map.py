#!/usr/bin/env python3
"""Validate the course-to-method source map without fetching external sources."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from fs_safety import SafePathError, read_json, validate_project_root


CONTENT_CLASSES = {
    "normative_method",
    "solution_pattern",
    "few_shot_example",
    "counterexample",
    "evaluation_asset",
    "time_sensitive_claim",
    "domain_claim_needs_expert",
    "discarded",
}
ADOPTIONS = {"adopt", "adapt", "counterexample", "exclude"}
MATERIAL_FORMATS = {"docx", "pdf", "html", "catalog"}
MATERIAL_RELATIONSHIPS = {"primary", "companion", "asset", "template", "catalog"}
MATERIAL_CLASSES = {"method", "technical_reference", "case", "evaluation_asset", "career", "catalog"}
MATERIAL_REVIEW_STATUSES = {"reviewed"}
MATERIAL_DISPOSITIONS = {"adopt", "adapt", "reference", "counterexample", "exclude"}
MATERIAL_REQUIRED_FIELDS = {
    "material_id",
    "title",
    "format",
    "source_locator",
    "relationship",
    "content_class",
    "review_status",
    "disposition",
    "mapped_source_ids",
    "method_ids",
    "target_stages",
    "evidence_boundary",
    "reason",
}
LOCAL_PATH_RE = re.compile(r"(?:^|/)(?:Users|private|var|tmp|home|opt|Volumes)/", re.IGNORECASE)
EXTERNAL_MATERIAL_ID_RE = re.compile(r"^external-[A-Za-z0-9][A-Za-z0-9._-]*$")
SOURCE_LOCATION_HINTS = (
    "主题", "章节", "部分", "页", "P1", "表", "流程", "模块", "段落", "字段",
    "场景", "目录", "问", "指标", "规则", "架构", "案例", "内容", "数据", "评测",
    "引用", "检索", "审核", "商业", "调研", "报告", "项目", "截图", "链路", "开发",
    "服务", "演示", "总结", "协议", "对比",
)
REQUIRED_FIELDS = {
    "source_id",
    "material_ids",
    "source_locator",
    "source_location",
    "method_id",
    "content_class",
    "adoption",
    "target_stages",
    "target_artifacts",
    "reason",
    "evidence_boundary",
    "freshness_requirement",
}


def _default_skill_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load(path: Path, label: str):
    return read_json(path, label)


def _has_granular_source_location(value: str) -> bool:
    normalized = value.strip()
    return len(normalized) >= 4 and any(hint in normalized for hint in SOURCE_LOCATION_HINTS)


def _is_allowed_material_id(value: object, inventory_material_ids: set[str]) -> bool:
    return isinstance(value, str) and (
        value in inventory_material_ids or EXTERNAL_MATERIAL_ID_RE.fullmatch(value) is not None
    )


def _validate_material_inventory(
    inventory: object,
    source_ids: set[str],
    method_ids: set[str],
    stage_ids: set[str],
) -> tuple[list[str], dict]:
    errors: list[str] = []
    if not isinstance(inventory, dict):
        return ["material inventory must be an object"], {}
    catalog = inventory.get("catalog")
    materials = inventory.get("materials")
    if not isinstance(catalog, dict):
        errors.append("material inventory catalog must be an object")
        catalog = {}
    if not isinstance(materials, list):
        return errors + ["material inventory materials must be a list"], {}

    expected_ids = {f"{index:02d}" for index in range(1, 37)}
    seen_ids: set[str] = set()
    for index, material in enumerate(materials):
        prefix = f"materials[{index}]"
        if not isinstance(material, dict):
            errors.append(f"{prefix} must be an object")
            continue
        for key, value in material.items():
            if isinstance(value, str) and LOCAL_PATH_RE.search(value):
                errors.append(f"{prefix}.{key} contains a local path")
        errors.extend(f"{prefix} missing {field}" for field in sorted(MATERIAL_REQUIRED_FIELDS - set(material)))
        material_id = material.get("material_id")
        if not isinstance(material_id, str) or not re.fullmatch(r"\d{2}", material_id):
            errors.append(f"{prefix}.material_id must be a two-digit string")
        elif material_id in seen_ids:
            errors.append(f"duplicate material_id: {material_id}")
        else:
            seen_ids.add(material_id)
        for field in ("title", "source_locator", "evidence_boundary", "reason"):
            value = material.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{prefix}.{field} must be non-empty")
            elif LOCAL_PATH_RE.search(value):
                errors.append(f"{prefix}.{field} contains a local path")
        if material.get("format") not in MATERIAL_FORMATS:
            errors.append(f"{prefix}.format is invalid: {material.get('format')!r}")
        if material.get("relationship") not in MATERIAL_RELATIONSHIPS:
            errors.append(f"{prefix}.relationship is invalid: {material.get('relationship')!r}")
        if material.get("content_class") not in MATERIAL_CLASSES:
            errors.append(f"{prefix}.content_class is invalid: {material.get('content_class')!r}")
        if material.get("review_status") not in MATERIAL_REVIEW_STATUSES:
            errors.append(f"{prefix}.review_status is invalid: {material.get('review_status')!r}")
        disposition = material.get("disposition")
        if disposition not in MATERIAL_DISPOSITIONS:
            errors.append(f"{prefix}.disposition is invalid: {disposition!r}")
        for field, allowed in (("mapped_source_ids", source_ids), ("method_ids", method_ids), ("target_stages", stage_ids)):
            values = material.get(field)
            if not isinstance(values, list) or any(not isinstance(item, str) or not item.strip() for item in values):
                errors.append(f"{prefix}.{field} must be a string list")
                continue
            if len(values) != len(set(values)):
                errors.append(f"{prefix}.{field} contains duplicates")
            for item in values:
                if item not in allowed:
                    errors.append(f"{prefix}.{field} contains unknown value: {item}")
        if disposition in {"adopt", "adapt", "counterexample"}:
            if not material.get("method_ids"):
                errors.append(f"{prefix} adopted material must map to at least one method")
            if not material.get("target_stages"):
                errors.append(f"{prefix} adopted material must map to at least one stage")
        if disposition == "exclude" and not str(material.get("reason", "")).strip():
            errors.append(f"{prefix} excluded material needs a reason")

    if seen_ids != expected_ids:
        errors.append(
            "material inventory must contain exactly 01-36; "
            f"missing={sorted(expected_ids - seen_ids)}, extra={sorted(seen_ids - expected_ids)}"
        )
    expected_counts = {
        "total_materials": 36,
        "complete_topic_notes": 14,
        "pdfs": 21,
        "catalog_entries": 1,
    }
    for field, expected in expected_counts.items():
        if catalog.get(field) != expected:
            errors.append(f"catalog.{field} must equal {expected}")
    computed_counts = {
        "total_materials": len(materials),
        "complete_topic_notes": sum(item.get("format") == "docx" for item in materials if isinstance(item, dict)),
        "pdfs": sum(item.get("format") == "pdf" for item in materials if isinstance(item, dict)),
        "catalog_entries": sum(item.get("format") == "catalog" for item in materials if isinstance(item, dict)),
    }
    if computed_counts != expected_counts:
        errors.append(f"material format counts do not match 14/21/1: {computed_counts}")
    return errors, {
        "material_count": len(materials),
        "material_dispositions": {
            disposition: sum(item.get("disposition") == disposition for item in materials if isinstance(item, dict))
            for disposition in sorted(MATERIAL_DISPOSITIONS)
        },
    }


def _declared_ids(value, label: str, errors: list[str]) -> list[str]:
    if not isinstance(value, list) or not value or not all(isinstance(item, str) and item.strip() for item in value):
        errors.append(f"{label} must be a non-empty string list")
        return []
    if len(value) != len(set(value)):
        errors.append(f"{label} contains duplicate ids")
    return value


def validate_map(
    skill_root: Path,
    map_path: Path,
    registry_path: Path | None = None,
    inventory_path: Path | None = None,
) -> dict:
    errors: list[str] = []
    source_map = _load(map_path, "source map")
    registry = _load(skill_root / "references/stage-registry.json", "stage registry")
    method_registry = _load(registry_path or skill_root / "references/method-registry.json", "method registry")
    inventory = _load(
        inventory_path or skill_root / "references/course-material-inventory.json",
        "course material inventory",
    )

    if not isinstance(source_map, dict):
        return {"ok": False, "errors": ["source map must be an object"]}
    records = source_map.get("records")
    if not isinstance(records, list):
        return {"ok": False, "errors": ["source map records must be a list"]}

    declared_source_ids = _declared_ids(source_map.get("source_ids"), "source_ids", errors)

    stages = registry.get("stages", []) if isinstance(registry, dict) else []
    stage_ids = {
        item.get("id")
        for item in stages
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    declared_method_ids = _declared_ids(
        method_registry.get("method_ids") if isinstance(method_registry, dict) else None,
        "method registry method_ids",
        errors,
    )
    method_ids = set(declared_method_ids)
    inventory_errors, inventory_summary = _validate_material_inventory(
        inventory,
        set(declared_source_ids),
        method_ids,
        stage_ids,
    )
    errors.extend(inventory_errors)

    inventory_materials = inventory.get("materials", []) if isinstance(inventory, dict) else []
    inventory_material_ids = {
        item.get("material_id")
        for item in inventory_materials
        if isinstance(item, dict) and isinstance(item.get("material_id"), str)
    }
    inventory_source_materials: dict[str, set[str]] = {}
    inventory_material_sources: dict[str, set[str]] = {}
    for item in inventory_materials:
        if not isinstance(item, dict) or not isinstance(item.get("material_id"), str):
            continue
        material_id = item["material_id"]
        mapped_sources = item.get("mapped_source_ids", [])
        if not isinstance(mapped_sources, list):
            continue
        inventory_material_sources[material_id] = set(mapped_sources)
        for source_id in mapped_sources:
            inventory_source_materials.setdefault(source_id, set()).add(material_id)

    seen_pairs: set[tuple[str, str, str, str, str]] = set()
    seen_sources: set[str] = set()
    seen_methods: set[str] = set()
    map_source_materials: dict[str, set[str]] = {}
    map_material_sources: dict[str, set[str]] = {}
    for index, record in enumerate(records):
        prefix = f"records[{index}]"
        if not isinstance(record, dict):
            errors.append(f"{prefix} must be an object")
            continue
        missing = sorted(REQUIRED_FIELDS - set(record))
        errors.extend(f"{prefix} missing {field}" for field in missing)
        source_id = record.get("source_id")
        method_id = record.get("method_id")
        if source_id not in set(declared_source_ids):
            errors.append(f"{prefix} unknown source_id: {source_id!r}")
        else:
            seen_sources.add(source_id)
        if method_id not in method_ids:
            errors.append(f"{prefix} unknown method_id: {method_id!r}")
        elif isinstance(method_id, str):
            seen_methods.add(method_id)
        pair = (
            str(source_id),
            str(method_id),
            str(record.get("source_location")),
            str(record.get("content_class")),
            str(record.get("adoption")),
        )
        if pair in seen_pairs:
            errors.append(f"{prefix} duplicate source-method mapping: {pair[0]} -> {pair[1]}")
        seen_pairs.add(pair)
        content_class = record.get("content_class")
        adoption = record.get("adoption")
        if content_class not in CONTENT_CLASSES:
            errors.append(f"{prefix} invalid content_class: {content_class!r}")
        if adoption not in ADOPTIONS:
            errors.append(f"{prefix} invalid adoption: {adoption!r}")
        for field in ("source_locator", "source_location", "reason", "evidence_boundary", "freshness_requirement"):
            if not isinstance(record.get(field), str) or not record[field].strip():
                errors.append(f"{prefix} {field} must be non-empty")
        source_location = record.get("source_location")
        if isinstance(source_location, str) and source_location.strip() and not _has_granular_source_location(source_location):
            errors.append(f"{prefix} source_location must identify a chapter, page, table, or section")
        material_ids = record.get("material_ids")
        if (
            not isinstance(material_ids, list)
            or not material_ids
            or any(not isinstance(item, str) or not item.strip() for item in material_ids)
        ):
            errors.append(f"{prefix} material_ids must be a non-empty string list")
            material_ids = []
        elif len(material_ids) != len(set(material_ids)):
            errors.append(f"{prefix} material_ids contains duplicates")
        for material_id in material_ids:
            if not _is_allowed_material_id(material_id, inventory_material_ids):
                errors.append(f"{prefix} material_ids contains unknown value: {material_id!r}")
            elif material_id in inventory_material_ids:
                map_source_materials.setdefault(source_id, set()).add(material_id)
                map_material_sources.setdefault(material_id, set()).add(source_id)
        for stage_id in record.get("target_stages", []) if isinstance(record.get("target_stages"), list) else []:
            if stage_id not in stage_ids:
                errors.append(f"{prefix} unknown stage: {stage_id!r}")

    # Bidirectional check: material mapped_source_ids must match source-map material_ids.
    for source_id in set(declared_source_ids):
        expected_materials = inventory_source_materials.get(source_id, set())
        observed_materials = map_source_materials.get(source_id, set())
        if expected_materials != observed_materials:
            errors.append(
                f"source_map source ({source_id}) material_ids {sorted(observed_materials)} "
                f"does not match inventory mapped_source_ids {sorted(expected_materials)}"
            )
    for material_id, expected_sources in inventory_material_sources.items():
        observed_sources = map_material_sources.get(material_id, set())
        if expected_sources != observed_sources:
            errors.append(
                f"inventory material ({material_id}) mapped_source_ids {sorted(expected_sources)} "
                f"does not match source_map material_ids {sorted(observed_sources)}"
            )

    # Bidirectional check: method source_ids must match source_map records
    map_method_sources: dict[str, set[str]] = {}
    for r in records:
        if isinstance(r, dict) and "method_id" in r and "source_id" in r:
            map_method_sources.setdefault(r["method_id"], set()).add(r["source_id"])

    methods = method_registry.get("methods", []) if isinstance(method_registry, dict) else []
    for index, method in enumerate(methods):
        if not isinstance(method, dict):
            continue
        mid = method.get("method_id")
        declared_sources = set(method.get("source_ids", [])) if isinstance(method.get("source_ids"), list) else set()
        expected_sources = map_method_sources.get(mid, set())
        if declared_sources != expected_sources:
            errors.append(
                f"method_registry method ({mid}) source_ids {sorted(declared_sources)} does not match source_map records {sorted(expected_sources)}"
            )

    errors.extend(f"missing declared source: {source_id}" for source_id in sorted(set(declared_source_ids) - seen_sources))
    errors.extend(f"missing mapped method: {method_id}" for method_id in sorted(set(declared_method_ids) - seen_methods))
    return {
        "ok": not errors,
        "record_count": len(records),
        "source_count": len(seen_sources),
        "method_count": len(seen_methods),
        **inventory_summary,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-root", type=Path, default=_default_skill_root())
    parser.add_argument("--map", dest="map_path", type=Path)
    parser.add_argument("--registry", dest="registry_path", type=Path)
    parser.add_argument("--inventory", dest="inventory_path", type=Path)
    parser.add_argument("--json", action="store_true", help="kept for a stable script interface")
    args = parser.parse_args(argv)
    try:
        skill_root = validate_project_root(str(args.skill_root))
        map_path = args.map_path or skill_root / "references/course-method-source-map.json"
        result = validate_map(skill_root, map_path, args.registry_path, args.inventory_path)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 2
    except Exception as exc:  # structured failure is part of the contract
        print(json.dumps({"ok": False, "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
