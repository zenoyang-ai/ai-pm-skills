#!/usr/bin/env python3
"""Compare two screenshots and optionally enforce a calibrated pixel ratio."""

import argparse
import json
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("actual", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--threshold", type=int, default=0)
    parser.add_argument("--max-diff-ratio", type=float)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    try:
        from PIL import Image, ImageChops
    except ImportError:
        result = {"valid": False, "error": "Pillow is unavailable. Install Pillow before comparing screenshots."}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    try:
        reference = Image.open(args.reference).convert("RGBA")
        actual = Image.open(args.actual).convert("RGBA")
    except Exception as error:
        result = {"valid": False, "error": "Could not read screenshots: %s" % error}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    if reference.size != actual.size:
        result = {"valid": False, "error": "Screenshot dimensions differ: %s vs %s" % (reference.size, actual.size)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    diff = ImageChops.difference(reference, actual)
    pixels = list(diff.getdata())
    changed = sum(1 for pixel in pixels if max(pixel) > args.threshold)
    total = len(pixels)
    ratio = changed / total if total else 0.0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    diff.save(args.out)
    result = {
        "valid": True,
        "metric_type": "pixel_difference",
        "reference": str(args.reference),
        "actual": str(args.actual),
        "diff": str(args.out),
        "width": reference.width,
        "height": reference.height,
        "changed_pixels": changed,
        "total_pixels": total,
        "diff_ratio": ratio,
        "threshold": args.threshold,
        "within_threshold": args.max_diff_ratio is None or ratio <= args.max_diff_ratio,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.max_diff_ratio is not None and ratio > args.max_diff_ratio:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
