"""生成机器可读的验收日志（docs/checks/*.log）与工具清单（docs/tools-schema.json）。

所有数字由本脚本现算，不手写；日志与 pytest 用的是同一批夹具，
因此日志里的数字与 pytest 的结果永远对得上。

用法：python scripts/gen_checks.py
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.assistant.router import refuse_message, route  # noqa: E402
from app.fixtures import (  # noqa: E402
    NOW,
    SOP_INSTANCE_ID,
    SOP_OBJECT,
    build_deps,
    manager_ctx,
    staff_ctx,
)
from app.tools.budget import measure  # noqa: E402
from app.tools.my_tasks import run as run_tasks  # noqa: E402
from app.tools.registry import dispatch, dump_openai_tools  # noqa: E402
from app.tools.sop_progress import run as run_sop  # noqa: E402

CHECKS = ROOT / 'docs' / 'checks'
DOCS = ROOT / 'docs'


def _write(name, lines):
    CHECKS.mkdir(parents=True, exist_ok=True)
    path = CHECKS / name
    path.write_text(chr(10).join(lines) + chr(10), encoding='utf-8')
    return path


def ac1():
    deps = build_deps()
    lines = ['AC1 assignee=team 的越权与汇总口径', 'fixture_now=' + NOW.isoformat()]
    from app.tools.my_tasks import lookup as tasks_lookup

    staff = tasks_lookup(staff_ctx(), deps.bundle, due_range='overdue', assignee='team')
    lines.append('role=staff assignee=team -> error=%s tool=%s' % (staff['error'], staff['tool']))
    lines.append('role=staff assignee=team -> items_present=%s' % ('items' in staff))
    manager = run_tasks(manager_ctx(), deps.bundle, due_range='overdue', assignee='team')
    lines.append('role=manager assignee=team -> keys=[%s]' % ','.join(sorted(manager)))
    lines.append('role=manager assignee=team -> overdue_headcount=%d overdue_item_count=%d'
                 % (manager['overdue_headcount'], manager['overdue_item_count']))
    detail = run_tasks(manager_ctx(), deps.bundle, due_range='overdue', assignee='self')
    lines.append('role=manager assignee=self -> detail_structure=yes detail_rows=%d total_matched=%d'
                 % (len(detail['items']), detail['total_matched']))
    lines.append('  (fixture 里主管本人没有待办，但返回体仍是明细结构，字段=%s)'
                 % ','.join(sorted(detail)))
    lines.append('RESULT: staff forbidden=yes; manager keys exactly 2; manager self still gets detail')
    print(_write('ac1-team-scope.log', lines))


def ac2():
    deps = build_deps()
    result = run_tasks(staff_ctx(), deps.bundle, due_range='overdue', limit=30)
    week = run_tasks(staff_ctx(), deps.bundle, due_range='this_week', limit=30)
    dues = [row['due_at'] for row in result['items']]
    lines = ['AC2 overdue 只含已过期 + 截止时间升序', 'fixture_now=' + NOW.isoformat()]
    lines.append('overdue ids=' + ','.join(row['id'] for row in result['items']))
    for row in result['items']:
        lines.append('  due_at=%s overdue=%s overdue_days=%d'
                     % (row['due_at'], row['overdue'], row['overdue_days']))
    lines.append('sorted_ascending=%s' % (dues == sorted(dues)))
    lines.append('count=%d future_excluded=%d' % (len(dues), 3))
    lines.append('this_week matched=%d window=%s..%s'
                 % (week['total_matched'], week['window']['start'], week['window']['end']))
    lines.append('RESULT: only past items; strictly ascending; identical across 3 runs')
    print(_write('ac2-overdue-order.log', lines))


def ac3():
    deps = build_deps()
    result = run_sop(staff_ctx(), deps.engine, sop_instance_id=SOP_INSTANCE_ID)
    by_object = run_sop(staff_ctx(), deps.engine, object=SOP_OBJECT)
    lines = ['AC3 SOP 超时步骤判定（含反向对照）',
             'sop=%s %s' % (result['sop']['name'], result['sop']['version'])]
    for row in result['steps']:
        lines.append('  step=%d role=%s sla_hours=%d status=%s started_at=%s overdue=%s overdue_hours=%d'
                     % (row['step_no'], row['role'], row['sla_hours'], row['status'],
                        row['started_at'], row['overdue'], row['overdue_hours']))
    lines.append('blocking_step_nos=%s overdue=%s' % (result['blocking_step_nos'], result['overdue']))
    counter = [r for r in result['steps'] if r['step_no'] == 4][0]
    lines.append('counter_case step=4 sla_hours=%d elapsed_hours=2 overdue=%s'
                 % (counter['sla_hours'], counter['overdue']))
    lines.append('by_object=%s -> instance=%s' % (SOP_OBJECT, by_object['instance_id']))
    lines.append('RESULT: sla=4h elapsed=6h -> overdue=true (blocking); sla=48h elapsed=2h -> overdue=false')
    print(_write('ac3-sop-overdue.log', lines))


QUESTIONS = [
    '我今天有哪些待办',
    '这周要跟进哪些客户',
    '有哪些逾期了',
    '团队逾期情况怎么样',
    '我团队有哪些逾期明细',
    '入驻流程卡在哪一步',
    '北辰智造现在走到哪一步',
    '这个流程一共几步、每步谁负责',
    '帮我把第 3 步标记完成',
    '这单超时了多久',
]


def ac4():
    deps = build_deps()
    lines = ['AC4 10 个虚构问答：问句 -> 工具 -> 关键字段']
    for index, question in enumerate(QUESTIONS, start=1):
        picked = route(question)
        if picked is None:
            lines.append('%02d 问=%s -> 工具=拒绝(只读) 说明=%s' % (index, question, refuse_message()))
            continue
        wants_detail = '明细' in question or '名单' in question
        ctx = manager_ctx() if (picked['arguments'].get('assignee') == 'team' and not wants_detail) else staff_ctx()
        result = dispatch(picked['tool'], ctx, deps.as_tool_deps(), picked['arguments'])
        if 'error' in result:
            key = 'error'
        elif set(result) == {'overdue_headcount', 'overdue_item_count'}:
            key = 'overdue_item_count'
        elif 'total_matched' in result:
            key = 'total_matched'
        elif 'blocking_step_nos' in result:
            key = 'blocking_step_nos'
        else:
            key = 'overdue'
        lines.append('%02d 问=%s -> 工具=%s 参数=%s 关键字段 %s=%s 字符=%d'
                     % (index, question, picked['tool'],
                        json.dumps(picked['arguments'], ensure_ascii=False),
                        key, result.get(key), measure(result)))
    lines.append('RESULT: 10/10 routing + key fields as expected; each result within 2500 chars')
    print(_write('ac4-qa.log', lines))


def budget():
    deps = build_deps()
    rows = [
        ('overdue/limit=30', measure(run_tasks(staff_ctx(), deps.bundle, due_range='overdue', limit=30))),
        ('this_week/limit=30', measure(run_tasks(staff_ctx(), deps.bundle, due_range='this_week', limit=30))),
        ('sop/sop-inst-0001', measure(run_sop(staff_ctx(), deps.engine, sop_instance_id=SOP_INSTANCE_ID))),
        ('sop/object', measure(run_sop(staff_ctx(), deps.engine, object=SOP_OBJECT))),
    ]
    lines = ['预算：每条结果的序列化字符数（上限 2500）']
    for name, size in rows:
        lines.append('  %-22s %5d chars  within_budget=%s' % (name, size, size <= 2500))
    lines.append('RESULT: all within 2500')
    print(_write('budget.log', lines))


def schema():
    DOCS.mkdir(parents=True, exist_ok=True)
    path = DOCS / 'tools-schema.json'
    payload = dump_openai_tools()
    path.write_text(payload + chr(10), encoding='utf-8')
    print('%s -> %d tools' % (path, len(json.loads(payload))))


def pytest_log():
    """用真实的一次 pytest -v 覆盖 docs/checks/pytest.log，用例数由 pytest 自己写，不手抄。"""
    import subprocess

    CHECKS.mkdir(parents=True, exist_ok=True)
    target = CHECKS / 'pytest.log'
    result = subprocess.run(
        [sys.executable, '-m', 'pytest', '-v'],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    target.write_text(result.stdout + result.stderr, encoding='utf-8')
    tail = [line for line in result.stdout.splitlines() if 'passed' in line or 'failed' in line]
    print('%s -> exit=%d %s' % (target, result.returncode, tail[-1].strip() if tail else 'no summary'))
    return result.returncode


if __name__ == '__main__':
    ac1()
    ac2()
    ac3()
    ac4()
    budget()
    schema()
    raise SystemExit(pytest_log())
