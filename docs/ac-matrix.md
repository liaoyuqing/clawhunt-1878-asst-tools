# 逐条验收对照表

四条验收原文 → 实现位置 → 用例 → 证据文件 → 实测值。

| AC | 验收原文 | 实现 | 用例 | 证据 | 实测值 |
| --- | --- | --- | --- | --- | --- |
| 1 | 业务员传 assignee=team 返回权限错误；主管只得到人数与条数汇总（测试） | `app/tools/my_tasks.py` 的 `run()` 在读取任何数据之前判角色；`_team_summary()` 只回两个键 | `tests/test_team_scope.py`（11 条）、`tests/test_http.py`（3 条跨层） | `docs/checks/ac1-team-scope.log` | 业务员 `error=forbidden`、`items_present=False`；主管键集合 `[overdue_headcount, overdue_item_count]`，值 `2` / `9` |
| 2 | overdue 查询结果只含已过期待办，并按截止时间升序排列（测试） | `app/tools/my_tasks.py` 的 `_window()` 与 `run()` 的排序键 `(due_at, id)` | `tests/test_overdue_order.py`（13 条） | `docs/checks/ac2-overdue-order.log` | 5 条逾期、3 条未来被排除；`sorted_ascending=True`；三次调用结果完全相同 |
| 3 | sop_progress_lookup 对超时步骤返回 overdue=true（测试） | `app/stubs/object_index.py` 解析关联对象 + `app/stubs/sop_engine.py` 的 `step_view()` 按「开始时间 + sla_hours」判，未开始不判 | `tests/test_sop_overdue.py`（14 条）、`tests/test_object_index.py`（7 条） | `docs/checks/ac3-sop-overdue.log` | 第 3 步 `sla_hours=4` 已过 6 小时 → `overdue=true`、`overdue_hours=2`、列入 `blocking_step_nos=[3]`；反向对照第 4 步 `sla_hours=48` 只过 2 小时 → `overdue=false` |
| 4 | 10 个虚构问答测试全部通过 | `app/assistant/router.py` 路由 + `app/tools/registry.py` 的 `dispatch()` | `tests/test_qa_bank.py`（12 条：10 条问答 + 2 条清单自检） | `docs/checks/ac4-qa.log` | 10/10 路由正确，关键字段符合预期；单条结果字符数 49–1915，全部 ≤ 2500 |

## 用例总数

| 文件 | 用例数 | 覆盖 |
| --- | --- | --- |
| `tests/test_team_scope.py` | 11 | AC1、参数校验 |
| `tests/test_overdue_order.py` | 13 | AC2、limit 边界、custom 窗口 |
| `tests/test_sop_overdue.py` | 14 | AC3、卡点、按对象查实例、错误码 |
| `tests/test_qa_bank.py` | 12 | AC4 |
| `tests/test_object_index.py` | 7 | `object` 参数的解析链路、同对象多次实例取最新、索引层只读 |
| `tests/test_budget.py` | 7 | 2500 字符预算 |
| `tests/test_readonly.py` | 17 | 只读性（AST 静态扫描，按模块参数化） |
| `tests/test_http.py` | 12 | HTTP 层、角色不可提权 |
| 合计 | **93** | `pytest -q` → `93 passed in 0.52s`（见 `docs/checks/pytest.log`） |

## 需求里额外写死、AC 未逐条列出的口径

| 口径 | 位置 | 断言值 |
| --- | --- | --- |
| 结果 ≤ 2500 字符 | `app/tools/budget.py` | 2406 字符不动（`truncated=False`）；超限时 `dropped>0` 且保留头部 |
| 排序按截止时间升序、同一时刻按 id | `app/tools/my_tasks.py` | 同一 `due_at` 的三条按 `todo-a/b/c` 返回，输入倒序也一致 |
| `limit` 边界 0 / 31 / 30 | `app/tools/my_tasks.py::_check_limit` | 0 与 31 抛 `invalid_argument`，30 正常 |
| `due_range=custom` 缺起止日期 | `app/tools/my_tasks.py::_window` | 抛 `invalid_argument`，`field=start_date` |
| 工具说明写明只读 | `registry.py` 的描述、两个工具的 `note` | 描述含「只读」与「不能代替用户勾选完成 SOP 步骤」 |
| 代码无写操作 | `tests/test_readonly.py` | 六个模块的 AST 里没有 `POST/PUT/PATCH/DELETE`，没有 `save/commit/add/update/flush/write` 调用 |
