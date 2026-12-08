---
name: ai-competitive-analysis
description: Use when comparing AI products, competitors, substitutes, or build-versus-buy options; researching product capabilities, pricing, positioning, user experience, or enterprise fit; running a hands-on product comparison; creating a 9-item competitor canvas; preparing an interview answer; refreshing an old competitor analysis; or turning supplied competitor material into a report. Do not use for business-imitation benchmarks, standalone model/system evaluation, or a cross-stage AI lifecycle decision.
---

# AI Competitive Analysis

## Overview

Own the full chain from a competitive question to a defensible decision artifact:

`decision brief → candidate scope & selection logic → source research & evidence ledger → 6-dimension comparison → optional hands-on test → auxiliary framework analysis → recommendation & canvas → delivery report / F05 handoff`.

The report/canvas is a delivery stage of this skill, not a second skill. By default, finish the analysis and automatically produce the corresponding report. A formal decision changes the evidence bar and report depth; it does not itself pause delivery. The decision mode does not itself pause; pause before final prose only when the user explicitly requests an `explicit_draft_confirmation` (for example, “正式成稿前先让我确认”). External writes or purchases are an external action and still require their own action-time authorization. Missing candidate names do not cancel automatic delivery; infer canonical market candidates from the problem space, apply selection logic, and complete the analysis.

This skill owns product/market evidence and the final competitor report, 9-item canvas, or selection report. It does not own model-release gates, training-data production, or cross-stage AI product lifecycle decisions. For a new lifecycle handoff to `F05`, create `ai-artifact-envelope/v2`, then seal and validate it with this Skill's local `scripts/artifact_envelope.py` against `references/artifact-envelope-v2.json`. Preserve the native recommendation status separately from the normalized lifecycle status. `artifact_content_hash` binds the report body; `envelope_hash` binds the canonical envelope metadata. A polished or imported report never becomes lifecycle `go` by itself.

## When to use

Use this skill for:

- AI competitor, alternative, substitute, and market-product analysis;
- “哪个产品更适合”“买还是自研”“接入哪家”“竞品分析报告”“选型报告”“竞品画布”;
- candidate selection logic, 3-tier competitor classification (`direct`, `indirect`, `potential`);
- structured 6-core dimension analysis (features, UX, business model, GTM/acquisition, team/corporate background, corporate strategy) and enterprise procurement fit (security, deployment, permissions, TCO, migration, lock-in, SLA);
- hands-on comparison of two or more AI products with the same user tasks;
- SWOT/TOWS actionable strategy formulation (SO, ST, WO, WT);
- generating a 9-item competitor canvas (`competitor_canvas`) for lifecycle F05 delivery;
- structuring an interview answer for competitive analysis without fabricating past achievements;
- refreshing time-sensitive pricing, plans, versions, or feature claims;
- turning supplied competitor notes into a report without silently pretending to have researched them.
- 0→1 阶段只有想法、没有内部资料时，快速扫描 3–5 款公开可用同类产品，拆解各自差异化解法路径与真实人机边界。

Route elsewhere when:

- the request is business imitation or “找一个值得模仿的对标” → `dbs-benchmark`;
- the core question is model/system quality, regression, or release readiness → `ai-evaluation`;
- the user is moving an AI product through multiple lifecycle stages → `ai-product-lifecycle`;
- the user only wants generic document formatting and has no competitor-analysis reasoning task → a document/report skill.

## Evidence Source Separation

Strictly separate and label the four evidence classes in the evidence ledger and comparison tables:

1. `vendor_claim`: Official vendor marketing, documentation, pricing tables, or sales material;
2. `user_supplied`: User-provided notes, observed requirements, or internal constraints;
3. `inferred`: Inferred architectural capabilities, team trajectories, or estimated metrics (must tag as `[团队估算]` or `[待验证]`);
4. `hands_on_observed`: Empirically verified run-time behavior, actual API responses, or reproducible sandbox test results.

## Hands-On Testing & Evaluation Boundaries

When conducting a hands-on comparison across two or more products:
- If hands-on execution is `not_run` or `blocked`, the supporting mode remains `standard`; still return the final competitor report using documented market and product evidence.
- A future PoC recommendation is not current hands-on evidence; do not trigger `ai-evaluation` merely to recommend a future test or suggest a benchmark. Trigger evaluation support only when active, executable test cases and outputs are ready for side-by-side assessment.

## Six-Step Competitive Analysis Framework

Always execute the complete 6-step competitive analysis process:

1. **Clarify Analysis Purpose**: Define the core product, strategic, or procurement decision to be made.
2. **Explain Selection Logic (MANDATORY GATE)**: Explicitly justify why each candidate is included and why others are excluded. Never jump directly into feature listing without selection logic.
3. **Determine Analysis Dimensions**: Select core 6 dimensions and enterprise extension dimensions according to decision depth.
4. **Detail Data Sources and Freshness**: Record explicit source URL/document, date, region, and plan tier for every fact.
5. **Select Analysis Tools & Auxiliary Frameworks**: Apply SWOT/TOWS, Porter's Five Forces, or user experience journey mapping within their defined boundaries.
6. **Determine Deliverables & Decision Conclusions**: Produce the requested delivery format with actionable, falsifiable recommendations.

## Three-Tier Competitor Classification

Categorize all candidates into four explicit types:

| Type | Meaning & Gate Criteria |
|---|---|
| `direct` | Compete for same target users, same core job (JTBD), and same budget bucket. Direct substitution. |
| `indirect` | Solve partial needs of the user, or represent a capability within a larger product suite. |
| `potential` | Not a direct replacement today, but will become one once a specific condition triggers. **MANDATORY GATE:** Must explicitly declare `future_threat_trigger` and `time_horizon`. |
| `non_competitor` | In same broad industry but serves different users, jobs, or business models. Must record `exclusion_reason`. |

Candidate record model:
`candidate_name | competitor_type | selection_reason | shared_user | shared_job | shared_budget | substitution_path | future_threat_trigger | time_horizon | exclusion_reason | evidence_refs`.

## Analysis Dimensions: Core Six & Enterprise Extension

### Core 6 Dimensions (Course Core Layer)
1. **Features & Capabilities**: Core capability coverage, AI differentiation, workflow integration depth.
2. **User Experience**: Usability, learning curve, latency perception, error handling/undo design.
3. **Business & Monetization Model**: Pricing structure (seat/token/tiered/one-off), free tiers, expansion model.
4. **Go-to-Market & Acquisition**: Channels (PLG, enterprise sales, ecosystem bundling, open-source), customer profile.
5. **Team & Corporate Background**: Technical pedigree, funding stage, enterprise sustainability.
6. **Corporate Strategy & Positioning**: Strategic roadmap, ecosystem moats, long-term vision.

### Enterprise Procurement Extension Layer (Retained for High-Stakes Decisions)
- Security & privacy (SOC2, data retention for training, encryption);
- Deployment options (SaaS, VPC, on-prem);
- Permissions & audit (RBAC/ABAC, tenant isolation, access logs);
- 3-year TCO (licenses + compute/API + implementation + maintenance);
- Migration cost & lock-in (exportability, API compatibility, exit strategy);
- Observability & SLA (99.9% uptime, incident response tiers).

## Nine-Item Competitor Canvas (Adapted Specification)

Source metadata: `source_claimed_count: 9`, `source_enumerated_groups: 8`, `adaptation_status: "adapted"`.

Nine normalized canvas components:
1. `product_stage`: Current lifecycle stage and resource constraints;
2. `core_problem`: Current core bottleneck and cost of failure;
3. `analysis_objective`: Decision target and expected deliverable;
4. `candidate_classification`: Direct, indirect, potential, and non-competitor breakdown;
5. `selection_logic`: Inclusion and exclusion criteria based on JTBD;
6. `dimensions_and_scoring`: Standardized dimensions, scoring criteria, and date/tier normalization;
7. `swot_tows_matrix`: SWOT facts and SO/ST/WO/WT actionable strategies;
8. `evidence_ledger`: Source provenance, dates, versions, and unknown gaps;
9. `recommendation_and_next_steps`: Differentiation moat, Buy/Build/Partner/Don't-do decision, and action items.

Each item tracks: `status` (`verified | pending_assumption | draft`), `content`, `evidence_refs`, `assumptions`, `unknowns`.

## Auxiliary Framework Rules & Boundaries

- **SWOT / TOWS**: Never provide standalone lists of S/W/O/T. Always derive actionable cross-strategies:
  - **SO**: Use strengths to capture opportunities;
  - **ST**: Use strengths to counter threats;
  - **WO**: Overcome weaknesses by exploiting opportunities;
  - **WT**: Minimize weaknesses and avoid threats (risk floor).
- **Porter's Five Forces**: Use ONLY for macro industry structure, market entry barriers, supplier/buyer bargaining power, and substitute/new entrant threats. **STRICTLY PROHIBITED** for evaluating UI/UX, interaction details, or specific feature comparisons.

## Choose Output Mode

| Mode | Typical request | Output format |
|---|---|---|
| `scan` | “快速扫一下这个赛道有哪些产品” | Lightweight candidate landscape and feature matrix |
| `standard` | “系统分析这几个产品” | Standard 6-dimension competitor report |
| `hands-on` | “用同一批任务实测对比两个产品” | Side-by-side empirical testing report |
| `decision` | “帮我采购/选型/决定买还是做” | High-evidence decision report (pause only if `explicit_draft_confirmation` requested) |
| `lean-internal` | “内部快速同步竞品结论” | 1 feature comparison table + 1 radar/heatmap + 1 decision conclusion |
| `competitor-canvas` | “输出竞品画布”“准备 F05 交付物” | 9-item structured competitor canvas artifact |
| `two-slide` | “做两页汇报胶囊” | Slide 1 landscape/gaps + Slide 2 differentiation/action |
| `interview-answer` | “面试中如何回答竞品分析” | 9-step interview narrative with non-fabrication placeholders |
| `report-only` | “把这些笔记整理成报告” | Report draft with provenance gap flags |
| `refresh` | “更新上次报告” | Change log + refreshed report |

## Radar Chart Acceptance Gate (Anti-False-Precision)

Plot a radar chart ONLY when ALL 6 conditions are met:
1. **Identical dimensions** across all evaluated competitors;
2. **Consistent scoring scale** with documented anchor definitions;
3. **Normalized environment** (same billing period, region, tier);
4. **Traced evidence** for every individual score;
5. **Disclosed weights** with sensitivity explanation;
6. **No zero-filling for unknowns** (unknowns must remain `unknown`).

If ANY condition is unmet, automatically downgrade to a **structured comparison table** or **qualitative heatmap**.

## Delivery Contract to Lifecycle F05

When delivering to `ai-product-lifecycle` stage `F05`, ensure:
- The delivery package contains: `analysis_objective`, `competitor_selection_logic`, `competitor_types`, `comparison_dimensions`, `evidence_ledger`, `key_findings`, `differentiation_opportunities`, `recommendation`.
- Deliverable mapping:
  - Full 9-item canvas satisfies lifecycle `competitor_canvas`;
  - Alternatives and trade-off analysis satisfies `alternative_decision`;
  - A competitor report alone does NOT equal a full `mrd` (MRD must additionally cover market sizing, TAM/SAM/SOM, segmentation, and market entry strategy).

## B2B Compliant Research Rules

Never impersonate customers or fabricate identities to elicit competitor intelligence. Use the 6 compliant research avenues:
1. Request official product demos through legitimate organizational identity;
2. Leverage public free tiers, self-serve trials, and sandbox environments;
3. Inquire with vendor sales stating legitimate industry/technical research purpose;
4. Review public case studies, government procurement disclosures, and tender documents;
5. Conduct interviews with verified existing users;
6. Execute reproducible hands-on tests on publicly accessible APIs or demo sandboxes.

## References

- Full frameworks, dimension criteria, canvas schema, and radar gates: `references/competitor-selection-and-frameworks.md`
- Interview narrative structure and few-shot example: `references/competitor-interview-fewshot.md`
- Report skeletons for all 6 output modes: `references/report-templates.md`
- Course source mapping: `references/course-source-map.json`
