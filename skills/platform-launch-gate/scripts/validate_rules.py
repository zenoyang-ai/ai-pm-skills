#!/usr/bin/env python3
"""Validate platform launch rules against rule schema and source registry.

Zero third-party dependencies. Offline only.
"""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

VALID_SCOPES = {
    "admission",
    "category",
    "payment",
    "permission",
    "content_safety",
    "submission_process",
}

VALID_AUTHORITY_TIERS = {"official", "tutorial", "unverified"}

REQUIRED_FIELDS = {
    "rule_id",
    "platform",
    "scope",
    "statement",
    "authority_tier",
    "source_id",
    "freshness_policy",
    "verify_before_submission",
}

BLACKLIST_REQUIRED_FIELDS = {
    "rule_type",
    "prohibited_behavior",
    "rejection_reason",
    "safe_alternative",
}

SUSPECT_PATTERNS = ["过审后再", "隐藏", "伪装", "规避审核"]

CLAIM_STATUS_VALUES = {"verified", "unverified"}

POLICY_STATUS_VALUES = {"current", "superseded", "unresolved"}


def _hash_file(path):
    """SHA-256 of a single file's bytes."""
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_rule_pack_hash(rules_dir):
    """Deterministic SHA-256 over sorted rule .md files only (excluding _ prefixed)."""
    import hashlib
    h = hashlib.sha256()
    rules_dir = Path(rules_dir)
    for md_file in sorted(rules_dir.glob("*.md")):
        if md_file.name.startswith("_"):
            continue
        h.update(md_file.name.encode("utf-8"))
        h.update(md_file.read_bytes())
    return "sha256:" + h.hexdigest()


def compute_source_registry_hash(source_registry_path):
    """Deterministic SHA-256 over source-registry.json only."""
    import hashlib
    reg_path = Path(source_registry_path)
    h = hashlib.sha256()
    h.update(reg_path.read_bytes())
    return "sha256:" + h.hexdigest()


def compute_provider_snapshot_hash(rules_dir, source_registry_path):
    """Deterministic SHA-256 over the rule-provider bundle: sorted rule .md files
    plus the source registry. Covers the real regression where rule text is
    unchanged but the source registry (URIs/tiers) changes."""
    import hashlib

    h = hashlib.sha256()
    rules_dir = Path(rules_dir)
    reg_path = Path(source_registry_path)
    for md_file in sorted(rules_dir.glob("*.md")):
        if md_file.name.startswith("_"):
            continue
        h.update(md_file.name.encode("utf-8"))
        h.update(md_file.read_bytes())
    h.update(reg_path.name.encode("utf-8"))
    h.update(reg_path.read_bytes())
    return "sha256:" + h.hexdigest()


def parse_iso8601(date_str):
    if not isinstance(date_str, str) or not date_str.strip():
        return False
    clean = date_str.strip()
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d"):
        try:
            datetime.strptime(clean, fmt)
            return True
        except ValueError:
            continue
    if re.match(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?$", clean):
        return True
    return False


def extract_json_blocks(markdown_text):
    blocks = []
    pattern = re.compile(r"```json[^\n]*\n(.*?)\n```", re.DOTALL)
    for match in pattern.finditer(markdown_text):
        blocks.append(match.group(1).strip())
    return blocks


def validate_rules(rules_dir, source_registry_path):
    errors = []
    warnings = []
    rules_validated = 0

    source_registry_path = Path(source_registry_path)
    if not source_registry_path.exists():
        return {
            "ok": False,
            "rules_count": 0,
            "errors": [f"source registry not found: {source_registry_path}"],
            "warnings": [],
        }

    try:
        with open(source_registry_path, "r", encoding="utf-8") as f:
            reg_data = json.load(f)
    except Exception as e:
        return {
            "ok": False,
            "rules_count": 0,
            "errors": [f"failed to parse source registry JSON: {e}"],
            "warnings": [],
        }

    sources = {}
    for s in reg_data.get("sources", []):
        if isinstance(s, dict) and "source_id" in s:
            src_id = s["source_id"]
            if src_id in sources:
                errors.append(f"source-registry.json: duplicate source_id: {src_id}")
            sources[src_id] = s

    rules_dir = Path(rules_dir)
    if not rules_dir.exists():
        return {
            "ok": False,
            "rules_count": 0,
            "errors": [f"rules directory not found: {rules_dir}"],
            "warnings": [],
        }

    seen_rule_ids = set()
    md_files = sorted(rules_dir.glob("*.md"))
    for md_file in md_files:
        if md_file.name.startswith("_"):
            continue
        try:
            content = md_file.read_text(encoding="utf-8")
        except Exception as e:
            errors.append(f"{md_file.name}: cannot read file: {e}")
            continue

        json_blocks = extract_json_blocks(content)
        if not json_blocks:
            continue

        for b_idx, block_text in enumerate(json_blocks):
            try:
                data = json.loads(block_text)
            except Exception as e:
                errors.append(f"{md_file.name} block {b_idx}: invalid JSON: {e}")
                continue

            if not isinstance(data, list):
                errors.append(f"{md_file.name} block {b_idx}: root must be a JSON array of rules")
                continue

            for r_idx, rule in enumerate(data):
                if not isinstance(rule, dict):
                    errors.append(f"{md_file.name} block {b_idx} rule {r_idx}: must be an object")
                    continue

                rules_validated += 1
                rule_id = rule.get("rule_id", f"rule_{r_idx}")

                # Duplicate rule_id detection (global uniqueness per _rule-schema.md)
                if rule_id in seen_rule_ids:
                    errors.append(f"{md_file.name} [{rule_id}]: duplicate rule_id (must be globally unique)")
                seen_rule_ids.add(rule_id)

                for field in REQUIRED_FIELDS:
                    if field not in rule:
                        errors.append(f"{md_file.name} [{rule_id}]: missing required field: {field}")

                scope = rule.get("scope")
                if scope not in VALID_SCOPES:
                    errors.append(f"{md_file.name} [{rule_id}]: invalid scope: {scope}")

                tier = rule.get("authority_tier")
                if tier not in VALID_AUTHORITY_TIERS:
                    errors.append(f"{md_file.name} [{rule_id}]: invalid authority_tier: {tier}")

                eff_date = rule.get("effective_date")
                ver_date = rule.get("verified_at")
                if not eff_date and not ver_date:
                    errors.append(f"{md_file.name} [{rule_id}]: both effective_date and verified_at are missing")
                else:
                    if eff_date and not parse_iso8601(eff_date):
                        errors.append(f"{md_file.name} [{rule_id}]: invalid effective_date format: {eff_date}")
                    if ver_date and not parse_iso8601(ver_date):
                        errors.append(f"{md_file.name} [{rule_id}]: invalid verified_at format: {ver_date}")

                source_id = rule.get("source_id")
                if source_id:
                    if source_id not in sources:
                        errors.append(f"{md_file.name} [{rule_id}]: unknown source_id: {source_id}")
                    else:
                        src = sources[source_id]
                        src_tier = src.get("authority_tier")
                        if src_tier != tier:
                            errors.append(
                                f"{md_file.name} [{rule_id}]: authority_tier mismatch with source {source_id} ({tier} vs {src_tier})"
                            )
                        # Official-source supersession: a superseded source must not
                        # back a current release-critical claim on its own.
                        if src_tier == "official":
                            src_status = src.get("policy_status", "unresolved")
                            if src_status not in POLICY_STATUS_VALUES:
                                errors.append(
                                    f"{md_file.name} [{rule_id}]: source {source_id} has invalid policy_status: {src_status}"
                                )
                            elif src_status == "superseded":
                                superseded_by = src.get("superseded_by")
                                if not superseded_by or superseded_by not in sources:
                                    errors.append(
                                        f"{md_file.name} [{rule_id}]: superseded source {source_id} must declare a valid superseded_by"
                                    )
                                else:
                                    errors.append(
                                        f"{md_file.name} [{rule_id}]: rule cites superseded source {source_id}; must cite its successor {superseded_by} (or mark the statement historical)"
                                    )
                        elif src_tier == "tutorial" and src.get("policy_status") == "superseded":
                            errors.append(
                                f"{md_file.name} [{rule_id}]: rule cites superseded source {source_id}"
                            )
                        # P0-3: official source with policy_status != current cannot
                        # support a claim_support_status=verified rule. Unverified
                        # claims are fine (honest "not yet checked" state), but
                        # marking verified against an unstated-current official
                        # source violates the Skill's own currency discipline.
                        if src_tier == "official" and rule.get("claim_support_status") == "verified":
                            if src_status != "current":
                                errors.append(
                                    f"{md_file.name} [{rule_id}]: official source {source_id} "
                                    f"has policy_status={src_status}; verified claims on "
                                    f"official sources require policy_status=current"
                                )

                if rule.get("verify_before_submission") is not True:
                    errors.append(f"{md_file.name} [{rule_id}]: verify_before_submission must be true")

                claim_status = rule.get("claim_support_status")
                if claim_status not in CLAIM_STATUS_VALUES:
                    errors.append(
                        f"{md_file.name} [{rule_id}]: claim_support_status must be one of {sorted(CLAIM_STATUS_VALUES)}"
                    )
                elif claim_status == "verified":
                    if not rule.get("claim_verified_at") or not parse_iso8601(rule["claim_verified_at"]):
                        errors.append(f"{md_file.name} [{rule_id}]: claim_support_status=verified requires valid claim_verified_at")
                    if not str(rule.get("support_locator", "")).strip():
                        errors.append(f"{md_file.name} [{rule_id}]: claim_support_status=verified requires non-empty support_locator")

                if rule.get("rule_type") == "blacklist":
                    for bl_field in BLACKLIST_REQUIRED_FIELDS:
                        if not rule.get(bl_field):
                            errors.append(f"{md_file.name} [{rule_id}]: blacklist rule missing or empty field: {bl_field}")
                else:
                    stmt = str(rule.get("statement", ""))
                    for pattern in SUSPECT_PATTERNS:
                        if pattern in stmt:
                            warnings.append(
                                f"{md_file.name} [{rule_id}]: suspicious phrasing '{pattern}' detected in non-blacklist rule; check if rule encourages evasion"
                            )

    return {
        "ok": len(errors) == 0,
        "rules_count": rules_validated,
        "errors": errors,
        "warnings": warnings,
        "rule_pack_hash": compute_rule_pack_hash(rules_dir),
        "source_registry_hash": compute_source_registry_hash(source_registry_path),
        "provider_snapshot_hash": compute_provider_snapshot_hash(rules_dir, source_registry_path),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rules-dir", default=None, help="Directory containing platform rules markdown files")
    parser.add_argument("--source-registry", default=None, help="Path to sources/source-registry.json")
    parser.add_argument("--json", action="store_true", help="Output results in JSON format")
    args = parser.parse_args()

    skill_root = Path(__file__).resolve().parent.parent
    rules_dir = Path(args.rules_dir) if args.rules_dir else skill_root / "references" / "platform-rules"
    source_reg = Path(args.source_registry) if args.source_registry else skill_root / "sources" / "source-registry.json"

    res = validate_rules(rules_dir, source_reg)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        if res["ok"]:
            rc = res["rules_count"]; print(f"Validation SUCCESS: {rc} rules verified across all packs.")
        else:
            ec = len(res["errors"]); print(f"Validation FAILED: {ec} errors found:")
            for err in res["errors"]:
                print(f"  - {err}")

    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
