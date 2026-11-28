"""把 SOP 引擎的步骤投影成待办（source=sop_step）。

真实系统里 SOP 步骤待办由工作台定时物化到一张待办表；本单先用投影桩，
投影规则写死：未完成且已开始的步骤才有截止时间，未开始的步骤不产生待办，
因此不会出现「还没轮到就已经逾期」的噪声。
"""
from __future__ import annotations

from datetime import timedelta
from typing import Iterable, List

from app.stubs.crm_todo import TodoItem
from app.stubs.sop_engine import STATUS_DONE, STATUS_PENDING, SopInstance, SopStep
from app.timeutil import as_site

SOURCE_SOP_STEP = 'sop_step'


def _due(step: SopStep):
    if step.started_at is None:
        return None
    return as_site(step.started_at) + timedelta(hours=step.sla_hours)


def project(instances: Iterable[SopInstance]) -> List[TodoItem]:
    rows: List[TodoItem] = []
    for instance in instances:
        for step in instance.steps:
            if step.status in (STATUS_DONE, STATUS_PENDING) or step.started_at is None:
                continue
            due = _due(step)
            if due is None:
                continue
            rows.append(
                TodoItem(
                    id='sop-%s-%02d' % (instance.instance_id, step.step_no),
                    source=SOURCE_SOP_STEP,
                    title='%s / 第 %d 步 %s' % (instance.sop_name, step.step_no, step.name),
                    due_at=due,
                    assignee_id=str(step.role_user or ''),
                    team_id=str(instance.team_id or ''),
                    done=False,
                    object_ref=instance.object_ref,
                )
            )
    return rows
