"""`my_tasks_lookup`：本人待办汇总（只读）。

口径（写死，不随调用变化）：
- 只查本人；`assignee='team'` 只有主管可用，业务员调用抛 ToolPermissionError，不降级；
- 主管走团队分支时只回人数与条数两个键，明细字段一个都不出现；
- 一律按截止时间升序，同一时刻按 id 升序，保证同一查询多次执行结果一致；
- `overdue` 只含 due_at 严格早于当前时刻的待办，恰好等于当前时刻不算逾期；
- 结果不超过 2500 字，超出时整条丢弃尾项并带 truncated / dropped。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.context import ToolContext
from app.stubs.crm_todo import TodoItem
from app.tools.budget import DEFAULT_BUDGET, truncate_to_budget
from app.tools.errors import ToolPermissionError, ToolValidationError
from app.tools.sources import ALL_SOURCES, SourceBundle
from app.timeutil import as_site, day_start, iso, overdue_days, parse_date, week_start

TOOL_NAME = 'my_tasks_lookup'
DUE_RANGES = ('today', 'this_week', 'overdue', 'custom')
ASSIGNEES = ('self', 'team')
DEFAULT_LIMIT = 15
MAX_LIMIT = 30

DESCRIPTION = (
    '汇总当前用户自己的待办：CRM 跟进、SOP 步骤、AI 复核队列三个来源合并，'
    '按截止时间升序返回。只读工具，不会修改任何待办状态，也不能替你勾选完成 SOP 步骤。'
    '主管可以传 assignee=team 查看团队逾期汇总，但只返回逾期人数与条数，不返回明细。'
)

SUMMARY_KEYS = frozenset({'overdue_headcount', 'overdue_item_count'})


def _check_limit(limit: Any) -> int:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ToolValidationError(TOOL_NAME, 'limit', 'expects an integer')
    if limit < 1 or limit > MAX_LIMIT:
        raise ToolValidationError(
            TOOL_NAME, 'limit', 'must be within 1..%d, got %d' % (MAX_LIMIT, limit)
        )
    return limit


def _window(
    due_range: str, start_date: Optional[str], end_date: Optional[str], now: datetime
) -> tuple:
    """把 due_range 翻译成 [low, high) 半开区间；None 表示该侧不设限。"""
    if due_range == 'today':
        low = day_start(now)
        return low, low + timedelta(days=1)
    if due_range == 'this_week':
        low = week_start(now)
        return low, low + timedelta(days=7)
    if due_range == 'overdue':
        return None, as_site(now)
    if due_range == 'custom':
        if not start_date or not end_date:
            raise ToolValidationError(
                TOOL_NAME, 'start_date', 'is required when due_range=custom'
            )
        low = day_start(parse_date(start_date, 'start_date'))
        end = day_start(parse_date(end_date, 'end_date'))
        if end < low:
            raise ToolValidationError(TOOL_NAME, 'end_date', 'must not be earlier than start_date')
        return low, end + timedelta(days=1)
    raise ToolValidationError(TOOL_NAME, 'due_range', 'must be one of today/this_week/overdue/custom')


def _in_window(item: TodoItem, low: Optional[datetime], high: Optional[datetime], strict: bool) -> bool:
    due = as_site(item.due_at)
    if low is not None and due < low:
        return False
    if high is not None:
        if strict:
            if not due < high:
                return False
        elif due >= high:
            return False
    return True


def _team_summary(bundle: SourceBundle, ctx: ToolContext, source: str, low, high) -> Dict[str, Any]:
    """主管汇总：只算逾期。返回体的键集合恰好等于 SUMMARY_KEYS。"""
    rows = [t for t in bundle.for_team(ctx.team_id, source) if not t.done]
    overdue_rows = [t for t in rows if as_site(t.due_at) < as_site(ctx.now)]
    return {
        'overdue_headcount': len({t.assignee_id for t in overdue_rows}),
        'overdue_item_count': len(overdue_rows),
    }


def run(
    ctx: ToolContext,
    bundle: SourceBundle,
    due_range: str = 'today',
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    source: str = 'all',
    limit: int = DEFAULT_LIMIT,
    assignee: str = 'self',
    budget: int = DEFAULT_BUDGET,
) -> Dict[str, Any]:
    if assignee not in ASSIGNEES:
        raise ToolValidationError(TOOL_NAME, 'assignee', 'must be self or team')
    if due_range not in DUE_RANGES:
        raise ToolValidationError(TOOL_NAME, 'due_range', 'must be today/this_week/overdue/custom')
    if source != 'all' and source not in ALL_SOURCES:
        raise ToolValidationError(TOOL_NAME, 'source', 'unknown source %r' % (source,))
    limit = _check_limit(limit)

    # 越权判定放在最前面，且不读任何数据：业务员永远看不到团队数字
    if assignee == 'team' and not ctx.is_manager:
        raise ToolPermissionError(TOOL_NAME)

    low, high = _window(due_range, start_date, end_date, ctx.now)
    if assignee == 'team':
        return _team_summary(bundle, ctx, source, low, high)

    rows = [t for t in bundle.for_self(ctx.user_id, source) if not t.done]
    strict = due_range == 'overdue'
    hit = [t for t in rows if _in_window(t, low, high, strict)]
    hit.sort(key=lambda t: (as_site(t.due_at), t.id))
    selected = hit[:limit]

    items: List[Dict[str, Any]] = []
    for item in selected:
        due = as_site(item.due_at)
        late = due < as_site(ctx.now)
        items.append(
            {
                'id': item.id,
                'source': item.source,
                'title': item.title,
                'due_at': iso(due),
                'overdue': late,
                'overdue_days': overdue_days(due, ctx.now) if late else 0,
                'assignee': item.assignee_id,
                'object_ref': item.object_ref,
            }
        )

    payload: Dict[str, Any] = {
        'tool': TOOL_NAME,
        'due_range': due_range,
        'source': source,
        'assignee': 'self',
        'window': {'start': iso(low), 'end': iso(high)},
        'total_matched': len(hit),
        'items': items,
        'note': '只读结果，不修改任何待办状态',
    }
    return truncate_to_budget(payload, budget)


def lookup(ctx: ToolContext, bundle: SourceBundle, **kwargs: Any) -> Dict[str, Any]:
    """注册表暴露的入口：捕获 ToolError 并序列化，业务层不会看到未处理异常。"""
    from app.tools.errors import ToolError, serialize_error

    try:
        return run(ctx, bundle, **kwargs)
    except ToolError as exc:
        return serialize_error(exc)
