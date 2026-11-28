"""只读性：代码里没有任何写操作，工具说明写明助手不能替用户勾完成。

静态扫描 + 运行时断言两层：AST 扫两个工具模块与三个桩模块的方法名/字符串，
确保没有 POST/PUT/PATCH/DELETE、没有 save/commit/add/update；
再扫注册表，确保不存在任何写工具。
"""
from __future__ import annotations

import ast
import pathlib

import pytest

from app.tools import registry

ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOL_MODULES = [
    ROOT / 'app' / 'tools' / 'my_tasks.py',
    ROOT / 'app' / 'tools' / 'sop_progress.py',
    ROOT / 'app' / 'tools' / 'sources.py',
    ROOT / 'app' / 'stubs' / 'crm_todo.py',
    ROOT / 'app' / 'stubs' / 'sop_engine.py',
    ROOT / 'app' / 'stubs' / 'review_queue.py',
]

FORBIDDEN_VERBS = ('POST', 'PUT', 'PATCH', 'DELETE')
FORBIDDEN_CALLS = ('save', 'commit', 'add', 'delete', 'update', 'flush', 'write')


def _tree(path: pathlib.Path) -> ast.Module:
    return ast.parse(path.read_text(encoding='utf-8'))


@pytest.mark.parametrize('path', TOOL_MODULES, ids=[p.name for p in TOOL_MODULES])
def test_no_http_write_verbs(path):
    source = path.read_text(encoding='utf-8')
    for verb in FORBIDDEN_VERBS:
        assert verb not in source, '%s mentions %s' % (path.name, verb)


@pytest.mark.parametrize('path', TOOL_MODULES, ids=[p.name for p in TOOL_MODULES])
def test_no_mutating_method_calls(path):
    for node in ast.walk(_tree(path)):
        if isinstance(node, ast.Call):
            func = node.func
            name = getattr(func, 'attr', None) or getattr(func, 'id', None)
            assert name not in FORBIDDEN_CALLS, '%s calls %s()' % (path.name, name)


def test_registry_exposes_only_read_only_tools():
    assert registry.names() == ['my_tasks_lookup', 'sop_progress_lookup']
    for name in registry.names():
        assert registry.describe(name)['read_only'] is True


def test_registry_has_no_write_tool_names():
    blob = ' '.join(registry.names()).lower()
    for bad in ('complete', 'finish', 'approve', 'reject', 'update', 'delete'):
        assert bad not in blob


def test_descriptions_state_read_only():
    my_tasks = registry.describe('my_tasks_lookup')['description']
    sop = registry.describe('sop_progress_lookup')['description']
    assert '只读' in my_tasks
    assert '只读' in sop
    assert '不能代替用户勾选完成 SOP 步骤' in sop


def test_tool_results_say_read_only():
    from app.fixtures import SOP_INSTANCE_ID, build_deps, staff_ctx
    from app.tools.my_tasks import run as tasks_run
    from app.tools.sop_progress import run as sop_run

    deps = build_deps()
    tasks = tasks_run(staff_ctx(), deps.bundle, due_range='overdue')
    sop = sop_run(staff_ctx(), deps.engine, sop_instance_id=SOP_INSTANCE_ID)
    assert '只读' in tasks['note']
    assert '不能代替用户勾选完成' in sop['note']


def test_openai_schema_has_no_write_function():
    tools_dump = registry.openai_tools()
    assert [t['function']['name'] for t in tools_dump] == ['my_tasks_lookup', 'sop_progress_lookup']
    for entry in tools_dump:
        assert entry['type'] == 'function'
        assert entry['function']['parameters']['type'] == 'object'
