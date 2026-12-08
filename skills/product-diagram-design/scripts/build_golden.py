#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_golden.py — build Golden 01 (swimlane) + Golden 02 (dual-path) sample diagrams
using svgkit, following references/svg-contract.md. Demonstrates the skill's intended
visual baseline: happy-path central, semantic colors, clean corridors, legend off.

Output: assets/golden/<name>.svg + .png + .ir.yaml
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)
import svgkit as S

OUT = os.path.join(SCRIPTS, 'assets', 'golden')


def build_golden01():
    """跨境运营 Agent — 泳道图. Lanes: 用户 / 运营Agent / 确定性引擎 / 数据与服务.

    RC3：泳道统一 add_swimlane（完整 panel 边框 + Header + 分隔线，节点距边 ≥24）；
    横向 handoff 对齐 center-y 走单水平直线；规则引擎回流走短外围轨；数据回流走底部外围轨。
    """
    d = S.Diagram()
    TOP = 96
    LANE_H = 430                        # lane 底 y=526  > a4(493) + 底部数据走廊(520)+安全边
    LANE_W = 340
    lane_ws = [0, 360, 700, 1040]
    lane_ids = ['user', 'agent', 'engine', 'data']
    lanes = [
        ('user', '用户', '发起任务', S.C['gray_bg']),
        ('agent', '运营 Agent', '编排与决策', S.C['blue_bg']),
        ('engine', '确定性引擎', '规则自动执行', S.C['green_bg']),
        ('data', '数据与外部服务', '存储与第三方', S.C['gray_bg']),
    ]
    for i, (lid, name, sub, col) in enumerate(lanes):
        d.add_swimlane(lane_ws[i], TOP, LANE_W, LANE_H, name, sub, col, lid)

    cx = [lane_ws[i] + LANE_W / 2 for i in range(4)]
    CT = TOP + 42                         # header 底，content 起点（+20 header_gap）

    # ---- 节点（横向 handoff 的 paired 节点 center-y 对齐）----
    # user lane：u1 与 agent lane 的 a1 对齐 cy183 → u1.right→a1.left 单水平线
    u1 = S.Node(50, CT + 22, 200, 50)     # y160..210 cy185
    d.add_node(u1, S.rect_shape(u1, 'primary'), 'u1', 'task',
               S.node_texts(u1, '输入报价需求'))
    a1 = S.Node(cx[1] - 110, CT + 22, 220, 50)   # y160..210 cy185
    d.add_node(a1, S.rect_shape(a1, 'primary'), 'a1', 'task',
               S.node_texts(a1, '解析任务与上下文'))
    a2 = S.Node(cx[1] - 60, CT + 112, 120, 76, 'decision')   # y250..326 cy288
    d.add_node(a2, S.diamond_shape(a2), 'a2', 'decision',
               S.node_texts(a2, '需调价?'))
    dl = S.Node(730, CT + 123, 220, 54)   # y261..315 cy288（与 a2 对齐 → a2.right→dl.left 直连）
    d.add_node(dl, S.rect_shape(dl, 'primary'), 'd1', 'task',
               S.node_texts(dl, '规则引擎试算'))
    a3 = S.Node(cx[1] - 110, CT + 232, 220, 54)   # y370..424 cy397
    d.add_node(a3, S.rect_shape(a3), 'a3', 'task',
               S.node_texts(a3, '生成报价方案'))
    a4 = S.Node(cx[1] - 60, CT + 317, 120, 38, 'end')   # y455..493 cy474
    d.add_node(a4, S.capsule_shape(a4, 'startend'), 'a4', 'end',
               S.node_texts(a4, '方案完成'))
    st = S.Node(1064, CT + 22, 200, 54)   # y160..214 cy187（lane4 左内边距恰 24）
    d.add_node(st, S.rect_shape(st), 's1', 'task',
               S.node_texts(st, '查询基础数据'))

    d.height = 560                        # 底部走廊 y520 + 安全边 ≥28 → 需 ≥548

    # ---- edges（route_between 自动 facing 口；横向配对齐后单水平直线）----
    # user → agent handoff（cy 已对齐 → 直线）
    d.add_edge(S.route_between(u1, a1), 'control', label='提交需求',
               label_pos=((u1.right[0] + a1.left[0]) / 2, u1.cy - 12),
               rid='g01_u1_a1', frm='u1', to='a1')
    # agent spine（cx 对齐 → 直线）
    d.add_edge(S.route_between(a1, a2), 'control', rid='g01_a1_a2', frm='a1', to='a2')
    d.add_edge(S.route_between(a2, a3), 'control', label='否(维持)',
               label_pos=(a2.cx, (a2.bottom[1] + a3.top[1]) / 2),
               rid='g01_a2_a3', frm='a2', to='a3')
    d.add_edge(S.route_between(a3, a4), 'control', rid='g01_a3_a4', frm='a3', to='a4')
    # 需调价 → 交规则引擎（a2.right→dl.left 直线）
    d.add_edge(S.route_between(a2, dl), 'control', label='是 → 交规则引擎',
               label_pos=((a2.right[0] + dl.left[0]) / 2, a2.cy - 12),
               rid='g01_a2_d1', frm='a2', to='d1')
    # 规则结果回流 → a3.top（dl.bottom 下探到 y370 后水平右进）
    d.add_edge(S.route_between(dl, a3, via=[(840, 370)],
                               source_port='bottom', target_port='top'),
               'control', label='规则结果', label_pos=(780, 380),
               rid='g01_d1_a3', frm='d1', to='a3')
    # 数据回流：底部外围走廊 y520 → 右上行 x1000（dl/st 间隙）→ a1.right，与 u1→a1 的 left 进线分离
    d.add_edge(S.route_between(st, a1, via=[(1164, 520), (1000, 520), (1000, 185)],
               source_port='bottom', target_port='right'),
               'data', label='基础数据', label_pos=(1082, 516),
               rid='g01_s1_a1', frm='s1', to='a1')

    d.write(os.path.join(OUT, 'golden01_swimlane.svg'))
    S.render_from_ir(os.path.join(OUT, 'golden01_swimlane.svg'),
                     os.path.join(OUT, 'golden01_swimlane.png'),
                     os.path.join(OUT, 'golden01_swimlane.ir.yaml'))
    print('golden01 written')


def build_golden02():
    """RAG + SQL 双链路客服 — flowchart, two happy paths with a low-confidence fallback."""
    d = S.Diagram()
    s = S.Node(600, 60, 150, 38, 'start'); d.add_node(s, S.capsule_shape(s, 'startend'),
              's0', 'start', S.node_texts(s, '用户提问'))
    c = S.Node(580, 150, 140, 80, 'decision'); d.add_node(c, S.diamond_shape(c),
              'c1', 'decision', S.node_texts(c, '问题类型?'))
    # RAG branch
    ra = S.Node(200, 300, 220, 54); d.add_node(ra, S.rect_shape(ra, 'primary'),
               'r1', 'task', S.node_texts(ra, '向量检索知识库', '召回 top-k 片段'))
    rb = S.Node(200, 400, 220, 54); d.add_node(rb, S.rect_shape(rb),
               'r2', 'task', S.node_texts(rb, 'LLM 生成答复', '引用来源'))
    rc = S.Node(200, 500, 220, 54); d.add_node(rc, S.rect_shape(rc),
               'r3', 'task', S.node_texts(rc, '返回答复+引用'))
    # SQL branch
    sa = S.Node(980, 300, 220, 54); d.add_node(sa, S.rect_shape(sa, 'primary'),
               'q1', 'task', S.node_texts(sa, '生成 SQL 查询', '结构化数据'))
    sb = S.Node(980, 400, 220, 54); d.add_node(sb, S.rect_shape(sb),
               'q2', 'task', S.node_texts(sb, '执行查询+校验', 'guardrail 过滤'))
    sc = S.Node(980, 500, 220, 54); d.add_node(sc, S.rect_shape(sc),
               'q3', 'task', S.node_texts(sc, '返回结果'))
    e = S.Node(600, 610, 150, 38, 'end'); d.add_node(e, S.capsule_shape(e, 'startend'),
              'e1', 'end', S.node_texts(e, '答复用户'))
    fb = S.Node(600, 400, 240, 54); d.add_node(fb, S.rect_shape(fb, 'exception'),
              'f1', 'task', S.node_texts(fb, '置信低 → 转人工'))   # cy427 与 rb 对齐 → 直连
    d.height = 700
    d.add_edge(S.ortho(s.bottom, c.top), 'control')
    d.add_edge(S.ortho(c.left, ra.top, via=[(ra.cx, c.cy)]), 'control', label='文本/语义',
               label_pos=(ra.cx, c.cy - 12))
    d.add_edge(S.ortho(ra.bottom, rb.top), 'control')
    d.add_edge(S.ortho(rb.bottom, rc.top), 'control')
    d.add_edge(S.ortho(c.right, sa.top, via=[(sa.cx, c.cy)]), 'control', label='结构化查询',
               label_pos=(sa.cx, c.cy - 12))
    d.add_edge(S.ortho(sa.bottom, sb.top), 'control')
    d.add_edge(S.ortho(sb.bottom, sc.top), 'control')
    d.add_edge(S.ortho(rc.bottom, e.left, via=[(300, e.cy)]), 'control')
    d.add_edge(S.ortho(sc.bottom, e.right, via=[(1100, e.cy)]), 'control')
    d.add_edge(S.route_between(rb, fb), 'exception', label='低置信')     # 对齐后单水平直连
    d.add_edge(S.route_between(fb, e), 'exception')
    d.write(os.path.join(OUT, 'golden02_duallink.svg'))
    S.render_from_ir(os.path.join(OUT, 'golden02_duallink.svg'),
                     os.path.join(OUT, 'golden02_duallink.png'),
                     os.path.join(OUT, 'golden02_duallink.ir.yaml'))
    print('golden02 written')


if __name__ == '__main__':
    build_golden01()
    build_golden02()
