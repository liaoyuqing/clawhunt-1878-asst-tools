"""三个待办来源的适配层：把桩的统一成同一形状再交给 my_tasks_lookup。

接入真实接口时只改这一层——工具实现不感知来源差异。
"""
from __future__ import annotations

from typing import Dict, List

from app.stubs.crm_todo import SOURCE_FOLLOW_UP, StubCrmTodo, TodoItem
from app.stubs.review_queue import SOURCE_REVIEW, StubReviewQueue
from app.stubs.sop_engine import StubSopEngine
from app.stubs.sop_todo import SOURCE_SOP_STEP
from app.stubs.sop_todo import project as project_sop

ALL_SOURCES = (SOURCE_FOLLOW_UP, SOURCE_SOP_STEP, SOURCE_REVIEW)


class SourceBundle:
    """按所有者（本人或团队）汇总所有来源的待办。"""

    def __init__(
        self,
        crm: StubCrmTodo,
        sop: StubSopEngine,
        reviews: StubReviewQueue,
        instances_provider,
    ) -> None:
        self.crm = crm
        self.sop = sop
        self.reviews = reviews
        self._instances_provider = instances_provider

    def for_self(self, user_id: str, source: str = 'all') -> List[TodoItem]:
        picked: List[TodoItem] = []
        if source in ('all', SOURCE_FOLLOW_UP):
            picked.extend(self.crm.list_follow_up(user_id))
        if source in ('all', SOURCE_REVIEW):
            picked.extend(self.reviews.list_pending(user_id))
        if source in ('all', SOURCE_SOP_STEP):
            picked.extend([t for t in project_sop(self._instances_provider()) if t.assignee_id == user_id])
        return picked

    def for_team(self, team_id: str, source: str = 'all') -> List[TodoItem]:
        picked: List[TodoItem] = []
        if source in ('all', SOURCE_FOLLOW_UP):
            picked.extend(self.crm.list_follow_up_by_team(team_id))
        if source in ('all', SOURCE_REVIEW):
            picked.extend(self.reviews.list_pending_by_team(team_id))
        if source in ('all', SOURCE_SOP_STEP):
            picked.extend([t for t in project_sop(self._instances_provider()) if t.team_id == team_id])
        return picked
