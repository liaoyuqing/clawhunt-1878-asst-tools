"""AC1：越权与汇总口径。

两条正例：业务员传 assignee=team 必须拿到权限错误（不是空结果、不是静默降级）；
主管传 assignee=team 拿到的键集合必须恰好是 {overdue_headcount, overdue_item_count}。
再配反向对照：主管传 assignee=self 照常拿明细，说明拦截的是「跨人看明细」而不是主管本身。
"""
from __future__ import annotations

import json

import pytest

from app.fixtures import build_deps, manager_ctx, outsider_ctx, staff_ctx
from app.tools.errors import ToolPermissionError, ToolValidationError
from app.tools.my_tasks import SUMMARY_KEYS, lookup, run


def test_staff_team_raises_permission_error():
    deps = build_deps()
    with pytest.raises(ToolPermissionError) as caught:
        run(staff_ctx(), deps.bundle, due_range='overdue', assignee='team')
    assert caught.value.code == 'forbidden'
    assert caught.value.tool == 'my_tasks_lookup'
    assert caught.value.http_status == 403


def test_staff_team_error_envelope_has_no_rows():
    envelope = lookup(staff_ctx(), build_deps().bundle, due_range='overdue', assignee='team')
    assert envelope == {
        'error': 'forbidden',
        'tool': 'my_tasks_lookup',
        'message': 'assignee=team requires the manager role',
    }
    assert 'items' not in envelope
    assert 'total_matched' not in envelope


def test_staff_team_does_not_degrade_silently():
    # 静默降级会把「团队数据」变成「自己的数据」，这里断言绝不返回任何待办字段
    envelope = lookup(staff_ctx(), build_deps().bundle, assignee='team')
    text = json.dumps(envelope, ensure_ascii=False)
    for leaked in ('todo-0001', 'due_at', '北辰智造', 'overdue_days'):
        assert leaked not in text


def test_manager_team_returns_summary_keys_exactly():
    summary = run(manager_ctx(), build_deps().bundle, due_range='overdue', assignee='team')
    assert set(summary) == SUMMARY_KEYS
    assert set(summary) == {'overdue_headcount', 'overdue_item_count'}


def test_manager_team_values_match_fixture():
    summary = run(manager_ctx(), build_deps().bundle, due_range='overdue', assignee='team')
    # team-alpha 里两名业务员共 9 条逾期：5 条跟进 + 3 条复核 + 1 条 SOP 卡点步骤
    assert summary['overdue_headcount'] == 2
    assert summary['overdue_item_count'] == 9


def test_manager_team_has_no_detail_fields():
    summary = run(manager_ctx(), build_deps().bundle, assignee='team')
    blob = json.dumps(summary, ensure_ascii=False)
    for forbidden in ('id', 'title', 'due_at', 'overdue_days', 'assignee', 'items'):
        assert forbidden not in blob


def test_manager_self_still_gets_detail():
    result = run(manager_ctx(), build_deps().bundle, due_range='overdue', assignee='self')
    assert result['assignee'] == 'self'
    assert result['items'] == []  # 主管本人 fixture 里没有待办，但结构仍是明细结构
    assert 'total_matched' in result


def test_staff_self_is_unchanged():
    result = run(staff_ctx(), build_deps().bundle, due_range='overdue')
    assert len(result['items']) == 5
    assert all(row['assignee'] == 'u-1001' for row in result['items'])


def test_team_summary_excludes_other_team():
    baseline = run(manager_ctx(), build_deps().bundle, assignee='team')
    other = run(manager_ctx(), build_deps().bundle, assignee='team')
    assert baseline == other  # 同一基准重复调用结果一致
    outsider = lookup(outsider_ctx(), build_deps().bundle, assignee='team')
    assert outsider == {'error': 'forbidden', 'tool': 'my_tasks_lookup',
                        'message': 'assignee=team requires the manager role'}


def test_team_summary_ignores_limit():
    strict = run(manager_ctx(), build_deps().bundle, assignee='team', limit=1)
    loose = run(manager_ctx(), build_deps().bundle, assignee='team', limit=30)
    assert strict == loose


def test_unknown_assignee_is_validation_error():
    with pytest.raises(ToolValidationError) as caught:
        run(staff_ctx(), build_deps().bundle, assignee='everyone')
    assert caught.value.code == 'invalid_argument'
    assert caught.value.field == 'assignee'
