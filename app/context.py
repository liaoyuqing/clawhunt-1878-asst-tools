"""工具调用上下文：身份、组织、团队与时间基准。

身份只来自会话（网关注入的 principal），不接受请求参数、请求体或查询串覆盖，
因此调用方无法通过 URL 或 JSON 字段把角色提权为主管。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.timeutil import SITE_TZ, as_site, now_site

ROLE_STAFF = 'staff'
ROLE_MANAGER = 'manager'
ROLES = (ROLE_STAFF, ROLE_MANAGER)


@dataclass(frozen=True)
class ToolContext:
    user_id: str
    role: str
    org_id: str
    team_id: str
    now: datetime = field(default_factory=now_site)

    def __post_init__(self) -> None:
        if self.role not in ROLES:
            raise ValueError('unknown role: ' + repr(self.role))
        object.__setattr__(self, 'now', as_site(self.now) if self.now.tzinfo else self.now.replace(tzinfo=SITE_TZ))

    @property
    def is_manager(self) -> bool:
        return self.role == ROLE_MANAGER

    def at(self, moment: datetime) -> 'ToolContext':
        return ToolContext(self.user_id, self.role, self.org_id, self.team_id, moment)
