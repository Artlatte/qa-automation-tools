# QA Automation Toolkit

用 Python 写的两个自动化测试小工具，一个测手游，一个测 Web / 接口项目：

- **GameAutoTest**：基于 OpenCV 图像识别的游戏 UI 自动化，支持 ADB 真机和内置模拟设备，附带客户端性能采集和 Monkey 稳定性测试。
- **SoftAutoTest**：用 Playwright 做 Web UI 自动化、requests 做接口自动化，接口用例里可以直接写 SQL 校验数据库，另外带一个简单的接口压测模块。

两个工具都是 tkinter 图形界面 + 命令行两种用法，用例写成 YAML，执行后生成离线的 HTML 报告，同时输出 `result.json` 和 `junit.xml`。

为了让项目克隆下来就能跑，两个工具各带了一个用代码模拟的被测对象：一个是模拟手游「星旅幻想」（可交互的界面状态机），一个是基于 SQLite 的演示商城「星云商城」。不接真机、不部署服务也能把整套流程走完。真实接入的入口也都保留了：GameAutoTest 可以切到 ADB 真机 / 模拟器，SoftAutoTest 可以用 `--url` 指向自己的系统并用 `--db` 配 SQLite / MySQL。

## 安装

第一次使用（或 clone 之后）双击 `install.bat`，脚本会在项目目录里创建 `.venv`、装依赖，pip 缓存和临时目录也放在项目下，不占 C 盘。

手动安装：

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium   # 系统已有 Edge/Chrome 可以不装
```

Linux / macOS 把 `.venv\Scripts\python.exe` 换成 `python` 即可。SoftAutoTest 会按 Edge → Chrome → Playwright 自带 Chromium 的顺序找能用的浏览器，Windows 10/11 一般装完依赖就能跑。

## 快速开始

| | 操作 |
| --- | --- |
| 1 | 双击 `install.bat` 安装依赖 |
| 2 | 双击 `start_game_tool.bat` 或 `start_soft_tool.bat` 打开工作台 |
| 3 | 默认已经选好内置演示对象并勾选了全部用例，点「开始执行」，等十几秒会自动打开测试报告 |
| 4 | 想跑单元测试的话双击 `run_tests.bat`（20 条，约 7 秒） |

命令行用法：

```bash
# 游戏回归（内置模拟设备，约 11 秒）
.venv\Scripts\python.exe -m game_auto_test --cli

# 游戏稳定性测试（Monkey 随机事件，300 次，约 3 秒）
.venv\Scripts\python.exe -m game_auto_test --stability --events 300 --seed 42

# 软件回归（UI + 接口 + SQL 校验，无头模式约 16~21 秒）
.venv\Scripts\python.exe -m soft_auto_test --cli

# 接口压测（演示站点，20 并发 10 秒）
.venv\Scripts\python.exe -m soft_auto_test.loadtest --demo --concurrency 20 --duration 10

# 全部测试：20 条 unittest + 12 条 YAML 用例 + 6 条 CSV 数据驱动 + 3 条新特性测试
.venv\Scripts\python.exe -m pytest -q
```

失败时 CLI 退出码为 1，成功为 0，可以直接拿来做 CI 门禁。

## 示例报告

仓库里放了五份真实运行生成的报告，clone 下来就能直接打开看（GitHub 网页只显示 HTML 源码，需要下载到本地双击）：

- 游戏回归：[`docs/demo_reports/game/report.html`](docs/demo_reports/game/report.html)
- 游戏性能：[`docs/demo_reports/game_perf/perf_report.html`](docs/demo_reports/game_perf/perf_report.html)
- 游戏稳定性：[`docs/demo_reports/game_stability/stability_report.html`](docs/demo_reports/game_stability/stability_report.html)
- 软件回归：[`docs/demo_reports/soft/report.html`](docs/demo_reports/soft/report.html)
- 接口压测：[`docs/demo_reports/soft_loadtest/loadtest_report.html`](docs/demo_reports/soft_loadtest/loadtest_report.html)

## 界面截图

GameAutoTest 有四个页签，下面是回归、性能采集、稳定性测试完成后的界面：

![GameAutoTest 回归](docs/images/game_ui_regression.png)

![GameAutoTest 性能采集](docs/images/game_ui_perf.png)

![GameAutoTest 稳定性测试](docs/images/game_ui_stability.png)

内置模拟手游的界面（程序生成的 720×1280 画面，包含登录、引导、主城、背包、道具详情、商城、购买确认）：

![模拟游戏画面](docs/images/game_demo_screens.png)

对应的三份游戏报告：

![游戏回归报告](docs/images/game_report_overview.png)

![游戏性能报告](docs/images/game_perf_report.png)

![游戏稳定性报告](docs/images/game_stability_report.png)

SoftAutoTest 有三个页签（自动化测试 / 接口压测 / 使用指南）：

![SoftAutoTest 回归](docs/images/soft_ui_regression.png)

![SoftAutoTest 接口压测](docs/images/soft_ui_loadtest.png)

演示站点界面：

| 登录页 | 商城首页 | 下单成功 |
| --- | --- | --- |
| ![登录](docs/images/soft_site_login.png) | ![商城](docs/images/soft_site_store.png) | ![下单成功](docs/images/soft_site_order_success.png) |

软件回归报告（接口请求/响应双栏，密码和 Token 会脱敏；SQL 和结果集双栏；UI 截图可以点开看大图）：

![软件报告概览](docs/images/soft_report_overview.png)

![软件报告 SQL 校验步骤](docs/images/soft_report_db.png)

![软件报告 UI 步骤](docs/images/soft_report_ui.png)

接口压测报告：

![接口压测报告](docs/images/soft_loadtest_report.png)

## 两个工具都做了什么

| | GameAutoTest | SoftAutoTest |
| --- | --- | --- |
| 被测对象 | 模拟手游「星旅幻想」；可切 ADB 真机 / 模拟器 | 演示商城「星云商城」（SQLite）；可用 `--url` 指向任意系统 |
| 用例形式 | YAML，14 个动作（`click_image / wait_image / assert_image / assert_not_image`、坐标点击、滑动、返回键、输入、`shell` 等） | YAML，`type: ui` 走浏览器（15 个 UI 动作），`type: api` 走接口，可插入 `db` 步骤 |
| 定位 / 断言 | OpenCV 模板匹配，支持阈值和超时；失败时截图标出最高分候选位置 | Playwright 等待与断言（文本、可见、隐藏、禁用、输入值、URL、标题）；接口断言状态码和 JSONPath |
| 专项测试 | 性能采集：FPS / CPU / 内存 / 电池温度，实时曲线、自动分析、CSV + HTML 报告。稳定性：随机事件覆盖 8 个界面，ADB 下调用 `monkey` 并解析 `logcat` 找崩溃和 ANR | 数据库校验：在接口用例里写 SQL，断言查询结果或影响行数。接口压测：固定并发 + 时长，统计 QPS、成功率、P50/P90/P95/P99、逐秒吞吐和错误样本 |
| 隔离 | 每个 YAML 用例独立执行，失败后后续步骤标 SKIP | 每条用例启动独立的演示站点实例（随机端口 + 独立 SQLite 文件），互不影响 |
| 报告 | `report.html` / `perf_report.html` / `stability_report.html`、`result.json`、`junit.xml` | `report.html` / `loadtest_report.html`、`result.json`、`junit.xml` |
| 工程化 | CLI、pytest 参数化、GitHub Actions 与 Jenkinsfile 示例 | 同左，另有 CSV 参数化的登录接口数据驱动示例 |

细节（完整的 YAML 关键字表、配置项、API 一览、FAQ）在子目录文档里：

- [`game_auto_test/README.md`](game_auto_test/README.md)
- [`soft_auto_test/README.md`](soft_auto_test/README.md)

## YAML 用例示例

**GameAutoTest**：

```yaml
name: 背包使用道具主流程
app: com.demo.starlight
tags: [核心功能, 背包]
steps:
  - action: launch
  - action: wait_image
    image: btn_start.png
    timeout: 5
  - action: click_image
    image: btn_start.png
    desc: 点击「开始游戏」进入新手引导
  - action: click_image
    image: btn_skip_guide.png
    desc: 跳过引导
  - action: click_image
    image: nav_backpack.png
    desc: 点击底部导航「背包」
  - action: assert_image
    image: title_backpack.png
  - action: click_image
    image: item_potion.png
  - action: click_image
    image: btn_use.png
  - action: wait_image
    image: btn_confirm_use.png
  - action: click_image
    image: btn_confirm_use.png
  - action: assert_image
    image: toast_used.png
  - action: assert_not_image
    image: btn_confirm_use.png
  - action: screenshot
    name: 使用道具后背包
```

**SoftAutoTest**：UI、接口、SQL 共用一套 `steps`：

```yaml
# UI 用例：Playwright 驱动浏览器
name: 加购改量与下单主流程
type: ui
steps:
  - goto: "/"
  - fill: ["#username", "admin"]
  - click: "#btn-login"
  - expect_text: ["#user-name", "admin"]
  - click: "[data-id='1'] .btn-add"
  - click: "#btn-cart"
  - expect_text: ["#cart-total", "¥299.00"]
  - click: ".cart-item[data-id='1'] .qty-plus"
  - expect_text: ["#cart-total", "¥598.00"]
  - click: "#btn-checkout"
  - fill: ["#receiver", "测试用户"]
  - click: "#btn-submit-order"
  - expect_visible: "#order-success"
```

```yaml
# 接口 + 数据库用例：requests 发请求，db 步骤执行 SQL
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

## 测试

仓库自带三层测试：

```bash
# 20 条 unittest：解析函数、断言、状态机、隔离和失败路径
.venv\Scripts\python.exe -m unittest discover -s tests -v

# 41 条 pytest：上面的 unittest + 把 12 条 YAML 用例参数化 + 6 条 CSV 数据驱动 + 3 条新特性
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pytest tests_pytest/test_yaml_cases.py -q -k game     # 只跑游戏 YAML
.venv\Scripts\python.exe -m pytest tests_pytest/test_yaml_cases.py -q -k api      # 只跑软件接口 + SQL
.venv\Scripts\python.exe -m pytest tests_pytest/test_yaml_cases.py -q -k ui       # 只跑软件 UI
```

最近一次在 Windows 11 / Python 3.11 下的结果：

| 项目 | 结果 |
| --- | --- |
| `pytest -q` | 40 通过 + 1 跳过（本机检测到在线模拟器时，「无 ADB 设备提示」那条会自动跳过），约 70 秒 |
| `run_tests.bat`（unittest） | 20 条通过，约 7 秒 |
| 游戏回归（模拟设备） | 5 / 5 用例，61 / 61 步，约 11 秒 |
| 游戏稳定性（模拟设备，300 事件） | 300 / 300 事件，8 / 8 状态覆盖，0 崩溃 / 0 ANR，约 3 秒 |
| 软件回归（无头 + 演示站点） | 7 / 7 用例，126 / 126 步（含 3 个 SQL 断言步骤），约 16~21 秒 |
| 接口压测（演示站点） | 20 并发 10 秒约 7200 请求，QPS ≈ 720，P95 ≈ 31 ms（跟机器负载有关） |

CI 配置参考：`ci/github-actions.yml`（Ubuntu + Python 3.11，依次跑 pytest、游戏回归、游戏稳定性、软件回归、接口压测并上传 `artifacts/`）和 `ci/Jenkinsfile`（等价的 Jenkins 声明式流水线，收集 JUnit 并归档产物）。用 GitHub Actions 时把 `ci/github-actions.yml` 复制到 `.github/workflows/ci.yml` 即可。这两份配置还没有在远端的 GitHub Actions 或 Jenkins 上实际跑过，里面的命令都在本地跑通了。

## 项目结构

```text
qa-automation-tools/
├── common/                         # 共用：tkinter 主题组件、报告基础样式/脚本、JUnit 导出
├── game_auto_test/                 # GameAutoTest 游戏自动化测试工具
│   ├── app.py / stability_ui.py    # tkinter 工作台 + 稳定性页签
│   ├── engine.py                   # YAML 关键字执行引擎 + 步骤截图/标注
│   ├── device.py                   # BaseDevice / DemoDevice / ADBDevice + dumpsys 解析
│   ├── vision.py                   # OpenCV 模板匹配、结果标注
│   ├── perf.py                     # 性能采集、指标分析、CSV 与 HTML 报告
│   ├── stability.py                # Monkey 随机事件、状态覆盖、logcat 崩溃/ANR 检测与报告
│   ├── report.py                   # 回归 HTML 报告 + result.json + junit.xml
│   ├── scripts/                    # 5 条 YAML 用例
│   ├── templates/                  # 14 张图像识别模板
│   ├── demo_assets/                # 模拟设备的画面、浮层、热区
│   └── README.md
├── soft_auto_test/                 # SoftAutoTest 软件自动化测试工具
│   ├── app.py / loadtest_ui.py     # tkinter 工作台 + 接口压测页签
│   ├── runner.py                   # UI + API + DB(SQL) 关键字执行引擎
│   ├── report.py                   # 软件 HTML 报告 + result.json + junit.xml
│   ├── loadtest.py                 # 接口压测引擎、CLI、HTML 报告
│   ├── demo_site/
│   │   ├── server.py               # 星云商城后端（标准库 HTTP + SQLite）
│   │   └── static/index.html       # 单页前端（无外部依赖）
│   ├── cases/                      # 7 条 YAML 用例（4 UI + 3 接口/数据库）
│   └── README.md
├── tests/                          # 20 条 unittest
├── tests_pytest/                   # pytest 封装：YAML 参数化、CSV 数据驱动、新特性测试
├── tools/gen_game_demo_assets.py   # 生成模拟游戏画面、模板与热区
├── ci/github-actions.yml           # GitHub Actions 配置（复制到 .github/workflows/ci.yml 启用）
├── ci/Jenkinsfile                  # Jenkins 配置
├── docs/
│   ├── images/                     # README 截图
│   └── demo_reports/               # 五份运行示例报告
├── install.bat / start_*.bat / run_tests.bat
├── requirements.txt / pytest.ini / LICENSE / .gitignore
└── README.md
```

## 已知限制

- ADB 真机 / 模拟器这条路径，目前在本机模拟器上验证过设备连接、整屏截图和电池温度采集；针对具体游戏的模板匹配、`monkey` 稳定性和完整性能采集，需要按目标游戏的分辨率准备模板、填好包名后再实测。命令拼接和 `dumpsys` / `logcat` 解析函数有单元测试覆盖，若遇到厂商 ROM 输出格式不同导致某项指标取不到，按实际输出调一下正则即可。
- `--db` 支持 SQLite 和 MySQL（MySQL 需要额外装 `pymysql`）。目前只有 SQLite 路径有端到端的用例覆盖，MySQL 没连真实库测过。
- 演示模式下的性能数据是按场景写死的仿真值（带一点波动），只用来跑通采集、分析和报告流程，不代表真实游戏的性能。
- 接口压测是固定并发按时间施压，输出的是本机上的测试结果，适合开发时随手测一下接口基线；阶梯加压、分布式施压、长稳压测这类需求还是建议用 JMeter / Locust / k6。

## License

[MIT](LICENSE)
