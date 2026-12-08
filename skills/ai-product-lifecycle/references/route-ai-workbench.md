# AI 工作台专项路由

## 何时适用

当项目本身是多步骤 AI 工作台、编排器、评测台、Artifact/StepRun 管理器或带人工门禁的运行控制面时，选择 `ai_workbench`。不要把它当作所有 AI 产品的默认架构。

## 核心对象

F09-F12 必须显式区分：

- `Artifact`：用户可见、可版本化、可导出、带证据和状态的产物。
- `StepRun`：一次步骤运行，记录输入快照、Prompt/模型/工具版本、输出、错误和耗时。
- `Coordinator`：负责依赖、顺序、重试、中断、人工确认和下游失效的编排器。
- `Human Gate`：用户或责任人明确确认的状态迁移，不由模型自行通过。
- `Export`：可分享内容与内部调试/隐私数据分离，导出前做脱敏和范围检查。

机器门禁对应的专项产物是 F09 `artifact_contract`、F10 `step_run_contract`、F13 `replay_protocol` 和 F14 `export_redaction_audit`。

## F08/F13 回放协议

固定输入、阶段、依赖、模型配置、路由版本和 Fake/Live 模式，保存可重放 fixture。Replay 证明协议、渲染、状态机或已录制结果的可复现性；它不证明实时模型质量。评测须分别检查步骤成功、依赖正确、人工门禁、失败闭环、导出边界和隐私泄漏。

## F14 运行边界

明确 `fake_offline`、`replay_only`、`live_blocked`、`live_unverified` 和 `production_verified`。Live 被鉴权、路由、凭证、环境或模型配置阻断时，保持阻断并记录错误码；不能用本地 Fake 或静态导出掩盖。Production verified 仍需独立的业务指标归因。

## 禁止误判

- 有 Artifact/StepRun 数据结构不等于有实时 Agent 服务。
- 有页面回放不等于有真实用户或生产流量。
- 一次回放通过不等于所有下游产物仍有效；上游版本变化必须让下游变为 `stale`。
- 导出成功不等于数据已获准公开分享。
