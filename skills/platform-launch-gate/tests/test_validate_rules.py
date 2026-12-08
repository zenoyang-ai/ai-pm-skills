import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"

def run_validator(rules_dir, registry_path):
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPTS_DIR / "validate_rules.py"),
            "--rules-dir", str(rules_dir),
            "--source-registry", str(registry_path),
            "--json"
        ],
        capture_output=True,
        text=True,
    )

class TestValidateRules(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.rules_dir = self.root / "platform-rules"
        self.rules_dir.mkdir(parents=True)
        self.registry_path = self.root / "source-registry.json"

        self.valid_source = {
            "schema_version": "v1",
            "sources": [
                {
                    "source_id": "SRC-OFF-001",
                    "title": "Official Test Source",
                    "authority_tier": "official",
                    "policy_status": "current",
                    "verified_at": "2026-08-27T00:00:00Z"
                },
                {
                    "source_id": "SRC-TUT-001",
                    "title": "Tutorial Test Source",
                    "authority_tier": "tutorial",
                    "retrieved_at": "2026-08-27T00:00:00Z"
                }
            ]
        }
        with open(self.registry_path, "w", encoding="utf-8") as f:
            json.dump(self.valid_source, f, indent=2)

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_rule_file(self, filename, rules):
        p = self.rules_dir / filename
        content = f"# Test Rules\n\n```json\n{json.dumps(rules, indent=2, ensure_ascii=False)}\n```\n"
        p.write_text(content, encoding="utf-8")

    def test_01_valid_pack_passes(self):
        rules = [
            {
                "rule_id": "RULE-01",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "Valid statement",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "freshness_policy": "check_before_use_30d",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-27T00:00:00Z",
                "support_locator": "test source section",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("valid.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertEqual(res.returncode, 0, res.stdout)
        data = json.loads(res.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["rules_count"], 1)

    def test_02_date_double_missing_fails(self):
        rules = [
            {
                "rule_id": "RULE-02",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "No date provided",
                "authority_tier": "official",
                "source_id": "SRC-OFF-001",
                "freshness_policy": "check_before_use_30d",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-27T00:00:00Z",
                "support_locator": "test source section",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("no_date.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("both effective_date and verified_at are missing" in e for e in data["errors"]))

    def test_03_unknown_source_id_fails(self):
        rules = [
            {
                "rule_id": "RULE-03",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "Unknown source",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "NON_EXISTENT_SRC",
                "freshness_policy": "check_before_use_30d",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-27T00:00:00Z",
                "support_locator": "test source section",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("unknown_source.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("unknown source_id" in e for e in data["errors"]))

    def test_04_authority_tier_mismatch_fails(self):
        rules = [
            {
                "rule_id": "RULE-04",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "Tier mismatch rule",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-TUT-001",
                "freshness_policy": "check_before_use_30d",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-27T00:00:00Z",
                "support_locator": "test source section",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("tier_mismatch.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("authority_tier mismatch" in e for e in data["errors"]))

    def test_05_blacklist_missing_rejection_reason_fails(self):
        rules = [
            {
                "rule_id": "RULE-05",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "rule_type": "blacklist",
                "prohibited_behavior": "Cheating",
                "safe_alternative": "Do not cheat",
                "statement": "Blacklist item missing reason",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "freshness_policy": "check_before_use_30d",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-27T00:00:00Z",
                "support_locator": "test source section",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("blacklist_bad.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("rejection_reason" in e for e in data["errors"]))

    def test_06_missing_verify_before_submission_fails(self):
        rules = [
            {
                "rule_id": "RULE-06",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "Missing verify flag",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": False
            }
        ]
        self.write_rule_file("missing_verify.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("verify_before_submission" in e for e in data["errors"]))

    def test_07_missing_statement_fails(self):
        rules = [
            {
                "rule_id": "RULE-07",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "freshness_policy": "check_before_use_30d",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-27T00:00:00Z",
                "support_locator": "test source section",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("missing_statement.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("statement" in e for e in data["errors"]))

    def test_08_malformed_json_block_fails(self):
        p = self.rules_dir / "bad_json.md"
        p.write_text("# Bad JSON\n\n```json\n[ { bad json } ]\n```\n", encoding="utf-8")
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("invalid json" in e.lower() for e in data["errors"]))

    def test_09_suspicious_phrasing_generates_warning_without_failing(self):
        rules = [
            {
                "rule_id": "RULE-09",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "在审核期间临时隐藏特定业务入口过审后再行放开",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "freshness_policy": "check_before_use_30d",
                "claim_support_status": "unverified",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("suspicious.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertEqual(res.returncode, 0, res.stdout)
        data = json.loads(res.stdout)
        self.assertTrue(data["ok"])
        self.assertTrue(len(data["warnings"]) > 0)
        self.assertTrue(any("suspicious phrasing" in w for w in data["warnings"]))

    def test_10_claim_verified_requires_date_and_locator(self):
        rules = [
            {
                "rule_id": "RULE-10",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "Verified claim without evidence fields",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "claim_support_status": "verified",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("claim_bad.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("claim_verified_at" in e or "support_locator" in e for e in data["errors"]))

    def test_11_claim_unverified_allowed_without_evidence_fields(self):
        rules = [
            {
                "rule_id": "RULE-11",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "Unverified claim is a legal state",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "claim_support_status": "unverified",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("claim_unverified.md", rules)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertEqual(res.returncode, 0, res.stdout)
        data = json.loads(res.stdout)
        self.assertTrue(data["ok"])

    def test_12_provider_snapshot_hash_covers_registry_and_rules(self):
        # P0-2 回归：真实事件（规则未变、registry 变化）必须反映在 provider snapshot hash 中
        # 同时验证三 hash 分离行为
        base_rules = [
            {
                "rule_id": "RULE-12",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "Snapshot hash sensitivity probe",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-27T00:00:00Z",
                "support_locator": "official page section 1",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("probe.md", base_rules)
        res1 = run_validator(self.rules_dir, self.registry_path)
        d1 = json.loads(res1.stdout)
        h1 = d1["provider_snapshot_hash"]
        rp1 = d1["rule_pack_hash"]
        sr1 = d1["source_registry_hash"]

        # 只改 registry → source_registry_hash 变，provider_snapshot_hash 变，rule_pack_hash 不变
        reg2 = json.loads(json.dumps(self.valid_source))
        reg2["sources"][0]["verified_at"] = "2026-09-01T00:00:00Z"
        reg2_path = self.root / "source-registry-v2.json"
        with open(reg2_path, "w", encoding="utf-8") as f:
            json.dump(reg2, f, indent=2)
        res2 = run_validator(self.rules_dir, reg2_path)
        d2 = json.loads(res2.stdout)
        self.assertNotEqual(h1, d2["provider_snapshot_hash"], "registry change must change provider_snapshot_hash")
        self.assertEqual(rp1, d2["rule_pack_hash"], "registry change must NOT change rule_pack_hash")
        self.assertNotEqual(sr1, d2["source_registry_hash"], "registry change must change source_registry_hash")

        # 再改规则文件内容 → 三个 hash 全变
        (self.rules_dir / "probe.md").write_text(
            "# touched\n\n" + (self.rules_dir / "probe.md").read_text(encoding="utf-8"), encoding="utf-8"
        )
        res3 = run_validator(self.rules_dir, reg2_path)
        d3 = json.loads(res3.stdout)
        self.assertNotEqual(d2["provider_snapshot_hash"], d3["provider_snapshot_hash"],
                            "rule-file change must change provider_snapshot_hash")
        self.assertNotEqual(rp1, d3["rule_pack_hash"],
                            "rule-file change must change rule_pack_hash")
        self.assertEqual(d2["source_registry_hash"], d3["source_registry_hash"],
                         "rule-file change must NOT change source_registry_hash")

    def test_13_superseded_official_source_cannot_back_release_critical_rule(self):
        # Official-vs-official supersession：规则只引用被取代的官方源 → 必须失败
        reg = {
            "schema_version": "v1",
            "sources": [
                {
                    "source_id": "OFFICIAL-OLD",
                    "title": "Old policy page",
                    "authority_tier": "official",
                    "policy_status": "superseded",
                    "superseded_by": "OFFICIAL-NEW",
                    "verified_at": "2024-01-01T00:00:00Z"
                },
                {
                    "source_id": "OFFICIAL-NEW",
                    "title": "Current policy page",
                    "authority_tier": "official",
                    "policy_status": "current",
                    "verified_at": "2026-03-01T00:00:00Z"
                }
            ]
        }
        reg_path = self.root / "registry-super.json"
        with open(reg_path, "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=2)

        def rule_citing(src_id):
            return [
                {
                    "rule_id": "RULE-13",
                    "platform": "wechat_miniprogram",
                    "scope": "payment",
                    "statement": "Payment policy probe",
                    "authority_tier": "official",
                    "verified_at": "2026-08-28T00:00:00Z",
                    "source_id": src_id,
                    "claim_support_status": "verified",
                    "claim_verified_at": "2026-08-28T00:00:00Z",
                    "support_locator": "old page section 1",
                    "freshness_policy": "check_before_use_30d",
                    "verify_before_submission": True
                }
            ]

        # 引用 OLD（superseded）→ fail，错误必须点名 successor
        self.write_rule_file("super_old.md", rule_citing("OFFICIAL-OLD"))
        res_old = run_validator(self.rules_dir, reg_path)
        self.assertNotEqual(res_old.returncode, 0)
        data_old = json.loads(res_old.stdout)
        self.assertTrue(any("superseded source OFFICIAL-OLD" in e and "OFFICIAL-NEW" in e for e in data_old["errors"]))

        # 引用 NEW（current）→ 通过
        self.write_rule_file("super_old.md", rule_citing("OFFICIAL-NEW"))
        res_new = run_validator(self.rules_dir, reg_path)
        self.assertEqual(res_new.returncode, 0, res_new.stdout)
        self.assertTrue(json.loads(res_new.stdout)["ok"])

    def test_14_superseded_source_missing_superseded_by_fails(self):
        # superseded 但未声明继承者 → 配置即非法（防止悬空取代关系）
        # 官方源：superseded_by 缺失检查在 official 代码路径内触发
        reg = {
            "schema_version": "v1",
            "sources": [
                {
                    "source_id": "OFFICIAL-OLD2",
                    "title": "Old policy page without successor",
                    "authority_tier": "official",
                    "policy_status": "superseded",
                    "verified_at": "2024-01-01T00:00:00Z"
                }
            ]
        }
        reg_path = self.root / "registry-super2.json"
        with open(reg_path, "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=2)
        rules = [
            {
                "rule_id": "RULE-14",
                "platform": "wechat_miniprogram",
                "scope": "payment",
                "statement": "Probe",
                "authority_tier": "official",
                "verified_at": "2026-08-28T00:00:00Z",
                "source_id": "OFFICIAL-OLD2",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-28T00:00:00Z",
                "support_locator": "old page section 1",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("super2.md", rules)
        res = run_validator(self.rules_dir, reg_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertTrue(any("must declare a valid superseded_by" in e for e in data["errors"]))

    def test_15_official_unresolved_cannot_support_verified_claim(self):
        # P0-3 回归：official source + policy_status=unresolved → claim 最多 unverified
        reg = {
            "schema_version": "v1",
            "sources": [
                {
                    "source_id": "OFFICIAL-UNCHECKED",
                    "title": "Official source with unknown currency",
                    "authority_tier": "official"
                }
            ]
        }
        reg_path = self.root / "registry-unresolved.json"
        with open(reg_path, "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=2)

        # Case A: official + unresolved + verified → FAIL
        rules_fail = [
            {
                "rule_id": "RULE-15A",
                "platform": "wechat_miniprogram",
                "scope": "payment",
                "statement": "Verified against unchecked source",
                "authority_tier": "official",
                "verified_at": "2026-08-28T00:00:00Z",
                "source_id": "OFFICIAL-UNCHECKED",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-28T00:00:00Z",
                "support_locator": "some section",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("unres_fail.md", rules_fail)
        res_fail = run_validator(self.rules_dir, reg_path)
        self.assertNotEqual(res_fail.returncode, 0)
        data_fail = json.loads(res_fail.stdout)
        self.assertTrue(any("policy_status=unresolved" in e and "verified" in e for e in data_fail["errors"]))

        # Case B: official + unresolved + unverified → PASS
        rules_pass = [
            {
                "rule_id": "RULE-15B",
                "platform": "wechat_miniprogram",
                "scope": "payment",
                "statement": "Honest unverified claim",
                "authority_tier": "official",
                "verified_at": "2026-08-28T00:00:00Z",
                "source_id": "OFFICIAL-UNCHECKED",
                "claim_support_status": "unverified",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("unres_pass.md", rules_pass)
        (self.rules_dir / "unres_fail.md").unlink()
        res_pass = run_validator(self.rules_dir, reg_path)
        self.assertEqual(res_pass.returncode, 0, res_pass.stdout)
        self.assertTrue(json.loads(res_pass.stdout)["ok"])

    def test_16_duplicate_rule_id_fails(self):
        # Duplicate rule_id across files → fail (global uniqueness per _rule-schema.md)
        rules = [
            {
                "rule_id": "DUP-001",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "First occurrence",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-27T00:00:00Z",
                "support_locator": "section 1",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": True
            }
        ]
        rules2 = [
            {
                "rule_id": "DUP-001",
                "platform": "wechat_miniprogram",
                "scope": "payment",
                "statement": "Duplicate occurrence",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "SRC-OFF-001",
                "claim_support_status": "verified",
                "claim_verified_at": "2026-08-27T00:00:00Z",
                "support_locator": "section 2",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("dup_a.md", rules)
        self.write_rule_file("dup_b.md", rules2)
        res = run_validator(self.rules_dir, self.registry_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("duplicate rule_id" in e for e in data["errors"]))

    def test_17_duplicate_source_id_in_registry_fails(self):
        # Duplicate source_id in source-registry.json → fail
        reg = {
            "schema_version": "v1",
            "sources": [
                {
                    "source_id": "DUP-SRC",
                    "title": "First source",
                    "authority_tier": "official",
                    "policy_status": "current",
                    "verified_at": "2026-08-27T00:00:00Z"
                },
                {
                    "source_id": "DUP-SRC",
                    "title": "Duplicate source",
                    "authority_tier": "official",
                    "policy_status": "current",
                    "verified_at": "2026-08-27T00:00:00Z"
                }
            ]
        }
        reg_path = self.root / "registry-dup.json"
        with open(reg_path, "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=2)
        rules = [
            {
                "rule_id": "RULE-DUP",
                "platform": "wechat_miniprogram",
                "scope": "admission",
                "statement": "Rule with dup source",
                "authority_tier": "official",
                "verified_at": "2026-08-27T00:00:00Z",
                "source_id": "DUP-SRC",
                "freshness_policy": "check_before_use_30d",
                "verify_before_submission": True
            }
        ]
        self.write_rule_file("dup_src.md", rules)
        res = run_validator(self.rules_dir, reg_path)
        self.assertNotEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertFalse(data["ok"])
        self.assertTrue(any("duplicate source_id" in e for e in data["errors"]))

if __name__ == "__main__":
    unittest.main()
