"""结果字数预算：整条丢弃尾项，不截半个 JSON。

做法：先把结果按既定顺序（一律按截止时间升序、同一时刻按 id 升序）排好，
再自尾向前整条丢弃，直到序列化后的长度落入预算。
返回体始终带 truncated 与 dropped，调用方与前端都能看出「还有多少没显示」。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

DEFAULT_BUDGET = 2500


def measure(payload: Dict[str, Any]) -> int:
    return len(json.dumps(payload, ensure_ascii=False))


def truncate_to_budget(
    obj: Dict[str, Any],
    budget: int = DEFAULT_BUDGET,
    items_key: str = 'items',
) -> Dict[str, Any]:
    """按条丢弃 obj[items_key] 的尾项，使序列化长度不超过 budget。"""
    payload: Dict[str, Any] = dict(obj)
    rows: List[Dict[str, Any]] = list(payload.get(items_key) or [])
    payload['item_count'] = len(rows)
    payload['truncated'] = False
    payload['dropped'] = 0
    payload[items_key] = rows
    if measure(payload) <= budget:
        return payload
    dropped = 0
    while rows and measure(payload) > budget:
        rows.pop()
        dropped += 1
        payload[items_key] = rows
        payload['truncated'] = True
        payload['dropped'] = dropped
    while measure(payload) > budget and payload.get('note'):
        payload['note'] = ''
    return payload
