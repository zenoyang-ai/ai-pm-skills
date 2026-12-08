# 资质与备案 DAG Schema (Qualification Pipeline Schema)

本文件定义平台准入前置依赖 DAG 的节点类型、依赖边类型和生成规则。**不在文档中硬编码具体链路或天数**——实际的 prerequisite DAG 由当前 rule pack 中的规则动态生成；政策变化只需更新 rule pack，不需要修改本文件。

---

## 节点类型 (Node Types)

| 节点类型 | 说明 | source |
|---|---|---|
| `entity_qualification` | 主体资质准备（个人身份证 / 个体工商户营业执照 / 企业执照） | rule pack admission scope |
| `domain_service` | 域名购买与实名认证、云服务部署、SSL 证书配置 | 视项目技术方案而定 |
| `filing` | 备案（小程序备案、ICP 备案等），具体前置条件和流程以 rule pack submission_process scope 为准 | rule pack submission_process scope |
| `category_declaration` | 服务类目选择与行业资质提交 | rule pack category scope |
| `permission_declaration` | 敏感接口权限申报 | rule pack permission scope |
| `submission` | 代码提审与正式发布 | rule pack submission_process scope |

---

## 依赖边类型 (Edge Types)

| 边类型 | 说明 |
|---|---|
| `required` | 必须完成 A 才能开始 B（硬性前置） |
| `conditional` | 在特定条件下 A 是 B 的前置（具体条件由 rule pack 中声明的前置关系决定） |
| `recommended` | 推荐先完成 A 再进行 B（不阻断，但影响成功率） |

---

## 如何从 Rule Pack 生成 DAG

1. 读取 `wechat-miniprogram.md` 中当前所有规则；
2. 按 `scope` 分组，将规则映射到对应节点类型（`admission` → `entity_qualification`，`submission_process` → `filing`/`submission` 等）；
3. 检查各规则 statement 中的前置条件描述，生成依赖边（例如：WMP-PRC-001 的 statement 明确"备案完成方可进入版本发布流程"，生成 `filing → submission (required)`）；
4. 未在规则中声明前置关系的节点对之间不添加依赖边；
5. 生成的 DAG 供主 Skill F06S Gate 执行时参考，不在本文件中固化。

---

## 注意事项

- **政策变化时**：更新 `wechat-miniprogram.md` 中的规则即可，DAG 会随下次 Gate 执行重新生成；
- **天数不冻结**：审批周期以主管机关与平台当前时效为准，不在 DAG 中硬编码自然日；
- **主体类型差异**：不同主体类型的节点集可能不同，具体由 rule pack admission scope 中的规则决定。
