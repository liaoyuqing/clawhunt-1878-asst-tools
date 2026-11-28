"""2500 字预算：整条丢弃尾项，不截半个字符串。

两条主用例：内容约 2400 字时原样返回（truncated=False）；约 3000 字时被丢弃尾项
（truncated=True 且 dropped>0），并且返回体仍然是一个能被 json.loads 完整解析的对象。
"""
from __future__ import annotations

import json

from datetime import timedelta

import pytest

from app.fixtures import NOW, _item, staff_ctx
from app.stubs.crm_todo import SOURCE_FOLLOW_UP, StubCrmTodo
from app.stubs.review_queue import StubReviewQueue
from app.stubs.sop_engine import StubSopEngine
from app.tools.budget import DEFAULT_BUDGET, measure, truncate_to_budget
from app.tools.my_tasks import run
from app.tools.sources import SourceBundle
from app.tools.sop_progress import run as sop_run


def _bundle(rows):
    return SourceBundle(
        crm=StubCrmTodo(rows),
        sop=StubSopEngine([]),
        reviews=StubReviewQueue([]),
        instances_provider=lambda: [],
    )


def _rows(count: int):
    return [
        _item(
            'todo-%04d' % i,
            SOURCE_FOLLOW_UP,
            '回访客户 %02d：确认续约与场地档期' % i,
            NOW - timedelta(hours=i + 1),
            'u-1001',
            'team-alpha',
        )
        for i in range(count)
    ]


def test_small_result_is_untouched():
    result = run(staff_ctx(), _bundle(_rows(11)), due_range='overdue', limit=30)
    size = measure(result)
    assert size <= DEFAULT_BUDGET
    assert size >= 2300  # 2406 字：贴着上限但没越线，正是要保住的那一档
    assert result['truncated'] is False
    assert result['dropped'] == 0
    assert len(result['items']) == 11


def test_large_result_drops_tail():
    result = run(staff_ctx(), _bundle(_rows(14)), due_range='overdue', limit=30)
    assert measure(result) <= DEFAULT_BUDGET
    assert result['truncated'] is True
    assert result['dropped'] > 0
    assert result['item_count'] == 14
    assert len(result['items']) + result['dropped'] == 14


def test_truncated_payload_still_parses():
    result = run(staff_ctx(), _bundle(_rows(14)), due_range='overdue', limit=30)
    text = json.dumps(result, ensure_ascii=False)
    again = json.loads(text)
    assert again['truncated'] is True
    assert isinstance(again['items'], list)
    assert text.endswith('}')  # 不是被砍半的字符串


def test_dropped_items_are_the_tail():
    full = run(staff_ctx(), _bundle(_rows(14)), due_range='overdue', limit=30, budget=100000)
    cut = run(staff_ctx(), _bundle(_rows(14)), due_range='overdue', limit=30)
    kept_ids = [row['id'] for row in cut['items']]
    full_ids = [row['id'] for row in full['items']]
    assert kept_ids == full_ids[:len(kept_ids)]  # 保留的是头部，丢掉的是尾部
    assert len(kept_ids) + cut['dropped'] == len(full_ids)


def test_custom_budget_is_respected():
    payload = {'tool': 'x', 'items': [{'id': str(i), 'title': '标题' * 5} for i in range(20)]}
    small = truncate_to_budget(payload, budget=400)
    assert measure(small) <= 400
    assert small['truncated'] is True


def test_sop_result_within_budget():
    from app.fixtures import build_deps, SOP_INSTANCE_ID

    result = sop_run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID)
    assert measure(result) <= DEFAULT_BUDGET
    assert result['truncated'] is False
    assert len(result['steps']) == 5


def test_sop_result_drops_steps_when_over_budget():
    from app.fixtures import build_deps, SOP_INSTANCE_ID

    result = sop_run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID, budget=1200)
    assert measure(result) <= 1200
    assert result['truncated'] is True
    assert result['steps'] != [] or result['dropped'] == 5
