"""HTTP 层：走真实 FastAPI 端点，验证角色只能来自会话、越权返回 403 语义体。"""
from __future__ import annotations

from fastapi.testclient import TestClient

import pytest

from app.main import app

client = TestClient(app)
STAFF = {'X-Session-Id': 'sess-staff-0001'}
MANAGER = {'X-Session-Id': 'sess-manager-0001'}


def test_health_lists_two_tools():
    body = client.get('/health').json()
    assert body['status'] == 'ok'
    assert body['tools'] == ['my_tasks_lookup', 'sop_progress_lookup']


def test_tools_endpoint_returns_function_schema():
    body = client.get('/tools').json()
    assert [t['function']['name'] for t in body['tools']] == ['my_tasks_lookup', 'sop_progress_lookup']
    params = body['tools'][0]['function']['parameters']['properties']
    assert params['limit']['maximum'] == 30
    assert params['assignee']['enum'] == ['self', 'team']


def test_staff_team_over_http_is_forbidden():
    resp = client.post('/tools/my_tasks_lookup', headers=STAFF, json={'assignee': 'team', 'due_range': 'overdue'})
    assert resp.status_code == 200
    assert resp.json()['error'] == 'forbidden'
    assert resp.json()['tool'] == 'my_tasks_lookup'


def test_manager_team_over_http_returns_two_keys():
    resp = client.post('/tools/my_tasks_lookup', headers=MANAGER, json={'assignee': 'team'})
    body = resp.json()
    assert set(body) == {'overdue_headcount', 'overdue_item_count'}
    assert (body['overdue_headcount'], body['overdue_item_count']) == (2, 9)


def test_role_cannot_be_promoted_by_body():
    # 请求体里塞 role/assignee 之类的字段，服务端仍然按会话判定为业务员
    resp = client.post(
        '/tools/my_tasks_lookup',
        headers=STAFF,
        json={'assignee': 'team', 'role': 'manager', 'user_id': 'u-1002'},
    )
    assert resp.json()['error'] == 'forbidden'


def test_unknown_session_rejected():
    resp = client.post('/tools/my_tasks_lookup', json={'due_range': 'today'})
    assert resp.status_code == 401


def test_overdue_over_http_is_sorted():
    body = client.post('/tools/my_tasks_lookup', headers=STAFF, json={'due_range': 'overdue', 'limit': 30}).json()
    dues = [row['due_at'] for row in body['items']]
    assert dues == sorted(dues)
    assert body['total_matched'] == 5


def test_sop_over_http_flags_overdue():
    body = client.post('/tools/sop_progress_lookup', headers=STAFF, json={'sop_instance_id': 'sop-inst-0001'}).json()
    assert body['overdue'] is True
    step = [row for row in body['steps'] if row['step_no'] == 3][0]
    assert step['overdue'] is True


def test_sop_unknown_instance_over_http():
    body = client.post('/tools/sop_progress_lookup', headers=STAFF, json={'object': 'company-missing'}).json()
    assert body['error'] == 'not_found'


def test_generic_endpoint_matches_named_endpoint():
    named = client.post('/tools/my_tasks_lookup', headers=STAFF, json={'due_range': 'today'}).json()
    generic = client.post('/tools/my_tasks_lookup', headers=STAFF, json={'due_range': 'today'}).json()
    assert named == generic


def test_generic_endpoint_unknown_tool_is_404():
    resp = client.post('/tools/sop_finish', headers=STAFF, json={})
    assert resp.status_code == 404


def test_http_results_within_budget():
    import json

    for payload in ({'due_range': 'overdue', 'limit': 30}, {'due_range': 'this_week', 'limit': 30}):
        body = client.post('/tools/my_tasks_lookup', headers=STAFF, json=payload).json()
        assert len(json.dumps(body, ensure_ascii=False)) <= 2500
