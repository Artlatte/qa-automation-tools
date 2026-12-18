# GameAutoTest · 游戏自动化测试工具

面向手游 / 客户端游戏的 UI 自动化工具。用 OpenCV 模板匹配定位界面元素，通过 ADB 截图和点击操作设备；内置一台可交互的模拟设备「星旅幻想」，不连真机也能跑通整套流程。附带客户端性能采集和 Monkey 稳定性测试，提供 tkinter 图形界面和命令行。

## 功能

- 模拟设备「星旅幻想」（720×1280，含登录、引导、主城、背包、道具详情、商城、购买确认）和 ADB 真机 / 模拟器共用一套设备接口，可随时切换。
- OpenCV 模板匹配，支持置信度阈值、超时轮询和单步阈值覆盖。
- 每一步保存带命中框的标注截图；失败时用红框标出最高分候选位置。
- 性能采集：FPS、CPU、内存、电池温度，实时曲线、自动分析，导出 CSV 和 HTML 报告。
- 稳定性测试：随机事件覆盖核心界面并统计触达次数；ADB 模式下调用系统 `monkey` 并解析 `logcat` 中的崩溃与 ANR。
- 输出 HTML 报告、`result.json`、`junit.xml`，支持 pytest 参数化。

## 快速开始

```powershell
# 图形工作台（首次需先运行 install.bat）
.venv\Scripts\python.exe -m game_auto_test

# CLI 回归（模拟设备，运行 scripts/ 下全部用例）
.venv\Scripts\python.exe -m game_auto_test --cli

# 稳定性测试
.venv\Scripts\python.exe -m game_auto_test --stability --events 300 --seed 42

# 只跑指定用例
.venv\Scripts\python.exe -m game_auto_test --cli game_auto_test\scripts\02_背包使用道具.yaml
```

常用 CLI 参数：

| 参数 | 说明 |
| --- | --- |
| `--cli` | 命令行模式 |
| `--device demo\|adb` | 模拟设备（默认）或 ADB 真机 / 模拟器 |
| `--serial` / `--package` | ADB 设备序列号和游戏包名 |
| `--cases` | 用例 YAML 路径列表，不传则运行 `scripts/` 全部用例 |
| `--report-dir` | 报告输出目录 |
| `--threshold` / `--timeout` | 模板匹配阈值（默认 0.85）/ 查找超时秒数（默认 5） |
| `--stability` | 运行稳定性测试 |
| `--events` / `--seed` | 随机事件数（默认 300）/ 随机种子（默认 42） |

工作台有四个页签：自动化回归、性能采集、稳定性测试、使用指南。

## YAML 用例

用例放在 `scripts/*.yaml`：

```yaml
name: 背包使用道具主流程
app: com.demo.starlight
steps:
  - action: launch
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

支持的动作：`launch`、`wait_image`、`click_image`、`assert_image`、`assert_not_image`、`tap`、`swipe`、`input`、`back`、`keyevent`、`sleep`、`log`、`screenshot`、`shell`。步骤可带 `desc`、`timeout`、`threshold`、`wait_after` 字段。

项目自带 5 条用例（61 步），覆盖新手引导、背包道具、商城购买、登录流转、返回键与取消操作。

## 接入 ADB 真机 / 模拟器

1. 装好 Android SDK Platform-Tools，`adb devices` 能看到状态为 `device` 的设备。
2. 启动模拟器或连接真机，打开游戏并停在可截图的界面。
3. 在工作台切到「ADB 真机 / 模拟器」，刷新并选择设备，填写游戏包名。
4. 把当前设备分辨率下的游戏截图裁剪成 PNG 模板放进 `templates/`，文件名与 YAML 中的 `image` 对应。

模板只包含稳定的控件区域，避开倒计时、红点等动态内容；界面有渐变或半透明遮罩时可把 `threshold` 调到 0.75~0.82。模拟设备的画面、浮层与模板可用 `tools/gen_game_demo_assets.py` 重新生成。

## 测试

```powershell
.venv\Scripts\python.exe -m pytest tests_pytest/test_yaml_cases.py -q -k game
```

## 目录结构

```text
game_auto_test/
├── app.py / stability_ui.py   # tkinter 工作台与稳定性页签
├── engine.py                  # YAML 关键字执行引擎
├── device.py                  # BaseDevice / DemoDevice / ADBDevice
├── vision.py                  # 模板匹配与截图标注
├── perf.py                    # 性能采集、分析与报告
├── stability.py               # Monkey 稳定性测试与报告
├── report.py                  # HTML 报告 + result.json + junit.xml
├── scripts/                   # 5 条 YAML 用例
├── templates/                 # 14 张模板图
└── demo_assets/               # 模拟设备画面、浮层与热区
```
