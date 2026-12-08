# Specialist Skill Evaluation Runbook

## Current evidence status

`iteration-1` for the three specialist skills is intentionally classified as `qualitative_design_review`. The existing outputs and metadata are preserved, but no quantitative pass rate should be reported until an independent grader and benchmark artifacts exist.

Required artifacts for `iteration-2-formal-eval`:

1. Run the same prompt set with the previous skill snapshot and the candidate skill in the same run window.
2. Save complete outputs and `timing.json` for every run. Do not replace a missing timing value with an estimate.
3. Grade each assertion into `<run>/grading.json` with `text`, `passed`, and evidence tied to the output.
4. Aggregate only real run records into `benchmark.json`/`benchmark.md`; include mean, standard deviation, delta, and per-case results.
5. Use each specialist's local `evals/trigger-evals.json` for per-Skill trigger optimization; keep the lifecycle `evals/routing-evals.json` as an owner/mode matrix only. Add at least 20 trigger queries per skill, split 60/40 into development and held-out sets, and repeat each query three times. Near-miss queries must cover lifecycle, data-quality, report-building, `dbs-benchmark`, and prototype routing.
6. For dynamic competitor facts, freeze a source-ledger fixture with URL/document, access date, region, plan, and hash. Do not use live prices as a proxy for routing quality.

The routing matrix uses one `primary_owner` and one `primary_mode`, plus an explicit `supporting_skills` array. A supporting Skill supplies evidence; it is never a second primary owner. The old ambiguous `expected_owner` array is not valid in new cases.

The forward grader binds the routing marker to the same raw response that the user would see. It reports two separate results: `strict_pass` requires every machine field, including `delivery_action`, to match exactly; `semantic_pass` allows a useful visible report or routed response to be assessed separately when only the delivery marker differs. Acceptance uses `strict_pass`; semantic results must never hide a machine-contract failure. A `final_report` is semantically valid only when the response visibly contains a substantive report. For an external owner such as `dbs-benchmark` or `build-report/document`, an exact owner/mode plus a useful routed response is semantically valid even when the marker uses `task_output` rather than the internal `route_elsewhere` label.

The independent forward benchmark lives at `<project_workspace>/specialist-evals/`. It executes the same prompt/model window across `baseline`, frozen `previous`, and sealed `candidate` lanes. Runtime snapshots include operational Skill material but exclude `evals/`, tests, expected answers, and grading files. Use `--case-ids` for a bounded smoke run before the full held-out run; formal evidence still requires the complete held-out set and repeated runs. A case used to repair the Skill or grader is a regression case, not an independent held-out case. The balanced `specialist-evals/benchmark-cases-unseen-v1.json` suite is the next independent candidate set and must be frozen before any model call.

Historical replay eligibility is recorded in `replay-compat-index-*.json`. `replayable` means the required frozen snapshot and matrix hashes are available; `archive_only` preserves evidence but must not be presented as reproducible replay. Classification itself does not launch a model.

Until these artifacts are present, use `qualitative_design_review` or `pending_assumption`, never `Go` or a numeric superiority claim.

## Acceptance gates

- No unresolved P0 contract failure.
- Strict held-out routing accuracy at least 95% overall and 100% on explicit-confirmation and `dbs-benchmark` near-misses; report semantic delivery accuracy separately.
- Every formal assertion has independent evidence; no metadata-only `passed: true`.
- Benchmark denominators, missing runs, timing, and repeated-run variance are visible.
- Human review confirms that the report is usable and that evidence tags are not upgraded by formatting.

真实回放的 Skill 必须使用准备阶段生成的 `_frozen_skill` 只读快照。评测工作区位于项目目录的 `evaluation-workspace/`，不属于日常 Skill 发现根目录；跨机器运行时可用 `AI_LIFECYCLE_EVAL_WORKSPACE` 指定它。runner
不会把全局 Skill 根目录作为可写 `--add-dir` 暴露给模型；每条 with-skill
运行前后校验冻结快照的 hash，快照发生漂移时该 lane 失败并禁止进入评测。v4 evaluator 还从该次运行的
`run-manifest.json` 读取准备时绑定的 Skill/evaluator hash；当前全局安装源或 evaluator 源码变化只作为版本漂移
诊断，不会把已经完成的冻结回放误判为失败。缺少或篡改 run manifest 仍会结构化失败。

回放输入默认执行敏感信息扫描；高置信密钥、Bearer header、邮箱、中国手机号或身份证样式会失败关闭。只有经审查的测试夹具才可通过 `AI_LIFECYCLE_SENSITIVE_INPUT=allow` 明确放行。CLI 日志默认只保存字节数与哈希；`AI_LIFECYCLE_CLI_LOG_CONTENT=full` 会保存原文，仅可用于已确认无敏感信息的受控调试。新运行默认记录 30 天保留策略，过期后的删除仍需人工按明确目录执行。

Validator 和 artifact hash 是确定性证据，不是模型 prose。运行时契约提供 `scripts/hash_file.py <project_dir> <relative_file>` 计算安全的 SHA-256；回放提示要求模型复制该命令的原始 stdout，工具无法读取绑定文件时必须 fail closed 到 `Iterate`/`Stop`。评测器会拒绝格式错误、过期或与文件内容不一致的 hash。
