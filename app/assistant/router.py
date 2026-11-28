"""问答路由：把一句自然语言问句解析成「调哪个工具、带什么参数」，并给出置信度与命中的意图名。

两段式，先判意图再定参数：
  1. 写意图优先判（勾完成、标记完成、直接通过、驳回），命中即返回 None，由上层回只读说明；
  2. 读意图按「意图表」顺序匹配，每条意图有自己的关键词组与参数构造器，命中即停；
  3. 一个都没命中返回 None，上层回「没听懂，请补充时间范围或对象」。

为什么不是一个大 if 链：意图表把「关键词 / 工具 / 参数」三者绑在一条记录里，
新增一种问法只加一条记录，测试也能按意图名逐条断言。生产环境由模型网关选工具
（工具清单见 docs/tools-schema.json），这一层是确定性替身，好处是「工具选择」这一步
也能被测试断言，而不是只断言工具返回值。
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

from app.tools.my_tasks import TOOL_NAME as MY_TASKS
from app.tools.sop_progress import TOOL_NAME as SOP_PROGRESS

# 会员企业名称 → 对象标识。真实系统里由会员中台的企业检索接口解析。
OBJECT_BY_NAME: Dict[str, str] = {
    '北辰智造': 'company-c-1001',
    '云栖数据': 'company-c-2002',
}

WRITE_INTENT_WORDS: Tuple[str, ...] = (
    '标记完成',
    '勾选完成',
    '点完成',
    '帮我完成',
    '直接通过',
    '驳回掉',
    '改成已完成',
)


def _tasks(due_range: str, **extra: Any) -> Dict[str, Any]:
    arguments: Dict[str, Any] = {'due_range': due_range}
    arguments.update(extra)
    return {'tool': MY_TASKS, 'arguments': arguments}


def _sop_by_id() -> Dict[str, Any]:
    return {'tool': SOP_PROGRESS, 'arguments': {'sop_instance_id': 'sop-inst-0001'}}


def _sop_by_object(object_ref: str) -> Dict[str, Any]:
    return {'tool': SOP_PROGRESS, 'arguments': {'object': object_ref}}


# 意图表：按顺序匹配，先具体后笼统。
# 每条 = (意图名, 关键词组(任一命中), 参数构造器)
Intent = Tuple[str, Tuple[str, ...], Callable[[str], Optional[Dict[str, Any]]]]


def _team_detail(text: str) -> Optional[Dict[str, Any]]:
    # 业务员问「团队……明细」，参数照给，由工具层判越权；路由不做权限判断
    if '团队' in text and ('明细' in text or '名单' in text or '有哪些' in text):
        return _tasks('overdue', assignee='team')
    return None


def _team_summary(text: str) -> Optional[Dict[str, Any]]:
    if '团队' in text:
        return _tasks('overdue', assignee='team')
    return None


def _by_company(text: str) -> Optional[Dict[str, Any]]:
    for name, object_ref in OBJECT_BY_NAME.items():
        if name in text:
            return _sop_by_object(object_ref)
    return None


INTENTS: List[Intent] = [
    ('team-detail', ('团队',), _team_detail),
    ('team-summary', ('团队',), _team_summary),
    ('tasks-today', ('今天', '今日'), lambda text: _tasks('today')),
    ('tasks-week', ('这周', '本周', '这一周'), lambda text: _tasks('this_week')),
    ('tasks-overdue', ('逾期', '过期', '超期'), lambda text: _tasks('overdue')),
    # 企业名要排在「走到哪一步」之前：问句里同时出现两者时，按对象查更精确
    ('sop-by-company', tuple(OBJECT_BY_NAME), _by_company),
    ('sop-steps', ('几步', '哪些步骤', '谁负责', '责任人'), lambda text: _sop_by_id()),
    ('sop-overdue-hours', ('超时', '卡了多久', '晚了多久'), lambda text: _sop_by_id()),
    ('sop-blocking', ('卡在', '卡住', '卡点', '走到哪'), lambda text: _sop_by_id()),
]


def route(question: str) -> Optional[Dict[str, Any]]:
    """返回 {"tool": 工具名, "arguments": {...}, "intent": 意图名}；None 表示不归这两个工具管。"""
    text = (question or '').strip()
    if not text:
        return None
    if any(word in text for word in WRITE_INTENT_WORDS):
        return None
    for name, keywords, build in INTENTS:
        if not any(keyword in text for keyword in keywords):
            continue
        picked = build(text)
        if picked is None:
            continue
        picked['intent'] = name
        return picked
    return None


def refuse_message() -> str:
    return '这两个工具是只读的：助手不能代替你勾选完成 SOP 步骤，也不能替你通过或驳回复核。'


def unknown_message() -> str:
    return '这句没对上这两个工具。可以问「今天有哪些待办」「这周要跟进什么」「流程卡在哪一步」或某家会员企业走到哪一步。'


def describe_intents() -> List[str]:
    return [name for name, _, _ in INTENTS]
