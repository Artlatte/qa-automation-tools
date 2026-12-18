# QA Automation Toolkit

用 Python 写的两个自动化测试工具：

- **GameAutoTest**：游戏 UI 自动化，基于 OpenCV 模板匹配定位界面元素，支持 ADB 真机 / 模拟器，内置一台可交互的模拟设备，带客户端性能采集和 Monkey 稳定性测试。
- **SoftAutoTest**：Web 与接口自动化，Playwright 驱动浏览器做 UI 自动化、requests 做接口自动化，接口用例里可以插入 SQL 校验数据库，附带一个接口压测模块。

两个工具都有 tkinter 图形界面和命令行用法，用例写成 YAML，运行后生成离线的 HTML 报告，并输出 `result.json` 和 `junit.xml`。

## 安装

第一次使用（或 clone 后）双击 `install.bat`，会在项目目录创建 `.venv` 并装好依赖。手动安装：

```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m playwright install chromium   # 系统已有 Edge/Chrome 可省略
```

Linux / macOS 下把 `.venv\Scripts\python.exe` 换成 `python`。

## 快速开始

双击 `start_game_tool.bat` 或 `start_soft_tool.bat` 打开图形界面。默认已选好内置被测对象并勾选全部用例，点「开始执行」，结束后会自动打开测试报告。

命令行用法：

```bash
# 游戏回归（内置模拟设备）
.venv\Scripts\python.exe -m game_auto_test --cli

# 游戏稳定性测试
.venv\Scripts\python.exe -m game_auto_test --stability --events 300 --seed 42

# 软件回归（UI + 接口 + SQL 校验）
.venv\Scripts\python.exe -m soft_auto_test --cli

# 接口压测
.venv\Scripts\python.exe -m soft_auto_test.loadtest --demo --concurrency 20 --duration 10

# 全部测试（unittest + YAML 用例 + 数据驱动）
.venv\Scripts\python.exe -m pytest -q
```

两个工具的 CLI 都是失败退出码为 1、成功为 0，可以直接接入 CI。

## 两个工具

| | GameAutoTest | SoftAutoTest |
| --- | --- | --- |
| 被测对象 | 内置模拟手游「星旅幻想」；可切 ADB 真机 / 模拟器 | 内置演示商城「星云商城」（SQLite）；可用 `--url` 指向自己的系统 |
| 用例 | YAML：模板匹配、点击、等待、断言、截图等动作 | YAML：UI 步骤（Playwright）、接口步骤（requests）、SQL 步骤 |
| 专项 | 性能采集（FPS / CPU / 内存 / 电池温度）；Monkey 稳定性测试 | 数据库校验；接口压测（QPS、成功率、P50/P90/P95/P99） |
| 报告与工程化 | HTML 报告、`result.json`、`junit.xml`、pytest 封装 | 同左，另有 CSV 数据驱动示例 |

## 目录结构

```text
qa-automation-tools/
├── common/                 # tkinter 主题组件、报告样式、JUnit 导出
├── game_auto_test/         # GameAutoTest：视觉匹配、设备抽象、性能、稳定性、工作台
├── soft_auto_test/         # SoftAutoTest：UI/API/SQL 执行、演示站点、压测、工作台
├── tests/                  # unittest
├── tests_pytest/           # pytest 封装：YAML 参数化、CSV 数据驱动
├── tools/                  # 模拟设备素材生成脚本
├── ci/                     # GitHub Actions 与 Jenkins 配置示例
├── install.bat / start_game_tool.bat / start_soft_tool.bat / run_tests.bat
├── requirements.txt / pytest.ini / LICENSE
└── README.md
```

## 更多说明

- GameAutoTest 的 CLI 参数、YAML 动作、模板制作与真机接入：[`game_auto_test/README.md`](game_auto_test/README.md)
- SoftAutoTest 的 CLI 参数、YAML 语法、API 与数据库步骤：[`soft_auto_test/README.md`](soft_auto_test/README.md)

CI 配置示例放在 `ci/` 下：`ci/github-actions.yml`（复制到 `.github/workflows/ci.yml` 启用）和 `ci/Jenkinsfile`。

## License

[MIT](LICENSE)
