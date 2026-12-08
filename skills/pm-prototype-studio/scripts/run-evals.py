#!/usr/bin/env python3
"""Run deterministic PM Prototype Studio fixture and artifact checks."""

import argparse
import json
import subprocess
import sys
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]


def run(command):
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    return {"command": command, "passed": result.returncode == 0, "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    errors = []
    config_path = SKILL_ROOT / "evals/evals.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    cases = config.get("cases")
    if not isinstance(cases, list) or not cases:
        errors.append("evals/evals.json needs non-empty cases")
        cases = []
    seen = set()
    for case in cases:
        case_id = case.get("id") if isinstance(case, dict) else None
        if not case_id or case_id in seen:
            errors.append("eval case ids must be unique and non-empty")
            continue
        seen.add(case_id)
        fixture_path = SKILL_ROOT / "evals" / str(case.get("fixture", ""))
        if not fixture_path.is_file():
            errors.append(f"missing fixture for {case_id}: {fixture_path}")
            continue
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        if fixture.get("id") != case_id:
            errors.append(f"fixture id mismatch for {case_id}")
        if not case.get("required_artifacts") or not case.get("assertions"):
            errors.append(f"case {case_id} needs required_artifacts and assertions")

    checks = []
    if args.output:
        root = args.output.resolve()
        manifest_path = root / "manifest.json"
        if not manifest_path.is_file():
            errors.append("output manifest.json is missing")
        else:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            matching = next((case for case in cases if case.get("mode") == manifest.get("input_mode")), None)
            if not matching:
                errors.append(f"no eval case for input_mode {manifest.get('input_mode')}")
            else:
                for relative in matching.get("required_artifacts", []):
                    if not (root / relative).exists():
                        errors.append(f"required eval artifact is missing: {relative}")
            validators = [
                ["python3", str(SKILL_ROOT / "scripts/validate-spec.py"), str(root / "prototype-spec.yaml"), "--json"],
                ["python3", str(SKILL_ROOT / "scripts/validate-handoff.py"), str(root), "--json"],
            ]
            if manifest.get("input_mode") == "reference_clone":
                validators.extend([
                    ["python3", str(SKILL_ROOT / "scripts/validate-geometry.py"), str(root / "geometry-audit.json"), "--json"],
                    ["python3", str(SKILL_ROOT / "scripts/validate-svg-import.py"), str(root / "figma-import.svg"), "--json"],
                ])
            checks = [run(command) for command in validators]
            for check in checks:
                if not check["passed"]:
                    errors.append(f"validator failed: {' '.join(check['command'])}")
    payload = {"valid": not errors, "errors": errors, "case_count": len(cases), "checks": checks}
    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"valid: {payload['valid']}")
        for error in errors:
            print(f"error: {error}")
    return 0 if payload["valid"] else 2


if __name__ == "__main__":
    sys.exit(main())
