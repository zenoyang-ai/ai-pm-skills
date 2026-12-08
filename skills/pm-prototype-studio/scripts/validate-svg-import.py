#!/usr/bin/env python3
"""Validate the portable editable SVG fallback emitted for Figma/MoDao handoff."""

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


SVG_NS = "{http://www.w3.org/2000/svg}"
REQUIRED_GROUPS = {"rail", "workspace-sidebar", "main", "feature-grid", "records"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    errors = []
    warnings = []
    path = args.svg.resolve()
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as error:
        result = {"valid": False, "errors": [f"Could not parse SVG: {error}"], "warnings": []}
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.as_json else result)
        return 2

    if root.tag != f"{SVG_NS}svg":
        errors.append("root element must be svg")
    for attr in ("width", "height", "viewBox"):
        if not root.get(attr):
            errors.append(f"root {attr} is required")

    groups = {element.get("id") for element in root.iter(f"{SVG_NS}g") if element.get("id")}
    missing_groups = sorted(REQUIRED_GROUPS - groups)
    if missing_groups:
        errors.append("missing semantic groups: " + ", ".join(missing_groups))

    text_count = sum(1 for element in root.iter(f"{SVG_NS}text") if (element.text or "").strip())
    use_count = sum(1 for element in root.iter(f"{SVG_NS}use"))
    image_count = sum(1 for element in root.iter(f"{SVG_NS}image"))
    foreign_count = sum(1 for element in root.iter(f"{SVG_NS}foreignObject"))
    if text_count < 10:
        errors.append(f"expected editable text nodes, found {text_count}")
    if use_count < 3:
        warnings.append(f"few reusable vector symbols found: {use_count}")
    if image_count:
        errors.append("raster image nodes are not allowed in the editable fallback")
    if foreign_count:
        errors.append("foreignObject is not portable across the Figma/MoDao SVG import path")

    result = {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "groups": sorted(groups),
        "text_nodes": text_count,
        "vector_uses": use_count,
        "image_nodes": image_count,
        "foreign_objects": foreign_count,
        "source": str(path),
    }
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
