"""CRM 待办接口桩（S2-CRM 未上线前的替身）：跟进待办。

同样只有读取方法。真实接入时把 list_follow_up 换成 CRM 的待办分页接口即可，
字段名与工具层的取用口径一一对应，替换时不用改工具实现。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from app.timeutil import as_site

SOURCE_FOLLOW_UP = 'crm_follow_up'


@dataclass
class TodoItem:
    id: str
    source: str
    title: str
    due_at: datetime
    assignee_id: str
    team_id: str
    done: bool = False
    object_ref: Optional[str] = None

    def sort_key(self):
        return (as_site(self.due_at), self.id)


class StubCrmTodo:
    name = 'stub-crm-todo'

    def __init__(self, follow_up: Optional[List[TodoItem]] = None) -> None:
        self._follow_up: List[TodoItem] = list(follow_up or [])

    def list_follow_up(self, user_id: str) -> List[TodoItem]:
        return [t for t in self._follow_up if t.assignee_id == user_id]

    def list_follow_up_by_team(self, team_id: str) -> List[TodoItem]:
        return [t for t in self._follow_up if t.team_id == team_id]
