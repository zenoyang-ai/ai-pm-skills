---
name: ai-evaluation
description: Use when evaluating an AI model, Agent, RAG system, prompt, workflow, or AI product; checking whether a version meets a quality or release bar; comparing versions; auditing an existing evaluation; analyzing Badcases; or turning evaluation results into a defensible report. Do not use for market/competitor selection unless the request requires hands-on capability testing.
---

# AI Evaluation

## Overview

Treat evaluation as a decision instrument, not a score generator. Freeze what is being tested, why it is being tested, what evidence is allowed to support, and how every aggregate result can be recomputed from case-level records.

This skill owns evaluation design, supported execution, result analysis, release gates, Badcase diagnosis, regression planning, and evaluation reports. It does not own market research, purchasing recommendations, training-data production, or claims about production business value.

For `standard` and `release`, read `references/evaluation-contract.md` before designing the run. If the result will cross into lifecycle orchestration, emit `ai-artifact-envelope/v2`, then seal and validate it with the local `scripts/artifact_envelope.py` against `references/artifact-envelope-v2.json`. Include the producer, evidence tag, runtime status, native and normalized gate status, structured source references, explicit unknowns, `artifact_content_hash`, hash specification, and `envelope_hash`. Lifecycle import keeps the artifact `in_review` and human acceptance `pending`; evaluation evidence alone cannot grant lifecycle `Go`. A qualitative review without independent grading is not a benchmark pass. The v1 Schema remains historical compatibility material only.

## When to use

Use this skill for:

- model, prompt, workflow, RAG, Agent, multimodal, or AI-product evaluation;
- “是否达标”“哪个版本更好”“是否退化”“能否上线”“评测报告”“回归测试”;
- auditing an existing scorecard or report;
- diagnosing Badcases and designing a regression set;
- analyzing supplied evaluation results without rerunning the system.

Do not use it as the main skill when the core question is which external product to buy, copy, partner with, or build; route that to `ai-competitive-analysis`. Do not use it for generic prompt polishing without a task and regression criterion. Do not imply that offline, replay, internal-use, or UAT evidence proves production or business value.

## Select one mode before working

| Mode | Use | Default evidence level | Main output |
|---|---|---|---|
| `quick` | small exploratory comparison | `directional` | short finding, limits, next test |
| `design` | build an evaluation plan or set | `directional` or `release` | Evaluation Contract, set plan, rubric |
| `standard` | compare a stable object | `directional` or `release` | scorecard, slices, Badcases, report |
| `release` | publish, rollout, or rollback decision | `release`/`high-risk` | gate decision and evidence pack |
| `audit` | inspect an existing evaluation | unchanged | audit findings and repair list |
| `diagnose` | explain observed failures | unchanged | Badcase register and counterfactual tests |
| `analyze-results` | analyze supplied results only | as supplied | recomputed findings and limitations |

If the user asks for “快速看一下”, start with `quick`; do not silently upgrade to `release`. If the task involves money, permissions, personal data, medical/legal advice, or external side effects, recommend `release` or `high-risk` controls even when the user asks for a quick answer.

## Core workflow

### 1. Write the decision contract

State:

- the decision question and decision owner;
- the object under test: base model, prompt/workflow, RAG component, Agent chain, complete product, UAT, or business outcome;
- risk level and the action that follows a pass;
- the strongest conclusion the evidence may support and the conclusions it must not support;
- baseline or comparison target.

If the object, decision, or baseline is unknown, keep the result at `pending_assumption` and ask only the question that can change the gate.

### 2. Freeze the system and dataset

Record a version manifest before execution:

- provider, exact model/deployment ID, code/build ID, prompt/system instructions and parameters;
- tool schemas, permissions, knowledge-base/index snapshot, retrieval settings, and environment;
- evaluation-set ID, version/hash, source/rights, task/risk/difficulty labels, and contamination checks;
- evaluator/Judge model, prompt, rubric version, runtime mode, date/time, retries, cache and random seed where relevant.

Any material change creates a new candidate. Never patch a few cases and call that a new version.

### 3. Check the evaluation set

Separate these sets:

- training/adaptation data;
- development and Judge-calibration data;
- public regression data;
- protected hidden holdout;
- release and post-fix regression data.

Freeze inclusion/exclusion rules, sampling frame, real-frequency samples, risk oversamples, duplicate checks, and near-duplicate contamination checks. A small convenient set can support only a directional observation, never a population or release claim.

When designing the set, also check the four-bucket coverage and the three principles (multi-dimension, graded difficulty, model-unseen leakage control) in `references/trace-triage-and-release-gate.md`.

### 4. Choose the evaluation tier and route pack

Use route-specific checks when applicable:

- **Model/generation:** factuality, task success, instruction following, refusal/safety, cost, latency, and repeatability.
- **RAG:** retrieval coverage, evidence support, citation correctness, authorization, freshness, refusal when evidence is insufficient, and generation quality.
- **Agent:** intent/slot, planning, tool choice, parameters, permissions, confirmation, state, retries/idempotency, side-effect ledger, and truthful execution status.
- **SFT/adaptation:** train/dev/test isolation, checkpoint/config freeze, generalization, regression, safety, and data contamination.
- **Multimodal:** OCR/ASR/transcription correctness, cross-modal grounding, missing-modality behavior, and output accessibility.

Do not treat hidden reasoning as observable evidence. Evaluate tool traces, state transitions, citations, parameters, and user-visible behavior.

### 5. Execute only what is supported

Distinguish:

- `design-run`: produces a manifest and protocol;
- `execute-supported`: runs only systems for which the current session has an authorized, working connection;
- `analyze-results`: reads supplied case-level results;
- `blocked`: records a missing permission, connector, log, or runtime dependency.

Never write “tested” when only a plan was produced. Never turn a blocked live call into a production result.

### 6. Score with a frozen protocol

Use deterministic checks first. For subjective judgments, define the rubric, anchors, blind order, calibration set, disagreement handling, and Judge version before inspecting the final comparison.

Do not convert GSB, SBS, 5/3/1, percentages, or different units into one average unless an explicit, justified mapping was frozen before the run. Prefer case-level results, slices, paired deltas, uncertainty intervals, and error categories.

For AI Judge:

- test position/order bias, self-preference, verbosity bias, prompt injection, and version drift;
- calibrate against expert labels and record agreement and adjudication;
- route Judge disagreement or high-risk cases to human review;
- never let an uncalibrated Judge release a high-risk system.

### 7. Analyze, diagnose, and report

Every headline number must be recomputable from case-level records and must show its denominator. Report planned cases, executable cases, scored cases, unknown/missing cases, and excluded cases separately. Timeouts, errors, refusals, and missing logs follow the pre-registered rule; they may not disappear silently.

For a Badcase, distinguish:

- `symptom`: observed failure;
- `root_cause_hypothesis`: candidate cause;
- `supporting_evidence` and `counterfactual_test`;
- `confidence`;
- `confirmed_root_cause`;
- owner, smallest safe fix, and regression case.

Do not infer “model weakness” or “prompt problem” from one output without a counterfactual.

For live or replayed Badcases, locate the failing layer with the six-layer Trace map and the “layer-5 entrance, 10-second binary split” in `references/trace-triage-and-release-gate.md`; use its five checks when offline scores diverge from online behavior.

### 8. Apply the gate

Use `Go`, `Conditional`, `Iterate`, or `Stop` only when the evidence level matches the requested decision. `Conditional` may allow only pre-approved low-risk gaps; it cannot waive critical failures or unknown high-risk cases.

When preparing a release gate, use the `P0 = 0` three-tier gate template and the five-minute config-level stop-loss sequence in `references/trace-triage-and-release-gate.md`; this extends, and does not replace, the Hard gates below.

## Hard gates

Block a release-strength conclusion when any of these is missing:

1. decision/object/version is not frozen;
2. evaluation-set lineage, rights, sampling, or contamination status is unknown;
3. metric formula, denominator, missing-data handling, and threshold were not predeclared;
4. results cannot be recomputed from case-level records;
5. Judge calibration or human review is missing for subjective/high-risk decisions;
6. a critical failure is hidden by an aggregate average;
7. the fix and final test share the same unprotected cases;
8. runtime evidence is only a design, replay, offline, internal-use, or UAT artifact but the conclusion says production or business value.

Critical failures are zero-tolerance unless the user explicitly defines a safer, approved exception. Examples include unauthorized access/action, missing confirmation before a side effect, wrong financial/travel/security parameters, duplicate side effects, fabricated success, cross-tenant leakage, and untraceable execution.

## Output contracts

### `quick`

1. Scope and evidence level
2. Directional finding or “not yet comparable”
3. Top observed differences
4. What the evidence cannot support
5. Smallest next test

### `standard` / `release`

1. Decision and object
2. Version and dataset manifest
3. Method and rubric
4. Case-level and sliced results
5. Missing/unknown/excluded accounting
6. Critical failures and Badcases
7. Comparison uncertainty and limitations
8. Gate decision and owner actions
9. Evidence boundary: offline/replay/UAT/live/production status

### `audit` / `analyze-results`

Keep supplied claims separate from verified facts. Recompute only what the supplied records support; label unsupported or irreproducible claims as `pending_assumption`, `reconstruction`, or `result_claim` with the missing provenance.

## Common mistakes

- treating 12 convenient examples as population accuracy;
- dropping timeouts or errors from the denominator;
- comparing floating aliases rather than exact versions;
- using one run for stochastic behavior;
- averaging incompatible score scales;
- letting a Judge replace permissions, tool logs, or side-effect ledgers;
- repairing a prompt and retesting only the visible Badcase;
- calling UAT “validated ROI”;
- reporting a polished conclusion without a protected holdout or reproducible manifest.

## Example

For “旅行 Agent v2 是否能上线”, start in `release`, freeze the build and tool environment, keep all 180 cases plus a protected high-risk holdout, mark missing logs as unknown, make unauthorized actions and duplicate bookings critical failures, calibrate any Judge on expert labels, and return `NO-GO` if a critical case or high-risk unknown remains. A 97% ordinary success rate cannot override that gate.
