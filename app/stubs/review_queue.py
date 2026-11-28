"""复核队列接口桩（S5-GW 的 AI 复核队列未上线前的替身）。

本单只读引用：复核待办与其他来源一起参与 my_tasks_lookup 的合并与排序，
工具不提供任何「通过 / 驳回」动作。
"""
from __future__ import annotations

from typing import List, Optional

from app.stubs.crm_todo import TodoItem

SOURCE_REVIEW = 'review'


class StubReviewQueue:
    name = 'stub-review-queue'

    def __init__(self, reviews: Optional[List[TodoItem]] = None) -> None:
        self._reviews: List[TodoItem] = list(reviews or [])

    def list_pending(self, user_id: str) -> List[TodoItem]:
        return [t for t in self._reviews if t.assignee_id == user_id]

    def list_pending_by_team(self, team_id: str) -> List[TodoItem]:
        return [t for t in self._reviews if t.team_id == team_id]
