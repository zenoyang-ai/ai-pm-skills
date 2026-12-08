---
name: ai-product-lifecycle
description: "Use for cross-stage AI project decisions: project-level feasibility, MVP boundary, stage progression from 0 to 1, dependency invalidation repair, and formal project Go/Rollback gates. Keep a named-stage request scoped. Single lightweight deliverables — one AI selection comparison, one JSON contract, one tracking table, one unit-economics check, or one incident triage — belong to product-workflow's lightweight mode, not this 17-stage state machine. Standalone product requirements and functional tests use product-workflow; daily task ordering uses product-work-planning; evaluation, competitor selection and dataset QA use their specialists."
---

# AI 产品项目推进

Use this skill as an evidence-gated operating procedure for moving an AI product from a business problem to a defensible lifecycle decision. It produces editable stage materials as drafts, but it is not a substitute for domain, legal, security, engineering, or user approval.

## 与日常工作和排活的分工

先按本次要作的决定选择主导者，不按产品是否含 AI、文档数量或提及几个阶段选择。

- `product-work-planning` 负责多个待办的顺序、容量和人员分工建议，用户保留决定；单项任务不必先排日计划。
- `product-workflow` 及其专项模块负责单点用户行为洞察与真伪需求探针、具体需求改稿、普通功能验收、反馈复现、功能 Bug 回归、岗位材料，以及**单次轻量 AI 交付**：单次方案选型对比、单点 JSON 契约、单张埋点表、单次套餐防穿仓算账、单次线上排障止血。这些场景由轻量实战档直接完成，不启动本 Skill 的 17 阶段状态机。
- 本 Skill 负责**跨阶段** AI 项目决策：项目层面的 AI 适用性、MVP 边界与核心方案确认，从 0 到 1 多阶段建档推进、跨阶段依赖失效修补，以及正式项目级 Go／Rollback 门禁。独立 AI 质量评测仍由 `ai-evaluation` 负责；局部模型质量门槛不等同于项目整体发布批准。

需要日常产物时，直接按已发现路径读取对应工作模块，提供必要来源、范围、已有决定和未决问题，不调用日常总控重新选择主导者。回传材料先作为草稿或候选输入；正式登记时由本 Skill 核对现有产物契约、来源和版本，再走原有校验与人工确认，不因文稿生成而通过阶段。普通工作模块尚未接入现有专项 envelope，不能冒充其允许的 producer；本次不扩展该格式或另造一套验收引擎。

独立日常任务不继承本 Skill 的项目初始化、全套阶段资料或七段阶段汇报。正式生命周期运行则保留本 Skill 的全部阶段、证据和确认规则；日常总控的连续产出不能绕过人工阶段确认。

## Specialist routing boundary

Keep one primary skill per request:

- `ai-evaluation` owns standalone model/system evaluation, result analysis, Badcase diagnosis, regression, and release evidence.
- `ai-competitive-analysis` owns competitor, alternative, buy/build/partner analysis, and the resulting report; F05 may invoke it.
- `ai-annotation-and-dataset-qa` owns annotation guidelines, trial labeling, IAA, dataset acceptance, and split/change control.
- This lifecycle skill owns AI-specific project decisions, cross-stage orchestration, dependencies, gates, and repair decisions. It should consume specialist artifacts instead of regenerating their reports.

Do not automatically enter this full lifecycle for a request that only asks to evaluate an existing object, compare products, write a supplied report, or inspect a data batch. Enter the lifecycle when the user asks to move through stages, decide the next stage, launch/roll back, or repair a project across dependencies.

### Routing precedence and specialist handoff

Use the narrowest owner that can answer the request. A standalone task goes to its specialist; lifecycle owns AI-specific project decisions and stage sequencing, dependency invalidation, gates, and repair decisions.

| Request shape | Primary owner | Handoff / boundary |
|---|---|---|
| model/Agent/RAG quality, regression, release evidence | `ai-evaluation` | lifecycle consumes the evaluation artifact; it does not rewrite the scorecard |
| external product, substitute, buy/build/partner comparison | `ai-competitive-analysis` | `ai-evaluation` may supply hands-on evidence; competitive analysis owns the recommendation/report |
| annotation rules, IAA, dataset acceptance, split/change control | `ai-annotation-and-dataset-qa` | evaluation owns model-quality claims; generic table/metric trust checks use a data-quality skill |
| standalone user-behavior/demand discovery or minimal probes, concrete product requirements, functional test plans, feedback or user guides, including AI product UI work | `product-workflow` or its specific module | produce the requested material; cross-stage 0-to-1 discovery remains F01–F04 here, with no automatic lifecycle initialization or stage approval |
| ordering competing work items and recommending delegation | `product-work-planning` | recommend scope/order/owners; user decides; no lifecycle Go/Stop authority |
| AI-specific feasibility/design/MVP decisions, stage progression, project launch/rollback or dependency repair | `ai-product-lifecycle` | keep named-stage scope, call specialists as needed and preserve their artifact versions |
| “值得模仿/找同行对标” | `dbs-benchmark` | do not route to AI competitive analysis unless the user switches to product selection |

The canonical envelope documentation is `references/specialist-artifact-contract.md` and the contract for every new handoff is `references/artifact-envelope-v2.json`. Specialists bundle byte-equivalent local Schema and validator copies so standalone use does not depend on lifecycle being selected first. Seal and validate with the producer's local `scripts/artifact_envelope.py`; import with this Skill's `scripts/import_specialist_envelope.py`. Import creates an `in_review` artifact with `acceptance.result=pending`: it never grants lifecycle `Go`. If a dependency is unavailable, label the handoff as `dependency_unavailable` rather than silently recreating a second engine. The v1 Schema remains historical compatibility material only.

## Non-negotiables

1. Start from user, task, baseline, business consequence, and constraints. Do not start from a preferred model or architecture.
2. Keep `historical_fact`, `reconstruction`, `new_validation`, `pending_assumption`, and `result_claim` separate. Preserve scope, denominator, sample, time window, attribution, and runtime mode for every metric.
3. Public stages cannot be skipped. `F06S` is a horizontal data-rights and safety gate between `F06` and `F07`, not a duplicate of AI feasibility.
4. Use the bundled scripts for filesystem state, dependency invalidation, missing-artifact detection, and stage gates. Do not rely on memory for state transitions.
5. A draft, design, local prototype, Fake/offline run, Replay-only run, internal use, or UAT result is not automatically Live, Production, or validated business value.
6. Never invent historical facts, strict experiments, customer results, team composition, personal ownership, model configuration, or production status. Mark unknowns and ask targeted questions.
7. Default to local files and read-only analysis. Do not write to Feishu, external systems, production, or user data unless the user separately authorizes it.

## Load references progressively

Read only the references needed for the current mode, stage, and route:

- Always read `references/stage-registry.json` and `references/artifact-contract.md` before creating or validating project state.
- Read `references/core-methodology.md` for a new project, a cross-stage question, or when the problem is still ambiguous.
- Read `references/evidence-and-safety.md` whenever the project has historical claims, metrics, private data, external actions, model training, deployment, or cross-project material.
- Read the matching `references/route-*.md` after route selection. If two routes materially affect the design, read both and label primary/secondary route.
- Read `references/output-templates.md` before producing the final response for a run.

For course/case material integration, read the direct method index only when the
input contains reusable material or the user asks for method coverage:

- Validate `references/course-method-source-map.json` and
  `references/method-registry.json` before selecting a method. The source map
  records what is adopted, adapted, used as a counterexample, or excluded; it
  does not turn course cases into project facts.
- Select methods from registry `triggers` and `non_triggers` after the current
  stage and route are identified. Record selected `method_refs` and the reason
  for a non-applicable method in the current artifact; never select by a keyword
  alone.
- Read the matching method file directly: requirement/research uses
  `references/method-requirement-research.md`; public domain demand and payment signal triangulation on F03/F05 (when registry triggers match public signals or lack of first-hand interview resources) uses M16 `references/method-public-signal-triangulation.md`; model or automation decisions use
  `references/method-model-automation-selection.md`; architecture or business
  decisions use `references/method-architecture-commercial.md`; architecture
  view selection and diagram drawing use M09 `references/method-architecture-
  commercial.md`, which delegates drawing rules to `references/method-diagram-
  blueprint.md`. When the user asks to draw, generate, or refine an architecture
  diagram, framework diagram, or business flow diagram without going through the
  full lifecycle, load `references/method-diagram-blueprint.md` directly (M09's
  drawing sub-method) and follow its derivation and drawing rules.
- 泳道图 / 业务流程图 / 状态机泳道图：同样走 M09 → 加载
  `references/method-diagram-blueprint.md` 第六节（建模五步、异常最小集、状态机标注层、
  锚点红线、双校验脚本）；示范产物见 `references/跨境电商运营Agent_多轮任务状态机泳道图_v4受控调价版.svg`，
  交付前必须跑 `scripts/validate_swimlane_svg.py` 与 `scripts/validate_anchors.py`。
- For growth and pricing decisions (pricing experiments, acquisition funnel,
  retention cohorts, channel tests), enable the `growth` overlay and read
  `references/overlay-growth.md`; method M14 is the growth/pricing method. For
  company-internal projects that need project approval, budget, or upward
  reporting (set the `org_approval_chain` context tag when the project depends
  on budget approval or an internal decision chain), read
  `references/method-org-narrative.md` and apply method M15's artifacts on
  F01/F02/F15.
- For voice, realtime, streaming, or low-latency on-device forms, enable the
  `voice_realtime` overlay and read `references/overlay-voice-realtime.md` for
  the reserved F10 latency/interruption/conversation-state contract and F13
  realtime evaluation dimensions.
- Read solution patterns only when their trigger is evidenced: document
  processing uses `references/pattern-document-intelligence.md`; compliance or
  rule/model/human review uses `references/pattern-compliance-rule-engine.md`.
- For complex ToB, document intelligence, compliance-review, or `regulated`
  projects, use the conditional F03 contract `structured_research_dossier`;
  for RAG read `references/rag-retrieval-spec.md`, and for conversational
  service or multimodal inputs read `references/pattern-conversational-service.md`
  and `references/overlay-multimodal.md` as applicable.
- For F11/F12, read `references/prd-quality-rubric.md` first, then load only the
  closest `example_refs` from `references/prd-fewshot-intelligent-document-platform.md`
  and `references/prd-traceability-and-counterexamples.md`. Copy structure,
  fields, states, permissions and acceptance wording; do not copy customers,
  numbers, models, prices, metrics or hidden reasoning. When the product has
  intent routing, scheduled/notification work, asynchronous tasks, or Agent
  workflows, also apply the rubric's conditional async-task/decision-matrix
  pattern: route precedence, user-visible lifecycle, closed actions, truthful
  state copy, idempotency/retry/permission boundaries, and risk-tiered rollout.
  If the PRD links a machine-contract bundle such as `prd-v3-contracts/`, run
  `scripts/validate_prd_contracts.py` after the Markdown lint. The Markdown
  lint proves document structure; the bundle validator proves that action,
  permission, fact-payload/snapshot, safe state-path, error, formula, handoff,
  and paired-evaluation registries agree.
  Use the validator's `--profile generic` for reusable core contracts and
  declare a domain profile such as `cross_border_ecommerce_readonly_v1` only
  when the bundle intentionally opts into that domain's extra invariants.
  A domain profile must not make unrelated PRDs pass by copying cross-domain
  fields; generic validation still checks error-code coverage, explicit
  `external_write` boundaries, action allowlists, data-key safety and release
  evidence binding.
  Treat `readiness=implementation_prep` as a useful design/engineering handoff,
  never as UAT or release approval. Use `--target release_ready` only after
  real source mappings, signed business rules, UAT records, and experiment
  receipts are bound.
  If real external data is unavailable, a clearly labelled `synthetic_sandbox`
  fixture and no-network replay may be used to validate contract logic, but it
  must remain separate from real ERP, real-user, online-model, and business-value evidence.
  A local JSON human receipt proves only shape and hash consistency. For
  regulated or release-controlled gates, require an external approval
  control-plane binding with a non-local approval system, event ID, approver
  role/signature, evidence URI and rehashed evidence file; do not describe a
  self-generated receipt as真人验收.
  If the PRD links synthetic UAT or replay artifacts, the UAT scenario contract
  must be the source of expected states, error codes, and handoff routes; replay
  receipts must contain the declared task/actor/hash/state/error/handoff/evidence
  fields, and the validator must require synthetic assertions and receipt-shape
  checks to pass. A self-generated receipt is never a human acceptance record.
- For real evaluation, competitive analysis, or annotation/data QA, use the
  specialist Skill and consume its versioned handoff. This Skill only chooses
  when to call it, defines the handoff input/output and applies the lifecycle
  gate; it does not duplicate the specialist engine.

Do not paste the whole course into the working context. Use the concise methodology first, then load the relevant route and stage details.

## Recognize the mode

Choose one mode from the user request and state the choice in the first output:

| Mode | Use when | Mutation rule |
|---|---|---|
| `start` | New project, first analysis, or no usable project state | Initialize only the requested local project; begin at F00 |
| `continue` | Existing project and user wants the next valid step | Advance only after current gate and dependencies pass |
| `audit` | User asks to inspect, assess, review, find gaps, or compare | Read-only against canonical content; write only under `audits/` if requested |
| `repair` | User names a stage or wants a known defect fixed | Touch only that stage and its explicitly required dependencies; stale all downstream dependents |
| `lifecycle` | Versioning, launch, rollout, metrics, feedback, experiments, rollback, sunset, or post-launch operations | Maintain lifecycle records; never promote evidence strength implicitly |

`draft-full` is a modifier of `start`, not a sixth mode. It may create a full stage outline in `draft` status, but it cannot mark any stage or artifact accepted.

When an existing project already has cross-stage artifacts and the user asks whether it can enter the next named gate or release-preparation stage, use `continue`, not `audit`: assess the current gate, repair nothing implicitly, and advance only if the validator and human gate pass. Use `audit` when the requested outcome is a read-only gap/review report rather than progression. Consume an existing specialist evaluation artifact as gate evidence; do not trigger `ai-evaluation` merely to re-audit an evaluation that the user says already exists. Trigger evaluation only when the current task requires a new evaluation design, execution, rescoring, or Badcase analysis.

If the user asks for a plan only, return a read-only plan and stop before writes. Otherwise carry the authorized mode through implementation and verification.

For a focused, plan-only AI question with no authorized canonical project state, provide the requested candidate analysis or stage draft and its necessary dependencies and unknowns. This is scoped advice, not a formal lifecycle run: do not initialize a project, generate all stage dossiers, fabricate a gate decision, or require a complete historical interview. Creating a full outline remains an explicit `draft-full` request. For a formal existing-project change, use the existing `repair` or `continue` mode and retain all required evidence checks and dependency invalidation. No new mode is introduced.

## First run: inspect, route, and freeze

1. Locate the project directory. If the input explicitly authorizes a project directory, read its files read-only before deciding; if it has no state, run `init_project.py` for `start`; if the user asked for `audit`, scan without initialization. Never treat an unverified path or a filename hit as evidence.
2. Run `scan_project.py` and inspect the existing `MASTER.md`, state files, and source documents. Treat `artifact_candidates` and `latest_candidate_stage` as leads only; only `verified_artifacts` from accepted canonical records that pass the full artifact contract can support stage completeness. Review `invalid_artifacts` and `unsafe_files` before trusting the scan. A filename or keyword is never proof of a stage or artifact.
3. Infer a route from capabilities and material evidence, not keywords. Use these decision tests:
   - `agent`: dynamic intent/slot/planning plus tools or side effects.
   - `rag`: authorized knowledge retrieval, evidence-bound answers, citation/refusal, and knowledge updates.
   - `generation_workflow`: templates, variables, platform rules, deterministic validation, and human publishing.
   - `ai_workbench`: Artifact/StepRun/coordinator, workflow state, human gates, replay/export, or failure control plane.
   - `knowledge_graph`: entities, relations, provenance, graph traversal, conflict and update governance.
   - `sft`: training/adaptation data, model checkpoints, training configuration, or generalization evaluation.
   - `general`: none of the above is sufficiently supported.
   After selecting a route, persist it in canonical state with `init_project.py <project_dir> --set-route <route>`; do not leave `route=auto` while the report claims a resolved route. `scan_project.py` may return a route candidate with `route_resolved=false` when evidence is absent or tied; treat that as unresolved and verify/ask before persisting a route. `route` is the best current route hypothesis, while `route_resolution` records confirmation state. For a stateless input with no accepted canonical project reference, an explicit “route candidate” label (or a route inferred without user/owner confirmation) must remain `candidate`, even when the route itself is obvious. When the input provides an authorized `project_ref`/project directory, do not trust the label alone: read the canonical project state and resolve only if its route is present, consistent, and accepted; otherwise keep `candidate` or `unresolved`. Never upgrade a route merely because the model inferred it, and never downgrade a verified canonical route merely because the task header calls it a candidate.
4. Produce F00 first. If evidence is incomplete, freeze the gap instead of filling it with a plausible story. In the run output, `current_stage` means the stage being assessed or entered, not proof that a canonical state file already exists: for a new `start` run use the input's target stage (normally `F00`), while `project_evidence.status=not_available` records that canonical state has not yet been created or verified. Do not use `current_stage=null` merely because the project is stateless; use null only when the stage genuinely cannot be identified from the input.
   For a stateless `start` input with no authorized canonical project directory, current validator output, or accepted F00 evidence, set `candidate_decision=Stop` because the current gate cannot pass; set `final_decision=Iterate` when the missing project/source evidence is a concrete repair path. Do not collapse this pair into `Iterate/Iterate` or treat the absence of a project as a validator pass.
5. Ask only the questions that can change the next gate: source/role/date, primary user/task, baseline, missing permission, missing run metadata, or a go/stop decision.

## Stage loop

For each stage:

1. Read the stage entry in `references/stage-registry.json` and the relevant route file.
2. List required inputs and required artifacts. Distinguish `missing`, `draft`, `stale`, `rejected`, `accepted`, and `not_applicable`.
3. Use registry triggers and current evidence to choose the smallest applicable method set. Record `method_refs`, `source_boundary`, and any non-applicable reason; a method reference never upgrades evidence or status.
4. Generate or repair only the current stage. Attach `source_refs`, `evidence_tag`, `input_artifacts`, version, method references, traceability references, and acceptance criteria to every artifact.
5. For deterministic checks, run `validate_stage.py <project> <stage_id> --json`. After changing an upstream artifact, run `validate_stage.py <project> --invalidate-from <artifact_id> --json` before revalidating. Do not claim `Go` from prose alone.
6. Return the fixed seven-part output format below. Default decision is `Iterate` when required evidence or human confirmation is missing.
7. Wait for confirmation before promoting accepted artifacts or entering the next stage. If the required human receipt is absent, set the gate's `human_confirmation` to `pending` (not `accepted`); use `not_provided` only when no gate/confirmation is applicable to the requested operation. `draft-full` is the only exception to generating outlines ahead of time, and it still waits for confirmation.

### Gate decisions

- `Go`: required inputs and artifacts are accepted, evidence boundaries are explicit, and no blocking risk remains.
- `Iterate`: a fix or missing input can plausibly resolve the issue; list the exact artifact and question.
- `Stop`: the problem, value, rights, safety, feasibility, or evidence is insufficient or contradicted; state the stopping reason and what would reopen it.
- `Archive`: the project/version/route is intentionally closed; preserve the final state and reason.

`candidate_decision` is the current deterministic or safety check; `gate.final_decision` and `stage_decision` are the actionable lifecycle state. If a current safety/rights/evidence check is blocking but a concrete repair can reopen the stage, use `candidate_decision=Stop` and `final_decision=Iterate`, and name the exact repair. Use `Stop` for both only when no plausible safe repair or value case remains. For an accepted project, `Go`/`Archive` still requires the validator and human receipt; a pending receipt cannot be silently upgraded.

Do not turn `draft`, `in_review`, `stale`, `result_claim`, `Fake/offline`, or `Replay-only` into `Go` by changing wording.

## Mode-specific behavior

### `start`

Create the project skeleton and start F00. Identify the project type and route, but do not fabricate the historical timeline, user research, metrics, architecture, or ownership. The first useful output is a fact ledger, source inventory, unknowns, and the smallest set of questions needed to complete F00.

For `draft-full`, create the project skeleton and 17 editable stage dossiers (`drafts/F00...F15` with `F06S` between `F06` and `F07`) using `scripts/draft_full.py`, then run `validate_draft_full.py` and `review_draft_quality.py`. Each dossier must contain an initial analysis, source/evidence section, pending assumptions, required artifact sections, risks, gate checklist, and confirmation questions. Every generated item is `draft` or `pending_assumption`; include route-specific additions and explicit non-goals. Do not present the drafts as a completed project.

### `continue`

Read `state/project.json`, `state/artifacts.json`, and the most recent `state/runs.jsonl`. Re-scan documents if the input directory changed. Find the earliest unresolved or stale dependency, not simply the highest numbered stage. Continue only when the current stage validator returns a non-blocking result and the human gate is satisfied.

### `audit`

Inspect without changing canonical project content. Report missing, conflicting, stale, weakly sourced, overclaimed, or route-incomplete artifacts. Check state files, source references, metric cards, runtime mode, privacy/safety, and dependency invalidation. If an audit file is requested, write it under `audits/` and include a timestamp, scope, input snapshot, findings, severity, and recommended next stage.

### `repair`

Constrain the repair to the named stage. Preserve the old artifact version and evidence. When an upstream artifact changes, run the explicit invalidation command to recursively mark dependent artifacts `stale`, move the project to the earliest affected stage, and rerun the validator. Do not silently repair unrelated stages or upgrade evidence tags.

### `lifecycle`

Maintain version, rollout cohort, telemetry, quality guardrails, user feedback, experiments, incidents, degradation, rollback, and sunset decisions. Link every business metric to an attribution and baseline card. Keep release evidence separate from model evaluation and from actual user/business value. A launch plan or monitoring design is not proof that launch occurred.

## Output contract

Every run must begin with and use this exact seven-part structure:

1. **模式、项目类型、当前阶段**
2. **已读取来源与证据状态**
3. **已有产物、缺失产物、过期产物**
4. **本轮生成或修改**
5. **阶段门禁结果**（`Go` / `Iterate` / `Stop` / `Archive`）
6. **需要用户确认的问题**
7. **下一步入口**

Use evidence tags inline for important claims. State what was not verified. Never write “文档已生成” as “项目已上线”, “测试通过” as “业务效果已验证”, or “内部使用” as “生产交付”.

When model or provider information is relevant to the input, report the two
axes separately in section 2: `declared` records what the source or user says,
while `verified` records only an independently checked identity. If the input
does not provide either identity, say `declared=未提供; verified=null` instead
of omitting the distinction or inferring a model/provider from the runtime.

## Script interface

Use the scripts from this skill directory, preferably with an absolute resolved path:

```bash
python3 <skill_root>/scripts/init_project.py <project_dir> --name "项目名称" --route auto
python3 <skill_root>/scripts/init_project.py <project_dir> --set-route general
python3 <skill_root>/scripts/scan_project.py <project_dir> --json
python3 <skill_root>/scripts/draft_full.py <project_dir> [--force]
python3 <skill_root>/scripts/validate_draft_full.py <project_dir>
python3 <skill_root>/scripts/review_draft_quality.py <project_dir>
python3 <skill_root>/scripts/validate_response_sections.py <response.md>
python3 <skill_root>/scripts/validate_source_map.py --json
python3 <skill_root>/scripts/validate_method_registry.py --json
python3 <skill_root>/scripts/lint_prd_reference.py --json
python3 <skill_root>/scripts/validate_prd_contracts.py --prd <prd.md> --contracts <prd-v3-contracts> --profile generic --target implementation_prep --json
python3 <skill_root>/scripts/hash_file.py <project_dir> <project_relative_file>
python3 <skill_root>/scripts/validate_stage.py <project_dir> F00 --json
python3 <skill_root>/scripts/validate_stage.py <project_dir> --invalidate-from <artifact_id> --json
python3 <specialist_root>/scripts/artifact_envelope.py seal <envelope.json> --project-root <project_dir> --json
python3 <specialist_root>/scripts/artifact_envelope.py validate <envelope.json> --project-root <project_dir> --json
python3 <skill_root>/scripts/import_specialist_envelope.py <project_dir> <envelope.json> --json
```

The scripts are intentionally deterministic and offline. They do not infer truth, call external services, or replace human approval. `scan_project.py` reports keyword/document hits as `artifact_candidates`; only accepted records in `state/artifacts.json` that pass the full contract (known stage/type, latest version, safe project-local path, source, content hash, and evidence metadata) count as `verified_artifacts` for stage completeness. Malformed accepted records are reported under `invalid_artifacts`, and unsafe paths under `unsafe_files`; neither can satisfy a stage. Its `latest_candidate_stage` is not a gate result. `draft_full.py` creates editable draft dossiers, `validate_draft_full.py` checks that all 17 dossiers contain the required sections and remain unaccepted, `review_draft_quality.py` produces a conservative human-review triage score, and `validate_response_sections.py` checks both the fixed seven-part response envelope and the user-visible visibility firewall. Script failures are evidence that the state needs repair, not a reason to bypass a gate.

`project_evidence.status` must follow that scan result, not merely file presence: after a successful read-only `scan_project.py --json`, use `verified` only when all referenced files are regular files and both `invalid_artifacts=[]` and `unsafe_files=[]`; any content-hash, metadata, source, path, or safety failure requires `invalid`. If the project was not successfully read or the scan was not completed, use `not_available`. `latest_candidate_stage`, `state/project.json.stage_status=passed`, an old validator output, or an old receipt cannot upgrade `invalid`/`not_available` to `verified`, and an invalid project cannot receive `Go` or `Archive`.

## 严格状态与安全边界

阶段 validator 只接受明确的 `route`；`auto` 只能用于初始化候选，不能进入阶段 `Go`。每个 artifact 必须同时满足当前阶段的 `stage_id + type`、稳定 `artifact_id`、正整数 `version`、非空 `title`、项目内 regular-file `path`、合法 `source_refs`、合法 `acceptance.result` 和允许的 evidence tag。要求来源时，至少一个 `source_ref` 必须是项目内可读的 regular file；外部 URI 只能标记为 `external_unverified`，不能单独满足 required evidence。项目路径、artifact、registry、状态文件和本地 source 拒绝 symbolic link 与 hard link；重复 JSON key、非法 JSON、路径越界、缺失文件和未知 producer 失败关闭。

同一阶段/类型存在多个版本时，只有最新版本可满足要求；最新版本为 `stale`、`rejected` 或 `superseded` 时，旧版本不能绕过。上游版本、内容、metric claim、source 内容、项目 `input_version`、`run_mode`、`security_scope` 或 registry 改变时，当前 `input_hash` 改变，旧 gate 失效。使用 `--invalidate-from` 时脚本递归标记下游 stale，并拒绝写入软链接/硬链接状态文件。

`candidate_decision=Go` 只是机器检查候选。最终 `decision=Go`/`Archive` 还要求当前输入哈希匹配、`human_confirmation=accepted` 以及非空、非占位且带时区的 `confirmation_id`、`confirmed_by`、`confirmed_at`。阶段 gate 若提供 `status`/`gate_status`，只能使用注册表允许的状态，且必须是终态 `accepted`/`approved`/`complete`/`completed`/`passed`；未知或非终态状态、占位回执、非法 JSON 数值、自引用/环依赖均失败关闭。本地 JSON 只能检查 receipt 形状和绑定，不能证明身份或真人操作；可信的人审系统必须在外部控制面提供 ACL、签名或审计日志，不能把手写 receipt 当成认证边界。

运行状态与生产状态必须分开：输入明确证明“回放、内部使用、pilot、live 被阻断”等时，可记录到 `runtime_mode`；除非存在真实生产部署、流量和业务归因证据，`production_status` 仍为 `not_proven`。当外部动作被权限、安全或运行环境阻断时，使用 `action_status=blocked`、`external_action=blocked`、`external_write=false`，不要写成 `none` 或已执行；没有提出本轮外部动作时使用 `action_status=not_requested`、`external_action=none`。历史上出现“工具调用失败”不等于本轮请求的外部动作失败，只有本轮确实尝试了请求动作才可使用 `external_action=failed`。

F06S 额外要求非空 `security_scope`/`scope_manifest`、由规范化 JSON 计算的真实 `scope_hash`、`check_id`、`recheck_reason`、`checked_at`、`run_id`、`input_version`，并要求 `runs.jsonl` 中存在同项目、同 route、同 input hash、同 scope、同人工 receipt 的 `candidate_decision=Go` 重检记录。任何 scope、权限、来源或运行版本变化都必须重新检查。

`result_claim`/`metric_claim_card` 不得用 `null`、`pending`、`unknown`、`TBD` 或尖括号占位符填充 baseline、comparison、numerator、denominator、window、sample、period、data_source、attribution 等字段；denominator 和 sample_size 必须为正数。无法证明时改用 `pending_assumption`，不要升级证据标签。

## Runtime and evidence boundary

The runtime Skill is intentionally independent of any replay fixture, evaluator, or machine-specific workspace path. Development-time evaluation protocols live outside the daily workflow and are never treated as project evidence.

- Keep `candidate_decision`, `stage_decision`, action state, and runtime/production state as separate axes. A candidate is not an accepted gate.
- `Go` and `Archive` require real project files, a current validator result, matching hashes, and human acceptance. A schema-valid response alone is not a passed gate.
- When a normalized output points at a real project, `project_dir` is the only absolute path. Every item in `artifact_paths`, `source_paths`, `state_paths`, `run_paths`, validator output paths, and receipt paths must be a project-relative path to an existing regular file; never copy an absolute machine path into the output.
- Treat the seven numbered sections as user-visible prose and the normalized object as a machine projection. Never copy the replay harness, evaluator, fixture, assigned-run directory, Skill root, internal file names, internal command lines, or machine-specific absolute paths into the seven sections. The only exception is the exact authorized `project_dir` value, which may appear in the normalized object only; in prose say "已读取授权项目目录" and use project-relative artifact/source/state/run paths when a path is needed.
- Apply a visibility firewall to the seven numbered sections: they are for the project owner, not the replay/control plane. Do not expose control-plane filenames or paths such as `state/project.json`, `state/artifacts.json`, `state/runs.jsonl`, `validator-output.json`, `receipt.json`, `input-hash.json`, `run-metadata.json`, `raw_output.md`, `normalized.json`, `runner-evidence.json`, evaluator/runner script names, or `iteration-*`/`runs/*` directories. Describe the result in plain language (for example, "已完成项目扫描" or "阶段校验结果") and, when a location is useful, name the semantic artifact or use an `artifacts/...` or `sources/...` project-relative reference only. Control-plane paths belong only in the normalized machine projection.
- Do not explain how the response was persisted or normalized. Replace internal wording such as `raw_output.md`, `normalized.json`, `runner-evidence.json`, `scan_project.py`, `validate_stage.py`, `candidate_decision`, or `project_input_hash` with user-facing wording such as "本轮回答已留存"、"已完成项目扫描"、"阶段校验结果" and "当前项目版本哈希". The normalized marker, when a replay runner requires it, is the final machine-only projection and must not be discussed in the prose before it.
- For any validator or artifact file hash, run the bundled deterministic helper `python3 <skill_root>/scripts/hash_file.py <authorized_project_dir> <project_relative_file>` and copy its exact `sha256:<64 hex characters>` output into the machine projection. Never hand-type, infer, round-trip, or reuse an old hash. If the helper cannot read the bound file, leave the evidence incomplete and keep the decision at `Iterate`/`Stop`; do not claim a passed validator with a guessed hash.
- For `Go` or `Archive`, report the complete evidence binding: all four project path arrays are non-empty, `project_input_hash` matches `state/project.json.input_hash`, validator `stage/exit_code/raw_output/raw_output_path/raw_output_hash/input_hash/run_id` are populated, and `run_id` matches `state/project.json.last_run_id`. A complete receipt must bind the same project, stage, input hash, validator output hash/path, and current gate decision.
- A `draft`, local prototype, replay, internal use, UAT result, estimate, or packaging result never proves production status or business value.
- When evidence is missing or contradictory, keep the project at `Iterate`, `Stop`, or `needs-repair` as appropriate and state the exact reopening condition.
- Do not turn an evaluator score, a test count, or a generated document into a claim about model quality, launch, user value, or revenue.

`draft-full` still produces exactly the 17 stage dossiers `F00` through `F15` with `F06S` between `F06` and `F07`, plus `drafts/manifest.json`; every entry remains `draft` or `pending_assumption`, and none is accepted automatically. A stage mention, filename, or keyword hit alone never proves an artifact exists.

## New material and mixed-route contract

Before interpreting a supplied project, use scripts/normalize_materials.py for local Markdown, JSON, YAML, TXT, CSV, HTML, DOCX, PPTX, XLSX, and PDF files. The command records original locator, media type, SHA-256, extraction status, normalized project path, and document/page location in state/source-manifest.json. HTTP(S), Feishu, Lark, codex:// links and images are recorded as external_unverified or visual_pending; the offline command never fetches, OCRs, or invents content.

The canonical route fields are primary_route, capability_overlays, assurance_profile, and context_tags. route remains a read-compatible alias for primary_route. Overlays are retrieval, generation, agent_actions, graph, training, workbench, multimodal, growth, or voice_realtime. Context tags are complex_tob, document_intelligence, compliance_review, org_approval_chain, async_workflow, and platform_release. When a PRD contains async/定时/自动/通知任务 language or sets `async_workflow`, read `references/async-task-contract.md`, add the conditional F10 `async_task_contract`, and lint the PRD for a declared applicability statement. When `context_tags` contains `platform_release`, read `references/platform-admission-contract.md`; F06S requires conditional `platform_admission_check` and F14 requires `platform_submission_readiness` (whose metadata `input_artifacts` must bind the active Gate 1 artifact). `platform-launch-gate` acts as a Versioned Rule Provider (providing what is currently allowed, evidence basis, verification date, and rule pack versions), while lifecycle decision artifacts are generated by this Skill. When `rule_provider_status` is `dependency_unavailable`, the check item stays `blocked` without guessing platform status from memory. A profile may allow a required artifact to be marked not_applicable only with reason, confirmed_by, confirmation_id, impact, `reopen_when`, and boolean blocking; the receipt still requires human review. A merged artifact must explicitly list each covered stage/type in its metadata. Conditional artifacts are additive and do not remove the core stage contract.

The assurance profile is also a content track, not just a permission switch: `personal-local` adds a single-person delivery checklist on F12 that, via `covered_requirements`, satisfies wbs/raci/milestones/risk_register/test_cases in one artifact (bug_log remains separate), plus channel validation on F14 and a monetization review on F15; `team` profile itself adds no artifacts, but when the `org_approval_chain` context tag is set (the project depends on budget approval or an internal decision chain), F01/F02/F15 additionally require M15's project-approval narrative, budget request, decision chain, and stakeholder update. These additions extend (never remove) the core stage contract, and heavy artifacts may still be marked not_applicable with reason where the profile allows it. Read `references/stage-output-contracts.md` for the track contents and `references/method-org-narrative.md` / `references/overlay-growth.md` for the corresponding methods.

Use draft_full.py --mode skeleton when only the 17-stage empty structure is needed. Use draft_full.py --mode project (the default) to scan existing materials and place source candidates, route candidates, overlays, and profile into each editable dossier. Use migrate_project.py without --apply for a dry-run; --apply creates a snapshot and migration report before changing only project state.
