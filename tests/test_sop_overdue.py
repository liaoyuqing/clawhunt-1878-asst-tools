"""AC3：SOP 超时步骤 overdue=true，并带正向 / 反向对照。

夹具第 3 步 sla_hours=4 已过 6 小时 → overdue=true 且是卡点；
第 4 步 sla_hours=48 只过 2 小时 → overdue=false，这是反向对照，证明判定不是恒真。
"""
from __future__ import annotations

from datetime import timedelta

import pytest

from app.fixtures import SOP_INSTANCE_ID, SOP_OBJECT, build_deps, staff_ctx
from app.stubs.sop_engine import STATUS_DONE, SopInstance, SopStep, StubSopEngine
from app.tools.errors import ToolNotFoundError, ToolValidationError
from app.tools.sop_progress import lookup, run
from app.fixtures import NOW


def _steps(result):
    return {row['step_no']: row for row in result['steps']}


def test_overdue_step_is_flagged():
    result = run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID)
    step = _steps(result)[3]
    assert step['sla_hours'] == 4
    assert step['overdue'] is True
    assert step['status'] == 'blocked'
    assert step['overdue_hours'] == 2  # 时限 4 小时、已过 6 小时 → 晚 2 小时


def test_overdue_step_is_listed_as_blocking():
    result = run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID)
    assert result['blocking_step_nos'] == [3]
    assert result['overdue'] is True


def test_not_yet_due_step_is_false():
    result = run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID)
    step = _steps(result)[4]
    assert step['sla_hours'] == 48
    assert step['overdue'] is False
    assert step['overdue_hours'] == 0


def test_pending_step_is_not_judged():
    result = run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID)
    step = _steps(result)[5]
    assert step['status'] == 'pending'
    assert step['started_at'] is None
    assert step['overdue'] is False


def test_completed_steps_have_no_overdue():
    result = run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID)
    done = [row for row in result['steps'] if row['status'] == STATUS_DONE]
    assert [row['step_no'] for row in done] == [1, 2]
    assert all(row['overdue'] is False for row in done)


def test_late_completion_keeps_overdue_flag():
    """24 小时时限、30 小时才完成：历史步骤的晚交必须留着。"""
    engine = StubSopEngine([
        SopInstance(
            instance_id='sop-late',
            sop_name='会员企业入驻流程',
            version='v2.3',
            object_ref='company-c-9',
            created_at=NOW - timedelta(days=10),
            steps=[
                SopStep(1, '资料初审', '运营专员', 24, STATUS_DONE,
                        started_at=NOW - timedelta(days=10),
                        finished_at=NOW - timedelta(days=8, hours=18)),
            ],
        )
    ])
    result = run(staff_ctx(), engine, sop_instance_id='sop-late')
    step = _steps(result)[1]
    assert step['overdue'] is True
    assert step['overdue_hours'] == 6


def test_zero_sla_is_immediately_overdue():
    engine = StubSopEngine([
        SopInstance(
            instance_id='sop-zero',
            sop_name='临时审批流程',
            version='v0.1',
            object_ref=None,
            created_at=NOW,
            steps=[SopStep(1, '即办', '运营专员', 0, 'current', started_at=NOW - timedelta(minutes=5))],
        )
    ])
    result = run(staff_ctx(), engine, sop_instance_id='sop-zero')
    assert _steps(result)[1]['overdue'] is True


def test_lookup_by_object_finds_latest_instance():
    result = run(staff_ctx(), build_deps().engine, object=SOP_OBJECT)
    assert result['instance_id'] == SOP_INSTANCE_ID
    assert result['object_ref'] == SOP_OBJECT


def test_progress_carries_sop_name_and_version():
    result = run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID)
    assert result['sop'] == {'name': '会员企业入驻流程', 'version': 'v2.3'}
    assert result['step_count'] == 5
    assert result['completed_step_count'] == 2
    assert result['current_step_no'] == 4


def test_every_step_has_role_and_sla():
    result = run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID)
    for row in result['steps']:
        assert row['role']
        assert isinstance(row['sla_hours'], int)


def test_both_arguments_rejected():
    with pytest.raises(ToolValidationError) as caught:
        run(staff_ctx(), build_deps().engine, sop_instance_id=SOP_INSTANCE_ID, object=SOP_OBJECT)
    assert caught.value.field == 'sop_instance_id'


def test_missing_arguments_rejected():
    with pytest.raises(ToolValidationError):
        run(staff_ctx(), build_deps().engine)


def test_unknown_instance_is_not_found():
    with pytest.raises(ToolNotFoundError) as caught:
        run(staff_ctx(), build_deps().engine, sop_instance_id='sop-does-not-exist')
    assert caught.value.code == 'not_found'


def test_unknown_object_is_not_found():
    envelope = lookup(staff_ctx(), build_deps().engine, object='company-unknown')
    assert envelope['error'] == 'not_found'
    assert envelope['tool'] == 'sop_progress_lookup'
