---
name: ai-annotation-and-dataset-qa
description: Use when designing or auditing AI annotation guidelines, label taxonomies, positive/negative examples, trial labeling, inter-annotator agreement, sampling inspection, dataset acceptance, Badcase-driven rule changes, or train/dev/regression/hidden-set separation for SFT, preference, RAG, Agent, or multimodal data.
---

# AI Annotation and Dataset QA

## Overview

Turn AI data work into a reproducible labeling and quality loop: define observable labels, anchor boundaries with examples, trial and calibrate, inspect by risk, isolate evidence gaps, version every change, and keep training data separate from protected evaluation data.

This is a focused Skill for annotation and dataset quality operations. It is not a full data-governance, access-control, deletion, vendor-management, or training-execution platform. When rights, privacy, provenance, or deletion evidence is missing, stop at review/hold instead of implying approval. Generic CSV/table reconciliation or metric trust checks belong to a data-quality skill unless the task also requires labels, annotator agreement, split integrity, or dataset acceptance.

## When to use

Use this skill for:

- designing or revising annotation rules, taxonomies, schemas, and examples;
- labeling single-turn/multi-turn conversations, preference/RM/DPO pairs, RAG chunks, Agent traces, or multimodal/OCR/ASR data;
- trial labeling, calibration, IAA, adjudication, sampling inspection, and dataset acceptance;
- separating train/dev/calibration/regression/hidden data;
- converting confirmed Badcases into a controlled data or rule change;
- auditing whether a dataset is reproducible, leakage-safe, and ready for the next workflow.

Do not use it as the main skill for model release decisions or final product quality; use `ai-evaluation`. Do not use it to invent missing tool logs, permissions, source rights, or labels. Do not put a protected final test set into training merely because it contains useful failures.

## Select a mode

| Mode | Use | Main output |
|---|---|---|
| `design` | create taxonomy, guideline, examples, trial plan | guideline and dataset card |
| `lint` | audit existing rules or data | defects, unknowns, and repair list |
| `acceptance` | decide whether a batch is usable | risk-sliced QC/IAA and Hold/Accept/Iterate |
| `change` | revise rules or data after Badcases | change record, split plan, regression handoff |

## Workflow

### 1. Define the labeling contract

State:

- task purpose and downstream decision;
- unit of annotation: document, turn, dialogue, event, tool call, span, image region, audio segment, pair, or trajectory;
- label schema, allowed values, hierarchy, multi-label rules, `unknown`, `ambiguous`, `not_applicable`, and abstain behavior;
- evidence required for each label and what counts as an inference;
- risk classes, critical labels, and reviewer authority;
- dataset source, rights, privacy scope, retention/deletion owner, version, and intended split.

Labels should describe observable evidence. For Agent work, annotate 18 observable reasoning and execution fields (intent, slots, tool choice, arguments, permission, confirmation, side-effect receipts, negative case types; see `references/qa-templates.md`); strictly do not label hidden chain-of-thought. Common split proportions (e.g. 8:2 or 9:1) are heuristic guides rather than mandatory universal constraints.

### 2. Write boundary-first guidelines

For every label include:

- definition and decision question;
- inclusion and exclusion criteria;
- nearest-confusable labels;
- at least one positive, negative, and boundary example;
- evidence span/source and `unknown` rule;
- escalation path for unresolved ambiguity.

Keep permission and user confirmation separate. Keep an observed final state separate from the agent’s claim of success. Never force a value to fill a required field when the source is missing.

### 3. Protect data splits

Maintain a manifest that separates:

- `train`: approved data for adaptation;
- `dev`: data allowed for tuning;
- `judge_calibration`: expert-labeled evaluator calibration;
- `public_regression`: visible stability checks;
- `hidden_holdout`: protected final test;
- `quarantine`: unresolved, missing, rights-unclear, contaminated, or disputed cases.

Split by user/entity/document/template/time where leakage is possible. Run exact and near-duplicate checks. A Badcase may enter a visible regression set without entering training; a hidden case must not enter guideline examples, prompt tuning, or training.

### 4. Trial and calibrate

Before production labeling:

1. select a stratified calibration slice covering every label, risk class, tool path, and boundary;
2. have at least two annotators label independently;
3. record disagreement reasons, not only agreement scores;
4. revise the guideline once, freeze its version, and rerun the affected slice;
5. preserve pre- and post-guideline labels.

Use raw agreement only as a descriptive measure. For single labels use an appropriate kappa; for multi-label, sequence, or missing-aware work use a suitable alpha or per-label agreement. Report confusion matrices, sample sizes, missingness, risk skew, and uncertainty. Do not let a high overall score hide a critical-label failure.

### 5. Inspect and accept

Use risk-stratified sampling:

- 100% review for critical permissions, privacy, financial, external-side-effect, or safety labels;
- 100% review for all disagreements and missing evidence;
- stratified random inspection for the remaining data, covering every label and boundary slice;
- record seed, sample frame, replacement rules, reviewer, and evidence.

Treat missing logs, missing source spans, or missing rights as `missing_evidence`/`unknown`, not as a guessed label. Recover from immutable provenance when possible; if not recoverable, quarantine and report the affected denominator and bias.

For disagreements:

1. freeze both original labels and guideline version;
2. collect the same context and evidence for both annotators;
3. use an independent domain adjudicator, with a safety reviewer for critical cases;
4. output a final gold label or `abstain/unknown` with reason;
5. distinguish pre-adjudication IAA from the post-adjudication gold.

Any unresolved high-risk disagreement or false-safe/false-permission label blocks acceptance.

### 6. Control a Badcase-driven change

Do not push a Badcase directly into training. Classify it first:

- model/system failure with a stable, evidenced label → candidate training or visible regression;
- annotation error → correct the guideline and relabel the affected slice;
- rule gap or ambiguity → quarantine until the boundary is decided;
- duplicate, leakage, rights, privacy, or contamination issue → exclude and investigate;
- infrastructure/logging failure → repair telemetry before using the case as gold.

Create a change record with old/new guideline, reason, affected labels/slices, sample and split movement, provenance, owner, reviewer, version, rollback, and regression plan. Re-run old baseline, changed slice, visible regression, and protected hidden tests. Do not call a label correction a model improvement without a fixed, independent evaluation.

### 7. Handoff to evaluation

When a data change is intended to improve model quality, hand off a versioned dataset card and change record using `ai-artifact-envelope/v2`. Seal and validate each new envelope with this Skill's local `scripts/artifact_envelope.py` against `references/artifact-envelope-v2.json`; `artifact_content_hash` binds the dataset card or change record, while `envelope_hash` binds envelope metadata. The evaluation owner decides release evidence; this skill owns data quality and split integrity. A lifecycle import remains `in_review` with human acceptance `pending`. Preserve the old dataset and old labels so changes remain auditable. If evaluation is unavailable, mark `dependency_unavailable`; do not infer a model-quality gain. Use v1 only when reading historical handoffs.

## Route notes and output templates

Read `references/qa-templates.md` after mode selection for route-specific fields and the `design`/`acceptance`/`change` output skeletons. Keep the main Skill focused on evidence, risk, and split rules.

## Acceptance gates

Hold or Iterate when:

1. the labeling unit, ontology, or evidence rule is ambiguous;
2. critical labels lack positive/negative/boundary anchors;
3. train/dev/calibration/regression/hidden separation is not auditable;
4. high-risk disagreements or missing logs remain unresolved;
5. IAA is reported only as an overall average with no risk slices;
6. rights, privacy, provenance, or deletion scope is unknown;
7. a change cannot be reproduced from old/new versions and a manifest;
8. Badcases were added to training and final evaluation without leakage review.

Acceptance is not a claim that a model improved or that a product is ready for release.

## Common mistakes

- using one overall agreement rate to approve high-risk data;
- treating missing logs as negative, positive, or harmless;
- letting an annotator infer hidden state or chain-of-thought;
- putting disputed cases into training to make the dataset larger;
- allowing the hidden holdout to appear in examples or prompt tuning;
- changing a guideline without preserving old labels and affected slices;
- calling label cleanup a model-quality gain;
- claiming “governance complete” without rights, privacy, access, and deletion evidence.

## Example

For “120 Agent labels contain 18 disagreements, 6 involving permissions, and 8 missing logs”, return `acceptance=Hold`: isolate missing evidence, review all critical cases, adjudicate with an independent reviewer, report risk-sliced IAA and false-safe errors, and accept only after the high-risk slice is fully evidenced and the remaining sample meets the predeclared agreement/QC bar.
