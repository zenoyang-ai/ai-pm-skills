# Specialist artifact contract

The machine-readable contract for new handoffs is `artifact-envelope-v2.json` in this directory. The same Schema and `scripts/artifact_envelope.py` validator are bundled in each specialist Skill so a specialist can run independently; the integration suite verifies that the copies are byte-equivalent. `artifact-envelope-v1.json` is retained only for historical compatibility and must not be used to create a new handoff.

## Required envelope

Every handoff from `ai-evaluation`, `ai-competitive-analysis`, or `ai-annotation-and-dataset-qa` to lifecycle must validate against the schema and include:

- `envelope_version`: `ai-artifact-envelope/v2`;
- `artifact_type`, `canonical_type`, `target_stage`, stable `artifact_id`, and producer-owned `artifact_version`;
- `producer_skill`, `artifact_owner`, and `handoff_target`;
- `evidence_tag` and `runtime_status`;
- `producer_gate_status` (the producer's native decision) and `normalized_gate_status` (the lifecycle mapping);
- project-relative `artifact_ref`, structured `source_refs`, `input_artifacts`, and `unknowns`;
- `artifact_content_hash`, plus `hash_spec` equal to `sha256:jcs-utf8-excluding-envelope-hash-v1` and a `sha256:` `envelope_hash`.

`artifact_content_hash` is calculated from the exact bytes of the regular, single-link project-local file named by `artifact_ref`. `envelope_hash` is calculated over the complete envelope with only its own `envelope_hash` field removed, serialized using deterministic JCS-style JSON canonicalization, and encoded as UTF-8. Object keys are sorted by the canonicalizer; array order is preserved. A producer must not calculate either hash over a pretty-printed or partially populated substitute.

`source_refs` identify the evidence that can be reopened. Use `local_file` for a project-relative file, `external_uri` for a web/document URI that is not independently verified, `artifact` for another accepted artifact, `ledger` for a case/source ledger, `raw_record` for immutable execution evidence, and `versioned_input` for a frozen dataset or prompt snapshot. Add a content hash when the referenced source is file-like.

`unknowns` contains objects with `code`, `detail`, and `blocking`. Missing evidence is never converted into a pass and a blocking unknown cannot be hidden by a formatted report.

## Evidence and gate mapping

| Producer evidence | Envelope `evidence_tag` |
|---|---|
| lifecycle `historical_fact` / `reconstruction` | same value |
| lifecycle `new_validation` | `new_validation` |
| competitive `official_claim` / `user_provided` | `supplied_claim` |
| competitive `hands_on_observed` | `new_validation` |
| evaluation `result_claim` | `result_claim` |
| unresolved premise or unavailable specialist | `pending_assumption` / `dependency_unavailable` |

Preserve the producer's native gate in `producer_gate_status`; do not flatten `Conditional`, `Accept`, or `Archive` into a generic pass. `normalized_gate_status` is the lifecycle interpretation:

- evaluation `Conditional` → `iterate` unless a documented low-risk exception exists;
- dataset `Hold` → `stop` for the dependent stage, or `iterate` when a named repair can reopen it;
- competitive `recommendation` → an analysis result, never lifecycle `go`;
- lifecycle `go`/`archive` still requires the lifecycle validator and a real human receipt.

A specialist artifact never grants lifecycle `go` automatically. When a specialist is used standalone, emit the same envelope locally; if the dependency cannot be fulfilled, use `dependency_unavailable` and keep the handoff non-accepting instead of inventing a second contract.

## Seal, validate, and import

Run the validator bundled with the producer Skill so standalone use remains portable:

```bash
python3 <specialist_root>/scripts/artifact_envelope.py seal <envelope.json> --project-root <project_dir> --json
python3 <specialist_root>/scripts/artifact_envelope.py validate <envelope.json> --project-root <project_dir> --json
```

Lifecycle then imports the already validated envelope:

```bash
python3 <lifecycle_root>/scripts/import_specialist_envelope.py <project_dir> <envelope.json> --json
```

The importer freezes a copy under `artifacts/handoffs/` and creates the canonical record with `status=in_review` and `acceptance.result=pending`. The lifecycle validator and a real human receipt are still required before any lifecycle `Go`.

## Ownership

- Evaluation owns case-level scoring, uncertainty, Badcase diagnosis, and release evidence.
- Competitive analysis owns candidate comparison, recommendation, and the final competitor report.
- Dataset QA owns annotation/data evidence, split integrity, and change records.
- Lifecycle owns sequencing, invalidation, cross-stage gates, and final project state.
