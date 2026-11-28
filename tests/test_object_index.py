"""关联对象 → SOP 实例的解析（`object` 参数靠这一层落地）。

这层是 `sop_progress_lookup(object=...)` 能成立的前提：只有 sop_instance_id 时工具不需要它，
一旦传的是会员企业标识，就必须先由索引把对象解析成实例 id，再去取进度。
"""
from __future__ import annotations

from datetime import timedelta

from app.fixtures import NOW, build_deps, staff_ctx
from app.stubs.object_index import instance_ids, known_objects, latest_instance_id, object_type
from app.stubs.sop_engine import SopInstance, SopStep, StubSopEngine
from app.tools.sop_progress import run


def test_object_type_from_prefix():
    assert object_type('company-c-1001') == 'company_id'
    assert object_type('site-s-0007') == 'site_id'
    assert object_type('order-x-1') is None


def test_index_maps_company_to_instance():
    assert instance_ids('company-c-1001') == ['sop-inst-0001']
    assert latest_instance_id('company-c-1001') == 'sop-inst-0001'


def test_unknown_object_has_no_instance():
    assert instance_ids('company-none') == []
    assert latest_instance_id('company-none') is None


def test_known_objects_are_fictional_and_sorted():
    rows = known_objects()
    assert rows == sorted(rows)
    assert all(ref.startswith('company-') for ref in rows)


def test_object_parameter_resolves_through_index():
    # fixture 的实例 id 在索引里，按对象查与按 id 查必须落到同一个实例
    by_id = run(staff_ctx(), build_deps().engine, sop_instance_id='sop-inst-0001')
    by_object = run(staff_ctx(), build_deps().engine, object='company-c-1001')
    assert by_object['instance_id'] == by_id['instance_id']
    assert by_object['blocking_step_nos'] == by_id['blocking_step_nos']


def test_index_picks_latest_instance_of_same_object():
    # 同一家会员企业先后两次入驻流程：索引末位是最新那次，要取它
    older = SopInstance(
        instance_id='sop-old', sop_name='会员企业入驻流程', version='v2.2',
        object_ref='company-c-9001', created_at=NOW - timedelta(days=90),
        steps=[SopStep(1, '资料初审', '运营专员', 24, 'done',
                      started_at=NOW - timedelta(days=90), finished_at=NOW - timedelta(days=89))],
    )
    newer = SopInstance(
        instance_id='sop-new', sop_name='会员企业入驻流程', version='v2.3',
        object_ref='company-c-9001', created_at=NOW - timedelta(days=3),
        steps=[SopStep(1, '资料初审', '运营专员', 24, 'current', started_at=NOW - timedelta(hours=3))],
    )
    engine = StubSopEngine([newer, older]);
    result = run(staff_ctx(), engine, object='company-c-9001')
    assert result['instance_id'] == 'sop-new'
    assert result['sop']['version'] == 'v2.3'


def test_index_has_no_write_methods():
    # 索引重建属于 SOP 引擎的职责，这一层只读
    import app.stubs.object_index as module

    public = [name for name in dir(module) if not name.startswith('_')]
    for bad in ('register', 'refresh', 'rebuild', 'save', 'delete', 'update'):
        assert bad not in public
