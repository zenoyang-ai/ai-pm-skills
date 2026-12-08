#!/usr/bin/env python3
"""Validate normalized geometry evidence for a reference-clone prototype."""

import argparse
import hashlib
import json
import sys
from pathlib import Path


ANCHORS = (
    "rail_width",
    "workspace_sidebar_width",
    "workspace_sidebar_right",
    "feature_grid_left",
    "feature_grid_right",
    "hero_top",
    "hero_height",
    "compact_top",
    "compact_height",
    "records_top",
    "rail_message_top",
    "rail_create_top",
    "rail_profile_top",
)
HORIZONTAL_ANCHORS = {
    "rail_width",
    "workspace_sidebar_width",
    "workspace_sidebar_right",
    "feature_grid_left",
    "feature_grid_right",
}


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def emit(payload, as_json):
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("valid: %s" % payload["valid"])
        for error in payload["errors"]:
            print("error: %s" % error)
        for warning in payload["warnings"]:
            print("warning: %s" % warning)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("geometry_json", type=Path)
    parser.add_argument("--max-delta", type=float, default=0.02)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()

    errors = []
    warnings = []
    try:
        payload = json.loads(args.geometry_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        result = {"valid": False, "errors": [f"Could not read geometry JSON: {error}"], "warnings": []}
        emit(result, args.as_json)
        return 2

    reference = payload.get("reference") if isinstance(payload, dict) else None
    actual = payload.get("actual") if isinstance(payload, dict) else None
    contract_viewport = payload.get("contract_viewport") if isinstance(payload, dict) else None
    image = reference.get("image") if isinstance(reference, dict) else None
    reference_ratios = reference.get("anchors_ratio") if isinstance(reference, dict) else None
    viewport = actual.get("viewport_css") if isinstance(actual, dict) else None
    actual_px = actual.get("anchors_px") if isinstance(actual, dict) else None
    actual_ratios = actual.get("anchors_ratio") if isinstance(actual, dict) else None
    measurement = payload.get("measurement") if isinstance(payload, dict) else None

    if not isinstance(image, dict) or not isinstance(image.get("width"), (int, float)) or not isinstance(image.get("height"), (int, float)):
        errors.append("reference.image.width/height are required")
    if not isinstance(viewport, dict) or not isinstance(viewport.get("width"), (int, float)) or not isinstance(viewport.get("height"), (int, float)):
        errors.append("actual.viewport_css.width/height are required")
    if not isinstance(contract_viewport, dict) or not isinstance(contract_viewport.get("width"), (int, float)) or not isinstance(contract_viewport.get("height"), (int, float)):
        errors.append("contract_viewport.width/height are required")
    elif isinstance(viewport, dict) and (viewport.get("width"), viewport.get("height")) != (contract_viewport.get("width"), contract_viewport.get("height")):
        errors.append("actual.viewport_css must match contract_viewport")
    if not isinstance(reference_ratios, dict):
        errors.append("reference.anchors_ratio is required")
    if not isinstance(actual_px, dict) or not isinstance(actual_ratios, dict):
        errors.append("actual.anchors_px and actual.anchors_ratio are required")
    if not isinstance(measurement, dict):
        errors.append("measurement evidence is required")
    else:
        if measurement.get("coordinate_system") != "viewport_css_top_left":
            errors.append("measurement.coordinate_system must be viewport_css_top_left")
        source_html = measurement.get("source_html")
        expected_hash = measurement.get("source_html_sha256")
        if not isinstance(source_html, str) or not source_html:
            errors.append("measurement.source_html is required")
        elif not isinstance(expected_hash, str) or len(expected_hash) != 64:
            errors.append("measurement.source HTML hash is required")
        else:
            source_path = (args.geometry_json.parent / source_html).resolve()
            try:
                source_path.relative_to(args.geometry_json.parent.resolve())
            except ValueError:
                errors.append("measurement.source_html must stay inside the output directory")
            else:
                if not source_path.is_file():
                    errors.append("measurement.source_html points to a missing file")
                elif file_sha256(source_path) != expected_hash:
                    errors.append("measurement.source HTML hash does not match the current file")

    computed = {}
    mismatches = {}
    if not errors:
        for anchor in ANCHORS:
            if anchor not in reference_ratios or anchor not in actual_px or anchor not in actual_ratios:
                errors.append(f"missing anchor: {anchor}")
                continue
            axis = viewport["width"] if anchor in HORIZONTAL_ANCHORS else viewport["height"]
            if not isinstance(axis, (int, float)) or axis <= 0:
                errors.append(f"invalid viewport axis for {anchor}")
                continue
            computed[anchor] = actual_px[anchor] / axis
            if abs(computed[anchor] - actual_ratios[anchor]) > 0.0015:
                mismatches[anchor] = {"stored": actual_ratios[anchor], "computed": computed[anchor]}
        if mismatches:
            errors.append("actual anchor ratios do not match actual pixel values")

    deltas = {}
    if not errors:
        for anchor in ANCHORS:
            delta = abs(actual_ratios[anchor] - reference_ratios[anchor])
            deltas[anchor] = delta
            if delta > args.max_delta:
                message = f"{anchor} delta {delta:.4f} exceeds max_delta {args.max_delta:.4f}"
                if anchor in {"rail_message_top", "rail_create_top", "rail_profile_top"}:
                    errors.append(message)
                else:
                    warnings.append(message)

    result = {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "max_delta": args.max_delta,
        "computed_actual_ratios": computed,
        "reference_deltas": deltas,
        "source": str(args.geometry_json.resolve()),
    }
    emit(result, args.as_json)
    return 0 if result["valid"] else 2


if __name__ == "__main__":
    sys.exit(main())
