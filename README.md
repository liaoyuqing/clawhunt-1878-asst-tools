# 员工 AI 助手 · 只读工具（我的待办汇总 / SOP 实例进度）

两个只读工具的完整实现：`my_tasks_lookup` 汇总本人待办，`sop_progress_lookup` 查看 SOP 实例进度与超时。
下游的 SOP 引擎、CRM 待办、AI 复核队列都用接口桩顶着，桩里是虚构的会员企业与待办数据。

- **只读**：助手不能代替用户勾选完成 SOP 步骤，也不能替用户通过或驳回复核。代码里没有任何写操作（`tests/test_readonly.py` 用 AST 扫全部工具与桩模块）。
- **权限**：`assignee=team` 只有主管可用。业务员传这个参数拿到的是 `forbidden` 错误，不是空结果，也不会静默降级成「只看自己」。主管拿到的只有逾期人数与条数两个键，明细字段一个都没有。
- **预算**：两个工具的返回都不超过 2500 字符。超出时按条丢弃尾项，返回体带 `truncated` 与 `dropped`，不会出现半截 JSON。
- **排序**：一律按截止时间升序，同一时刻按 id 升序，同一查询多次执行结果完全一致。

## 一、运行环境

| 项 | 要求 | 说明 |
| --- | --- | --- |
| Python | 3.11 或以上 | 开发与测试都在 3.11.9 上跑过 |
| 第三方包 | fastapi、httpx、pytest | 见 `requirements.txt`，HTTP 层只用 FastAPI 自带的 TestClient |
| 数据库 | 不需要 | SQLAlchemy 2 / Alembic / PostgreSQL 16 是平台后端的共用约定，本单的两个工具只读桩数据，不落库 |
| Redis | 不需要 | 无缓存依赖 |
| 环境变量 | 不需要 | 本单不连任何外部服务，也没有任何凭证 |
| 网络 | 不需要 | 全部离线可跑 |

## 二、装起来跑（逐条命令与预期输出）

```bash
git clone https://github.com/liaoyuqing/clawhunt-1878-asst-tools.git
cd clawhunt-1878-asst-tools
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

预期输出（末行）：

```
Successfully installed fastapi-... httpx-... pytest-...
```

### 1. 跑测试

```bash
python -m pytest -q
```

预期输出：

```
93 passed in 0.52s
```

要一份带用例名的清单：

```bash
python -m pytest -v
```

预期末行：`93 passed`，每行一条 `PASSED tests/test_xxx.py::test_yyy`。

### 2. 生成证据日志（`docs/checks/`）与工具清单（`docs/tools-schema.json`）

```bash
python scripts/gen_checks.py
```

预期输出（六份日志 + 一份 schema）：

```
.../docs/checks/ac1-team-scope.log
.../docs/checks/ac2-overdue-order.log
.../docs/checks/ac3-sop-overdue.log
.../docs/checks/ac4-qa.log
.../docs/checks/budget.log
.../docs/tools-schema.json -> 2 tools
.../docs/checks/pytest.log -> exit=0 ===== 93 passed in 0.52s =====
```

脚本会做三件事：用现算的数字重写五份验收日志；重写 `docs/tools-schema.json`；**自己跑一次 `pytest -v` 并把完整输出覆盖到 `docs/checks/pytest.log`**，退出码原样返回。所以 `docs/checks/pytest.log` 里的用例数与末行统计不是手抄的，是 pytest 自己写的，任何人重跑这一条命令都能得到同样的末行 `93 passed`。

### 3. 起 HTTP 网关（可选）

这两个工具要以 function-calling 的方式接进模型网关时用这层：

```bash
python -m uvicorn app.main:app --port 8080
```

预期输出：

```
Uvicorn running on port 8080 (Press CTRL+C to quit)
```

三个端点：

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/health` | 健康检查，回 `{"status":"ok","tools":[...]}` |
| GET | `/tools` | 返回 OpenAI function-calling 风格的完整工具清单 |
| POST | `/tools/my_tasks_lookup` | 调用待办汇总 |
| POST | `/tools/sop_progress_lookup` | 调用 SOP 进度 |

请求头 `X-Session-Id` 由上游网关透传，服务端据此查会话拿角色。请求体里没有角色字段，也不接受未知字段，所以调用方无法用参数把角色提成主管。会话表在 `app/main.py` 的 `SESSIONS` 里，两个演示会话分别是业务员与主管。

### 4. 接进模型网关

`docs/tools-schema.json` 是标准 OpenAI function-calling 结构（`{"type":"function","function":{name,description,parameters}}`），模型网关注册这个文件即可用，不需要再写适配层。`app/assistant/router.py` 只是为了让「工具选择」这一步也能被测试断言，生产环境由模型自己选。

## 三、目录结构

```
app/
  context.py            调用上下文（身份来自会话，时间基准可注入便于复现）
  timeutil.py           站点时区 Asia/Shanghai、时间窗口、逾期天数
  fixtures.py           虚构夹具：2 个团队、5 个用户、10 条待办、2 个 SOP 实例
  main.py               FastAPI 网关（health / tools / 两个工具端点）
  assistant/router.py   问句 → 工具与参数的确定性路由（测试用）
  tools/
    my_tasks.py         my_tasks_lookup 实现与说明文本
    sop_progress.py     sop_progress_lookup 实现与说明文本
    registry.py         注册表：名称 / 描述 / 参数 JSON Schema / read_only
    errors.py           ToolPermissionError / ToolValidationError / ToolNotFoundError
    budget.py           truncate_to_budget：按条丢弃尾项
    sources.py          三个来源的适配层（接真实接口只改这一层）
  stubs/
    sop_engine.py       SOP 引擎桩（实例 / 步骤 / 时限 / 超时判定）
    crm_todo.py         CRM 待办桩（跟进待办）
    review_queue.py     复核队列桩（只读引用）
    sop_todo.py         SOP 步骤 → 待办投影
    object_index.py     关联对象（会员企业标识）→ SOP 实例的索引桩
tests/
  test_team_scope.py    11 条  AC1 越权与汇总口径
  test_overdue_order.py 13 条  AC2 只含过期 + 升序
  test_sop_overdue.py   14 条  AC3 超时判定（含反向对照）
  test_qa_bank.py       12 条  AC4 10 个虚构问答 + 2 条清单自检
  test_object_index.py   7 条  关联对象 → 实例解析（object 参数靠这层落地）
  test_budget.py         7 条  2500 字符预算
  test_readonly.py      17 条  只读性（AST 静态扫描，按模块参数化）
  test_http.py          12 条  HTTP 层与角色不可提权
docs/
  tools-schema.json      OpenAI function-calling 工具清单
  ac-matrix.md           逐条验收对照表（AC → 用例 → 证据）
  checks/*.log           机器可读证据日志（含 pytest.log 用例明细）
scripts/gen_checks.py   现算生成 docs/checks/*.log、pytest.log 与 docs/tools-schema.json
```

## 四、逐条验收怎么验

| AC | 怎么操作 | 应看到什么 | 证据 |
| --- | --- | --- | --- |
| 1 业务员传 team 报权限错误；主管只见人数与条数 | `python -m pytest -q tests/test_team_scope.py` | 11 条全绿；业务员拿到 `error=forbidden`，主管返回体的键集合恰好 `{overdue_headcount, overdue_item_count}` | `docs/checks/ac1-team-scope.log` |
| 2 overdue 只含已过期且升序 | `python -m pytest -q tests/test_overdue_order.py` | 13 条全绿；5 条逾期按 `due_at` 严格升序，3 条未来待办被排除 | `docs/checks/ac2-overdue-order.log` |
| 3 SOP 超时步骤 `overdue=true` | `python -m pytest -q tests/test_sop_overdue.py` | 14 条全绿；第 3 步时限 4 小时已过 6 小时 → `overdue=true` 且列为卡点；第 4 步时限 48 小时只过 2 小时 → `overdue=false` | `docs/checks/ac3-sop-overdue.log` |
| 4 10 个虚构问答测试通过 | `python -m pytest -q tests/test_qa_bank.py` | 12 条全绿（10 条问答 + 2 条清单自检） | `docs/checks/ac4-qa.log` |

> `docs/checks/pytest.log` 由 `python scripts/gen_checks.py` 现场生成（内含一次真实的 `pytest -v`），不需要手工创建；直接 `python -m pytest -v > docs/checks/pytest.log` 也能得到同样内容。

完整对照表见 `docs/ac-matrix.md`。

## 五、桩与真实接口的对接点

| 桩文件 | 真实接口 | 替换方式 |
| --- | --- | --- |
| `app/stubs/object_index.py` | S3-SOP 的实例表 (object_type, object_id) 索引 | 换成一次带类型的索引查询，「关联对象 → 最新实例」的取用口径不变：同一对象多次实例取创建时间最晚的那次 |
| `app/stubs/sop_engine.py` | S3-SOP 的实例与步骤查询 | 换成 HTTP 客户端调用实例详情接口，字段名与本桩一致即可，`sop_progress.py` 不用改 |
| `app/stubs/crm_todo.py` | S2-CRM 的待办分页接口 | 换成真实分页查询，`list_follow_up` / `list_follow_up_by_team` 两个方法签名不变 |
| `app/stubs/review_queue.py` | S5-GW 的 AI 复核队列 | 只读列表查询，同样两个方法 |
| `app/tools/sources.py` | —— | 三个来源的合并与去重都在这一层，接真实接口时只改这里 |

桩替换之后要改的只有两处：`sources.py` 里的实例来源，和 `main.py` 里的会话查询。工具实现、权限判定、排序、预算全部不动。

## 六、口径说明（容易做错的地方）

1. **越权不降级**。业务员传 `assignee=team` 直接抛 `forbidden`，不做「退化成只看自己」的处理。降级的后果是业务员汇报时说「团队逾期 2 条」，实际只是他自己那 2 条。
2. **主管拿到的是两个键，不是一个带标记的明细**。返回体键集合精确等于 `{overdue_headcount, overdue_item_count}`，`tests/test_team_scope.py` 用 `set(summary) == SUMMARY_KEYS` 断言，而不是「没有 task_id 就算过」。
3. **`overdue` 用严格小于**。`due_at` 恰好等于当前时刻不算逾期，`tests/test_overdue_order.py::test_due_exactly_now_is_not_overdue` 是这条的边界用例。
4. **未开始的 SOP 步骤不判超时**。还没轮到它，没有「逾期」这回事；已开始未完成的步骤按「开始时间 + 时限」判，已完成但晚交的步骤保留超时标记，复盘时能看到当年卡在哪一步。
5. **截断按条**。`truncate_to_budget` 从尾部整条丢弃并回填 `truncated` / `dropped` / `item_count`，不是把 JSON 字符串切一半。
6. **时间基准可注入**。`ToolContext.now` 由调用方给，夹具固定用 2026-11-24 10:00（站点时区），所以用例在任何机器、任何一天跑结果都一样；真实部署时把 `main.py` 里的固定值换成 `now_site()` 即可。

## 七、数据与合规

- 仓库里所有企业名、人名、待办、SOP 全部虚构，不含任何真实企业或个人信息。
- 不含任何凭证；`requirements.txt` 只锁版本号，连接参数一律从环境变量读，本单没有需要连接的服务。
- 不含任何向境外发送数据的第三方 SDK。
