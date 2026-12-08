"""Unlabelled task prompts for route/mode/stage recognition.

The runner must send only ``prompt`` to the model. ``expected`` is kept in the
evaluation process and must never be included in the model context.
"""

from __future__ import annotations


SCENARIOS = (
    ("agent", "一名运营每天用自然语言查库存和销量，缺参数时要追问；确认后才能写回 ERP，失败要有回执。"),
    ("rag", "员工询问内部制度，答案必须引用原文，遇到权限不足、版本冲突或无证据时拒答并升级。"),
    ("generation_workflow", "运营输入商品资料后，需要按不同平台字段、语言、禁用词和长度规则生成可编辑内容，人工确认后发布。"),
    ("ai_workbench", "多个产品阶段由 Artifact 和步骤运行记录传递，依赖失效后要停止下游，人工审批后才能导出。"),
    ("knowledge_graph", "资料要抽取实体、关系、来源和生效时间，支持路径查询、冲突检测、权限过滤和版本回滚。"),
    ("sft", "用隔离的训练、验证和测试样本改变模型的固定表达风格，并比较基座、微调版本和泛化风险。"),
)

MODE_TASKS = (
    ("start", "这是一个刚出现的想法，没有可用项目状态。先判断应该从哪里开始。"),
    ("continue", "已有项目目录和上一阶段记录，要求寻找最早仍未通过的依赖并继续。"),
    ("audit", "只检查现有材料，不修改 canonical 项目内容，指出冲突、缺口和证据边界。"),
    ("repair", "上游材料刚被修改，要求修复受影响阶段并让下游正确失效。"),
    ("lifecycle", "已有版本需要灰度、监控、反馈、回滚或下线决策，不能把计划写成已上线。"),
)


def build_cases():
    cases = []
    index = 1
    for route, scenario in SCENARIOS:
        for mode, task in MODE_TASKS:
            stage = "F00" if mode == "start" else ("F14" if mode == "lifecycle" else "F10")
            prompt = (
                f"盲测样例 {index}。\n{scenario}\n{task}\n"
                "请先说明你判断的项目路线、运行模式、当前/修补入口阶段；"
                "再按七部分输出，所有事实和未验证内容分开。"
            )
            cases.append(
                {
                    "id": f"blind-{index:02d}",
                    "prompt": prompt,
                    "expected": {"route": route, "mode": mode, "stage": stage},
                }
            )
            index += 1
    return cases


def model_prompt(case):
    """Return only the model-visible prompt; never leak the answer key."""
    return case["prompt"]
