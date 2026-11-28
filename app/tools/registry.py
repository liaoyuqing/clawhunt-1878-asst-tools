"""工具注册表：名称、描述、参数 JSON Schema、只读标记。

导出格式对齐模型网关的 function-calling 约定（`{"type": "function", "function": {...}}`），
网关侧直接注册 `docs/tools-schema.json` 即可，不需要再写适配层。
两个工具都是 `readOnlyHint: true`，且注册表里不存在任何写方法。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from app.tools.errors import ToolPermissionError, ToolValidationError
from app.tools.my_tasks import DESCRIPTION as MY_TASKS_DESC
from app.tools.my_tasks import MAX_LIMIT, TOOL_NAME as MY_TASKS
from app.tools.my_tasks import lookup as my_tasks_lookup
from app.tools.sop_progress import DESCRIPTION as SOP_DESC
from app.tools.sop_progress import TOOL_NAME as SOP_PROGRESS
from app.tools.sop_progress import lookup as sop_progress_lookup

MY_TASKS_PARAMETERS: Dict[str, Any] = {
    'type': 'object',
    'additionalProperties': False,
    'properties': {
        'due_range': {
            'type': 'string',
            'enum': ['today', 'this_week', 'overdue', 'custom'],
            'description': '时间范围；custom 时 start_date 与 end_date 必填',
            'default': 'today',
        },
        'start_date': {'type': ['string', 'null'], 'description': 'YYYY-MM-DD，仅 custom 使用'},
        'end_date': {'type': ['string', 'null'], 'description': 'YYYY-MM-DD，仅 custom 使用'},
        'source': {
            'type': 'string',
            'enum': ['crm_follow_up', 'sop_step', 'review', 'all'],
            'description': '待办来源',
            'default': 'all',
        },
        'limit': {
            'type': 'integer',
            'minimum': 1,
            'maximum': MAX_LIMIT,
            'default': 15,
            'description': '最多返回条数，1..%d' % MAX_LIMIT,
        },
        'assignee': {
            'type': 'string',
            'enum': ['self', 'team'],
            'description': 'team 仅主管可用，且只返回逾期人数与条数',
            'default': 'self',
        },
    },
    'required': [],
}

SOP_PARAMETERS: Dict[str, Any] = {
    'type': 'object',
    'additionalProperties': False,
    'properties': {
        'sop_instance_id': {
            'type': ['string', 'null'],
            'description': 'SOP 实例 id；与 object 二选一',
        },
        'object': {
            'type': ['string', 'null'],
            'description': '关联对象标识，如 company_id；与 sop_instance_id 二选一',
        },
    },
    'required': [],
}

REGISTRY: Dict[str, Dict[str, Any]] = {
    MY_TASKS: {
        'name': MY_TASKS,
        'description': MY_TASKS_DESC,
        'parameters': MY_TASKS_PARAMETERS,
        'read_only': True,
        'returns_budget_chars': 2500,
    },
    SOP_PROGRESS: {
        'name': SOP_PROGRESS,
        'description': SOP_DESC,
        'parameters': SOP_PARAMETERS,
        'read_only': True,
        'returns_budget_chars': 2500,
    },
}


def names() -> List[str]:
    return list(REGISTRY)


def describe(name: str) -> Dict[str, Any]:
    if name not in REGISTRY:
        raise ToolValidationError(name, 'name', 'is not registered')
    return REGISTRY[name]


def openai_tools() -> List[Dict[str, Any]]:
    """OpenAI function-calling 风格的工具清单。"""
    out: List[Dict[str, Any]] = []
    for name in names():
        entry = REGISTRY[name]
        out.append(
            {
                'type': 'function',
                'function': {
                    'name': entry['name'],
                    'description': entry['description'],
                    'parameters': entry['parameters'],
                },
            }
        )
    return out


def dump_openai_tools() -> str:
    return json.dumps(openai_tools(), ensure_ascii=False, indent=2)


def dispatch(name: str, ctx, deps: Dict[str, Any], arguments: Dict[str, Any]) -> Dict[str, Any]:
    """统一入口：按名字路由到具体工具，未知名字与越权都返回结构化错误。"""
    from app.tools.errors import ToolError, serialize_error

    try:
        if name == MY_TASKS:
            return my_tasks_lookup(ctx, deps['bundle'], **arguments)
        if name == SOP_PROGRESS:
            return sop_progress_lookup(ctx, deps['engine'], **arguments)
        raise ToolValidationError(name, 'name', 'is not registered')
    except ToolError as exc:
        return serialize_error(exc)


def permission_error_names() -> List[str]:
    return [ToolPermissionError.code]
