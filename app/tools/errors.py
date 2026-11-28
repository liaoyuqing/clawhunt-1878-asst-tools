"""工具错误类型：参数校验错误、权限错误、未找到。

三类错误都序列化成稳定的 JSON 信封，模型网关据此把「不能做」与「没查到」区分开，
前端也能把 forbidden 渲染成一句可读的提示而不是一个 500。
"""
from __future__ import annotations

from typing import Any, Dict


class ToolError(Exception):
    code = 'tool_error'
    http_status = 400

    def __init__(self, tool: str, message: str) -> None:
        super().__init__(message)
        self.tool = tool
        self.message = message

    def to_dict(self) -> Dict[str, Any]:
        return {'error': self.code, 'tool': self.tool, 'message': self.message}


class ToolValidationError(ToolError):
    code = 'invalid_argument'
    http_status = 422

    def __init__(self, tool: str, field_name: str, message: str) -> None:
        super().__init__(tool, 'argument %r %s' % (field_name, message))
        self.field = field_name

    def to_dict(self) -> Dict[str, Any]:
        payload = super().to_dict()
        payload['field'] = self.field
        return payload


class ToolPermissionError(ToolError):
    """越权调用：明确报错，绝不静默降级成「只看自己」。"""

    code = 'forbidden'
    http_status = 403

    def __init__(self, tool: str, message: str = 'assignee=team requires the manager role') -> None:
        super().__init__(tool, message)


class ToolNotFoundError(ToolError):
    code = 'not_found'
    http_status = 404

    def __init__(self, tool: str, subject: str) -> None:
        super().__init__(tool, 'no record matched ' + subject)


def serialize_error(exc: ToolError) -> Dict[str, Any]:
    return exc.to_dict()
