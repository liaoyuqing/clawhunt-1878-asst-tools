"""工具网关：把两个只读工具挂成 HTTP 端点，供模型网关调用。

身份来自会话（`X-Session-Id` 由上游网关注入），服务端用它查出角色；
请求体里没有角色字段，也不接受未知字段——调用方无法用参数把角色提权为主管。
端点清单与 `docs/tools-schema.json` 的工具名一一对应。
桩数据以固定时间基准生成（DEMO_NOW），因此同一请求在任何一天执行结果一致，
真实部署时把 `_ctx` 里的 DEMO_NOW 换成 `now_site()` 即可，工具实现不用改。
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import FastAPI, Header, HTTPException

from app.context import ROLE_MANAGER, ROLE_STAFF, ToolContext
from app.fixtures import NOW as DEMO_NOW
from app.fixtures import ORG_ID, TEAM_ALPHA, USER_MANAGER, USER_STAFF, build_deps
from app.tools.errors import ToolError
from app.tools.my_tasks import run as run_tasks
from app.tools.registry import REGISTRY, dispatch, openai_tools
from app.tools.sop_progress import run as run_sop

SESSIONS: Dict[str, Dict[str, str]] = {
    'sess-staff-0001': {'user_id': USER_STAFF, 'role': ROLE_STAFF, 'team_id': TEAM_ALPHA},
    'sess-manager-0001': {'user_id': USER_MANAGER, 'role': ROLE_MANAGER, 'team_id': TEAM_ALPHA},
}

app = FastAPI(title='assistant-readonly-tools', version='1.0.0')


def _ctx(session_id: Optional[str]) -> ToolContext:
    principal = SESSIONS.get(session_id or '')
    if principal is None:
        raise HTTPException(status_code=401, detail='unknown session')
    return ToolContext(
        user_id=principal['user_id'],
        role=principal['role'],
        org_id=ORG_ID,
        team_id=principal['team_id'],
        now=DEMO_NOW,
    )


def _args(name: str, body: Dict[str, Any]) -> Dict[str, Any]:
    """只保留该工具声明过的参数；未知字段（role、user_id 之类）直接丢弃。"""
    allowed = set(REGISTRY[name]['parameters']['properties'])
    return {key: value for key, value in (body or {}).items() if key in allowed}


@app.get('/health')
def health() -> Dict[str, Any]:
    return {'status': 'ok', 'tools': list(REGISTRY)}


@app.get('/tools')
def tools_list() -> Dict[str, Any]:
    return {'tools': openai_tools()}


@app.post('/tools/my_tasks_lookup')
def my_tasks_endpoint(
    body: Dict[str, Any],
    x_session_id: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    ctx = _ctx(x_session_id)
    try:
        return run_tasks(ctx, build_deps().bundle, **_args('my_tasks_lookup', body))
    except ToolError as exc:
        return exc.to_dict()


@app.post('/tools/sop_progress_lookup')
def sop_endpoint(
    body: Dict[str, Any],
    x_session_id: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    ctx = _ctx(x_session_id)
    try:
        return run_sop(ctx, build_deps().engine, **_args('sop_progress_lookup', body))
    except ToolError as exc:
        return exc.to_dict()


@app.post('/tools/{name}')
def generic_endpoint(
    name: str,
    body: Dict[str, Any],
    x_session_id: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    if name not in REGISTRY:
        raise HTTPException(status_code=404, detail='unknown tool')
    ctx = _ctx(x_session_id)
    return dispatch(name, ctx, build_deps().as_tool_deps(), _args(name, body))
