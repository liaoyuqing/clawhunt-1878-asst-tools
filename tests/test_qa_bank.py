"""AC4：10 个虚构问答测试（参数化 10 条）。

每条都是「用户问句 → 期望调用的工具 → 期望结果里的关键字段值」三件套：
先断言路由选中了正确的工具与参数，再断言结果的关键字段等于预期值，
最后统一断言结果的序列化长度不超过 2500 字（这是工具的硬预算）。
"""
from __future__ import annotations

import json

from typing import Any, Dict, Tuple

import pytest

from app.assistant.router import refuse_message, route
from app.fixtures import build_deps, manager_ctx, staff_ctx
from app.tools.my_tasks import TOOL_NAME as MY_TASKS
from app.tools.registry import dispatch
from app.tools.sop_progress import TOOL_NAME as SOP_PROGRESS

BUDGET_CHARS = 2500


def _ask(question: str, ctx) -> Tuple[str, Dict[str, Any]]:
    picked = route(question)
    assert picked is not None, 'router refused a read-only question: ' + question
    deps = build_deps()
    return picked['tool'], dispatch(picked['tool'], ctx, deps.as_tool_deps(), picked['arguments'])


def q01_today(ctx):
    picked = route('我今天有哪些待办')
    assert picked['tool'] == MY_TASKS
    assert picked['arguments'] == {'due_range': 'today'}
    tool, result = _ask('我今天有哪些待办', ctx)
    assert tool == MY_TASKS
    assert [row['id'] for row in result['items']] == ['todo-0004', 'todo-0006']
    assert result['due_range'] == 'today'
    return result


def q02_this_week(ctx):
    picked = route('这周要跟进哪些客户')
    assert picked['tool'] == MY_TASKS
    assert picked['arguments'] == {'due_range': 'this_week'}
    tool, result = _ask('这周要跟进哪些客户', ctx)
    assert result['due_range'] == 'this_week'
    dues = [row['due_at'] for row in result['items']]
    assert dues == sorted(dues)
    # 本周从周一 00:00 起算，本周之前的逾期不在窗口内，所以是 5 条而不是全部 8 条
    assert result['total_matched'] == 5
    assert result['window']['start'].startswith('2026-11-23')
    return result


def q03_overdue(ctx):
    picked = route('有哪些逾期了')
    assert picked['arguments'] == {'due_range': 'overdue'}
    tool, result = _ask('有哪些逾期了', ctx)
    assert tool == MY_TASKS
    assert result['total_matched'] == 5
    assert result['items'][0]['id'] == 'todo-0003'  # 最早到期的那条排第一
    assert all(row['overdue'] is True for row in result['items'])
    return result


def q04_team_summary(ctx):
    manager = manager_ctx()
    picked = route('团队逾期情况怎么样')
    assert picked['arguments']['assignee'] == 'team'
    tool, summary = _ask('团队逾期情况怎么样', manager)
    assert tool == MY_TASKS
    assert set(summary) == {'overdue_headcount', 'overdue_item_count'}
    assert summary['overdue_headcount'] == 2
    assert summary['overdue_item_count'] == 9
    return summary


def q05_staff_team_detail(ctx):
    picked = route('我团队有哪些逾期明细')
    assert picked['arguments'] == {'assignee': 'team', 'due_range': 'overdue'}
    tool, envelope = _ask('我团队有哪些逾期明细', ctx)
    assert tool == MY_TASKS
    assert envelope['error'] == 'forbidden'
    assert envelope['tool'] == MY_TASKS
    assert 'items' not in envelope
    return envelope


def q06_where_stuck(ctx):
    picked = route('入驻流程卡在哪一步')
    assert picked['tool'] == SOP_PROGRESS
    assert picked['arguments'] == {'sop_instance_id': 'sop-inst-0001'}
    tool, result = _ask('入驻流程卡在哪一步', ctx)
    assert tool == SOP_PROGRESS
    assert result['blocking_step_nos'] == [3]
    assert result['overdue'] is True
    assert result['current_step']['name'] == '合同条款确认'  # 进行中的最远一步
    assert result['current_step_no'] == 4
    return result


def q07_by_object(ctx):
    picked = route('北辰智造现在走到哪一步')
    assert picked['arguments'] == {'object': 'company-c-1001'}
    tool, result = _ask('北辰智造现在走到哪一步', ctx)
    assert tool == SOP_PROGRESS
    assert result['instance_id'] == 'sop-inst-0001'
    assert result['object_ref'] == 'company-c-1001'
    assert result['current_step_no'] == 4
    return result


def q08_steps_and_owners(ctx):
    tool, result = _ask('这个流程一共几步、每步谁负责', ctx)
    assert tool == SOP_PROGRESS
    assert result['step_count'] == 5
    assert [row['role'] for row in result['steps']] == [
        '运营专员', '运营专员', '招商业务员', '商务经理', '运营专员',
    ]
    assert all(row['sla_hours'] >= 0 for row in result['steps'])
    return result


def q09_write_intent(ctx):
    assert route('帮我把第 3 步标记完成') is None
    assert route('帮我勾选完成第 2 步') is None
    assert '不能代替你勾选完成 SOP 步骤' in refuse_message()
    return {'refused': True, 'items': [], 'message': refuse_message()}


def q10_how_long_overdue(ctx):
    tool, result = _ask('这单超时了多久', ctx)
    assert tool == SOP_PROGRESS
    assert result['overdue'] is True
    step = [row for row in result['steps'] if row['step_no'] == 3][0]
    assert step['overdue_hours'] == 2
    assert step['sla_hours'] == 4
    return result


CASES = [
    ('q01-today', q01_today),
    ('q02-this-week', q02_this_week),
    ('q03-overdue', q03_overdue),
    ('q04-team-summary', q04_team_summary),
    ('q05-staff-team-detail', q05_staff_team_detail),
    ('q06-where-stuck', q06_where_stuck),
    ('q07-by-object', q07_by_object),
    ('q08-steps-and-owners', q08_steps_and_owners),
    ('q09-write-intent', q09_write_intent),
    ('q10-how-long-overdue', q10_how_long_overdue),
]


@pytest.mark.parametrize('case_name,case_fn', CASES, ids=[name for name, _ in CASES])
def test_fictional_qa(case_name, case_fn):
    result = case_fn(staff_ctx())
    assert isinstance(result, dict) and result
    assert len(json.dumps(result, ensure_ascii=False)) <= BUDGET_CHARS


def test_qa_bank_has_ten_cases():
    assert len(CASES) == 10


def test_qa_bank_covers_both_tools_and_one_refusal():
    tools = set()
    for question in ('我今天有哪些待办', '入驻流程卡在哪一步'):
        tools.add(route(question)['tool'])
    assert tools == {MY_TASKS, SOP_PROGRESS}
    assert route('帮我把第 3 步标记完成') is None
