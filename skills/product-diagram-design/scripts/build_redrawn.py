#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_redrawn.py — 重画 3 个负例（用本 Skill 规则的正确版本），产出 after/*.svg/.png/.ir.yaml

neg-01 阶段4 决策与风控 → Flowchart + Rule Group（纠偏图型）
neg-02 阶段6 执行·回读·回滚 → 有脊柱的泳道图（Happy Path 中央，异常走外围）
neg-03 七阶段端到端 → Overview 图（每阶段 1~2 动作，指向详图 A/B）
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)
sys.path.insert(0, SCRIPTS)
import svgkit as S

NEG = os.path.join(SCRIPTS, 'assets', 'negative')
C = S.C


def build_neg01_after():
    """阶段4 决策与风控 — Flowchart + Rule Group, 纠偏: 单 Owner 规则链不画泳道.

    RC3：单决策三出线各自分 y 轨（无异常/断货不同行，价格问题走中线脊柱）；
    横向对齐 cy 直连；规则集脊柱下行；block→block_end 同排横向直连。
    """
    out = os.path.join(NEG, 'neg-01-stage4', 'after')
    os.makedirs(out, exist_ok=True)
    d = S.Diagram()
    start = S.Node(390, 60, 180, 38, 'start')          # cx480
    d.add_node(start, S.capsule_shape(start, 'startend'), 'n0', 'start',
               S.node_texts(start, '阶段3 置信达标'))
    c = S.Node(420, 150, 120, 80, 'decision')          # cx480 cy190
    d.add_node(c, S.diamond_shape(c), 'c', 'decision',
               S.node_texts(c, '归因结论类型?'))
    # 无异常 -> end（与 c 同 cy，直连右出）
    ok_end = S.Node(700, 171, 150, 38, 'end')          # cy190
    d.add_node(ok_end, S.capsule_shape(ok_end, 'startend'), 'e1', 'end',
               S.node_texts(ok_end, '排查完成'))
    # 断货 -> 补货建议 -> end（右侧下一行，独立 y 轨）
    restock = S.Node(700, 260, 220, 54)                # cy287
    d.add_node(restock, S.rect_shape(restock), 'r', 'task',
               S.node_texts(restock, '产出补货/调拨建议', '对接采购 · 在途 ATP'))
    restock_end = S.Node(735, 350, 150, 38, 'end')     # cx810
    d.add_node(restock_end, S.capsule_shape(restock_end, 'startend'), 'e2', 'end',
               S.node_texts(restock_end, '补货已产出'))
    # 价格问题 -> 调价建议 -> rule group -> decision（中线脊柱）
    advise = S.Node(350, 300, 260, 54)                 # cx480
    d.add_node(advise, S.rect_shape(advise), 'p', 'task',
               S.node_texts(advise, '生成调价建议', '方向 · 幅度 · 保本/竞品参考'))
    rg = S.Node(260, 410, 440, 150, 'rule_group')      # cx480
    rules = ['• 保本价检查  新价≥成本·利润底线',
             '• 竞品区间    竞品均价 ±15%',
             '• 方向一致    与归因结论一致',
             '• 频控        同 SKU 24h ≤3 次',
             '• 幅度限制    单次 ≤ ±20%']
    d.add_node(rg, S.rect_shape(rg, 'rule_group'), 'rg', 'rule_group',
               S.node_texts(rg, '调价风控规则集', lines_desc=rules))
    pass_d = S.Node(420, 640, 120, 80, 'decision')     # cx480 cy680
    d.add_node(pass_d, S.diamond_shape(pass_d), 'pd', 'decision',
               S.node_texts(pass_d, '全部通过?'))
    # 通过 -> 阶段5 (与 pass_d 同 cy 直连)
    to5 = S.Node(700, 661, 240, 38, 'end')             # cy680
    d.add_node(to5, S.capsule_shape(to5, 'startend'), 'to5', 'end',
               S.node_texts(to5, '进入阶段 5 · 审批'))
    # 拦截 -> 告警 -> end（与 block 同排横向直连）
    block = S.Node(350, 780, 260, 54)                  # cx480 cy807
    d.add_node(block, S.rect_shape(block, 'exception'), 'bk', 'task',
               S.node_texts(block, '拦截改价并告警', '附违反项 · 建议转人工'))
    block_end = S.Node(700, 788, 150, 38, 'end')       # cy807
    d.add_node(block_end, S.capsule_shape(block_end, 'exception'), 'e3', 'end',
               S.node_texts(block_end, '超限拦截'))
    d.height = 880

    # edges（route_between 自动 facing 口；竖直对齐直下 / 横向对齐直连 / 断货用显式 via 垂直先下避免与无异常并线）
    d.add_edge(S.route_between(start, c), 'control')
    d.add_edge(S.route_between(c, ok_end), 'control', label='无异常')
    d.add_edge(S.route_between(c, restock, via=[(540, 287)]), 'control', label='断货',
               label_pos=(570, 230))
    d.add_edge(S.route_between(restock, restock_end), 'control')
    d.add_edge(S.route_between(c, advise), 'control', label='价格问题')
    d.add_edge(S.route_between(advise, rg), 'control')
    d.add_edge(S.route_between(rg, pass_d), 'control')
    d.add_edge(S.route_between(pass_d, to5), 'control', label='是')
    d.add_edge(S.route_between(pass_d, block), 'control', label='否')
    d.add_edge(S.route_between(block, block_end), 'exception')

    d.recenter()   # 纠偏“左重”：内容相对 1400 画布水平居中，消除右侧大片空白

    d.write(os.path.join(out, 'after_neg01_flowchart.svg'))
    S.render_from_ir(os.path.join(out, 'after_neg01_flowchart.svg'),
                     os.path.join(out, 'after_neg01_flowchart.png'),
                     os.path.join(out, 'after_neg01.ir.yaml'))
    print('neg01 after written')


def build_neg02_after():
    """阶段6 执行·回读·回滚 — 有脊柱的泳道图（3 lane, Happy Path 单条竖直脊柱, 异常外围）.

    RC3：
      泳道统一 add_swimlane（完整 panel 边框 + Header + 分隔线，节点距边 ≥24）；
      灰“回读实价”走底部外围轨 + 左侧走廊 x55 进 a3.left；红“失败/超时”走 y433 直进 human，
      二者位于 a3 不同侧、不同轨，彻底拉开；回滚走 y622 直进 detr；所有横向 paired 对齐 cy 直连。
    """
    out = os.path.join(NEG, 'neg-02-stage6', 'after')
    os.makedirs(out, exist_ok=True)
    d = S.Diagram()
    TOP = 96
    LANE_H = 700                       # lane 底 y=796 > 底部数据走廊 745 + 安全边
    lane_ws = [20, 470, 920]          # lane0 agent / lane1 deterministic / lane2 data
    LANE_W = 420
    lane_ids = ['agent', 'detr', 'data']
    lanes = [
        ('agent', 'Agent 编排引擎', '改价编排 · 撤回决策', C['blue_bg']),
        ('detr', '确定性计算层', '锁校验 · 乐观锁回滚', C['green_bg']),
        ('data', '数据与业务系统', '价格写入 · 回读确认', C['gray_bg']),
    ]
    for i, (lid, name, sub, col) in enumerate(lanes):
        d.add_swimlane(lane_ws[i], TOP, LANE_W, LANE_H, name, sub, col, lid)
    cx = [lane_ws[i] + LANE_W / 2 for i in range(3)]   # 230 / 680 / 1130

    # ---- agent lane: single vertical happy-path spine（cx230）----
    a0 = S.Node(cx[0] - 80, TOP + 62, 160, 38, 'start')        # y158..196 cy177
    d.add_node(a0, S.capsule_shape(a0, 'startend'), 'a0', 'start',
               S.node_texts(a0, '阶段5 已确认'))
    a1 = S.Node(cx[0] - 120, TOP + 134, 240, 54)               # y230..284 cy257
    d.add_node(a1, S.rect_shape(a1, 'primary'), 'a1', 'task',
               S.node_texts(a1, '校验 SKU 锁与幂等键', '乐观锁条件写 · 防重'))
    a2 = S.Node(cx[0] - 120, TOP + 222, 240, 54)               # y318..372 cy345
    d.add_node(a2, S.rect_shape(a2, 'primary'), 'a2', 'task',
               S.node_texts(a2, '调用业务系统改价', '含操作人 · 幂等键'))
    a3 = S.Node(cx[0] - 120, TOP + 310, 240, 54)               # y406..460 cy433
    d.add_node(a3, S.rect_shape(a3, 'primary'), 'a3', 'task',
               S.node_texts(a3, '回读确认平台实价', '成功/失败均回读'))
    a4 = S.Node(cx[0] - 120, TOP + 398, 240, 54)               # y494..548 cy521
    d.add_node(a4, S.rect_shape(a4, 'primary'), 'a4', 'task',
               S.node_texts(a4, '生效 · 开启撤回窗口', '快照 · 10 分钟'))
    a5 = S.Node(cx[0] - 60, TOP + 486, 120, 80, 'decision')    # y582..662 cy622
    d.add_node(a5, S.diamond_shape(a5), 'a5', 'decision',
               S.node_texts(a5, '窗口内撤回?'))
    to7 = S.Node(cx[0] - 110, TOP + 600, 220, 38, 'end')       # y696..734 cy715
    d.add_node(to7, S.capsule_shape(to7, 'startend'), 'to7', 'end',
               S.node_texts(to7, '进入阶段 7 · 效果追踪'))

    # ---- data lane: 价格写入（cy345 与 a2 对齐）+ 回读失败出口 ----
    b1 = S.Node(1040, TOP + 222, 180, 54)                      # y318..372 cy345
    d.add_node(b1, S.rect_shape(b1), 'b1', 'task',
               S.node_texts(b1, '价格写入', '同步返回码'))
    human = S.Node(1000, TOP + 310, 220, 54)                   # y406..460 cy433
    d.add_node(human, S.rect_shape(human, 'exception'), 'hu', 'task',
               S.node_texts(human, '接口失败/无法判定'))
    human_end = S.Node(1020, TOP + 424, 180, 38, 'end')        # y520..558 cy539
    d.add_node(human_end, S.capsule_shape(human_end, 'exception'), 'huend', 'end',
               S.node_texts(human_end, '转人工处理'))

    # ---- deterministic lane: 乐观锁回滚（cy622 与 a5 对齐）+ 已回滚 end ----
    rb = S.Node(cx[1] - 110, TOP + 499, 220, 54)               # y595..649 cy622
    d.add_node(rb, S.rect_shape(rb, 'exception'), 'rb', 'task',
               S.node_texts(rb, '乐观锁回滚', '当前价=快照才回滚'))
    rb_end = S.Node(cx[1] - 75, TOP + 584, 150, 38, 'end')     # y680..718 cy699
    d.add_node(rb_end, S.capsule_shape(rb_end, 'exception'), 'rbend', 'end',
               S.node_texts(rb_end, '已回滚'))

    d.height = 800                     # 数据底部走廊 y745 + 安全边 ≥28 → 需 ≥773

    # ---- edges ----
    # agent spine（cx230 对齐，垂直直下）
    d.add_edge(S.route_between(a0, a1), 'control')
    d.add_edge(S.route_between(a1, a2), 'control')
    d.add_edge(S.route_between(a2, a3), 'control')
    d.add_edge(S.route_between(a3, a4), 'control')
    d.add_edge(S.route_between(a4, a5), 'control')
    d.add_edge(S.route_between(a5, to7), 'control', label='不撤回',
               label_pos=(cx[0], (a5.bottom[1] + to7.top[1]) / 2))
    # a2 -> b1 价格写入（cy345 已对齐 → 单水平直线）
    d.add_edge(S.route_between(a2, b1), 'control', label='交业务系统',
               label_pos=((a2.right[0] + b1.left[0]) / 2, a2.cy - 12))
    # 灰回读实价：b1 右侧 → 先在数据泳道右侧 gutter x1300 竖直放下（避开 hu 右边界 1220）
    # → 底部数据走廊 y745 → 左侧 x55 上行 → a3.left（独立轨，与红异常 y433 分离）
    d.add_edge(S.route_between(b1, a3, via=[(1300, 345), (1300, 745), (55, 745), (55, 433)],
                               source_port='right', target_port='left'),
               'data', label='回读实价', label_pos=(640, 741))
    # a5 撤回 -> rb 回滚（cy622 已对齐 → 单水平直线）
    d.add_edge(S.route_between(a5, rb), 'exception', label='是(误操作)',
               label_pos=((a5.right[0] + rb.left[0]) / 2, a5.cy - 12))
    d.add_edge(S.route_between(rb, rb_end), 'exception')
    # a3 失败/超时 -> human（cy433 已对齐 → 单水平直线，走顶部独立 y 轨）
    d.add_edge(S.route_between(a3, human), 'exception', label='失败/超时',
               label_pos=((a3.right[0] + human.left[0]) / 2, a3.cy - 12))
    d.add_edge(S.route_between(human, human_end), 'exception')

    d.write(os.path.join(out, 'after_neg02_swimlane.svg'))
    S.render_from_ir(os.path.join(out, 'after_neg02_swimlane.svg'),
                     os.path.join(out, 'after_neg02_swimlane.png'),
                     os.path.join(out, 'after_neg02.ir.yaml'))
    print('neg02 after written')


def build_neg03_after():
    """七阶段端到端 — Overview 图（每阶段 1~2 关键动作, 指向详图 A/B）."""
    out = os.path.join(NEG, 'neg-03-overview', 'after')
    os.makedirs(out, exist_ok=True)
    d = S.Diagram()
    # title
    d.add_bg(f'<text x="60" y="40" class="gtitle">跨境运营 Agent · 端到端 7 阶段 Overview</text>')
    d.add_bg(f'<text x="60" y="62" class="n-desc">每阶段只留关键动作 · 阶段 4/6 → 见详图</text>')

    stages = [
        ('阶段1 意图澄清', '澄清可执行参数 · 权限校验', '发起排查 → 解析意图'),
        ('阶段2 数据拉取', '取到可用明细 · 充分性评估', '拉取进销存+广告 · 校验'),
        ('阶段3 计算归因', '可信归因 · 低置信降级', '指标计算 → 双层归因'),
        ('阶段4 决策风控', '结论分型 + 5 道规则拦截', '调价风控规则集', '→ 详图 A'),
        ('阶段5 审批确认', '人工确认 · 超时/取消分支', '运营确认调价'),
        ('阶段6 执行回读', '幂等改价 · 回读 · 乐观锁回滚', '改价 → 回读 → 撤回窗口', '→ 详图 B'),
        ('阶段7 效果归档', '度量效果 · 全程留痕', '效果追踪 · 归档'),
    ]
    y = 90
    ph_h = 64
    cx = 700
    for idx, (label, goal, act, *ref) in enumerate(stages):
        # phase band
        x0, x1 = 60, 1340
        d.add_bg(f'<rect x="{x0}" y="{y}" width="{x1-x0}" height="{ph_h}" class="phase" '
                 f'fill="{C["gray_bg"]}" opacity="0.5"/>')
        d.add_bg(f'<text x="{x0+16}" y="{y+20}" class="phase-title">{label}</text>')
        d.add_bg(f'<text x="{x0+16}" y="{y+37}" class="n-desc">{goal}</text>')
        # node in the middle
        nw = 340
        n = S.Node(cx - nw/2, y + 16, nw, 36)
        node_shape = S.capsule_shape(n, 'startend') if idx == 0 else S.rect_shape(n)
        node_type = 'start' if idx == 0 else 'task'
        d.add_node(n, node_shape, f'st{idx}', node_type,
                   S.node_texts(n, act, title_font=14))
        if ref:
            # “→ 详图 A/B” 是参考标记，不是流程节点/终态 → 放 background，不进 node 组
            d.add_bg(f'<g><rect x="1152" y="{y+17}" width="150" height="30" rx="15" '
                     f'fill="{C["gray_bg"]}" stroke="{C["border"]}" stroke-width="1"/><text '
                     f'x="1227" y="{y+37}" class="refnote" text-anchor="middle">{ref[0]}</text></g>')
        # down arrow between phases
        if y + ph_h < 90 + ph_h * len(stages):
            pass
        y += ph_h + 14

    d.height = y + 40   # 最低节点 bottom=610，底部安全边 28 → 需 ≥ 638
    # vertical connectors: each stage node bottom-center -> next stage node top-center
    # (node-anchored, in the gutter between phase bands)
    for i in range(len(stages) - 1):
        y1 = 90 + i * (ph_h + 14) + 16          # this stage node top
        y2 = 90 + i * (ph_h + 14) + 16 + 36     # this stage node bottom
        nxt_top = 90 + (i + 1) * (ph_h + 14) + 16  # next stage node top
        d.add_edge([(700, y2), (700, nxt_top)], 'control')
    d.write(os.path.join(out, 'after_neg03_overview.svg'))
    S.render_from_ir(os.path.join(out, 'after_neg03_overview.svg'),
                     os.path.join(out, 'after_neg03_overview.png'),
                     os.path.join(out, 'after_neg03.ir.yaml'))
    print('neg03 after written')


if __name__ == '__main__':
    build_neg01_after()
    build_neg02_after()
    build_neg03_after()
