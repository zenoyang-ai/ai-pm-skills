# Dataset QA Templates

Read this file after selecting `design`, `acceptance`, or `change` when a concrete output template is needed.

---

## Route additions

- **SFT/preference:** prompt/response, preference rationale, policy label, source, and split lineage; never copy Judge calibration or hidden cases into training.
- **RAG:** source authority, chunk boundaries, freshness, access scope, citation support, conflict, and refusal expectation.
- **Agent:** 18 observable fields for reasoning & tool invocation (see schema below); strictly prohibit hidden chain-of-thought as label; missing trace is unknown.
- **Multimodal:** source modality, OCR/ASR confidence, alignment, missing-modality behavior, and correction provenance.

---

## Agent Dataset Standard Schema (18 Observable Fields)

Agent 数据集与标注规范必须将**推理规划数据**与**工具调用执行数据**严格分离，且只标注客观可观察的要素：

```json
{
  "conversation_id": "会话唯一标识",
  "turn_id": "轮次编号 (1-indexed)",
  "intent": "用户显式表达的核心意图",
  "slots": {"key": "value (抽取的槽位键值对)"},
  "slot_source_turn": {"key": "槽位信息来源轮次"},
  "evidence_span": "支撑意图与槽位的原始对话原文片段",
  "unresolved_slots": ["尚未澄清的必填槽位清单"],
  "next_action": "clarify | call_tool | direct_reply | human_handoff",
  "expected_tool": "预期调用的工具名称",
  "actual_tool": "模型实际调用的工具名称",
  "expected_args": {"arg": "预期参数"},
  "actual_args": {"arg": "实际传入参数"},
  "permission": "调用所需权限与校验结果 (granted | denied | elevation_required)",
  "confirmation": "是否需要且是否已获得用户显式确认 (required_and_confirmed | not_required | missing_confirmation)",
  "actual_result": "工具返回的真实执行结果或错误码",
  "side_effect_receipt": "外部副作用回执与幂等流水号",
  "final_state": "success | failure | rollback | partial",
  "negative_case_type": "none | unauthorized_call | fabricated_args | slot_hallucination | repeated_side_effect"
}
```

> [!IMPORTANT]
> **标注红线与切分原则**：
> 1. **严禁标注隐藏思维链**：严禁把未在交互中公开可观察的隐藏思考过程（Hidden CoT）作为真值标注目标，所有标注必须基于客观意图、槽位、工具参数与真实执行回执。
> 2. **切分比例非绝对化**：课程中提到的 8:2 或 9:1 数据集切分仅为启发式经验参考，严禁固化为强制规则；切分比例应依据任务复杂度、长尾覆盖与风险分层由项目工程团队决定。

---

## `design`

Purpose/unit; schema and label definitions; boundary examples and abstain rules; evidence/provenance; split manifest and leakage controls; trial-labeling and IAA plan; QC sampling and escalation.

---

## `acceptance`

Batch/version/scope; planned/executed/complete/missing/quarantined counts; risk-sliced IAA/confusion/disagreement; missing-evidence ledger; adjudication/re-labeling; Hold/Accept/Iterate decision; owner and repair condition.

---

## `change`

Triggering incident / policy change / drift analysis; impact surface across pipelines and downstream systems; deprecation vs overwrite decision; migration / re-labeling protocol; shadow validation; rollout and rollback gates.
