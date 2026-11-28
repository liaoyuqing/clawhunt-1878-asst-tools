"""AC2：overdue 只含已过期，且按截止时间升序。

夹具里 5 条逾期 + 3 条未来，断言只回那 5 条、时间序列严格升序、
同一时刻按 id 升序（用一对同 due_at 的构造单独验证）；另配 limit 与窗口边界的反向对照。
"""
from __future__ import annotations

from datetime import timedelta

import pytest

from app.fixtures import NOW, build_deps, staff_ctx
from app.stubs.crm_todo import SOURCE_FOLLOW_UP, StubCrmTodo, TodoItem
from app.stubs.review_queue import StubReviewQueue
from app.stubs.sop_engine import StubSopEngine
from app.tools.errors import ToolValidationError
from app.tools.my_tasks import run
from app.tools.sources import SourceBundle
from app.timeutil import as_site


def _bundle(items):
    return SourceBundle(
        crm=StubCrmTodo(items),
        sop=StubSopEngine([]),
        reviews=StubReviewQueue([]),
        instances_provider=lambda: [],
    )


def test_overdue_returns_only_past_items():
    result = run(staff_ctx(), build_deps().bundle, due_range='overdue', limit=30)
    assert result['total_matched'] == 5
    assert len(result['items']) == 5
    assert all(as_site(row_due(row)) < NOW for row in result['items'])


def row_due(row):
    from datetime import datetime

    return datetime.fromisoformat(row['due_at'])


def test_overdue_is_sorted_ascending():
    result = run(staff_ctx(), build_deps().bundle, due_range='overdue', limit=30)
    dues = [row['due_at'] for row in result['items']]
    assert dues == sorted(dues)


def test_future_items_are_excluded():
    result = run(staff_ctx(), build_deps().bundle, due_range='overdue', limit=30)
    ids = {row['id'] for row in result['items']}
    for future_id in ('todo-0006', 'todo-0007'):
        assert future_id not in ids
    assert result['total_matched'] - len(ids) == 0


def test_due_exactly_now_is_not_overdue():
    boundary = TodoItem(
        id='todo-flag',
        source=SOURCE_FOLLOW_UP,
        title='恰好到点',
        due_at=NOW,
        assignee_id='u-1001',
        team_id='team-alpha',
    )
    result = run(staff_ctx(), _bundle([boundary]), due_range='overdue')
    assert result['items'] == []
    assert result['total_matched'] == 0


def test_completed_items_never_listed():
    result = run(staff_ctx(), build_deps().bundle, due_range='overdue', limit=30)
    assert 'todo-0009' not in {row['id'] for row in result['items']}


def test_same_due_at_breaks_tie_by_id():
    same = NOW - timedelta(hours=5)
    rows = [
        TodoItem('todo-b', SOURCE_FOLLOW_UP, 'B', same, 'u-1001', 'team-alpha'),
        TodoItem('todo-a', SOURCE_FOLLOW_UP, 'A', same, 'u-1001', 'team-alpha'),
        TodoItem('todo-c', SOURCE_FOLLOW_UP, 'C', same, 'u-1001', 'team-alpha'),
    ]
    first = run(staff_ctx(), _bundle(rows), due_range='overdue')
    second = run(staff_ctx(), _bundle(list(reversed(rows))), due_range='overdue')
    assert [r['id'] for r in first['items']] == ['todo-a', 'todo-b', 'todo-c']
    assert [r['id'] for r in second['items']] == ['todo-a', 'todo-b', 'todo-c']


def test_three_calls_are_stable():
    runs = [run(staff_ctx(), build_deps().bundle, due_range='overdue', limit=30) for _ in range(3)]
    assert runs[0] == runs[1] == runs[2]


def test_limit_takes_earliest_n():
    result = run(staff_ctx(), build_deps().bundle, due_range='overdue', limit=2)
    full = run(staff_ctx(), build_deps().bundle, due_range='overdue', limit=30)
    assert [r['id'] for r in result['items']] == [r['id'] for r in full['items'][:2]]
    assert result['total_matched'] == 5


def test_limit_bounds():
    assert len(run(staff_ctx(), build_deps().bundle, due_range='overdue', limit=30)['items']) <= 30
    for bad in (0, 31, -1):
        with pytest.raises(ToolValidationError) as caught:
            run(staff_ctx(), build_deps().bundle, due_range='overdue', limit=bad)
        assert caught.value.field == 'limit'


def test_custom_range_requires_dates():
    with pytest.raises(ToolValidationError) as caught:
        run(staff_ctx(), build_deps().bundle, due_range='custom')
    assert caught.value.field == 'start_date'


def test_custom_range_filters_window():
    result = run(
        staff_ctx(),
        build_deps().bundle,
        due_range='custom',
        start_date='2026-11-21',
        end_date='2026-11-24',
        limit=30,
    )
    dues = [row_due(row) for row in result['items']]
    assert dues == sorted(dues)
    assert all(row_due(row) >= row_due(result['items'][0]) for row in result['items'])
    assert result['window']['start'].startswith('2026-11-21')
    assert result['window']['end'].startswith('2026-11-25')


def test_today_range_covers_only_today():
    # today 是「今天到期」而不是「今天还没到点」：当天早些时候已过点的待办也算今天
    result = run(staff_ctx(), build_deps().bundle, due_range='today', limit=30)
    dues = [row_due(row) for row in result['items']]
    assert dues == sorted(dues)
    assert all(as_site(d).date() == as_site(NOW).date() for d in dues)
    assert [row['id'] for row in result['items']] == ['todo-0004', 'todo-0006']  # 09:30 已过点 + 16:00 未到点


def test_this_week_excludes_next_week():
    result = run(staff_ctx(), build_deps().bundle, due_range='this_week', limit=30)
    dues = [row_due(row) for row in result['items']]
    assert all(as_site(d) < as_site(NOW).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=7) for d in dues)
