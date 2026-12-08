"""泳道图方法论融入的回归保护：blueprint 第六节、M09 泳道分轨、demo/校验器存在性、SKILL.md 路由。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BP = (ROOT / "references" / "method-diagram-blueprint.md").read_text(encoding="utf-8")


def test_blueprint_section6_core_rules():
    for kw in ["建模五步", "最小异常集", "零断头", "状态命名表", "线型三分离",
               "锚点红线", "文本宽度预算", "图例必配", "阶段带"]:
        assert kw in BP, f"blueprint 第六节缺关键词: {kw}"


def test_blueprint_asis_tobe_same_type():
    assert "As-Is 与 To-Be 必须同图型" in BP, "blueprint 第六节缺 As-Is/To-Be 同图型规则"


def test_m09_registry_has_swimlane_track():
    reg = json.loads((ROOT / "references" / "method-registry.json").read_text(encoding="utf-8"))
    m09 = [m for m in reg["methods"] if m["method_id"] == "M09"][0]
    assert any("泳道图绘制" in p for p in m09["procedure"])
    assert any("零断头" in a for a in m09["acceptance_checks"])
    assert any("泳道图_" in e and "状态机" in e for e in m09["example_refs"])


def test_swimlane_demo_and_validators_exist():
    assert (ROOT / "references" / "跨境电商运营Agent_多轮任务状态机泳道图_v4受控调价版.svg").is_file()
    assert (ROOT / "scripts" / "validate_swimlane_svg.py").is_file()
    assert (ROOT / "scripts" / "validate_anchors.py").is_file()


def test_skill_md_routes_swimlane():
    assert "泳道" in (ROOT / "SKILL.md").read_text(encoding="utf-8")