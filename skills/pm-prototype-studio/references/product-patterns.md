# 高频产品 Pattern

V0.1 只提供高频结构提示，不把 Pattern Library 当成实施前置条件：

- Sidebar：产品区、工作区、设置区和当前项状态。
- Dashboard：摘要、趋势、任务、异常与下一步动作。
- Table：列、筛选、排序、批量动作、空/载入/错误状态。
- Detail Drawer：上下文详情、编辑、保存、关闭和失败反馈。
- Modal：标题、解释、主要动作、取消和危险确认。
- Form：字段、校验、缺参、保存中、成功和错误。
- Tabs：当前页、保留状态和跨页导航。
- Search/Filter：输入、无结果、清空和结果计数。
- AI Chat：输入、生成中、证据/引用、停止、重试和失败。
- Agent Run：理解、计划、预览、确认、执行、回执和异常。
- Human Gate：待确认参数、风险提示、确认/拒绝、审计信息。
- Audit Log：时间、操作者、动作、结果、失败原因和可回溯链接。

优先复用 `library` 或 `project_local`。缺失时允许 `local_new`，必须记录 `reason`、使用位置和后续可复用机会。
