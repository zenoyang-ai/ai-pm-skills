#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_unseen.py — 造 5 个 Unseen 泛化用例（证明 Skill 不只会画跨境电商）。

U01 内容审核   flowchart  单主脊柱 + 异常外围（调用审核API + 接口超时降级）
U02 RAG 入库  flowchart  格式校验 + 分块回切循环 + 向量化服务失败出口
U03 退款回滚   flowchart  支付异常 -> 退款 -> 失败回滚到原交易状态（rollback 命名）
U04 Tool Calling swimlane Agent/Tool/External 三泳道，跨泳道 handoff + 调用失败走廊
U05 采购      flowchart  预算校验 + 比价规则集(rule_group) + 豁免/关闭异常支路

每个用例产出 assets/unseen/<id>/<id>.svg + .png + .ir.yaml，并全部通过自动 QA；
发布级 IR 还应声明 relation_traceability: required 并通过 Relation QA。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)
import svgkit as S

UNSEEN = os.path.join(SCRIPTS, 'assets', 'unseen')
C = S.C


def write(d, outdir, name):
    """只写 SVG。PNG 渲染统一由各 build 末尾 render_from_ir 从 IR 派生（surface 唯一真源）。"""
    os.makedirs(outdir, exist_ok=True)
    svg = os.path.join(outdir, name + '.svg')
    d.write(svg)
    print('unseen svg written:', svg)


# ---------------------------------------------------------------------------
# U01 内容审核 — flowchart
# ---------------------------------------------------------------------------
def build_u01():
    out = os.path.join(UNSEEN, 'u01_moderation')
    d = S.Diagram()
    a1 = S.Node(640, 50, 120, 38, 'start')
    d.add_node(a1, S.capsule_shape(a1, 'startend'), 'a1', 'start',
               S.node_texts(a1, '内容发布请求'))
    b1 = S.Node(590, 120, 220, 54)
    d.add_node(b1, S.rect_shape(b1, 'primary'), 'b1', 'task',
               S.node_texts(b1, '调用审核API初筛', '规则+模型并联'))
    c1 = S.Node(640, 210, 120, 80, 'decision')
    d.add_node(c1, S.diamond_shape(c1), 'c1', 'decision',
               S.node_texts(c1, '命中风险?'))
    d1 = S.Node(590, 330, 220, 54)
    d.add_node(d1, S.rect_shape(d1, 'primary'), 'd1', 'task',
               S.node_texts(d1, '发布上架'))
    d1e = S.Node(625, 420, 150, 38, 'end')
    d.add_node(d1e, S.capsule_shape(d1e, 'startend'), 'd1e', 'end',
               S.node_texts(d1e, '已发布'))
    # left corridor
    d2 = S.Node(350, 330, 220, 54)
    d.add_node(d2, S.rect_shape(d2, 'exception'), 'd2', 'task',
               S.node_texts(d2, '转人工复核', '高风险内容'))
    d2e = S.Node(385, 420, 150, 38, 'end')
    d.add_node(d2e, S.capsule_shape(d2e, 'exception'), 'd2e', 'end',
               S.node_texts(d2e, '拦截/下架'))
    f1 = S.Node(110, 120, 230, 54)
    d.add_node(f1, S.rect_shape(f1, 'exception'), 'f1', 'task',
               S.node_texts(f1, '接口超时·降级', '重试并告警'))
    f1e = S.Node(140, 200, 170, 38, 'end')     # cx225 与 f1 对齐 → f1.bottom 直下
    d.add_node(f1e, S.capsule_shape(f1e, 'exception'), 'f1e', 'end',
               S.node_texts(f1e, '转人工兜底'))
    d.height = 500

    d.add_edge(S.ortho(a1.bottom, b1.top), 'control')
    d.add_edge(S.ortho(b1.bottom, c1.top), 'control')
    d.add_edge(S.ortho(c1.bottom, d1.top), 'control', label='否(放行)',
               label_pos=(c1.cx, (c1.bottom[1] + d1.top[1]) / 2))
    d.add_edge(S.ortho(d1.bottom, d1e.top), 'control')
    d.add_edge(S.ortho(c1.left, d2.left, via=[(250, c1.cy), (250, d2.cy)]),
               'exception', label='是(拦截)', label_pos=(250, c1.cy))
    d.add_edge(S.ortho(d2.bottom, d2e.top), 'exception')
    d.add_edge(S.ortho(b1.left, f1.right), 'exception', label='接口超时')
    d.add_edge(S.ortho(f1.bottom, f1e.top), 'exception')

    write(d, out, 'u01_moderation')

    ir = {
        'diagram': {'purpose': '内容发布前自动审核：规则+模型初筛，命中转人工，接口超时降级',
                    'audience': '产品/审核策略', 'target_surface': 'proposal',
                    'type': 'flowchart', 'detail_level': 'detail',
                    'notation_mode': 'editorial_product'},
        'nodes': [
            {'id': 'a1', 'type': 'start', 'title': '内容发布请求', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'b1', 'type': 'task', 'title': '调用审核API初筛', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'c1', 'type': 'decision', 'title': '命中风险?', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'd1', 'type': 'task', 'title': '发布上架', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'd1e', 'type': 'end', 'title': '已发布', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'd2', 'type': 'task', 'title': '转人工复核', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'd2e', 'type': 'end', 'title': '拦截/下架', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'f1', 'type': 'task', 'title': '接口超时·降级', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'f1e', 'type': 'end', 'title': '转人工兜底', 'importance': 'secondary', 'path_role': 'exception'},
        ],
        'edges': [
            {'from': 'a1', 'to': 'b1', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'b1', 'to': 'c1', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'c1', 'to': 'd1', 'type': 'control', 'label': '否(放行)', 'handoff': False},
            {'from': 'd1', 'to': 'd1e', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'c1', 'to': 'd2', 'type': 'exception', 'label': '是(拦截)', 'handoff': True},
            {'from': 'd2', 'to': 'd2e', 'type': 'exception', 'label': '', 'handoff': False},
            {'from': 'b1', 'to': 'f1', 'type': 'exception', 'label': '接口超时', 'handoff': False},
            {'from': 'f1', 'to': 'f1e', 'type': 'exception', 'label': '', 'handoff': False},
        ],
    }
    with open(os.path.join(out, 'u01.ir.yaml'), 'w', encoding='utf-8') as f:
        import yaml
        yaml.safe_dump(ir, f, allow_unicode=True, sort_keys=False)
    S.render_from_ir(os.path.join(out, 'u01_moderation.svg'),
                     os.path.join(out, 'u01_moderation.png'), os.path.join(out, 'u01.ir.yaml'))


# ---------------------------------------------------------------------------
# U02 RAG 入库 — flowchart
# ---------------------------------------------------------------------------
def build_u02():
    out = os.path.join(UNSEEN, 'u02_ingest')
    d = S.Diagram()
    a1 = S.Node(625, 50, 150, 38, 'start')
    d.add_node(a1, S.capsule_shape(a1, 'startend'), 'a1', 'start',
               S.node_texts(a1, '接收待入库文档'))
    a2 = S.Node(630, 130, 140, 80, 'decision')
    d.add_node(a2, S.diamond_shape(a2), 'a2', 'decision',
               S.node_texts(a2, '格式与权限校验?'))
    b1 = S.Node(590, 250, 220, 54)
    d.add_node(b1, S.rect_shape(b1, 'primary'), 'b1', 'task',
               S.node_texts(b1, '解析与清洗', '去水印/空段'))
    b2 = S.Node(590, 345, 220, 54)
    d.add_node(b2, S.rect_shape(b2, 'primary'), 'b2', 'task',
               S.node_texts(b2, '分块切分 chunking', '固定窗口+重叠'))
    b3 = S.Node(630, 440, 140, 80, 'decision')
    d.add_node(b3, S.diamond_shape(b3), 'b3', 'decision',
               S.node_texts(b3, '块质量达标?'))
    b4 = S.Node(590, 560, 220, 54)
    d.add_node(b4, S.rect_shape(b4, 'primary'), 'b4', 'task',
               S.node_texts(b4, '调用向量化服务', 'Embedding 批量'))
    b5 = S.Node(590, 655, 220, 54)
    d.add_node(b5, S.rect_shape(b5, 'primary'), 'b5', 'task',
               S.node_texts(b5, '写入向量库'))
    b6 = S.Node(630, 750, 140, 38, 'end')
    d.add_node(b6, S.capsule_shape(b6, 'startend'), 'b6', 'end',
               S.node_texts(b6, '入库完成'))
    aexc = S.Node(120, 196, 230, 54)           # top=196 > a2.cy170  → 从 a2.left 的 y170 走廊上方绕过后垂直落入 top
    d.add_node(aexc, S.rect_shape(aexc, 'exception'), 'aexc', 'task',
               S.node_texts(aexc, '格式不支持·拒收'))
    aexce = S.Node(135, 292, 200, 38, 'end')   # cx235 与 aexc 对齐 → aexc.bottom 直下
    d.add_node(aexce, S.capsule_shape(aexce, 'exception'), 'aexce', 'end',
               S.node_texts(aexce, '拒收归档'))
    f1 = S.Node(150, 560, 220, 54)
    d.add_node(f1, S.rect_shape(f1, 'exception'), 'f1', 'task',
               S.node_texts(f1, '服务失败·重试已尽'))
    f1e = S.Node(165, 655, 190, 38, 'end')
    d.add_node(f1e, S.capsule_shape(f1e, 'exception'), 'f1e', 'end',
               S.node_texts(f1e, '失败归档'))
    d.height = 820

    d.add_edge(S.ortho(a1.bottom, a2.top), 'control')
    d.add_edge(S.ortho(a2.bottom, b1.top), 'control', label='是')
    d.add_edge(S.ortho(b1.bottom, b2.top), 'control')
    d.add_edge(S.ortho(b2.bottom, b3.top), 'control')
    d.add_edge(S.ortho(b3.bottom, b4.top), 'control', label='是')
    d.add_edge(S.ortho(b4.bottom, b5.top), 'control')
    d.add_edge(S.ortho(b5.bottom, b6.top), 'control')
    d.add_edge(S.ortho(b3.right, b2.right, via=[(b3.x + b3.w + 40, b3.cy)]),
               'control', label='否(重新切分)',
               label_pos=(b3.x + b3.w + 40, b3.cy - 16))
    d.add_edge(S.ortho(a2.left, aexc.top), 'exception', label='否(格式不支持)')
    d.add_edge(S.ortho(aexc.bottom, aexce.top), 'exception')
    d.add_edge(S.ortho(b4.left, f1.right), 'exception', label='服务失败')
    d.add_edge(S.ortho(f1.bottom, f1e.top), 'exception')

    write(d, out, 'u02_ingest')
    ir = {
        'diagram': {'purpose': '文档 RAG 入库流水线：格式校验、分块、向量化、入库',
                    'audience': '工程/数据团队', 'target_surface': 'proposal',
                    'type': 'flowchart', 'detail_level': 'detail',
                    'notation_mode': 'editorial_product'},
        'nodes': [
            {'id': 'a1', 'type': 'start', 'title': '接收待入库文档', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a2', 'type': 'decision', 'title': '格式与权限校验?', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'b1', 'type': 'task', 'title': '解析与清洗', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'b2', 'type': 'task', 'title': '分块切分 chunking', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'b3', 'type': 'decision', 'title': '块质量达标?', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'b4', 'type': 'task', 'title': '调用向量化服务', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'b5', 'type': 'task', 'title': '写入向量库', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'b6', 'type': 'end', 'title': '入库完成', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'aexc', 'type': 'task', 'title': '格式不支持·拒收', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'aexce', 'type': 'end', 'title': '拒收归档', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'f1', 'type': 'task', 'title': '服务失败·重试已尽', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'f1e', 'type': 'end', 'title': '失败归档', 'importance': 'secondary', 'path_role': 'exception'},
        ],
        'edges': [
            {'from': 'a1', 'to': 'a2', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'a2', 'to': 'b1', 'type': 'control', 'label': '是', 'handoff': False},
            {'from': 'b1', 'to': 'b2', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'b2', 'to': 'b3', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'b3', 'to': 'b4', 'type': 'control', 'label': '是', 'handoff': False},
            {'from': 'b3', 'to': 'b2', 'type': 'control', 'label': '否(重新切分)', 'handoff': False},
            {'from': 'b4', 'to': 'b5', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'b5', 'to': 'b6', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'a2', 'to': 'aexc', 'type': 'exception', 'label': '否(格式不支持)', 'handoff': False},
            {'from': 'aexc', 'to': 'aexce', 'type': 'exception', 'label': '', 'handoff': False},
            {'from': 'b4', 'to': 'f1', 'type': 'exception', 'label': '服务失败', 'handoff': False},
            {'from': 'f1', 'to': 'f1e', 'type': 'exception', 'label': '', 'handoff': False},
        ],
    }
    with open(os.path.join(out, 'u02.ir.yaml'), 'w', encoding='utf-8') as f:
        import yaml
        yaml.safe_dump(ir, f, allow_unicode=True, sort_keys=False)
    S.render_from_ir(os.path.join(out, 'u02_ingest.svg'),
                     os.path.join(out, 'u02_ingest.png'), os.path.join(out, 'u02.ir.yaml'))


# ---------------------------------------------------------------------------
# U03 退款回滚 — flowchart
# ---------------------------------------------------------------------------
def build_u03():
    out = os.path.join(UNSEEN, 'u03_refund')
    d = S.Diagram()
    a1 = S.Node(625, 50, 150, 38, 'start')
    d.add_node(a1, S.capsule_shape(a1, 'startend'), 'a1', 'start',
               S.node_texts(a1, '支付成功'))
    a2 = S.Node(590, 130, 220, 54)
    d.add_node(a2, S.rect_shape(a2, 'primary'), 'a2', 'task',
               S.node_texts(a2, '对账与风控核查'))
    a3 = S.Node(630, 230, 140, 80, 'decision')
    d.add_node(a3, S.diamond_shape(a3), 'a3', 'decision',
               S.node_texts(a3, '发现异常?'))
    a4 = S.Node(630, 355, 140, 38, 'end')
    d.add_node(a4, S.capsule_shape(a4, 'startend'), 'a4', 'end',
               S.node_texts(a4, '订单正常完成'))
    b1 = S.Node(860, 243, 240, 54)        # cx980 cy270 与 a3/b2 对齐 → a3.right 直连 + b1.bottom 直下
    d.add_node(b1, S.rect_shape(b1, 'exception'), 'b1', 'task',
               S.node_texts(b1, '冻结资金并发起退款'))
    b2 = S.Node(890, 330, 180, 80, 'decision')   # cx980
    d.add_node(b2, S.diamond_shape(b2), 'b2', 'decision',
               S.node_texts(b2, '退款执行结果?'))
    e2 = S.Node(905, 520, 150, 38, 'end')        # cx980 与 b2 对齐 → b2.bottom 直下
    d.add_node(e2, S.capsule_shape(e2, 'startend'), 'e2', 'end',
               S.node_texts(e2, '客户已退款'))
    d1 = S.Node(700, 470, 210, 54)
    d.add_node(d1, S.rect_shape(d1, 'exception'), 'd1', 'task',
               S.node_texts(d1, '回滚到原交易状态'))
    e3 = S.Node(700, 560, 210, 38, 'end')
    d.add_node(e3, S.capsule_shape(e3, 'exception'), 'e3', 'end',
               S.node_texts(e3, '已回滚至原状'))
    d.height = 640

    d.add_edge(S.ortho(a1.bottom, a2.top), 'control')
    d.add_edge(S.ortho(a2.bottom, a3.top), 'control')
    d.add_edge(S.ortho(a3.bottom, a4.top), 'control', label='否')
    d.add_edge(S.ortho(a3.right, b1.left), 'exception', label='是(异常)')
    d.add_edge(S.ortho(b1.bottom, b2.top), 'exception')
    d.add_edge(S.ortho(b2.bottom, e2.top), 'exception', label='成功')
    d.add_edge(S.ortho(b2.left, d1.top), 'exception', label='失败')
    d.add_edge(S.ortho(d1.bottom, e3.top), 'exception', label='回滚完成')
    write(d, out, 'u03_refund')
    ir = {
        'diagram': {'purpose': '支付异常处置：退款或回滚到原交易状态',
                    'audience': '资金/风控', 'target_surface': 'proposal',
                    'type': 'flowchart', 'detail_level': 'detail',
                    'notation_mode': 'editorial_product'},
        'nodes': [
            {'id': 'a1', 'type': 'start', 'title': '支付成功', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a2', 'type': 'task', 'title': '对账与风控核查', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a3', 'type': 'decision', 'title': '发现异常?', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a4', 'type': 'end', 'title': '订单正常完成', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'b1', 'type': 'task', 'title': '冻结资金并发起退款', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'b2', 'type': 'decision', 'title': '退款执行结果?', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'e2', 'type': 'end', 'title': '客户已退款', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'd1', 'type': 'task', 'title': '回滚到原交易状态', 'importance': 'secondary', 'path_role': 'rollback'},
            {'id': 'e3', 'type': 'end', 'title': '已回滚至原状', 'importance': 'secondary', 'path_role': 'rollback'},
        ],
        'edges': [
            {'from': 'a1', 'to': 'a2', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'a2', 'to': 'a3', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'a3', 'to': 'a4', 'type': 'control', 'label': '否', 'handoff': False},
            {'from': 'a3', 'to': 'b1', 'type': 'exception', 'label': '是(异常)', 'handoff': False},
            {'from': 'b1', 'to': 'b2', 'type': 'exception', 'label': '', 'handoff': False},
            {'from': 'b2', 'to': 'e2', 'type': 'exception', 'label': '成功', 'handoff': False},
            {'from': 'b2', 'to': 'd1', 'type': 'exception', 'label': '失败', 'handoff': False},
            {'from': 'd1', 'to': 'e3', 'type': 'exception', 'label': '回滚完成', 'handoff': False},
        ],
    }
    with open(os.path.join(out, 'u03.ir.yaml'), 'w', encoding='utf-8') as f:
        import yaml
        yaml.safe_dump(ir, f, allow_unicode=True, sort_keys=False)
    S.render_from_ir(os.path.join(out, 'u03_refund.svg'),
                     os.path.join(out, 'u03_refund.png'), os.path.join(out, 'u03.ir.yaml'))


# ---------------------------------------------------------------------------
# U04 Tool Calling — swimlane
# ---------------------------------------------------------------------------
# RC3 P0-2 / P0-1：横向 handoff 用 route_between 自动 facing 口 + 两节点 center-y 对齐
# → 单水平直线（a2→t1, t1→exc1）；灰色返回走底部独立轨道，红色异常走中部独立轨道；
# 泳道统一 add_swimlane（完整 panel 边框 + Header + 分隔线），节点距 Lane 内边 ≥24px。
def build_u04():
    out = os.path.join(UNSEEN, 'u04_tools')
    d = S.Diagram()
    TOP = 96
    LANE_H = 544                       # lane 底 y=640，包住 a_end(598) + 底部走廊
    lane_ws = [20, 640]
    LANE_W = [600, 740]
    lane_ids = ['agent', 'tool']
    lanes = [
        ('agent', 'Agent', '意图解析 · 汇总回复', C['blue_bg']),
        ('tool', '工具执行层', '并行调用 · 失败重试', C['green_bg']),
    ]
    for lid, name, sub, col in lanes:
        i = lane_ids.index(lid)
        d.add_swimlane(lane_ws[i], TOP, LANE_W[i], LANE_H, name, sub, col, lid)

    # ---- agent 泳道（x20..620）主脊柱，cy 对齐便于横向 handoff ----
    a1 = S.Node(180, TOP + 62, 240, 54)          # x180..420  y158..212  cy185
    d.add_node(a1, S.rect_shape(a1, 'primary'), 'a1', 'task',
               S.node_texts(a1, '解析意图·拟定工具序列'))
    a2 = S.Node(220, TOP + 184, 160, 80, 'decision')   # x220..400 y280..360 cy320
    d.add_node(a2, S.diamond_shape(a2), 'a2', 'decision',
               S.node_texts(a2, '需调用工具?'))
    a4 = S.Node(180, TOP + 374, 240, 54)        # x180..420  y470..524  cy497
    d.add_node(a4, S.rect_shape(a4, 'primary'), 'a4', 'task',
               S.node_texts(a4, '生成并回复用户'))
    a_end = S.Node(220, TOP + 444, 160, 38, 'end')   # x220..380 y540..578 cy559
    d.add_node(a_end, S.capsule_shape(a_end, 'startend'), 'a_end', 'end',
               S.node_texts(a_end, '回复完成'))
    e_exc = S.Node(456, TOP + 382, 140, 38, 'end')   # x456..596 y478..516 cy497（右内边距恰 24）
    d.add_node(e_exc, S.capsule_shape(e_exc, 'exception'), 'e_exc', 'end',
               S.node_texts(e_exc, '转人工接管'))

    # ---- tool 泳道（x640..1380），cy320 与 a2 对齐 → t1.left 对面相向直连 ----
    t1 = S.Node(760, TOP + 197, 240, 54)        # x760..1000 y293..347 cy320
    d.add_node(t1, S.rect_shape(t1, 'primary'), 't1', 'task',
               S.node_texts(t1, '并行调用工具/API', '含超时与限流'))
    exc1 = S.Node(1080, TOP + 197, 220, 54)     # x1080..1300 cy320
    d.add_node(exc1, S.rect_shape(exc1, 'exception'), 'exc1', 'task',
               S.node_texts(exc1, '重试后仍失败'))

    d.height = TOP + LANE_H + 40          # 680：lane 底 640 + 底部安全边

    # ---- edges（route_between 自动 facing 口；横向配对 cy 已对齐 → 单水平直线）----
    d.add_edge(S.route_between(a1, a2), 'control', rid='u04_a1_a2', frm='a1', to='a2',
               path_role='happy_path')  # 脊柱直下
    d.add_edge(S.route_between(a2, a4), 'control', label='否(自答)',
               label_pos=(a2.cx, (a2.bottom[1] + a4.top[1]) / 2),
               rid='u04_a2_a4', frm='a2', to='a4', path_role='happy_path')
    d.add_edge(S.route_between(a2, t1), 'control', label='是(调用工具)',
               label_pos=((a2.right[0] + t1.left[0]) / 2, a2.cy - 14),
               rid='u04_a2_t1', frm='a2', to='t1', path_role='happy_path')
    # 返回结果：底部独立轨道 y=600（远离红色异常 y=430），走外围，从 a4.left 进
    d.add_edge(S.route_between(t1, a4, via=[(880, 600), (100, 600), (100, 497)],
                               source_port='bottom', target_port='left'),
               'data', label='返回结果', label_pos=(520, 600),
               rid='u04_t1_a4', frm='t1', to='a4', path_role='feedback')
    d.add_edge(S.route_between(a4, a_end), 'control', rid='u04_a4_a_end', frm='a4', to='a_end',
               path_role='happy_path')
    d.add_edge(S.route_between(t1, exc1), 'exception', label='调用失败',
               label_pos=((t1.right[0] + exc1.left[0]) / 2, t1.cy - 14),
               rid='u04_t1_exc1', frm='t1', to='exc1', path_role='exception')
    # 重试已尽：中部异常轨道 y=430，绕开工具节点从 e_exc.left 进入（stub 26 ≥24）
    d.add_edge(S.route_between(exc1, e_exc, via=[(1190, 430), (430, 430), (430, 497)],
                               source_port='bottom', target_port='left'),
               'exception', label='重试已尽', label_pos=(700, 430),
               rid='u04_exc1_e_exc', frm='exc1', to='e_exc', path_role='exception')
    write(d, out, 'u04_tools')
    ir = {
        'diagram': {'purpose': 'Agent 根据意图调用外部工具并在失败时降级转人工',
                    'audience': '工程/Agent 平台', 'target_surface': 'proposal',
                    'type': 'swimlane', 'detail_level': 'detail',
                    'notation_mode': 'editorial_product',
                    'relation_traceability': 'required'},
        'lanes': [{'id': 'agent', 'owner': 'Agent'},
                  {'id': 'tool', 'owner': '工具执行层'}],
        'nodes': [
            {'id': 'a1', 'lane': 'agent', 'type': 'task', 'title': '解析意图·拟定工具序列', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a2', 'lane': 'agent', 'type': 'decision', 'title': '需调用工具?', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 't1', 'lane': 'tool', 'type': 'task', 'title': '并行调用工具/API', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a4', 'lane': 'agent', 'type': 'task', 'title': '生成并回复用户', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a_end', 'lane': 'agent', 'type': 'end', 'title': '回复完成', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'exc1', 'lane': 'tool', 'type': 'task', 'title': '重试后仍失败', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'e_exc', 'lane': 'agent', 'type': 'end', 'title': '转人工接管', 'importance': 'secondary', 'path_role': 'exception'},
        ],
        'edges': [
            {'id': 'u04_a1_a2', 'from': 'a1', 'to': 'a2', 'type': 'control', 'label': '', 'handoff': False, 'path_role': 'happy_path'},
            {'id': 'u04_a2_a4', 'from': 'a2', 'to': 'a4', 'type': 'control', 'label': '否(自答)', 'handoff': False, 'path_role': 'happy_path'},
            {'id': 'u04_a2_t1', 'from': 'a2', 'to': 't1', 'type': 'control', 'label': '是(调用工具)', 'handoff': True, 'path_role': 'happy_path'},
            {'id': 'u04_t1_a4', 'from': 't1', 'to': 'a4', 'type': 'data', 'label': '返回结果', 'handoff': False, 'path_role': 'feedback'},
            {'id': 'u04_a4_a_end', 'from': 'a4', 'to': 'a_end', 'type': 'control', 'label': '', 'handoff': False, 'path_role': 'happy_path'},
            {'id': 'u04_t1_exc1', 'from': 't1', 'to': 'exc1', 'type': 'exception', 'label': '调用失败', 'handoff': False, 'path_role': 'exception'},
            {'id': 'u04_exc1_e_exc', 'from': 'exc1', 'to': 'e_exc', 'type': 'exception', 'label': '重试已尽', 'handoff': True, 'path_role': 'exception'},
        ],
    }
    with open(os.path.join(out, 'u04.ir.yaml'), 'w', encoding='utf-8') as f:
        import yaml
        yaml.safe_dump(ir, f, allow_unicode=True, sort_keys=False)
    S.render_from_ir(os.path.join(out, 'u04_tools.svg'),
                     os.path.join(out, 'u04_tools.png'), os.path.join(out, 'u04.ir.yaml'))


# ---------------------------------------------------------------------------
# U05 采购 — flowchart + rule_group
# ---------------------------------------------------------------------------
def build_u05():
    out = os.path.join(UNSEEN, 'u05_procure')
    d = S.Diagram()
    a1 = S.Node(625, 50, 150, 38, 'start')
    d.add_node(a1, S.capsule_shape(a1, 'startend'), 'a1', 'start',
               S.node_texts(a1, '提交采购申请'))
    a2 = S.Node(590, 130, 220, 54)
    d.add_node(a2, S.rect_shape(a2, 'primary'), 'a2', 'task',
               S.node_texts(a2, '预算与需求校验'))
    a3 = S.Node(630, 230, 140, 80, 'decision')
    d.add_node(a3, S.diamond_shape(a3), 'a3', 'decision',
               S.node_texts(a3, '超预算?'))
    a4 = S.Node(590, 350, 220, 54)
    d.add_node(a4, S.rect_shape(a4, 'primary'), 'a4', 'task',
               S.node_texts(a4, '供应商比价'))
    rg = S.Node(540, 445, 320, 80, 'rule_group')
    rules = ['• 至少 3 家有效报价',
             '• 报价含税与交付期',
             '• 综合成本最优者优先']
    d.add_node(rg, S.rect_shape(rg, 'rule_group'), 'rg', 'rule_group',
               S.node_texts(rg, '比价规则集', lines_desc=rules))
    a5 = S.Node(630, 565, 140, 80, 'decision')
    d.add_node(a5, S.diamond_shape(a5), 'a5', 'decision',
               S.node_texts(a5, '满足比价规则?'))
    a6 = S.Node(590, 690, 220, 54)
    d.add_node(a6, S.rect_shape(a6, 'primary'), 'a6', 'task',
               S.node_texts(a6, '生成采购单并下单'))
    pend = S.Node(630, 785, 140, 38, 'end')
    d.add_node(pend, S.capsule_shape(pend, 'startend'), 'pend', 'end',
               S.node_texts(pend, '下单完成'))
    aexc = S.Node(900, 243, 200, 54)          # cy270 与 a3 对齐 → a3.right 直连
    d.add_node(aexc, S.rect_shape(aexc, 'exception'), 'aexc', 'task',
               S.node_texts(aexc, '提交豁免审批'))
    aexce = S.Node(900, 330, 200, 38, 'end')   # cx1000 与 aexc 对齐 → aexc.bottom 直下
    d.add_node(aexce, S.capsule_shape(aexce, 'exception'), 'aexce', 'end',
               S.node_texts(aexce, '豁免通过·继续'))
    t5 = S.Node(900, 578, 200, 54)          # cy605 与 a5 对齐 → a5.right 直连
    d.add_node(t5, S.rect_shape(t5, 'exception'), 't5', 'task',
               S.node_texts(t5, '关闭采购单并通知'))
    t5e = S.Node(905, 660, 190, 38, 'end')
    d.add_node(t5e, S.capsule_shape(t5e, 'exception'), 't5e', 'end',
               S.node_texts(t5e, '采购终止'))
    d.height = 860

    d.add_edge(S.ortho(a1.bottom, a2.top), 'control')
    d.add_edge(S.ortho(a2.bottom, a3.top), 'control')
    d.add_edge(S.ortho(a3.bottom, a4.top), 'control', label='否')
    d.add_edge(S.ortho(a4.bottom, rg.top), 'control')
    d.add_edge(S.ortho(rg.bottom, a5.top), 'control')
    d.add_edge(S.ortho(a5.bottom, a6.top), 'control', label='是')
    d.add_edge(S.ortho(a6.bottom, pend.top), 'control')
    d.add_edge(S.ortho(a3.right, aexc.left), 'exception', label='是(超预算)')
    d.add_edge(S.ortho(aexc.bottom, aexce.top), 'exception')
    d.add_edge(S.ortho(a5.right, t5.left), 'exception', label='否(不满足)')
    d.add_edge(S.ortho(t5.bottom, t5e.top), 'exception')
    write(d, out, 'u05_procure')
    ir = {
        'diagram': {'purpose': '采购申请：预算校验、比价规则集裁决、豁免/关闭异常支路',
                    'audience': '采购/财务', 'target_surface': 'proposal',
                    'type': 'flowchart', 'detail_level': 'detail',
                    'notation_mode': 'editorial_product'},
        'nodes': [
            {'id': 'a1', 'type': 'start', 'title': '提交采购申请', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a2', 'type': 'task', 'title': '预算与需求校验', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a3', 'type': 'decision', 'title': '超预算?', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a4', 'type': 'task', 'title': '供应商比价', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'rg', 'type': 'rule_group', 'title': '比价规则集', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a5', 'type': 'decision', 'title': '满足比价规则?', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'a6', 'type': 'task', 'title': '生成采购单并下单', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'pend', 'type': 'end', 'title': '下单完成', 'importance': 'primary', 'path_role': 'happy_path'},
            {'id': 'aexc', 'type': 'task', 'title': '提交豁免审批', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 'aexce', 'type': 'end', 'title': '豁免通过·继续', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 't5', 'type': 'task', 'title': '关闭采购单并通知', 'importance': 'secondary', 'path_role': 'exception'},
            {'id': 't5e', 'type': 'end', 'title': '采购终止', 'importance': 'secondary', 'path_role': 'exception'},
        ],
        'edges': [
            {'from': 'a1', 'to': 'a2', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'a2', 'to': 'a3', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'a3', 'to': 'a4', 'type': 'control', 'label': '否', 'handoff': False},
            {'from': 'a4', 'to': 'rg', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'rg', 'to': 'a5', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'a5', 'to': 'a6', 'type': 'control', 'label': '是', 'handoff': False},
            {'from': 'a6', 'to': 'pend', 'type': 'control', 'label': '', 'handoff': False},
            {'from': 'a3', 'to': 'aexc', 'type': 'exception', 'label': '是(超预算)', 'handoff': False},
            {'from': 'aexc', 'to': 'aexce', 'type': 'exception', 'label': '', 'handoff': False},
            {'from': 'a5', 'to': 't5', 'type': 'exception', 'label': '否(不满足)', 'handoff': False},
            {'from': 't5', 'to': 't5e', 'type': 'exception', 'label': '', 'handoff': False},
        ],
    }
    with open(os.path.join(out, 'u05.ir.yaml'), 'w', encoding='utf-8') as f:
        import yaml
        yaml.safe_dump(ir, f, allow_unicode=True, sort_keys=False)
    S.render_from_ir(os.path.join(out, 'u05_procure.svg'),
                     os.path.join(out, 'u05_procure.png'), os.path.join(out, 'u05.ir.yaml'))


if __name__ == '__main__':
    build_u01(); build_u02(); build_u03(); build_u04(); build_u05()
    print('\nAll 5 unseen cases built.')
