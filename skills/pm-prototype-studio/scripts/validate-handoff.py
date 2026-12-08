#!/usr/bin/env python3
"""Validate an output manifest without overstating Figma or MoDao delivery."""

import argparse
import hashlib
import json
import sys
from pathlib import Path


FIGMA_STATUSES = {"not_requested", "unavailable", "capture_only", "structured_passed", "failed"}
MODAO_STATUSES = {"not_requested", "handoff_only", "imported_unverified", "imported_passed", "failed"}
HTML_STATUSES = {"not_started", "failed", "passed", "passed_with_notes"}
FLOW_STATUSES = {"not_started", "failed", "passed", "passed_with_notes"}
STANDARD_FILES = (
    "prototype-spec.yaml",
    "screen-map.md",
    "decision-log.md",
    "source/index.html",
    "dist/index.html",
    "prototype.html",
    "test-report.html",
    "figma-handoff.md",
    "modao-checklist.md",
)
STANDARD_DIRECTORIES = (
    "screenshots/reference",
    "screenshots/baseline",
    "screenshots/actual",
    "screenshots/diff",
)


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_child(root, relative):
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    return candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    root = args.output_dir.resolve()
    errors = []
    warnings = []
    manifest = {}
    manifest_path = safe_child(root, "manifest.json")
    if manifest_path is None or not manifest_path.is_file():
        errors.append("manifest.json is required inside the output directory")
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            errors.append("manifest.json is not valid JSON: %s" % error)
    if isinstance(manifest, dict):
        for relative in STANDARD_FILES:
            required = safe_child(root, relative)
            if required is None or not required.is_file():
                errors.append(f"{relative} is required by the delivery contract")
        for relative in STANDARD_DIRECTORIES:
            required = safe_child(root, relative)
            if required is None or not required.is_dir():
                errors.append(f"{relative} directory is required by the delivery contract")
        for key in ("spec_version", "html_status", "figma_status", "modao_status", "primary_flow"):
            if not manifest.get(key):
                errors.append("manifest.%s is required" % key)
        if manifest.get("html_status") not in HTML_STATUSES:
            errors.append("manifest.html_status has an unsupported value")
        if manifest.get("figma_status") not in FIGMA_STATUSES:
            errors.append("manifest.figma_status has an unsupported value")
        if manifest.get("modao_status") not in MODAO_STATUSES:
            errors.append("manifest.modao_status has an unsupported value")
        if manifest.get("primary_flow") not in FLOW_STATUSES:
            errors.append("manifest.primary_flow has an unsupported value")
        if manifest.get("html_status") in {"passed", "passed_with_notes"}:
            html = safe_child(root, "dist/index.html")
            if html is None or not html.is_file():
                errors.append("dist/index.html is required when html_status is passed")
        if manifest.get("primary_flow") == "passed":
            for relative in ("flow.json", "browser-smoke.json", "package.json", "package-lock.json"):
                required = safe_child(root, relative)
                if required is None or not required.is_file():
                    errors.append(f"{relative} is required when primary_flow is passed")
        if manifest.get("modao_status") == "handoff_only":
            checklist = safe_child(root, "modao-checklist.md")
            if checklist is None or not checklist.is_file():
                errors.append("modao-checklist.md is required for modao_status handoff_only")
            warnings.append("MoDao is marked handoff_only; this does not prove an import occurred")
        if manifest.get("modao_status") == "imported_unverified":
            warnings.append("MoDao import is not verified; keep the status until a real import check exists")
        if manifest.get("figma_status") == "capture_only":
            warnings.append("Figma is capture_only; G4 editable delivery has not passed")
        if manifest.get("figma_status") == "structured_passed":
            handoff = safe_child(root, "figma-handoff.md")
            if handoff is None or not handoff.is_file():
                errors.append("figma-handoff.md is required when figma_status is structured_passed")
        svg_name = manifest.get("figma_import_svg")
        if svg_name:
            svg = safe_child(root, svg_name)
            if svg is None or not svg.is_file():
                errors.append("manifest.figma_import_svg points to a missing file")
        evidence = manifest.get("evidence")
        artifacts = evidence.get("artifacts") if isinstance(evidence, dict) else None
        if not isinstance(artifacts, list) or not artifacts:
            errors.append("manifest.evidence.artifacts must contain reproducible evidence paths")
        else:
            for artifact in artifacts:
                if not isinstance(artifact, str) or not artifact:
                    errors.append("manifest.evidence.artifacts entries must be non-empty strings")
                    continue
                target = safe_child(root, artifact)
                if target is None or not target.exists():
                    errors.append(f"manifest artifact is missing: {artifact}")
        lineage = manifest.get("lineage")
        hashes = lineage.get("sha256") if isinstance(lineage, dict) else None
        if not isinstance(hashes, dict):
            errors.append("manifest.lineage.sha256 is required")
        else:
            for required_hash in ("prototype-spec.yaml", "dist/index.html"):
                if required_hash not in hashes:
                    errors.append(f"manifest.lineage.sha256.{required_hash} is required")
            for relative, expected_hash in hashes.items():
                if not isinstance(relative, str) or not isinstance(expected_hash, str):
                    errors.append("manifest.lineage.sha256 must map paths to SHA-256 strings")
                    continue
                target = safe_child(root, relative)
                if target is None or not target.is_file():
                    errors.append(f"manifest hash target is missing: {relative}")
                    continue
                actual_hash = file_sha256(target)
                if actual_hash != expected_hash:
                    errors.append(f"manifest hash mismatch: {relative}")
        if (
            manifest.get("figma_status") == "structured_passed"
            and manifest.get("figma_file_state") == "blank_file_created_mcp_rate_limited"
        ):
            errors.append("a blank rate-limited Figma file cannot be marked structured_passed")
    else:
        errors.append("manifest.json must contain an object")
    result = {"valid": not errors, "errors": errors, "warnings": warnings, "manifest": manifest, "output_dir": str(root)}
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("valid: %s" % result["valid"])
        for error in errors:
            print("error: %s" % error)
        for warning in warnings:
            print("warning: %s" % warning)
    return 0 if result["valid"] else 2


if __name__ == "__main__":
    sys.exit(main())
