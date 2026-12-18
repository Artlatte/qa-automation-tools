# SoftAutoTest · 软件自动化测试工具

面向 Web 与接口项目的自动化测试工具。Playwright 驱动真实浏览器做 UI 自动化，requests 做接口自动化，接口用例里可以插入 SQL 步骤校验数据库。内置一个基于 SQLite 的演示商城「星云商城」，不部署任何服务即可跑通完整流程，也可以用 `--url` 指向自己的系统。附带接口压测模块，提供 tkinter 图形界面和命令行。

## 功能

- 一套 YAML 用例支持三种步骤：`type: ui` 走浏览器，`type: api` 走接口，接口用例中可插入 `db` 步骤执行 SQL 断言。
- UI 断言支持文本、可见、隐藏、禁用、可用、输入值、URL、标题；接口支持状态码、JSONPath、变量保存与 `${var}` 注入。
- 每条用例独立启动一个演示站点实例（随机端口 + 独立 SQLite 文件），用例之间互不影响；SQL 步骤自动连接当前实例的数据库。
- 每个 UI 步骤自动截图，接口步骤保留请求与响应（密码、Token 自动脱敏），SQL 步骤展示 SQL、参数与结果集。
- 接口压测：固定并发 + 时长，输出 QPS、成功率、P50/P90/P95/P99、逐秒吞吐、状态码分布和错误样本。
- 输出 HTML 报告、`result.json`、`junit.xml`，提供 pytest 封装与 CSV 数据驱动示例。

## 快速开始

```powershell
# 图形工作台（首次需先运行 install.bat）
.venv\Scripts\python.exe -m soft_auto_test

# CLI 回归（内置演示站点，无头模式）
.venv\Scripts\python.exe -m soft_auto_test --cli

# 只跑指定用例
.venv\Scripts\python.exe -m soft_auto_test --cli soft_auto_test\cases\api_02_购物车订单全链路.yaml

# 指向自己的系统，并指定数据库 DSN（可选）
.venv\Scripts\python.exe -m soft_auto_test --cli --url http://127.0.0.1:8765 --db sqlite:///D:/data/app.db

# 接口压测
.venv\Scripts\python.exe -m soft_auto_test.loadtest --demo --concurrency 20 --duration 10
.venv\Scripts\python.exe -m soft_auto_test.loadtest --url http://127.0.0.1:8765/api/health --concurrency 50 --duration 15
```

常用 CLI 参数：

| 参数 | 说明 |
| --- | --- |
| `--cli` | 命令行模式 |
| `--url` | 自定义被测地址 |
| `--db` | 自定义模式的数据库 DSN：`sqlite:///path.db` 或 `mysql://user:pass@host:3306/db` |
| `--headed` | 显示浏览器窗口 |
| `--cases` | 用例 YAML 路径列表，不传则运行 `cases/` 全部用例 |
| `--report-dir` | 报告输出目录 |

浏览器按 Edge → Chrome → Playwright 内置 Chromium 的顺序查找；都没有时执行 `.venv\Scripts\python.exe -m playwright install chromium`。

工作台有三个页签：自动化测试、接口压测、使用指南。演示站点也可以用 `.venv\Scripts\python.exe -m soft_auto_test.demo_site.server --port 8765 --open` 单独启动。

## YAML 用例

用例放在 `cases/*.yaml`，顶层字段为 `name`、`type`（`ui` / `api`）、`description`、`tags`、`steps`。

UI 动作：`goto`、`fill`、`click`、`press`、`reload`、`expect_text`、`expect_visible`、`expect_hidden`、`expect_disabled`、`expect_enabled`、`expect_value`、`expect_url`、`expect_title`、`wait`、`screenshot`。

接口步骤示例：

```yaml
name: 购物车与订单全链路接口
type: api
steps:
  - name: 登录并保存 Token
    request: {method: POST, url: /api/login, json: {username: admin, password: admin123}}
    assert_status: 200
    save: {token: "$.token"}
  - name: 加入购物车
    request:
      method: POST
      url: /api/cart/items
      headers: {Authorization: "Bearer ${token}"}
      json: {productId: 1, qty: 2}
    assert_status: 200
    assert_json: {"$.total": 598.0, "$.count": 2}
  - name: 提交订单
    request:
      method: POST
      url: /api/orders
      headers: {Authorization: "Bearer ${token}"}
      json: {receiver: 测试用户, phone: "13800138000", address: 星云市高新区测试路 1 号}
    assert_status: 201
    save: {order_id: "$.id"}
  - name: 数据库校验：订单主表已落库
    db:
      sql: "SELECT username, receiver, total, status FROM orders WHERE id = ?"
      params: ["${order_id}"]
    assert_row: {username: admin, receiver: 测试用户, total: 598.0, status: 已支付}
```

数据库步骤支持 `assert_row`、`assert_rows`、`assert_rowcount` 与 `save`（与 `db` 并列写在步骤里）。演示站点账号 `admin / admin123`、`tester / 123456`，REST API 覆盖登录、商品、购物车、订单与健康检查。

项目自带 7 条用例（4 条 UI + 3 条接口 / 数据库，共 126 步）。

## 接口压测

`soft_auto_test.loadtest` 支持 `--url` 或 `--demo`，可配置 `--method`、`--path`、`--body`、`--concurrency`、`--duration`。压测结束后输出 `loadtest_report.html` 与 `loadtest_result.json`，错误率超过 5% 或零请求时 CLI 退出码为 1。

## 测试

```powershell
.venv\Scripts\python.exe -m pytest tests_pytest/test_yaml_cases.py -q -k "api or ui"
.venv\Scripts\python.exe -m pytest tests_pytest/test_login_data_driven.py -q
```

## 目录结构

```text
soft_auto_test/
├── app.py / loadtest_ui.py   # tkinter 工作台与压测页签
├── runner.py                 # UI / API / DB 关键字执行引擎
├── report.py                 # HTML 报告 + result.json + junit.xml
├── loadtest.py               # 接口压测引擎、CLI 与报告
├── demo_site/                # 星云商城演示站点（标准库 HTTP + SQLite）
├── cases/                    # 7 条 YAML 用例
└── reports/                  # 运行产物
```
