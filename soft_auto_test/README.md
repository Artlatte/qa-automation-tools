# SoftAutoTest · 软件自动化测试工具

一个 Web / 接口项目的自动化测试工具：Playwright 驱动真实浏览器测 Web UI，requests 调 REST API，接口用例里可以直接插入 SQL 步骤校验数据库。用例都写在 YAML 里，一套 `steps` 同时支持 UI、接口和数据库三种步骤。

工具内置了一个用 Python 标准库 + SQLite 写的演示商城「星云商城」，不用部署任何服务就能跑通「登录 → 搜索 → 购物车 → 下单 → 数据库断言」和异常校验，还带一个接口压测页签。接真实系统时用 `--url` 指过去，用 `--db` 配置数据库连接即可。

![SoftAutoTest 回归完成](../docs/images/soft_ui_regression.png)

## 功能

- **UI + 接口 + 数据库三层校验**：`type: ui` 走浏览器；`type: api` 走接口，中间可以插 `db` 步骤（`sql + params` + `assert_row / assert_rows / assert_rowcount / save`）校验订单、订单明细、购物车等落库数据。
- **内置演示系统**：`demo_site/` 用标准库 `http.server` + SQLite 实现，前端是原生 JS 单页，无外部依赖、无 CDN，离线可用。演示账号 `admin / admin123`、`tester / 123456`。
- **用例级数据隔离**：每条用例启动独立的站点实例（随机空闲端口 + 独立 SQLite 文件），用例之间互不影响，可以任意顺序反复跑；SQL 步骤自动连接当前实例的数据库。
- **断言**：UI 支持文本、可见、隐藏、禁用、可用、输入值、URL、标题，都是带超时的轮询；接口支持状态码、JSONPath 值比对、保存变量和 `${var}` 注入；失败时给目标元素加红框并截图，接口失败保留请求和响应。
- **每步留证**：每个 UI 步骤自动截图（1366×860），每个接口步骤保存请求和响应（密码、Token 自动脱敏），SQL 步骤展示 SQL、参数和结果集，报告里点截图可以放大。
- **接口压测**：固定并发 + 固定时长，输出 QPS、成功率、平均 / P50 / P90 / P95 / P99 / 最大响应时间、逐秒吞吐、状态码分布和错误样本；工作台有实时 QPS 曲线，压测结果单独出报告，也支持 CLI。
- **工程化**：tkinter 工作台（3 个页签）、`--cli` 命令行、`result.json`、`junit.xml`、pytest 封装、CSV 数据驱动示例、GitHub Actions / Jenkinsfile 配置。

## 快速开始

双击 `start_soft_tool.bat`（首次需先运行 `install.bat`），或者用命令行：

```powershell
# 图形工作台（默认勾选全部 7 条用例和「显示浏览器界面」，能看到浏览器自动操作）
.venv\Scripts\python.exe -m soft_auto_test

# CLI 回归（内置演示站点，无头模式，约 16~21 秒）
.venv\Scripts\python.exe -m soft_auto_test --cli

# 只跑某条用例
.venv\Scripts\python.exe -m soft_auto_test --cli soft_auto_test\cases\ui_01_登录校验.yaml
.venv\Scripts\python.exe -m soft_auto_test --cli soft_auto_test\cases\api_02_购物车订单全链路.yaml

# 指向自己的系统，并指定数据库 DSN（SQL 步骤使用，可选）
.venv\Scripts\python.exe -m soft_auto_test --cli --url http://127.0.0.1:8765 --db sqlite:///D:/data/app.db --cases my_case.yaml

# 单独启动演示站点，用浏览器手动看
.venv\Scripts\python.exe -m soft_auto_test.demo_site.server --port 8765 --open

# 接口压测 CLI（演示站点，20 并发 10 秒）
.venv\Scripts\python.exe -m soft_auto_test.loadtest --demo --concurrency 20 --duration 10

# 接口压测 CLI（任意 URL / POST JSON）
.venv\Scripts\python.exe -m soft_auto_test.loadtest --url http://127.0.0.1:8765/api/health --concurrency 50 --duration 15
```

CLI 参数：`--cli` 命令行模式；`--url` 自定义被测地址；`--db` 自定义模式下的数据库 DSN（`sqlite:///path.db` 或 `mysql://user:pass@host:3306/db`）；`--headed` 显示浏览器；`--channel msedge|chrome`；`--cases` 用例列表（不传则跑全部）；`--report-dir` 报告目录。失败退出码 1，通过 0。

浏览器按 **Microsoft Edge → Google Chrome → Playwright 内置 Chromium** 的顺序找，优先复用系统已装的浏览器，不强制下载。如果都不可用：

```powershell
.venv\Scripts\python.exe -m playwright install chromium
```

工作台三个页签：

| 页签 | 说明 |
| --- | --- |
| ① 自动化测试 | 用例列表（默认全选）、运行配置（演示站点 / 自定义地址 + 可选数据库 DSN、显示浏览器、自动打开报告）、概览指标、执行日志、进度条、报告入口 |
| ② 接口压测 | 演示站点或自定义 HTTP 接口、GET/POST、并发（5/10/20/50/100）、时长（5/10/15/30 秒）、JSON 请求体；实时 QPS 曲线、QPS / 累计请求 / 错误率 / 平均响应卡片和结论；独立压测报告 |
| ③ 使用指南 | 上手步骤、YAML 关键字速查（含 `db` 步骤）、示例 |

勾选「显示浏览器界面」会打开真实浏览器窗口，并带约 120ms 的慢放；取消勾选就是无头后台执行，更快。示例报告：[`../docs/demo_reports/soft/report.html`](../docs/demo_reports/soft/report.html)、[`../docs/demo_reports/soft_loadtest/loadtest_report.html`](../docs/demo_reports/soft_loadtest/loadtest_report.html)。

## 内置用例（7 条 / 126 步）

| 类型 | 用例 | 步数 | 覆盖点 |
| --- | --- | --- | --- |
| UI | 01 登录校验与退出登录 | 14 | 错误密码提示、正确登录、用户名回显、退出后回到登录页且主应用隐藏 |
| UI | 02 商品搜索与空结果提示 | 22 | 初始 6 件商品、关键字「星能」命中 1 件及商品名、空结果空态 + 商品网格隐藏、清空后恢复 6 件 |
| UI | 03 加购改量与下单主流程 | 29 | 加购 → 徽标变 1 → 购物车 ¥299.00 → 数量 +1 → ¥598.00 → 结算 → 下单成功 → 订单号 XY 前缀 / 金额 / 购物车清零 |
| UI | 04 空购物车与结算表单校验 | 33 | 空购物车提示 + 结算按钮禁用、关闭抽屉、手机号格式错误提示、收货人为空提示、修正后下单成功 |
| API | 01 登录鉴权与商品查询接口 | 7 | 错误密码 401、缺密码 400、正确登录保存 Token、无 Token 访问购物车 401、带 Token 查空购物车、关键字搜索、不存在订单 404 |
| API+DB | 02 购物车与订单全链路接口 | 11 | 加购、累加、改量、金额 856.0、缺收货人 400、创建订单 201、3 个 SQL 断言（订单主表 / 订单明细两行 / 购物车表清零）、下单后接口清空、订单详情变量注入 |
| API | 03 购物车与下单异常参数校验 | 10 | 不存在商品 404、数量 0、空购物车下单、数量 100 超上限、手机号格式、地址过短、改数量为 0、删除购物车商品后清零 |

用例覆盖了正常流、边界值（数量 0 / 1 / 99 / 100、11 位手机号、地址最小长度）、异常流（未授权、资源不存在、空购物车、空字段）、状态一致性（改量后金额、下单后购物车和数据库同步、退出登录后界面切换）和反向断言（空态可见 / 列表隐藏、按钮禁用）。

## 演示站点「星云商城」

- 前端：`demo_site/static/index.html`，单页应用（登录 → 商城首页 / 搜索 / 商品网格 → 购物车抽屉 → 确认订单弹窗 → 下单成功弹窗），没有任何外部资源。
- 后端：`demo_site/server.py`，`ThreadingHTTPServer` + SQLite，HTTP/1.1 keep-alive，`request_queue_size=128`（为了能压测），写操作用 RLock 串行化。
- 每个实例用独立的 SQLite 文件（默认建在 `soft_auto_test/reports/.runtime/case_*/nebula.db`，实例关闭时自动清理），表结构：

| 表 | 关键字段 | 说明 |
| --- | --- | --- |
| `users` | username / password / nickname | 演示账号：`admin / admin123`（昵称 测试管理员）、`tester / 123456`（测试员） |
| `products` | id / name / description / price / icon / tone | 6 个商品 |
| `tokens` | token / username / created_at | 登录 Token |
| `cart_items` | username / product_id / qty | 购物车明细 |
| `orders` | id / username / receiver / phone / address / total / status / created_at | 订单主表，状态固定为 `已支付` |
| `order_items` | order_id / product_id / name / price / qty / subtotal | 订单明细 |

- 前端给自动化留了稳定的 `id` / `data-id` 钩子（如 `#btn-login`、`[data-id='1'] .btn-add`、`#cart-total`、`#btn-submit-order`、`#order-success`）。接真实项目时建议和开发约定统一的 `data-testid`。

### REST API

| 方法 | 路径 | 鉴权 | 说明 | 主要响应 / 错误 |
| --- | --- | --- | --- | --- |
| GET | `/api/health` | 否 | 健康检查（适合压测打点） | 200 `{"status":"ok","service":"nebula-mall"}` |
| POST | `/api/login` | 否 | 登录换取 Token（8 字节随机 hex） | 200 `{token, username, nickname}`；400 `请输入用户名和密码`；401 `用户名或密码错误` |
| GET | `/api/products?keyword=` | 否 | 商品列表，按名称 / 描述模糊匹配 | 200 `{items, total, keyword}` |
| GET | `/api/cart` | 是 | 当前用户购物车 | 200 `{items, total, count}`；401 `未登录或登录已过期` |
| POST | `/api/cart/items` | 是 | 加购 `{productId, qty?}`（默认 1） | 200 购物车；400 数量非法 / 超过 99；404 `商品不存在` |
| PUT | `/api/cart/items/<id>` | 是 | 修改数量 `{qty}`（1~99） | 200 购物车；400 数量非法；404 商品不存在 |
| DELETE | `/api/cart/items/<id>` | 是 | 移除商品 | 200 购物车 |
| POST | `/api/orders` | 是 | 用当前购物车创建订单 `{receiver, phone, address}` | 201 订单对象；400 `购物车为空…` / `收货人不能为空` / `请输入正确的 11 位手机号` / `收货地址至少 5 个字` |
| GET | `/api/orders/<id>` | 是 | 订单详情 | 200 订单对象；404 `订单不存在` |
| GET | `/api/orders` | 是 | 订单列表 | 200 `{items, total}` |

鉴权头是 `Authorization: Bearer <token>`。订单号格式 `XY + yyyyMMddHHmmss + 3 位序号`。

## YAML 用例语法

文件放在 `cases/*.yaml`。顶层字段：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `name` | 是 | 用例名称 |
| `type` | 否 | `ui`（默认，浏览器）或 `api`（接口 + 可选 SQL） |
| `description` / `tags` | 否 | 说明和标签，显示在界面和报告里 |
| `steps` | 是 | 步骤列表；UI 步骤只能包含一个动作关键字，可附带 `name`（步骤描述）和 `timeout`（秒，默认 5）；接口用例的每个步骤是 `request` 步骤或 `db` 步骤 |

### UI 动作（`type: ui`）

| 动作 | 参数形式 | 说明 |
| --- | --- | --- |
| `goto` | `"/"` 或完整 URL | 打开相对路径（拼接基础地址）或完整地址，等待 `domcontentloaded` |
| `fill` | `["#selector", "文本"]` | 清空并输入文本，等待元素可交互 |
| `click` | `"#selector"` | 点击元素，自动等待可见 / 可用 |
| `press` | `["#selector", "Enter"]` | 对元素按键 |
| `reload` | `true` | 刷新页面 |
| `expect_text` | `["#selector", "期望文本"]` | 轮询断言元素内部文本包含期望文本 |
| `expect_visible` | `"#selector"` | 断言元素在超时内可见 |
| `expect_hidden` | `"#selector"` | 断言元素在超时内不可见 / 不存在 |
| `expect_disabled` | `"#selector"` | 断言元素处于禁用状态（比如空购物车时的结算按钮） |
| `expect_enabled` | `"#selector"` | 断言元素处于可用状态 |
| `expect_value` | `["#selector", "期望值"]` | 断言输入框的 value 等于期望值 |
| `expect_url` | `"包含的片段"` | 轮询断言当前页面 URL 包含指定片段 |
| `expect_title` | `"包含的片段"` | 轮询断言页面标题包含指定片段 |
| `wait` | `0.3` | 等待指定秒数，不截图 |
| `screenshot` | `"检查点名称"` | 标记截图检查点（非 wait 动作每步都会自动截图，这个动作用于给关键截图命名） |

失败时的行为：任一操作或断言超时 / 异常 → 该步骤 `FAIL`，给目标元素加红色 outline，截当前浏览器画面，后续步骤标 `SKIP`，该用例 `FAIL`，然后继续跑下一条用例。

### 接口步骤（`type: api`）

```yaml
- name: 步骤描述（显示在报告里）
  request:
    method: POST                 # GET / POST / PUT / DELETE ...
    url: /api/orders/${order_id} # 相对路径拼接基础地址；支持 ${var} 注入
    headers: {Authorization: "Bearer ${token}"}
    params: {keyword: 星能}      # 可选，URL 查询参数
    json: {productId: 1, qty: 2} # 可选，JSON 请求体（也支持 data: 表单）
  assert_status: 201             # 单个状态码或列表 [200, 201]；不写时 4xx/5xx 视为失败
  assert_json:                   # 可选，JSONPath（简化语法 $.a.b[0].c）到期望值的映射
    "$.status": 已支付
    "$.total": 856.0
  save:                          # 可选，把响应字段存成变量供后面的 ${var} 使用
    order_id: "$.id"
  timeout: 15                    # 可选，请求超时秒数，默认 15
```

- 断言顺序：状态码 → `assert_json` 逐项比对 → `save` 提取变量。任一项失败就停止当前步骤（后面标 SKIP），请求和响应仍会完整记进报告。
- `assert_json` 数值比较带容差（`299` 和 `299.0` 算相等），布尔和数字严格区分；期望值里也支持 `${var}` 注入。
- 变量未定义时会直接报错，不会悄悄发出错误的请求。

### 数据库步骤（`db`，可以放在 `type: api` 用例的任意位置）

```yaml
- name: 数据库校验：订单主表已落库
  db:
    sql: "SELECT username, receiver, total, status FROM orders WHERE id = ?"
    params: ["${order_id}"]      # 支持 ${var} 注入；占位符按驱动来（SQLite 用 ?，MySQL 用 %s）
    # dsn: sqlite:///D:/data/app.db   # 可选，默认用运行配置 / --db；演示模式自动注入当前实例的库
  assert_row: {username: admin, receiver: 测试用户, total: 856.0, status: 已支付}
  timeout: 10

- name: 数据库校验：订单明细两行且金额正确
  db:
    sql: "SELECT name, qty, subtotal FROM order_items WHERE order_id = ? ORDER BY product_id"
    params: ["${order_id}"]
  assert_rows:
    - {name: 星能机械键盘, qty: 2, subtotal: 598.0}
    - {name: 云感无线鼠标, qty: 2, subtotal: 258.0}

- name: 数据库校验：购物车明细已清零
  db:
    sql: "SELECT COUNT(*) AS cnt FROM cart_items WHERE username = ?"
    params: [admin]
  assert_row: {cnt: 0}
```

| 字段 | 说明 |
| --- | --- |
| `db.sql` | 必填，SQL 语句；`SELECT` 返回结果集，`INSERT/UPDATE/DELETE` 返回影响行数 |
| `db.params` | 可选，参数列表，支持 `${var}`（SQLite 用 `?`，MySQL 用 `%s`） |
| `db.dsn` | 可选，覆盖运行配置的数据库连接；支持 `sqlite:///path.db`、`mysql://user:pass@host:3306/db`（MySQL 需要 pymysql） |
| `assert_row` | 断言首行指定列的值（数值带容差比较） |
| `assert_rows` | 按顺序断言全部结果行（行数必须一致，每行按给出的列比对） |
| `assert_rowcount` | 断言行数 / 影响行数 |
| `save` | 把首行指定列保存为 `${var}`，供后面的接口 / SQL 步骤使用 |

演示模式下 Runner 会自动使用当前用例那个独立 SQLite 实例的库文件；自定义地址模式通过工作台的「数据库」输入框或者 CLI `--db` 指定 DSN，也可以在步骤里写 `db.dsn`。

## 演示模式的隔离方式

```text
SoftRunner.run(cases)
  for case in cases:
      if demo_mode:  httpd, base_url = start_server_in_thread()   # 随机端口 + 全新的 SQLite 文件
      UI  -> browser.new_context(1366x860) -> Playwright 执行 -> context.close()
      API -> requests.Session 执行 + db 步骤连接当前实例的 SQLite
      if demo_mode:  httpd.shutdown(); httpd.server_close()        # 关闭并清理临时数据库
```

- 每条用例独立实例，所以可以任意顺序重复跑、反复调试单条用例，不会因为上一条用例下过单、清过购物车、残留登录状态而互相影响。
- 浏览器在一次回归里只启动一次，每条 UI 用例用独立的 context（干净的 Cookie / Storage）和新页面。
- 自定义地址模式（`--url`）不会再启动演示站点，多条用例共享外部系统的状态，用例的前置条件要按真实系统的数据准备方式来设计，数据库通过 `--db` 或步骤里的 `db.dsn` 配置。

## 接口压测（`loadtest.py` + 工作台「② 接口压测」）

- 引擎：`run_loadtest(url, method, headers, params, json_body, concurrency, duration, timeout, stop_event, progress_cb)`，每个线程用独立的 `requests.Session`，按固定并发持续发请求，直到时间到或者收到停止信号。
- 统计：总请求、成功（2xx/3xx）、失败（4xx/5xx 或异常）、错误率、QPS、平均 / 最小 / 最大响应时间、P50 / P90 / P95 / P99、状态码分布、去重后的错误样本（最多 8 条）、逐秒时间线（请求数 / 成功 / 失败 / 平均响应）。
- 判定规则：错误率 > 5% 或零请求 → `bad`（CLI 退出码 1）；错误率 0~5% 或 P95 > 800ms → `warn`；P95 > 2000ms → `bad`；否则 `ok`。
- 报告：`loadtest_report.html`（指标卡 + 结论 + 发现 + 每秒吞吐柱状图（成功 / 失败堆叠）+ 响应时间分位条形图 + 状态码分布 + 逐秒明细表 + 错误样本）、`loadtest_result.json`；`reports/latest_loadtest.html` 指向最近一次。
- CLI：

```powershell
.venv\Scripts\python.exe -m soft_auto_test.loadtest --demo --concurrency 20 --duration 10
.venv\Scripts\python.exe -m soft_auto_test.loadtest --url http://127.0.0.1:8765/api/health --concurrency 50 --duration 15
.venv\Scripts\python.exe -m soft_auto_test.loadtest --demo --path /api/login --method POST --body '{"username":"admin","password":"admin123"}' --concurrency 10 --duration 10
```

`--demo` 会自动启动一个演示站点实例，结束后关闭。本机 20 并发 10 秒大约 7200 个请求，QPS ≈ 720，P95 ≈ 31ms（跟机器负载有关，只能当本机参考值）。这个模块定位是开发 / 测试时随手跑的接口基线测试，阶梯加压、分布式施压、长时间稳定性压测还是用 JMeter / Locust / k6 更合适。

## 报告说明

![软件报告 UI 步骤](../docs/images/soft_report_ui.png)

- 概览：5 张统计卡（用例总数 / 通过 / 失败 / 步骤通过率 / 总耗时）和综合结论条；顶部元信息包括被测系统、浏览器、运行模式、数据库、开始时间、总耗时。
- 用例卡片：通过状态、类型标签、标签、描述、步骤通过数、耗时；失败的用例顶部有一条失败原因。
- 接口步骤：`REQUEST` / `RESPONSE` 双栏对照，有方法色标、状态码色标、耗时、格式化后的 JSON；`Authorization` 和 `password` / `token` 字段显示为 `••••••`，不会写进报告文件。
- SQL 步骤：`SQL` / `RESULT` 双栏对照：SQL 文本 + 参数 + 数据库标识（只显示 `SQLite · nebula.db`，不暴露临时绝对路径）/ 列和结果行。
- UI 步骤：动作标签、步骤描述、结果消息、耗时、定位选择器、1366×860 截图缩略图；点击截图打开灯箱大图，按 Esc 或点遮罩关闭。
- 每次执行输出到 `soft_auto_test/reports/run_YYYYMMDD_HHMMSS/`：`report.html`、`result.json`、`junit.xml`、`assets/*.jpg`；`latest.html` 指向最新报告。

## pytest 与数据驱动

- `tests_pytest/test_yaml_cases.py`：把 `cases/*.yaml`（4 条 UI + 3 条接口 / 数据库）参数化成独立的 pytest 用例，输出到 `tests_pytest/_output/`（已 gitignore）。
- `tests_pytest/test_login_data_driven.py`：读 `tests_pytest/data/login_cases.csv`，用 `pytest.mark.parametrize` 驱动 6 组登录接口数据（正确 / 错误密码 / 空用户名 / 空密码 / 另一账号 / 不存在的用户），演示 pytest + requests 做数据与代码分离。
- `tests_pytest/test_new_features.py`：验证 SQL 断言步骤、压测聚合、稳定性结果和报告文件生成。

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pytest tests_pytest/test_login_data_driven.py -q
```

## 目录结构

```text
soft_auto_test/
├── app.py                 # tkinter 图形工作台（自动化测试 / 接口压测 / 使用指南）
├── loadtest_ui.py         # 接口压测页签（Mixin）
├── runner.py              # SoftRunner：用例校验、Playwright、requests、DB(SQL)、事件回调
├── report.py              # HTML 报告 + result.json + junit.xml
├── loadtest.py            # 接口压测引擎、CLI、HTML 报告
├── demo_site/
│   ├── server.py          # 星云商城后端（标准库 HTTP/REST + SQLite DemoStore）
│   └── static/index.html  # 单页前端
├── cases/                 # 7 条 YAML 用例（4 UI + 3 API/DB，共 126 步）
├── reports/               # 运行产物（gitignore）
└── README.md
```

## FAQ

**Q：为什么优先复用系统 Edge / Chrome，而不是强制 `playwright install chromium`？**  
A：Windows 10/11 自带 Edge，复用系统浏览器可以省掉 150MB 多的下载；Playwright 自带的 Chromium 作为兜底，用统一的 `launch_browser()` 探测。CI 或 Linux 环境执行一次 `playwright install chromium` 就行。

**Q：演示站点是不是「自己测自己」？**  
A：演示站点只是测试靶场，作用跟 Saucedemo 这类公开练习站点差不多，好处是可以离线、确定性地复现完整业务（登录、搜索、购物车、订单、SQL 落库、错误校验）。工具本身（关键字引擎、断言、隔离、SQL 校验、截图、报告、压测）是通用的：用 `--url` 指向真实系统、`--db` 配真实数据库、用例改成真实系统的选择器就能用。接真实项目时建议和开发约定稳定的 `data-testid`，接口用例直接针对真实 API 写。

**Q：SQL 校验在真实项目里怎么用？**  
A：通过 `--db`（或者工作台的数据库输入框）传真实库的 DSN；MySQL 需要 `pip install pymysql`，`db.sql` 里用 `%s` 占位符。建议用只读账号 / 测试库，断言用参数化查询，报告里内置的 `mask_dsn` 会隐藏密码和 SQLite 临时路径。

**Q：UI 断言失败后还会继续执行后面的步骤吗？**  
A：不会。现在的策略是用例内快速失败：失败的步骤标红并截图，后面的步骤标 SKIP，然后继续跑下一条用例，避免脏状态引起误报，报告里能直接看到第一个失败点。如果想让失败后继续，可以改 `SoftRunner._run_ui_case` 里 `failed_at` 那段逻辑。

**Q：怎么新增一个 UI 关键字？**  
A：三步：在 `runner.py` 的 `UI_ACTIONS` 里加上动作名 → 在 `ui_step_desc()` 补默认描述 → 在 `_exec_ui()` 里加执行分支并返回中文消息。报告和界面不用改。

**Q：在 CI 里怎么用？**  
A：`.venv\Scripts\python.exe -m soft_auto_test --cli --report-dir artifacts\soft`，根据退出码（0 / 1）做门禁；`junit.xml` 可以被 Jenkins / GitLab / GitHub Actions 的测试报告插件解析，`result.json` 里有逐用例、逐步骤的结果和耗时。演示模式不依赖外部环境，适合无头 CI。
