# Evaluation Contract

Use this contract for any `standard` or `release` evaluation. A `quick` evaluation may leave fields pending, but must state the resulting evidence limit. For every new handoff to `ai-product-lifecycle`, wrap the result with `ai-artifact-envelope/v2`, then seal and validate it using the bundled `scripts/artifact_envelope.py` and `references/artifact-envelope-v2.json`. A standalone evaluator must not depend on lifecycle being selected first. The v1 Schema is historical compatibility material only.

## Required fields

### Decision

- decision question and owner;
- risk tier;
- object under test;
- baseline/comparison;
- allowed conclusion and forbidden inference;
- action after Go/Conditional/Iterate/Stop.
- owner of the resulting artifact and the handoff target, if any.

### System manifest

- provider and exact model/deployment/build;
- prompt/system instructions and parameters;
- code, tools, permissions, knowledge/index snapshot, environment;
- runtime mode, time window, retries, cache and seed;
- evaluator/Judge identity and versions.

### Dataset card

- dataset ID/version/hash;
- source, rights, privacy and access scope;
- target population, sampling frame and inclusion/exclusion;
- task/risk/difficulty labels and expected behavior;
- train/dev/calibration/regression/hidden split;
- duplicate, near-duplicate and contamination check;
- planned N and rationale.

### Metric and scoring protocol

- metric formula, unit and direction;
- numerator, denominator, unknown/error/timeout/refusal treatment;
- aggregation, slices, threshold and critical-failure rules;
- rubric anchors and examples;
- blind order, calibration, agreement, adjudication;
- Judge model/prompt/version and bias checks.

### Execution record

- case ID and input snapshot;
- output, tool trace, citations, parameters and side-effect ledger;
- status: pass/fail/unknown/error/timeout/refusal;
- latency, cost and retry chain;
- reviewer/Judge result and evidence links.

### Decision record

- case-level and aggregate results;
- uncertainty and comparison delta;
- missing/excluded accounting;
- critical failures and unresolved Badcases;
- regression and hidden-set result;
- human confirmation and rollback/monitoring plan;
- evidence boundary and unsupported claims.

## Minimum acceptance

- every headline number can be recomputed;
- every rate has a denominator;
- thresholds were fixed before final results;
- at least one risk slice exists;
- critical failures can block independently;
- high-risk subjective judgments have calibrated human review;
- version, data, environment and raw records are traceable;
- post-fix judgment uses cases not used to tune the fix;
- report says what it does not prove.
- artifact envelope includes `envelope_version`, stable `artifact_id`/`artifact_version`, `producer_skill`, `artifact_ref`, `evidence_tag`, `runtime_status`, `producer_gate_status`, `normalized_gate_status`, structured `source_refs`, structured `unknowns`, `artifact_content_hash`, `hash_spec`, and `envelope_hash`. `artifact_content_hash` is the SHA-256 of the referenced artifact body. `envelope_hash` uses `sha256:jcs-utf8-excluding-envelope-hash-v1` over the canonical envelope with only `envelope_hash` omitted. A valid import remains pending lifecycle validation and human acceptance.
