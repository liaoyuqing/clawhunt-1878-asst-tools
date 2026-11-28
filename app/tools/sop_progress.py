"""`sop_progress_lookup`：SOP 实例进度与超时判定（只读）。

口径：
- 入参二选一：`sop_instance_id`，或关联对象 `object`（如 company_id，取该对象最新实例）；
- 每步按「开始时间 + sla_hours」判超时，未开始的步骤不判超时；
- 已完成但晚于时限完成的步骤同样保留超时标记，复盘时能看到当年卡在哪一步；
- 卡点步骤 = 已超时且未完成的步骤；有卡点即 overdue=true；
- 结果不超过 2500 字，超出时整条丢弃尾项并带 truncated / dropped。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from app.context import ToolContext
from app.stubs.sop_engine import StubSopEngine
from app.tools.budget import DEFAULT_BUDGET, truncate_to_budget
from app.tools.errors import ToolNotFoundError, ToolValidationError
from app.timeutil import iso

TOOL_NAME = 'sop_progress_lookup'

DESCRIPTION = (
    '查询一个 SOP 实例走到哪一步：SOP 名称与版本、当前步骤、已完成步骤、卡点步骤、'
    '每步负责人角色与时限（小时）、以及是否超时。只读工具：助手不能代替用户勾选完成 SOP 步骤，'
    '查询不会改变任何步骤状态。'
)


def run(
    ctx: ToolContext,
    engine: StubSopEngine,
    sop_instance_id: Optional[str] = None,
    object: Optional[str] = None,
    budget: int = DEFAULT_BUDGET,
) -> Dict[str, Any]:
    has_id = bool(sop_instance_id)
    has_object = bool(object)
    if has_id and has_object:
        raise ToolValidationError(
            TOOL_NAME, 'sop_instance_id', 'pass either sop_instance_id or object, not both'
        )
    if not has_id and not has_object:
        raise ToolValidationError(TOOL_NAME, 'sop_instance_id', 'is required unless object is given')

    instance = None
    if has_id:
        instance = engine.get(str(sop_instance_id))
        if instance is None:
            raise ToolNotFoundError(TOOL_NAME, 'sop_instance_id=%s' % (sop_instance_id,))
    else:
        instance = engine.latest_for_object(str(object))
        if instance is None:
            raise ToolNotFoundError(TOOL_NAME, 'object=%s' % (object,))

    progress = engine.progress(instance, ctx.now)
    steps = progress.pop('steps')
    blocking = list(progress['blocking_step_nos'])

    payload: Dict[str, Any] = {
        'tool': TOOL_NAME,
        'sop': progress['sop'],
        'instance_id': progress['instance_id'],
        'object_ref': progress['object_ref'],
        'started_at': progress['started_at'],
        'current_step_no': progress['current_step_no'],
        'current_step': progress['current_step'],
        'completed_step_nos': progress['completed_step_nos'],
        'blocking_step_nos': blocking,
        'overdue': bool(blocking),
        'step_count': progress['step_count'],
        'completed_step_count': progress['completed_step_count'],
        'items': steps,
        'note': '只读结果，不能代替用户勾选完成 SOP 步骤',
    }
    return _finish(payload, budget)


def _finish(payload: Dict[str, Any], budget: int) -> Dict[str, Any]:
    """这里的明细键叫 steps，用 items 的预算切分后改名回 steps。"""
    trimmed = truncate_to_budget(payload, budget, items_key='items')
    trimmed['steps'] = trimmed.pop('items')
    trimmed['truncated'] = trimmed.get('truncated', False)
    return trimmed


def lookup(ctx: ToolContext, engine: StubSopEngine, **kwargs: Any) -> Dict[str, Any]:
    """注册表暴露的入口：只读、异常序列化。"""
    from app.tools.errors import ToolError, serialize_error

    try:
        return run(ctx, engine, **kwargs)
    except ToolError as exc:
        return serialize_error(exc)
