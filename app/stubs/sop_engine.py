"""SOP 引擎接口桩（S3-SOP 未上线前的替身）。

只提供读取：实例、步骤、时限。桩里没有任何写方法，
所以工具层即使想「替用户勾完成」也没有可调用的入口。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from app.stubs.object_index import instance_ids
from app.timeutil import as_site, iso, overdue_days, overdue_hours

STATUS_DONE = 'done'
STATUS_CURRENT = 'current'
STATUS_PENDING = 'pending'
STATUS_BLOCKED = 'blocked'


@dataclass
class SopStep:
    step_no: int
    name: str
    role: str
    sla_hours: int
    status: str = STATUS_PENDING
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    role_user: Optional[str] = None

    def due_at(self) -> Optional[datetime]:
        if self.started_at is None:
            return None
        return as_site(self.started_at) + timedelta(hours=self.sla_hours)


@dataclass
class SopInstance:
    instance_id: str
    sop_name: str
    version: str
    object_ref: Optional[str]
    created_at: datetime
    steps: List[SopStep] = field(default_factory=list)
    team_id: Optional[str] = None


class StubSopEngine:
    """按 instance_id 或关联对象（如 company_id）查 SOP 实例进度。"""

    name = 'stub-sop-engine'

    def __init__(self, instances: Optional[List[SopInstance]] = None) -> None:
        self._instances: Dict[str, SopInstance] = {}
        for item in instances or []:
            self._instances[item.instance_id] = item

    def get(self, instance_id: str) -> Optional[SopInstance]:
        return self._instances.get(instance_id)

    def latest_for_object(self, object_ref: str) -> Optional[SopInstance]:
        """按关联对象取最新实例：先走对象索引，索引里没有才回落到全表扫描。"""
        indexed = [self._instances[i] for i in instance_ids(object_ref) if i in self._instances]
        if not indexed:
            indexed = [i for i in self._instances.values() if i.object_ref == object_ref]
        if not indexed:
            return None
        indexed.sort(key=lambda i: (as_site(i.created_at), i.instance_id))
        return indexed[-1]

    def step_view(self, step: SopStep, now: datetime) -> Dict[str, object]:
        due = step.due_at()
        if step.status == STATUS_DONE and step.finished_at is not None:
            late = as_site(step.finished_at) > due if due else False
            hours = overdue_hours(due, step.finished_at) if due else 0
        elif step.started_at is not None:
            late = as_site(now) > due if due else False
            hours = overdue_hours(due, now) if due else 0
        else:
            # 未开始的步骤不判超时：还没轮到它，无从谈起逾期
            late = False
            hours = 0
        return {
            'step_no': step.step_no,
            'name': step.name,
            'role': step.role,
            'sla_hours': step.sla_hours,
            'status': step.status,
            'started_at': iso(step.started_at),
            'due_at': iso(due),
            'finished_at': iso(step.finished_at),
            'overdue': late,
            'overdue_hours': hours,
            'overdue_days': overdue_days(due, now) if late and step.finished_at is None else (
                overdue_days(due, step.finished_at) if late and due else 0
            ),
        }

    def progress(self, instance: SopInstance, now: datetime) -> Dict[str, object]:
        rows = [self.step_view(step, now) for step in sorted(instance.steps, key=lambda s: s.step_no)]
        current = [r for r in rows if r['status'] in (STATUS_CURRENT, STATUS_BLOCKED)]
        blocking = [r['step_no'] for r in rows if r['overdue'] and r['status'] != STATUS_DONE]
        completed = [r['step_no'] for r in rows if r['status'] == STATUS_DONE]
        return {
            'sop': {'name': instance.sop_name, 'version': instance.version},
            'instance_id': instance.instance_id,
            'object_ref': instance.object_ref,
            'started_at': iso(instance.created_at),
            'current_step_no': current[-1]['step_no'] if current else None,
            'current_step': current[-1] if current else None,
            'completed_step_nos': completed,
            'blocking_step_nos': blocking,
            'steps': rows,
            'overdue': bool(blocking),
            'step_count': len(rows),
            'completed_step_count': len(completed),
        }
