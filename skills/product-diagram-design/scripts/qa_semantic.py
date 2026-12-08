#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
qa_semantic.py — Semantic QA for product-diagram-design.

Reads the Semantic IR (yaml) and checks business-semantic invariants that a layout
cannot fix:
  1. One start, one primary end
  2. Every decision edge carries a condition label and has <=3 exits
  3. Every node eventually reaches a terminal state (reverse reachability from Ends)
  4. Every external call / human wait has a failure outlet
  5. Every rollback edge names its target
  6. Every handoff edge carries "who/what/why" info
  7. No dangling nodes (all paths end in explicit End)
  8. Swimlane lanes have non-empty human-readable owners
  9. Declared stages have unique ids and node stage references are valid

Termination: 使用「从所有 End 反向遍历」判断每个节点是否可达某个终态，而不是
递归猜测"循环会结束"。因此一个没有出向 End 的纯循环每个成员都会被判定为不可达
→ closure FAIL（这是旧实现会误放行"死循环"的修复点）。

IR schema: references/semantic-ir.md. Accepts yaml with 'diagram' + 'nodes' + 'edges'
structure. Exit 0 = pass, 1 = issues.
"""

import sys
import json
from collections import deque

try:
    import yaml
except ImportError:
    print("ERROR: pyyaml required. pip3 install pyyaml")
    sys.exit(2)

START_TYPES = {'start'}
END_TYPES = {'end'}
DATA_EDGE = {'data', 'message'}
VIEW_MODES = {
    'as_is', 'to_be', 'comparison', 'architecture', 'workflow',
    'system_boundary', 'capability_matrix',
}
EVIDENCE_SCOPES = {
    'historical_fact', 'reconstruction', 'new_validation', 'result_claim',
    'reference_example', 'proposal', 'mixed', 'unknown',
}
BRANCH_EXECUTIONS = {'serial_required', 'independent_reorderable', 'parallel'}
BRANCH_CONCURRENCY = {'none', 'declared'}
RELATION_TRACEABILITY = {'optional', 'required'}
TERMINAL_SEMANTICS = {'optional', 'required'}
TERMINAL_ROLES = {'normal_complete', 'blocked', 'waiting', 'handoff_out', 'cancelled'}
PATH_ROLES = {
    'happy_path', 'secondary', 'exception', 'rollback', 'retry', 'async', 'feedback'
}
OUTER_PATH_ROLES = {'exception', 'rollback', 'retry', 'async', 'feedback'}


def load_ir(path):
    with open(path, encoding='utf-8') as f:
        return yaml.safe_load(f)


def _validate_view_and_branch_metadata(diagram_meta, nodes, issues):
    """Validate optional fields that make view and branch meaning explicit.

    They are optional for legacy IR, but once present they must be machine
    readable.  This keeps an As-Is/To-Be boundary and independent branches from
    being inferred from titles or from the order of SVG edges.
    """
    view_mode = diagram_meta.get('view_mode')
    if view_mode is not None and view_mode not in VIEW_MODES:
        issues.append(f"[semantic][view] unknown view_mode '{view_mode}' "
                      f"(expected one of {sorted(VIEW_MODES)})")
    evidence_scope = diagram_meta.get('evidence_scope')
    if evidence_scope is not None and evidence_scope not in EVIDENCE_SCOPES:
        issues.append(f"[semantic][evidence] unknown evidence_scope '{evidence_scope}' "
                      f"(expected one of {sorted(EVIDENCE_SCOPES)})")
    relation_mode = diagram_meta.get('relation_traceability')
    if relation_mode is not None and relation_mode not in RELATION_TRACEABILITY:
        issues.append(f"[semantic][relations] unknown relation_traceability '{relation_mode}' "
                      f"(expected one of {sorted(RELATION_TRACEABILITY)})")

    groups = diagram_meta.get('branch_groups')
    if groups is None:
        return
    if not isinstance(groups, list):
        issues.append('[semantic][branch] branch_groups must be a list')
        return
    node_ids = {n.get('id') for n in nodes if n.get('id')}
    group_ids = set()
    for group in groups:
        if not isinstance(group, dict):
            issues.append('[semantic][branch] each branch group must be an object')
            continue
        group_id = group.get('id')
        if not group_id:
            issues.append('[semantic][branch] branch group is missing id')
        elif group_id in group_ids:
            issues.append(f"[semantic][branch] duplicate branch group id '{group_id}'")
        else:
            group_ids.add(group_id)
        execution = group.get('execution')
        if execution not in BRANCH_EXECUTIONS:
            issues.append(f"[semantic][branch] group '{group_id}' has unknown execution "
                          f"'{execution}'")
        concurrency = group.get('concurrency_claim', 'none')
        if concurrency not in BRANCH_CONCURRENCY:
            issues.append(f"[semantic][branch] group '{group_id}' has unknown "
                          f"concurrency_claim '{concurrency}'")
        if execution == 'parallel' and concurrency != 'declared':
            issues.append(f"[semantic][branch] group '{group_id}' declares parallel "
                          "execution without concurrency_claim=declared")
        for field in ('entry', 'join'):
            value = group.get(field)
            if value is not None and value not in node_ids:
                issues.append(f"[semantic][branch] group '{group_id}' {field} '{value}' "
                              'does not reference a node')
        branches = group.get('branches')
        if not isinstance(branches, list) or len(branches) < 2:
            issues.append(f"[semantic][branch] group '{group_id}' needs at least two "
                          'branches')
            continue
        for branch in branches:
            if isinstance(branch, str):
                branch_id = branch
                branch_entry = branch_exit = None
            elif isinstance(branch, dict):
                branch_id = branch.get('id') or '<anonymous>'
                branch_entry = branch.get('entry')
                branch_exit = branch.get('exit')
            else:
                issues.append(f"[semantic][branch] group '{group_id}' contains a "
                              'malformed branch')
                continue
            for field, value in (('entry', branch_entry), ('exit', branch_exit)):
                if value is not None and value not in node_ids:
                    issues.append(f"[semantic][branch] branch '{branch_id}' {field} "
                                  f"'{value}' does not reference a node")


def _validate_path_roles(diagram_meta, nodes, edges, issues):
    """Validate the optional route-role field on both nodes and edges.

    ``importance`` describes visual priority and ``edges[].type`` describes the
    relationship kind.  ``path_role`` is the independent route/corridor role.
    A node-level role remains useful for the common linear case, but a strict
    release IR must disambiguate mixed-corridor fan-out at edge level.
    """
    for node in nodes:
        if 'path_role' not in node:
            continue
        role = node.get('path_role')
        if not isinstance(role, str) or role not in PATH_ROLES:
            issues.append(f"[semantic][path_role] node '{node.get('title')}' has unknown "
                          f"path_role {role!r} (expected one of {sorted(PATH_ROLES)})")
    for edge in edges:
        if 'path_role' not in edge:
            continue
        role = edge.get('path_role')
        if not isinstance(role, str) or role not in PATH_ROLES:
            issues.append(f"[semantic][path_role] edge {edge.get('from')}->{edge.get('to')} "
                          f"has unknown path_role {role!r} (expected one of "
                          f"{sorted(PATH_ROLES)})")

    if diagram_meta.get('relation_traceability') != 'required':
        return

    # Optional mode returned above preserves legacy IR without edge roles. In
    # strict mode, however, mixed-corridor fan-out must still be inspected even
    # when every outgoing edge omitted path_role; otherwise a complex release
    # graph could silently fall back to renderer heuristics.

    node_by_id = {node.get('id'): node for node in nodes if node.get('id')}
    outgoing = {}
    for edge in edges:
        outgoing.setdefault(edge.get('from'), []).append(edge)

    for source_id, outs in outgoing.items():
        if len(outs) < 2:
            continue
        target_roles = {
            node_by_id.get(edge.get('to'), {}).get('path_role')
            for edge in outs
            if isinstance(node_by_id.get(edge.get('to'), {}).get('path_role'), str)
        }
        edge_types = {edge.get('type') for edge in outs if edge.get('type')}
        explicit_roles = {edge.get('path_role') for edge in outs
                          if 'path_role' in edge}
        mixed_corridor = (
            len(target_roles) > 1
            or len(edge_types) > 1
            or any(role in OUTER_PATH_ROLES for role in explicit_roles)
        )
        if mixed_corridor:
            missing = [f"{edge.get('from')}->{edge.get('to')}" for edge in outs
                       if 'path_role' not in edge]
            if missing:
                issues.append("[semantic][path_role] strict mixed-corridor fan-out from "
                              f"'{source_id}' requires explicit edge.path_role on all "
                              f"outgoing edges; missing {', '.join(missing)}")


def _validate_terminal_metadata(diagram_meta, nodes, issues):
    """Validate optional terminal roles without changing legacy IR semantics.

    ``optional`` is the default for existing diagrams.  ``required`` is useful
    for release/replay artifacts where every end must say whether it completes,
    blocks, waits, hands off, or is cancelled.  A strict diagram may have no
    ``normal_complete`` end; the role describes the terminal meaning and does
    not replace the separate primary-end invariant below.
    """
    mode = diagram_meta.get('terminal_semantics', 'optional')
    if mode not in TERMINAL_SEMANTICS:
        issues.append(f"[semantic][terminal] unknown terminal_semantics '{mode}' "
                      f"(expected one of {sorted(TERMINAL_SEMANTICS)})")
        return

    for node in nodes:
        role = node.get('terminal_role')
        if role is not None and node.get('type') not in END_TYPES:
            issues.append(f"[semantic][terminal] node '{node.get('title')}' has "
                          "terminal_role but is not an end node")
        if role is not None and (not isinstance(role, str) or role not in TERMINAL_ROLES):
            issues.append(f"[semantic][terminal] node '{node.get('title')}' has unknown "
                          f"terminal_role {role!r} (expected one of "
                          f"{sorted(TERMINAL_ROLES)})")

    if mode == 'required':
        for node in nodes:
            if node.get('type') != 'end':
                continue
            role = node.get('terminal_role')
            if not isinstance(role, str) or not role.strip():
                issues.append(f"[semantic][terminal] end '{node.get('title')}' is missing "
                              "terminal_role under terminal_semantics=required")


def _validate_swimlane_contract(diagram_meta, lanes, nodes, edges, issues):
    """Keep swimlane responsibility explicit in the IR.

    A swimlane node references a lane entity by its lane field.  The
    human-readable owner belongs to the lane entity, not to the node.  If this
    contract is missing, layout QA cannot check containment and an otherwise
    invalid responsibility map can appear green.
    """
    if diagram_meta.get('type') != 'swimlane':
        return

    if not isinstance(lanes, list) or not lanes:
        issues.append('[semantic][lane] swimlane diagram must declare a non-empty lanes list')
        lane_ids = set()
    else:
        lane_ids = set()
        for lane in lanes:
            if not isinstance(lane, dict) or not isinstance(lane.get('id'), str) \
                    or not lane.get('id').strip():
                issues.append('[semantic][lane] every lane must have a non-empty id')
                continue
            lane_id = lane['id']
            if lane_id in lane_ids:
                issues.append(f"[semantic][lane] duplicate lane id '{lane_id}'")
            lane_ids.add(lane_id)
            owner = lane.get('owner')
            if not isinstance(owner, str) or not owner.strip():
                issues.append(f"[semantic][lane] lane '{lane_id}' is missing a "
                              "human-readable owner")

    node_by_id = {node.get('id'): node for node in nodes if node.get('id')}
    for node in nodes:
        lane = node.get('lane')
        if not isinstance(lane, str) or not lane.strip():
            issues.append(f"[semantic][lane] node '{node.get('title')}' is missing lane "
                          "(swimlane nodes must reference lanes[].id)")
        elif lane not in lane_ids:
            issues.append(f"[semantic][lane] node '{node.get('title')}' references "
                          f"unknown lane '{lane}'")
        if 'owner' in node:
            issues.append(f"[semantic][lane] node '{node.get('title')}' uses owner; "
                          "put owner on lanes[] and reference it with lane")

    for edge in edges:
        if edge.get('handoff') is not True:
            continue
        source = node_by_id.get(edge.get('from'))
        target = node_by_id.get(edge.get('to'))
        if source and target and source.get('lane') and source.get('lane') == target.get('lane'):
            issues.append(f"[semantic][handoff] edge {edge.get('from')}->{edge.get('to')} "
                          "is marked handoff=true but stays in the same lane")


def _validate_stage_contract(stages, nodes, issues):
    """Validate optional stage metadata without making stages mandatory.

    A stage band is useful for swimlane diagrams, but it is not a required
    field for every diagram.  Once a node references a stage, however, the
    stage declaration must exist and be unambiguous; otherwise the renderer
    and reviewers can silently disagree about where that node belongs.
    """
    node_stages = [(node, node.get('stage')) for node in nodes if 'stage' in node]
    if stages is None:
        for node, stage in node_stages:
            issues.append(f"[semantic][stage] node '{node.get('title')}' references "
                          f"stage '{stage}' but stages is missing")
        return

    if not isinstance(stages, list):
        issues.append('[semantic][stage] stages must be a list')
        stage_ids = set()
    else:
        stage_ids = set()
        for stage in stages:
            if not isinstance(stage, dict) or not isinstance(stage.get('id'), str) \
                    or not stage.get('id').strip():
                issues.append('[semantic][stage] every stage must have a non-empty id')
                continue
            stage_id = stage['id']
            if stage_id in stage_ids:
                issues.append(f"[semantic][stage] duplicate stage id '{stage_id}'")
            stage_ids.add(stage_id)

    for node, stage in node_stages:
        if not isinstance(stage, str) or not stage.strip() or stage not in stage_ids:
            issues.append(f"[semantic][stage] node '{node.get('title')}' references "
                          f"unknown stage '{stage}'")


def run(ir_path, json_out=None):
    ir = load_ir(ir_path)
    nodes = ir.get('nodes', [])
    edges = ir.get('edges', [])
    diagram_meta = ir.get('diagram', {})
    issues = []

    node_by_id = {}
    for node in nodes:
        node_id = node.get('id')
        if not node_id:
            issues.append('[semantic][node] node is missing id')
        elif node_id in node_by_id:
            issues.append(f"[semantic][node] duplicate node id '{node_id}'")
        else:
            node_by_id[node_id] = node
    _validate_view_and_branch_metadata(diagram_meta, nodes, issues)
    _validate_path_roles(diagram_meta, nodes, edges, issues)
    _validate_swimlane_contract(diagram_meta, ir.get('lanes'), nodes, edges, issues)
    _validate_stage_contract(ir.get('stages'), nodes, issues)
    _validate_terminal_metadata(diagram_meta, nodes, issues)

    # 1. start / end counts
    starts = [n for n in nodes if n.get('type') in START_TYPES]
    ends = [n for n in nodes if n.get('type') in END_TYPES]
    primary_ends = [n for n in ends if n.get('importance') == 'primary']
    dtype = diagram_meta.get('type') or ''
    if len(starts) == 0:
        if dtype not in ('swimlane',):
            issues.append("[semantic][start] no start node")
    if len(starts) > 1:
        issues.append(f"[semantic][start] {len(starts)} start nodes (expect 1)")
    if len(ends) == 0:
        issues.append("[semantic][end] no primary end node")
    if len(primary_ends) > 1:
        issues.append(f"[semantic][end] {len(primary_ends)} primary end nodes "
                      "(expect 1; exception/rollback ends must be secondary)")
    elif len(ends) > 0 and len(primary_ends) == 0:
        issues.append("[semantic][end] no primary end node (all ends are secondary)")

    out_by = {}
    cond_by = {}
    for e in edges:
        if e.get('from') not in node_by_id or e.get('to') not in node_by_id:
            issues.append(f"[semantic][edge] {e.get('from')}->{e.get('to')} references "
                          'an unknown node')
        out_by.setdefault(e.get('from'), []).append(e)
        cond_by[(e.get('from'), e.get('to'))] = e.get('label') or ''

    # 2. decision exits
    for n in nodes:
        if n.get('type') != 'decision':
            continue
        outs = out_by.get(n['id'], [])
        if len(outs) == 0:
            issues.append(f"[semantic][decision] '{n.get('title')}' has no exits (broken/dup)")
        if len(outs) > 3:
            issues.append(f"[semantic][decision] '{n.get('title')}' has {len(outs)} exits (>3)")
        for e in outs:
            lbl = (e.get('label') or '').strip()
            if not lbl:
                issues.append(f"[semantic][decision] edge '{n.get('title')} -> "
                              f"{e.get('to')}' missing condition label")

    # 3. closure: 每个节点都必须能通过某条路径到达某个 End。
    #    反向从所有 End 遍历，得到「可达终态」集合；不在其内的非起止节点即死局/死循环。
    reverse = {}
    for e in edges:
        reverse.setdefault(e.get('to'), []).append(e)
    reachable = set()
    q = deque(nid for n in ends for nid in [n['id']])
    while q:
        nid = q.popleft()
        if nid in reachable:
            continue
        reachable.add(nid)
        for e in reverse.get(nid, []):
            frm = e.get('from')
            if frm is not None:
                q.append(frm)
    for n in nodes:
        if n.get('type') in START_TYPES or n.get('type') in END_TYPES:
            continue
        if n['id'] not in reachable:
            issues.append(f"[semantic][closure] '{n.get('title')}' has no path that "
                          f"reaches an end (dangling or pure cycle)")

    # 4. external call / human wait failure outlets
    #    一个外部/人工交互必须在「即时段连」里带失败出口：
    #      (a) 该节点某条直接出边是 exception/timeout/失败；或
    #      (b) 某个直接后继节点（通常是确认/回读节点）是某条异常出边的来源——
    #          即失败在「调用→确认」这一跳内被捕获。
    #    若既无直接失败出口、最近的确认节点也没有失败表象 → FAIL。
    fail_sources = set()
    for e in edges:
        lbl = e.get('label') or ''
        if e.get('type') in ('exception', 'timeout') or '失败' in lbl or '超时' in lbl:
            fail_sources.add(e.get('from'))
    for n in nodes:
        txt = (n.get('title') or '') + (n.get('detail') or '')
        is_external = n.get('path_role') == 'exception' or any(
            k in txt for k in ['调用', 'API', '拉取', '发送', '等待', '人工', '回调', '外部'])
        if is_external and n.get('type') in ('task', 'subprocess'):
            outs = out_by.get(n['id'], [])
            direct_fail = any(e.get('type') in ('exception', 'timeout')
                              or '失败' in (e.get('label') or '') or '超时' in (e.get('label') or '')
                              for e in outs)
            succ = {e.get('to') for e in outs}
            near_fail = any(m in fail_sources for m in succ)     # 直接后继承载失败出口
            if not (direct_fail or near_fail):
                issues.append(f"[semantic][failout] external/human node '{n.get('title')}' "
                              f"has no failure/exception outlet in its immediate interaction "
                              f"hop (must carry exception/timeout, or detect failure right at "
                              f"the confirming/readback successor)")

    # 5. rollback target
    for n in nodes:
        if n.get('type') in END_TYPES or n.get('type') in START_TYPES:
            continue
        if n.get('path_role') == 'rollback' or '回滚' in (n.get('title') or ''):
            outs = out_by.get(n['id'], [])
            ok = any(('回滚' in (e.get('label') or '') or '至' in (e.get('label') or '')
                      or '到' in (e.get('label') or '')) for e in outs)
            if not ok:
                issues.append(f"[semantic][rollback] '{n.get('title')}' rollback edge "
                              f"doesn't name its target")

    # 6. handoff info
    for e in edges:
        if e.get('handoff'):
            lbl = (e.get('label') or '').strip()
            if not lbl:
                issues.append(f"[semantic][handoff] edge {e.get('from')}->{e.get('to')} "
                              f"is a handoff but has no label (who/what/why)")

    total = len(issues)
    if json_out:
        with open(json_out, 'w', encoding='utf-8') as f:
            json.dump({'ir': ir_path, 'issues': issues, 'total': total},
                      f, ensure_ascii=False, indent=2)
    print(f"=== qa_semantic: {ir_path} ===")
    if total == 0:
        print("PASS: no semantic issues")
    else:
        for it in issues:
            print("   ", it)
    return 0 if total == 0 else 1


if __name__ == '__main__':
    args = sys.argv[1:]
    path = args[0]
    json_out = None
    if '--json' in args:
        json_out = args[args.index('--json') + 1]
    sys.exit(run(path, json_out))
