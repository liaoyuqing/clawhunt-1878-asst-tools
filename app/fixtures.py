"""固定夹具：全部为虚构的会员企业、人员与待办，时间基准固定，结果可复现。

时间基准 NOW 取固定值而不是「运行到此刻」，这样同一份用例在任何机器、任何一天跑
结果都一致；站点时区 Asia/Shanghai（UTC+8）。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.context import ROLE_MANAGER, ROLE_STAFF, ToolContext
from app.stubs.crm_todo import SOURCE_FOLLOW_UP, StubCrmTodo, TodoItem
from app.stubs.review_queue import SOURCE_REVIEW, StubReviewQueue
from app.stubs.sop_engine import (
    STATUS_BLOCKED,
    STATUS_CURRENT,
    STATUS_DONE,
    STATUS_PENDING,
    SopInstance,
    SopStep,
    StubSopEngine,
)
from app.timeutil import SITE_TZ

NOW = datetime(2026, 11, 24, 10, 0, 0, tzinfo=SITE_TZ)
TEAM_ALPHA = 'team-alpha'
TEAM_BETA = 'team-beta'
ORG_ID = 'org-fictional'

USER_STAFF = 'u-1001'        # 招商业务员，属 team-alpha
USER_MANAGER = 'u-1002'      # 团队主管，属 team-alpha
USER_STAFF_B = 'u-1003'      # 另一位招商业务员，属 team-alpha
USER_OUTSIDER = 'u-2001'     # team-beta 的业务员，用于跨团队隔离

SOP_INSTANCE_ID = 'sop-inst-0001'
SOP_OBJECT = 'company-c-1001'


def _ctx(user_id: str, role: str, team_id: str = TEAM_ALPHA, now: datetime = NOW) -> ToolContext:
    return ToolContext(user_id=user_id, role=role, org_id=ORG_ID, team_id=team_id, now=now)


def staff_ctx(now: datetime = NOW) -> ToolContext:
    return _ctx(USER_STAFF, ROLE_STAFF, TEAM_ALPHA, now)


def manager_ctx(now: datetime = NOW) -> ToolContext:
    return _ctx(USER_MANAGER, ROLE_MANAGER, TEAM_ALPHA, now)


def outsider_ctx(now: datetime = NOW) -> ToolContext:
    return _ctx(USER_OUTSIDER, ROLE_STAFF, TEAM_BETA, now)


def _item(tid: str, source: str, title: str, due: datetime, user: str, team: str, object_ref=None, done=False):
    return TodoItem(
        id=tid,
        source=source,
        title=title,
        due_at=due,
        assignee_id=user,
        team_id=team,
        done=done,
        object_ref=object_ref,
    )


def follow_up_items():
    return [
        # 5 条逾期（相对 NOW=2026-11-24 10:00）
        _item('todo-0001', SOURCE_FOLLOW_UP, '回访北辰智造续约意向', NOW - timedelta(days=3), USER_STAFF, TEAM_ALPHA),
        _item('todo-0003', SOURCE_FOLLOW_UP, '补齐云栖数据入驻材料', NOW - timedelta(days=4, hours=18, minutes=30), USER_STAFF, TEAM_ALPHA),
        _item('todo-0004', SOURCE_FOLLOW_UP, '确认锦川物流场地档期', NOW - timedelta(minutes=30), USER_STAFF, TEAM_ALPHA),
        # 3 条未到期
        _item('todo-0006', SOURCE_FOLLOW_UP, '准备恒美医疗方案初稿', NOW + timedelta(hours=6), USER_STAFF, TEAM_ALPHA),
        _item('todo-0007', SOURCE_FOLLOW_UP, '安排蓝湾生物走访', NOW + timedelta(days=1, hours=1), USER_STAFF, TEAM_ALPHA),
        # 已完成，不应出现在任何待办查询里
        _item('todo-0009', SOURCE_FOLLOW_UP, '已完成的旧回访', NOW - timedelta(days=6), USER_STAFF, TEAM_ALPHA, done=True),
        # 同团队另一位业务员的逾期
        _item('todo-0011', SOURCE_FOLLOW_UP, '回访启明装备', NOW - timedelta(days=2), USER_STAFF_B, TEAM_ALPHA),
        _item('todo-0012', SOURCE_FOLLOW_UP, '确认启明装备合同条款', NOW - timedelta(days=1), USER_STAFF_B, TEAM_ALPHA),
        # 另一团队，不应被 team-alpha 汇总到
        _item('todo-0021', SOURCE_FOLLOW_UP, 'beta 团队跟进', NOW - timedelta(days=9), USER_OUTSIDER, TEAM_BETA),
    ]


def review_items():
    return [
        _item('todo-0002', SOURCE_REVIEW, '复核北辰智造会员等级调整', NOW - timedelta(hours=16), USER_STAFF, TEAM_ALPHA),
        _item('todo-0005', SOURCE_REVIEW, '复核云栖数据资源对接申请', NOW - timedelta(days=4), USER_STAFF, TEAM_ALPHA),
        _item('todo-0013', SOURCE_REVIEW, '复核锦川物流服务包变更', NOW - timedelta(days=3, hours=4), USER_STAFF_B, TEAM_ALPHA),
    ]


def sop_instances():
    return [
        SopInstance(
            instance_id=SOP_INSTANCE_ID,
            sop_name='会员企业入驻流程',
            version='v2.3',
            object_ref=SOP_OBJECT,
            created_at=NOW - timedelta(days=6),
            team_id=TEAM_ALPHA,
            steps=[
                SopStep(1, '资料初审', '运营专员', 24, STATUS_DONE,
                        started_at=NOW - timedelta(days=6), finished_at=NOW - timedelta(days=5, hours=6)),
                SopStep(2, '资质核验', '运营专员', 48, STATUS_DONE,
                        started_at=NOW - timedelta(days=5, hours=6), finished_at=NOW - timedelta(days=3, hours=10)),
                # 卡点：时限 4 小时，已过 6 小时
                SopStep(3, '场地勘察排期', '招商业务员', 4, STATUS_BLOCKED,
                        started_at=NOW - timedelta(hours=6), role_user=USER_STAFF_B),
                # 反向对照：时限 48 小时，只过了 2 小时，不应判超时
                SopStep(4, '合同条款确认', '商务经理', 48, STATUS_CURRENT,
                        started_at=NOW - timedelta(hours=2), role_user=USER_STAFF),
                SopStep(5, '开通账号与权限', '运营专员', 24, STATUS_PENDING),
            ],
        ),
        SopInstance(
            instance_id='sop-inst-0002',
            sop_name='会员企业入驻流程',
            version='v2.2',
            object_ref='company-c-2002',
            created_at=NOW - timedelta(days=30),
            team_id=TEAM_BETA,
            steps=[SopStep(1, '资料初审', '运营专员', 24, STATUS_DONE,
                          started_at=NOW - timedelta(days=30), finished_at=NOW - timedelta(days=29))],
        ),
    ]


class Deps:
    """一次装配：三个桩 + 来源聚合，工具调用只依赖这一个对象。"""

    def __init__(self) -> None:
        self.crm = StubCrmTodo(follow_up_items())
        self.reviews = StubReviewQueue(review_items())
        self.engine = StubSopEngine(sop_instances())
        from app.tools.sources import SourceBundle

        self.bundle = SourceBundle(
            crm=self.crm,
            sop=self.engine,
            reviews=self.reviews,
            instances_provider=lambda: list(self.engine._instances.values()),  # noqa: SLF001
        )

    def as_tool_deps(self):
        return {'bundle': self.bundle, 'engine': self.engine}


def build_deps() -> Deps:
    return Deps()
