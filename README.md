# AI Product Manager Skills (`ai-pm-skills`)

一套覆盖 **需求洞察 → 需求细化 → 流程图与高保真原型 → AI 方案选型与 0-1 关卡 → 数据集与离线/线上评测 → 验收、反馈复现与排期** 的 **15-Skill 产品全流程工具集**。

支持 **Claude Code、Codex、Cursor、Trae、Antigravity** 等通用 Agent Skills 客户端一键安装；也可直接将本仓库或具体 `SKILL.md` 的 Raw 链接提供给网页端大模型读取执行。

```text
用户洞察 (product-user-discovery) -> 需求细化 (product-requirements-refine)
  -> 流程图/泳道图 (product-diagram-design) -> 可交互原型 (pm-prototype-studio)
  -> AI 0-1 推进 (ai-product-lifecycle / platform-launch-gate)
  -> 数据与评测 (ai-annotation-and-dataset-qa / ai-evaluation / ai-competitive-analysis)
  -> 验收/反馈/回归/手册/排期 (product-acceptance-test / feedback-reproduce / regression-cases / user-guides / work-planning)
  （统一总控路由：product-workflow）
```

---

## 快速安装（无需登录个人 GitHub）

### 方式一：通用一键安装（推荐，支持 Claude Code / Codex / Cursor 等）

```bash
npx skills add zenoyang-ai/ai-pm-skills
```

### 方式二：脚本一键安装到指定目录（默认不覆盖同名冲突，更新加 `--force`）

```bash
# 自动识别 ~/.claude/skills、~/.codex/skills 或 ~/.agents/skills
curl -fsSL https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/install.sh | bash

# 或指定自定义目录（例如项目内 .agents/skills）
curl -fsSL https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/install.sh | bash -s -- --dest ./.agents/skills
```

### 方式三：离线 / 免命令行安装

直接在 GitHub 页面点击 **`Code -> Download ZIP`** 解压，将 `skills/` 下的 15 个子文件夹放入对应客户端的 `skills` 目录即可。

---

## 15 个 Skill 清单与直达索引（供人查阅 & 供网页端 AI 按需抓取）

> **给网页端 AI 的读取指引**：若你处于无法挂载本地 Skills 目录的网页对话环境，请先阅读总控 [`skills/product-workflow/SKILL.md`](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-workflow/SKILL.md) 判断任务类型，再按需读取下方对应子模块的 `SKILL.md` Raw 链接执行，不要一次性加载全部文件。

### 1. 全局总控与日常产品全流程（10 个）

| Skill | 作用与适用场景 | `SKILL.md` 直达（Raw） |
| :--- | :--- | :--- |
| `product-workflow` | **产品与 AI 产品全局总控台**：不确定调哪个 Skill 时的唯一入口，单点或串联需求、JSON 契约、埋点、ROI 算账、评测排障、原型与验收 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-workflow/SKILL.md) |
| `product-user-discovery` | **用户行为洞察与需求真伪验证**：漏斗异常排查、反诱导访谈准备、判断值不值得做与最小验证方案 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-user-discovery/SKILL.md) |
| `product-requirements-refine` | **需求澄清与细化**：传统与 AI 需求提报/改稿，输出编号变更条款、方案比选、核心规则表与变更记录 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-requirements-refine/SKILL.md) |
| `pm-prototype-studio` | **可交互 HTML 原型工作台**：从 PRD/草图/参考图生成可点击原型，支持截图回归、Figma 整理与墨刀交接 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/pm-prototype-studio/SKILL.md) |
| `product-diagram-design` | **产品图示设计**：Flowchart / Swimlane 泳道图 / 产品能力矩阵，含语义 IR、渲染与视觉质检脚本 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-diagram-design/SKILL.md) |
| `product-acceptance-test` | **功能验收用例与执行报告**：基于确认需求设计可执行验收用例，整理通过/失败/受阻证据（与 AI 评分分离） | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-acceptance-test/SKILL.md) |
| `product-feedback-reproduce` | **反馈去重归类与复现**：群消息/内测反馈去重，整理复现步骤，区分缺陷、体验建议、配置问题与待核实项 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-feedback-reproduce/SKILL.md) |
| `product-regression-cases` | **回归用例库维护**：基于历史 Bug 与修复规则沉淀可复用回归用例，按版本变更圈定回归范围 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-regression-cases/SKILL.md) |
| `product-user-guides` | **岗位操作手册与内测指南**：编写面向业务岗位/内测用户的操作说明与反馈指引 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-user-guides/SKILL.md) |
| `product-work-planning` | **产品多待办排期与分工**：多任务优先级取舍、当日推进深度、临时插单重排与协同分工建议 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/product-work-planning/SKILL.md) |

### 2. AI 产品生命周期、评测与数据质量专项（5 个）

| Skill | 作用与适用场景 | `SKILL.md` 直达（Raw） |
| :--- | :--- | :--- |
| `ai-product-lifecycle` | **AI 产品 0-1 证据门控推进**：跨阶段可行性、MVP 边界、阶段推进与 Go/Rollback 决策关卡 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/ai-product-lifecycle/SKILL.md) |
| `platform-launch-gate` | **平台准入与提审前置门控**：微信小程序 / App Store / Google Play / Web 资质、类目、支付与敏感权限检查 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/platform-launch-gate/SKILL.md) |
| `ai-evaluation` | **AI 模型/Agent/RAG 评测体系**：评测集冻结、评分标准、版本对比、上线质量门槛、Bad Case 分层归因与报告 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/ai-evaluation/SKILL.md) |
| `ai-competitive-analysis` | **AI 竞品实测拆解**：基于真实任务跑测竞品能力边界、交互链路、成本延迟与差异化切口 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/ai-competitive-analysis/SKILL.md) |
| `ai-annotation-and-dataset-qa` | **AI 标注规范与数据集质检**：标签体系、正负例、试标一致性（IAA）、抽检规则与训练/评测/隐藏集隔离 | [Raw](https://raw.githubusercontent.com/zenoyang-ai/ai-pm-skills/main/skills/ai-annotation-and-dataset-qa/SKILL.md) |

---

## 边界说明

本仓库仅包含通用产品方法论、模板与确定性辅助脚本，不包含任何企业私有业务数据、个人简历或密钥凭据。
