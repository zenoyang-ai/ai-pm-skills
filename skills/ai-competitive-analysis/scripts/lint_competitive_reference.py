#!/usr/bin/env python3
"""Lint competitive analysis references for unverified concrete facts, achievements, and safety violations.

Checks:
1. Required anti-fabrication disclaimer present in few-shot references.
2. Prohibition of unflagged vendor names (expanded vendor list across domestic & global AI vendors).
3. Generalized achievement & unverified conclusion detection (e.g. "行业首选", "真实验证", "明确结论", "已完成", "已上线", "首创", "行业第一", "达到 95%", "500 家企业"), unless explicitly tagged with `[待验证]`, `[课程结构示例]`, `[团队估算]`, or wrapped in brackets.
4. Prohibition of unflagged concrete metrics, adoption counts, ROI claims, price amounts, and hardcoded dates in prose.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


# Expanded list of vendors (domestic & international AI/cloud/tool vendors)
VENDOR_NAMES = [
    # Chinese AI / Cloud
    r"豆包", r"Doubao",
    r"通义千问", r"通义", r"Qwen",
    r"文心一言", r"文心", r"ERNIE(?:\s*Bot)?",
    r"Kimi", r"Moonshot", r"月之暗面",
    r"智谱(?:\s*AI)?", r"ChatGLM", r"GLM",
    r"百川(?:\s*智能)?", r"Baichuan",
    r"MiniMax", r"稀宇科技",
    r"阶跃星辰", r"StepFun",
    r"商汤(?:\s*日日新)?", r"SenseTime",
    r"讯飞", r"科大讯飞", r"星火",
    r"飞书妙记", r"飞书", r"Lark",
    r"企业微信", r"企微", r"WeCom",
    r"钉钉", r"DingTalk",
    r"腾讯(?:\s*会议)?", r"Tencent",
    r"阿里(?:\s*云)?", r"Alibaba",
    r"百度", r"Baidu",
    # Global AI / Tools
    r"微软", r"Microsoft(?:\s*Copilot)?", r"Copilot",
    r"OpenAI", r"ChatGPT", r"GPT-[34oO0-9]+",
    r"Claude", r"Anthropic",
    r"DeepSeek", r"深度求索",
    r"Google(?:\s*Cloud)?", r"Gemini", r"Bard",
    r"Cursor",
    r"Windsurf",
    r"Midjourney",
    r"Notion(?:\s*AI)?",
    r"Zoom(?:\s*AI)?",
    r"Otter(?:\s*AI|\.ai)?",
    r"Perplexity",
    r"Mistral",
    r"Cohere",
]

# Match vendor names not enclosed in brackets
sorted_vendors = sorted(VENDOR_NAMES, key=lambda x: len(x), reverse=True)
VENDOR_REGEX_STR = "|".join(sorted_vendors)

UNFLAGGED_VENDOR_PATTERNS = [
    re.compile(rf"(?<!\[)(?:{VENDOR_REGEX_STR})(?!\])", re.IGNORECASE),
]

# Price patterns
PRICE_PATTERNS = [
    re.compile(r"(?<!\[)\$\s*\d+[\d.,/人月年seattoken]*(?!\])", re.IGNORECASE),
    re.compile(r"(?<!\[)\b\d+\s*(?:美元|元|USD|RMB|CNY|EUR|GBP)(?:/[人月年seattoken]*)?\b(?!\])", re.IGNORECASE),
    re.compile(r"(?<!\[)￥\s*\d+(?!\])"),
]

# Hardcoded dates
HARDCODED_DATE_PATTERNS = [
    re.compile(r"(?<!\[)\b202[0-9]-(?:0[1-9]|1[0-2])\b(?!\])"),
    re.compile(r"(?<!\[)\b202[0-9]\s*年(?:最新|公开|[0-9]{1,2}\s*月)?\b(?!\])"),
]

# Generalized achievements and unverified conclusions
ACHIEVEMENT_PATTERNS = [
    re.compile(r"(?<!\[)(?:行业首选|业内首选|首选方案|首选产品)(?!\])"),
    re.compile(r"(?<!\[)(?:真实验证|实测验证|充分验证)(?!\])"),
    re.compile(r"(?<!\[)(?:明确结论|已形成明确结论|确定结论|确定性结论)(?!\])"),
    re.compile(r"(?<!\[)(?:已完成|全面完成)(?!\])"),
    re.compile(r"(?<!\[)(?:已上线|成功上线|正式上线)(?!\])"),
    re.compile(r"(?<!\[)(?:首创|独创|业内首创|行业首创)(?!\])"),
    re.compile(r"(?<!\[)(?:行业第一|市场第一|排名第一|业内第一|全国第一)(?!\])"),
    re.compile(r"(?<!\[)(?:标杆产品|最佳实践|业界领先|绝对领先|遥遥领先)(?!\])"),
    re.compile(r"(?<!\[)(?:已验证|已实测|已确认)(?:的)?(?:结论|成果|数据|事实)(?!\])"),
]

# Concrete metrics, adoption counts, ROI
METRIC_AND_ADOPTION_PATTERNS = [
    re.compile(r"(?<!\[)\b\d+\s*家(?:企业|客户|公司|厂商|机构|团队)?\b(?!\])"),
    re.compile(r"(?<!\[)准确率(?:达到|为)?\s*\d+(?:\.\d+)?%(?!\])", re.IGNORECASE),
    re.compile(r"(?<!\[)达到\s*\d+(?:\.\d+)?%(?!\])", re.IGNORECASE),
    re.compile(r"(?<!\[)(?:提升|降低|节省|增长|减少)\s*\d+(?:\.\d+)?%(?!\])", re.IGNORECASE),
    re.compile(r"(?<!\[)缩短\s*\d+\s*(?:个)?(?:月|周|天|年|小时)(?!\])"),
    re.compile(r"(?<!\[)节省\s*\d+\s*(?:个)?(?:月|周|天|小时)(?!\])"),
    re.compile(r"(?<!\[)\b\d+\s*组(?:双语|技术|会议)?测试集\b(?!\])"),
    re.compile(r"(?<!\[)已核验\s*\d+\s*大门禁(?!\])"),
]

VALID_VERIFICATION_TAGS = [
    "[待验证]",
    "[课程结构示例]",
    "[团队估算]",
    "[复盘建议]",
    "[verified | pending_assumption]",
    "[pending_assumption]",
    "[verified]",
]


def lint_reference_file(file_path: Path) -> list[str]:
    violations: list[str] = []
    text = file_path.read_text(encoding="utf-8")
    lines = text.splitlines()

    # Fewshot specific checks
    if "fewshot" in file_path.name.lower():
        if "结构示范声明" not in text or "防虚构红线" not in text:
            violations.append(f"{file_path.name}: Missing required anti-fabrication disclaimer or structure notice")
        if "[待验证]" not in text and "[课程结构示例]" not in text:
            violations.append(f"{file_path.name}: Missing standard verification placeholders")

    for line_idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        # Skip markdown code fence lines or table boundary lines
        if stripped.startswith("```") or stripped.startswith("|---"):
            continue

        is_verified_line = any(tag in line for tag in VALID_VERIFICATION_TAGS)

        # 1. Vendor names
        for pat in UNFLAGGED_VENDOR_PATTERNS:
            for m in pat.finditer(line):
                violations.append(f"{file_path.name}:L{line_idx}: Unflagged vendor name '{m.group(0)}'")

        # 2. Achievement and metric patterns (allowed if line is tagged with valid verification tag)
        if not is_verified_line:
            for pat in ACHIEVEMENT_PATTERNS:
                for m in pat.finditer(line):
                    violations.append(f"{file_path.name}:L{line_idx}: Unflagged achievement or unverified conclusion '{m.group(0)}'")

            for pat in METRIC_AND_ADOPTION_PATTERNS:
                for m in pat.finditer(line):
                    violations.append(f"{file_path.name}:L{line_idx}: Unflagged concrete metric, adoption count or ROI claim '{m.group(0)}'")

        # 3. Prices (prohibited unless wrapped in brackets)
        for pat in PRICE_PATTERNS:
            for m in pat.finditer(line):
                violations.append(f"{file_path.name}:L{line_idx}: Unflagged price or currency amount '{m.group(0)}'")

        # 4. Hardcoded dates (prohibited unless wrapped in brackets)
        for pat in HARDCODED_DATE_PATTERNS:
            for m in pat.finditer(line):
                violations.append(f"{file_path.name}:L{line_idx}: Hardcoded date without placeholder '{m.group(0)}'")

    return violations


def lint_all_references(skill_dir: Path) -> dict:
    ref_dir = skill_dir / "references"
    if not ref_dir.is_dir():
        return {"ok": False, "error": f"references dir missing: {ref_dir}"}

    all_violations: list[str] = []
    files_checked: list[str] = []

    for file_path in sorted(ref_dir.glob("*.md")):
        files_checked.append(file_path.name)
        file_violations = lint_reference_file(file_path)
        all_violations.extend(file_violations)

    return {
        "ok": len(all_violations) == 0,
        "files_checked": files_checked,
        "violations": all_violations,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    result = lint_all_references(args.dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
