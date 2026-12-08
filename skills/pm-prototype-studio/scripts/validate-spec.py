#!/usr/bin/env python3
"""Validate a PM Prototype Studio spec with a small, dependency-light JSON Schema subset."""

import argparse
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "prototype-spec.schema.json"


def load_data(path):
    text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError as json_error:
        try:
            import yaml  # type: ignore
        except ImportError as error:
            raise ValueError(
                "Input is not JSON-compatible YAML and PyYAML is unavailable; install PyYAML or provide JSON-compatible YAML."
            ) from error
        try:
            return yaml.safe_load(text)
        except Exception as yaml_error:
            raise ValueError("Could not parse YAML: %s" % yaml_error) from yaml_error


def type_matches(value, expected):
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return True


def validate_node(value, schema, path, errors):
    expected = schema.get("type")
    if expected and not type_matches(value, expected):
        errors.append("%s must be %s" % (path, expected))
        return
    if "enum" in schema and value not in schema["enum"]:
        errors.append("%s must be one of %s" % (path, ", ".join(map(str, schema["enum"]))))
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append("%s must not be empty" % path)
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append("%s does not match the required pattern" % path)
    if isinstance(value, (int, float)) and value < schema.get("minimum", value):
        errors.append("%s must be >= %s" % (path, schema["minimum"]))
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append("%s must contain at least %s item(s)" % (path, schema["minItems"]))
        if "items" in schema:
            for index, item in enumerate(value):
                validate_node(item, schema["items"], "%s[%s]" % (path, index), errors)
    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                errors.append("%s.%s is required" % (path, key))
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in properties:
                    errors.append("%s.%s is not an allowed property" % (path, key))
        for key, child_schema in properties.items():
            if key in value:
                validate_node(value[key], child_schema, "%s.%s" % (path, key), errors)


def semantic_checks(spec, errors, warnings):
    if not isinstance(spec, dict):
        return
    screens = spec.get("screens", [])
    if not isinstance(screens, list):
        return
    screen_ids = [
        screen.get("id")
        for screen in screens
        if isinstance(screen, dict) and isinstance(screen.get("id"), str)
    ]
    duplicates = sorted({item for item in screen_ids if screen_ids.count(item) > 1})
    if duplicates:
        errors.append("screens contains duplicate id(s): %s" % ", ".join(duplicates))
    screen_set = set(screen_ids)
    flow = spec.get("flow", {})
    acceptance = spec.get("acceptance", {})
    flow = flow if isinstance(flow, dict) else {}
    acceptance = acceptance if isinstance(acceptance, dict) else {}
    primary_path = flow.get("primary_path", [])
    primary_path = [item for item in primary_path if isinstance(item, str)] if isinstance(primary_path, list) else []
    missing_path = [item for item in primary_path if item not in screen_set]
    if missing_path:
        errors.append("flow.primary_path references missing screen(s): %s" % ", ".join(missing_path))
    acceptance_path = acceptance.get("primary_path", [])
    acceptance_path = [item for item in acceptance_path if isinstance(item, str)] if isinstance(acceptance_path, list) else []
    missing_acceptance = [item for item in acceptance_path if item not in screen_set]
    if missing_acceptance:
        errors.append("acceptance.primary_path references missing screen(s): %s" % ", ".join(missing_acceptance))
    declared_states = set()
    for screen in screens:
        if isinstance(screen, dict) and isinstance(screen.get("states", []), list):
            declared_states.update(state for state in screen.get("states", []) if isinstance(state, str))
    required_states = acceptance.get("required_states", [])
    required_states = [state for state in required_states if isinstance(state, str)] if isinstance(required_states, list) else []
    missing_states = [state for state in required_states if state not in declared_states]
    if missing_states:
        errors.append("acceptance.required_states not declared by any screen: %s" % ", ".join(missing_states))
    if primary_path and acceptance_path and primary_path != acceptance_path:
        errors.append("flow.primary_path and acceptance.primary_path must match")
    components = spec.get("components", [])
    components = components if isinstance(components, list) else []
    for index, component in enumerate(components):
        if not isinstance(component, dict):
            continue
        reason = component.get("reason", "")
        if component.get("provenance") == "local_new" and (not isinstance(reason, str) or not reason.strip()):
            errors.append("components[%s].reason is required for local_new provenance" % index)
    references = spec.get("references", [])
    references = references if isinstance(references, list) else []
    for index, reference in enumerate(references):
        if not isinstance(reference, dict):
            continue
        observations = reference.get("observations", [])
        observations = observations if isinstance(observations, list) else []
        for observation_index, observation in enumerate(observations):
            if not isinstance(observation, dict):
                errors.append("references[%s].observations[%s] must be an object" % (index, observation_index))
                continue
            if not isinstance(observation.get("property"), str) or not observation.get("property", "").strip():
                errors.append("references[%s].observations[%s].property is required" % (index, observation_index))
            if "value" not in observation:
                errors.append("references[%s].observations[%s].value is required (use null when unknown)" % (index, observation_index))
            confidence = observation.get("confidence")
            if confidence not in (None, "observed", "inferred", "unknown"):
                errors.append("references[%s].observations[%s] has invalid confidence" % (index, observation_index))
    if not primary_path:
        warnings.append("flow.primary_path is empty; the prototype has no declared main user path")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args()
    errors = []
    warnings = []
    try:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        spec = load_data(args.spec)
        validate_node(spec, schema, "$", errors)
        semantic_checks(spec, errors, warnings)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        spec = None
        errors.append(str(error))
    result = {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "spec_version": spec.get("spec_version") if isinstance(spec, dict) else None,
        "source": str(args.spec),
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
