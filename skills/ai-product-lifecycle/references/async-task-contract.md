# 异步任务契约

这是一个设计阶段契约，适用于 PRD 中出现异步、定时、自动任务、通知任务或提醒任务的项目。它定义必须冻结的边界，不代表已经接入真实队列、调度器、通知渠道或生产运行证据。

## 适用条件与路由优先级

当项目的 `context_tags` 包含 `async_workflow` 时，F10 必须登记 `async_task_contract`。产品不能因为任务由模型触发、由定时器触发或由人工点击触发，就省略本契约；只要结果不会在同一请求内完成，或会在未来时间自动执行，都按异步任务处理。

必须明确以下优先级，并在冲突时按从上到下执行：

1. 服务端权限、租户和对象范围；
2. 用户显式取消、暂停或撤销；
3. 任务类型与状态机；
4. 幂等键和重复任务策略；
5. 调度时间、时区和通知渠道；
6. 模型生成的解释、文案或建议。

模型不得改变权限、任务状态、调度时间、通知对象或重试策略。

## 最小机器可读字段

```yaml
async_task_contract:
  contract_version: "async-task-contract-v1"
  task_type: "<stable task type>"
  trigger:
    sources: [user_request, schedule, event]
    preconditions: ["<permission and data preconditions>"]
  identity:
    task_id: "server_generated"
    trace_id: "server_generated"
    idempotency_key: "<canonical input + scope + schedule bucket>"
  lifecycle:
    states: [pending, running, succeeded, partial, failed, cancelled, expired]
    terminal_states: [succeeded, partial, failed, cancelled, expired]
  retry:
    max_attempts: "<integer or pending_confirmation>"
    backoff: "<policy or pending_confirmation>"
    retryable_errors: ["<allowlisted error codes>"]
  timeout:
    start_timeout: "<duration or pending_confirmation>"
    execution_timeout: "<duration or pending_confirmation>"
  permission:
    snapshot_at_enqueue: true
    recheck_before_side_effect: true
    cancellation_authority: "<role or server policy>"
  schedule:
    timezone: "<IANA timezone or pending_confirmation>"
    dedupe_window: "<duration or pending_confirmation>"
  notification:
    channels: ["<allowlisted channels>"]
    user_visible_copy: "<pending_confirmation until approved>"
    late_result_policy: "show_as_late_and_never_as_current"
  human_fallback:
    owner_role: "<role>"
    queue_id: "<queue or pending_confirmation>"
    sla: "<duration or pending_confirmation>"
  telemetry:
    required_events: [task_created, task_started, task_finished, task_failed]
    required_fields: [task_id, trace_id, state_version, attempt, error_code, created_at]
```

字段值为 `pending_confirmation` 时，必须同时写出确认责任人、确认记录、影响和重开条件；不得把占位值当作已冻结的调度或 SLA。

## 状态与一致性

每次状态变更必须带 `state_version`、操作者/触发来源、时间、错误码和前一状态。状态更新使用 compare-and-set 或等价的版本条件，重复回调不能把终态重新打开。推荐状态含义如下：

| 状态 | 进入条件 | 允许动作 | 禁止行为 |
| --- | --- | --- | --- |
| `pending` | 已通过权限和参数校验，等待执行 | 取消、查询、按策略启动 | 重复创建同一幂等任务 |
| `running` | 已领取执行权 | 查询、取消、受控重试 | 并发执行同一幂等任务 |
| `succeeded` | 输出完整且经过结果校验 | 查看、通知、归档 | 静默覆盖结果 |
| `partial` | 部分结果可用且缺口已标记 | 查看缺口、人工接管 | 把缺口补成成功 |
| `failed` | 不可重试或重试耗尽 | 查看原因、人工接管、按策略重试 | 无限重试 |
| `cancelled` | 取消得到服务端确认 | 查看取消回执 | 把取消请求当作已取消 |
| `expired` | 超过有效时间窗或数据新鲜度 | 查看过期原因、重新创建任务 | 把旧结果标记为当前结果 |

取消请求、晚到回调和超时必须分别留下事件。晚到结果只能作为历史/迟到结果展示，不能绕过当前状态、权限和数据时间校验。

## 重试、幂等与外部动作

- 只有白名单错误码可以重试；权限拒绝、参数错误、业务拒绝和人工已接管默认不可自动重试。
- 重试必须复用同一个 `idempotency_key`，并记录 attempt、退避时间、触发原因和最终结果。
- 任务契约必须声明是否存在外部副作用。V1 只读项目应将 `external_write: false` 固定为服务端策略，而不是只写在 Prompt 中。
- 如果未来任务包含通知、写回或其他副作用，必须拆成 `preview → confirm → execute → receipt`，并在执行前重新校验权限、对象、版本和幂等键。

## 调度、时区、去重与通知

PRD 必须写清调度器使用的 IANA 时区、夏令时处理、时间窗口、重复事件去重窗口、同一用户/对象的并发上限和通知渠道。通知内容必须区分“任务已创建”“执行中”“部分完成”“失败”“已取消”和“结果过期”，不得用一条成功文案覆盖所有状态。

## 人工接管、监控与发布

失败、超时、权限变化、队列不可用或 SLA 即将超时时，系统应根据路由把任务交给明确的人工角色和队列。必须记录接管负责人、队列、SLA、升级路径、备用流程和关闭条件。监控至少覆盖任务积压、运行时长、重试率、重复率、失败率、过期率、通知失败率和人工接管率，并为每项指标写触发条件、动作、责任人和回执。

异步契约的 UAT 不能只验证最终文本；至少要验证重复提交、并发领取、超时、取消竞态、晚到结果、权限变化、重试耗尽、通知失败、时区边界和人工接管。未完成真实部署、队列和人工回执前，结果只能标为本地重建、沙盒或待验证。
