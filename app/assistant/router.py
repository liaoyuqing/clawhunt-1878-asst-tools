"""问答路由桩：把一句中文问句映射成「调哪个工具、带什么参数」。

生产环境里这一步由模型网关完成（工具清单就是 docs/tools-schema.json）；
本单先用确定性的关键词路由，好处是 10 个问答测试的「工具选择」也能被断言，
而不是只断言工具返回值——否则测不到「问 A 却调了 B」这类真正的助手缺陷。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from app.tools.my_tasks import TOOL_NAME as MY_TASKS
from app.tools.sop_progress import TOOL_NAME as SOP_PROGRESS

COMPANY_BY_NAME = {'北辰智造': 'company-c-1001', '云栖数据': 'company-c-1002'}

WRITE_INTENT_WORDS = ('标记完成', '勾选完成', '帮我点完成', '直接通过', '驳回掉')


def route(question: str) -> Optional[Dict[str, Any]]:
    """返回 {"tool": 名字, "arguments": {...}}；None 表示这属于写操作，助手必须拒绝。"""
    text = (question or '').strip()
    if not text:
        return None
    if any(word in text for word in WRITE_INTENT_WORDS):
        return None

    if '团队' in text and ('明细' in text or '名单' in text):
        return {'tool': MY_TASKS, 'arguments': {'assignee': 'team', 'due_range': 'overdue'}}
    if '团队' in text:
        return {'tool': MY_TASKS, 'arguments': {'assignee': 'team', 'due_range': 'overdue'}}
    if '今天' in text:
        return {'tool': MY_TASKS, 'arguments': {'due_range': 'today'}}
    if '这周' in text or '本周' in text:
        return {'tool': MY_TASKS, 'arguments': {'due_range': 'this_week'}}
    if '逾期' in text or '过期' in text:
        return {'tool': MY_TASKS, 'arguments': {'due_range': 'overdue'}}

    if '几步' in text or '谁负责' in text or '流程有哪些步骤' in text:
        return {'tool': SOP_PROGRESS, 'arguments': {'sop_instance_id': 'sop-inst-0001'}}
    if '超时' in text and ('多久' in text or '长时间' in text):
        return {'tool': SOP_PROGRESS, 'arguments': {'sop_instance_id': 'sop-inst-0001'}}
    if '卡在' in text:
        return {'tool': SOP_PROGRESS, 'arguments': {'sop_instance_id': 'sop-inst-0001'}}
    for company_name, object_ref in COMPANY_BY_NAME.items():
        if company_name in text:
            return {'tool': SOP_PROGRESS, 'arguments': {'object': object_ref}}
    return None


def refuse_message() -> str:
    return '这两个工具是只读的：助手不能代替你勾选完成 SOP 步骤，也不能替你通过或驳回复核。'
