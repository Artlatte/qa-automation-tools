# GameAutoTest · 游戏自动化测试工具

一个面向手游 / 客户端游戏的 UI 自动化工具，用 OpenCV 模板匹配定位界面元素，走 ADB 截图和点击，另外带客户端性能采集和 Monkey 稳定性测试。带 tkinter 图形工作台，也可以命令行运行。

工具内置了一台模拟设备「星旅幻想」（720×1280 的模拟手游，界面状态可以真实流转），不连真机也能把回归、性能、稳定性整套流程跑通。接真机时在界面里切到「ADB 真机 / 模拟器」或者命令行加 `--device adb`，设备层和引擎不需要改。

![GameAutoTest 回归完成](../docs/images/game_ui_regression.png)

## 功能

- **零配置可跑**：内置 5 条 YAML 用例、14 张模板和模拟设备「星旅幻想」（登录 → 引导 → 主城 → 背包 → 道具详情 → 商城 → 购买确认）。
- **设备抽象**：`DemoDevice` 和 `ADBDevice` 实现同一个 `BaseDevice` 接口，引擎、性能、稳定性、报告各层不关心底层是模拟画面还是真机。
- **图像识别**：OpenCV `TM_CCOEFF_NORMED` 模板匹配，支持置信度阈值、超时轮询、单步覆盖阈值；核心动作是 `click_image / wait_image / assert_image / assert_not_image`。
- **每步留痕**：每一步保存标注截图（命中框 + 中心十字），失败时用红框标出最高分候选位置，报告里点击可放大。
- **模拟设备可以手动操作**：点击工作台左侧的实时预览就能直接操作设备（比如手动点进背包），和脚本执行不冲突。
- **性能采集**：FPS / CPU / 内存 / 电池温度，实时 FPS 曲线 + 指标卡 + 自动分析结论，导出 `perf_samples.csv` 和带 SVG 图表的 HTML 报告。
- **稳定性测试（Monkey）**：模拟设备用带偏向的随机事件覆盖 8 个核心界面，统计触达次数；ADB 真机调用系统 `monkey` 并解析 `logcat` 检测 `FATAL EXCEPTION` / `ANR in`，输出独立报告。
- **报告和工程化**：HTML 报告不依赖外部资源，另有 `result.json`、`junit.xml`、CLI 退出码、pytest 参数化封装、GitHub Actions / Jenkinsfile 示例。

## 快速开始

```powershell
# 打开图形工作台（首次需先运行 install.bat 创建 .venv）
.venv\Scripts\python.exe -m game_auto_test

# CLI 回归（模拟设备，跑 scripts/ 下全部用例）
.venv\Scripts\python.exe -m game_auto_test --cli

# CLI 稳定性测试
.venv\Scripts\python.exe -m game_auto_test --stability --events 300 --seed 42

# 只跑指定用例，自定义报告目录
.venv\Scripts\python.exe -m game_auto_test --cli game_auto_test\scripts\02_背包使用道具.yaml --report-dir game_auto_test\reports\demo

# 界面有渐变 / 粒子 / 半透明遮罩导致匹配偏弱时，调低阈值、加长超时
.venv\Scripts\python.exe -m game_auto_test --cli --threshold 0.8 --timeout 8
```

CLI 参数：

| 参数 | 说明 |
| --- | --- |
| `--cli` | 命令行模式（不打开图形界面） |
| `--device demo\|adb` | demo = 模拟设备（默认），adb = 真机 / 模拟器 |
| `--serial` / `--package` | 指定 ADB 设备和游戏包名；`--package` 同时用于稳定性和性能采集 |
| `--cases` | 用例 YAML 路径列表，不传时运行 `scripts/` 下全部用例 |
| `--report-dir` | 报告输出目录 |
| `--threshold` / `--timeout` | 模板匹配阈值（默认 0.85）/ 默认图像查找超时秒数（默认 5） |
| `--stability` | 运行稳定性测试（可以不写 `--cli`） |
| `--events` / `--seed` / `--throttle` | 随机事件数（默认 300）、随机种子（默认 42）、ADB monkey 事件间隔毫秒（默认 200） |

回归或稳定性失败时退出码为 1，成功为 0。

工作台四个页签：

| 页签 | 说明 |
| --- | --- |
| ① 自动化回归 | 设备连接（模拟 / ADB）、实时预览（点击可手动操作）、勾选用例（默认全选）、执行日志、步骤进度，完成后自动打开报告 |
| ② 性能采集 | 选场景和时长（10/15/30/60 秒），实时 FPS 曲线、5 张指标卡、自动结论，结束后打开性能报告 |
| ③ 稳定性测试 | 随机事件数（100/300/500）和随机种子，实时进度、事件数 / 状态覆盖 / 崩溃 ANR / 耗时卡片、8 个界面的触达次数和首次截图、崩溃日志（ADB） |
| ④ 使用指南 | 上手步骤、YAML 动作速查、脚本示例 |

示例报告：[`../docs/demo_reports/game/report.html`](../docs/demo_reports/game/report.html)、[`../docs/demo_reports/game_perf/perf_report.html`](../docs/demo_reports/game_perf/perf_report.html)、[`../docs/demo_reports/game_stability/stability_report.html`](../docs/demo_reports/game_stability/stability_report.html)。

## YAML 用例语法

用例放在 `scripts/*.yaml`，UTF-8 编码。顶层字段：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `name` | 是 | 用例名称，显示在界面和报告里 |
| `app` | 否 | 默认启动包名，`launch` 步骤可以用 `app` 字段覆盖 |
| `description` | 否 | 用例说明 |
| `tags` | 否 | 标签列表，显示在界面和报告里 |
| `steps` | 是 | 步骤列表，每步是一个带 `action` 的映射 |

每个步骤通用可选字段：`desc`（中文描述，覆盖默认文案）、`timeout`（秒，默认 5；`wait_image / click_image / assert_image` 用来轮询查找，`assert_not_image` 立即判断）、`threshold`（覆盖全局阈值）、`wait_after`（动作后等待秒数，按动作有默认值）。

| action | 参数 | 说明 |
| --- | --- | --- |
| `launch` | `app`（可选） | 启动应用；模拟设备重置到登录页，ADB 调用 `monkey -p pkg -c android.intent.category.LAUNCHER 1` |
| `wait_image` | `image`、`timeout`、`threshold` | 轮询等待模板出现；超时失败，并保留最高分候选框截图 |
| `click_image` | `image`、`wait_after` | 等待模板出现并点击中心点 |
| `assert_image` | `image`、`timeout` | 断言模板存在，不存在则用例失败 |
| `assert_not_image` | `image`、`threshold` | 反向断言模板不存在，用于验证弹窗关闭、页面切换 |
| `tap` | `x`、`y`、`wait_after` | 按坐标点击，用于临时调试或纯色按钮 |
| `swipe` | `x1`、`y1`、`x2`、`y2`、`duration`（ms） | 滑动 |
| `input` | `text`、`wait_after` | 输入文本；ADB 的 `input text` 只支持 ASCII，空格会自动转成 `%s` |
| `back` | `wait_after` | 系统返回键（keycode 4） |
| `keyevent` | `code`、`wait_after` | 指定按键事件 |
| `sleep` | `seconds` | 等待指定秒数，可以被「停止」中断，不截图 |
| `log` | `message` | 输出一行日志，不截图 |
| `screenshot` | `name` | 把当前画面记为截图检查点 |
| `shell` | `command` | 仅 ADB 模式，执行 `adb shell <command>`，输出摘要写进步骤消息；可用来开关网络、抓日志等 |

示例（`scripts/02_背包使用道具.yaml` 节选）：

```yaml
name: 背包使用道具主流程
app: com.demo.starlight
steps:
  - action: launch
  - action: wait_image
    image: btn_start.png
  - action: click_image
    image: btn_start.png
    desc: 点击「开始游戏」进入新手引导
  - action: wait_image
    image: btn_skip_guide.png
  - action: click_image
    image: btn_skip_guide.png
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

## 内置用例（5 条 / 61 步）

| 用例 | 步数 | 覆盖点 |
| --- | --- | --- |
| 01 新手引导主流程 | 8 | 启动、等待、点击开始、跳过引导、主城标题 / 导航断言、引导弹窗关闭反向断言 |
| 02 背包使用道具主流程 | 16 | 三层界面跳转、道具详情、使用 → 确认 → Toast 断言、弹窗关闭、截图 |
| 03 商城购买礼包主流程 | 13 | 商城入口、购买 → 确认购买、Toast 断言、货币扣减后的界面 |
| 04 登录页流转与反向校验 | 7 | 初始状态断言、`assert_not_image` 防误匹配 |
| 05 返回键与取消操作校验 | 17 | 坐标点击取消、系统返回键回退、取消后仍停留在详情页等状态一致性 |

这 5 条用例也被 `tests_pytest/test_yaml_cases.py` 参数化成了 pytest 用例，每次 `pytest -q` 都会独立跑一遍。

## 模板制作

1. 确定设备分辨率后，用 `adb exec-out screencap -p > screen.png` 截一张整屏图。模板必须和该设备截图同分辨率，工具不做缩放匹配。
2. 用任意截图工具裁剪目标控件（按钮、标题、图标、Toast），注意：
   - 只裁稳定不变的区域，避开倒计时、数量、红点这类动态内容；
   - 把控件自身的底色 / 描边一起裁进去，不要只裁纯文字；
   - 不要太小（建议不小于 40×40 px），也不要裁整个屏幕；
   - 保存为 PNG 放到 `game_auto_test/templates/`，文件名就是 YAML 里的 `image`。
3. 运行测试调整阈值：默认 0.85；界面有渐变、粒子、半透明遮罩时可以降到 0.75~0.82，并在对应步骤里用 `threshold` 单独指定。第一次接入建议先用 `assert_image` 看下置信度（报告里会显示匹配度和位置）。
4. 模拟设备的素材由 `tools/gen_game_demo_assets.py` 生成（画面、浮层、模板、热区 `layout.json`），改完配色或文案重新跑一下脚本就能刷新整套素材。

## 性能采集与报告

![性能报告](../docs/images/game_perf_report.png)

**模拟设备**用带波动的确定性仿真数据把「采集 → 实时图表 → 分析 → 报告」串起来，不同场景会给出不同结论：

| 场景 | 平均 FPS | 最低 FPS | 严重掉帧(<30) | 内存变化 | 最高温度 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |
| 背包页签高频切换（默认） | ≈55.1 | 26.8 | 2 次 | 846.9 → 913.6 MB（+7.9%） | 40.3°C | 需关注：帧率偏低 + 内存持续上涨 |
| 大世界跑图 | ≈59.1 | ≈58 | 0 | ≈+2.8 MB | ≈41°C | 优秀：帧率 / 内存 / 温控均正常 |
| 战斗副本技能连放 | ≈43.7 | 22.4 | 5 次 | ≈+17.8 MB | 44.2°C | 未达标：帧率低于 45 FPS 基线 |

> 这些数字只是仿真数据，用来验证采集和分析链路，不代表任何真实游戏。

**ADB 真机 / 模拟器**每秒采集一次：

| 指标 | 采集命令 | 解析方式 |
| --- | --- | --- |
| FPS | `dumpsys SurfaceFlinger --latency "<layer>"` | 从 `--list` 里找包名对应的图层（优先 `SurfaceView` / `UnityPlayer` / `GameView`），统计最近 1 秒内的有效呈现时间戳 |
| CPU | `dumpsys cpuinfo` | 汇总包名及 `pkg:*` 子进程的 CPU 百分比 |
| 内存 | `dumpsys meminfo <pkg>` | 读 `TOTAL PSS`（kB 转 MB） |
| 电池温度 | `dumpsys battery` | `temperature / 10`（°C） |

自动分析规则：

- 平均 FPS ≥ 55 且没有 <45 的采样 → 优秀；平均 ≥ 52 且无严重掉帧 → 需关注（帧率波动）；平均 ≥ 45 → 需关注（帧率偏低 + 严重掉帧）；平均 < 45 → 未达标。
- 内存增长 ≥ 40 MB 或 ≥ 5% → 疑似资源没及时释放，建议延长采集再对比一次；否则算平稳。
- CPU 均值 ≥ 45% 或峰值 ≥ 65% → 占用偏高；电池温度 ≥ 43°C → 温度偏高；否则正常。
- 综合等级：有任一项「未达标」就是未达标，否则有「需关注」就是需关注，其余为优秀。如果拿不到 FPS（有些机型不开放 SurfaceFlinger 图层），会给出提示，CPU / 内存 / 温度仍然会给结论。

报告产物：`perf_report.html`（指标卡 + 结论 + 逐条发现 + FPS 曲线和 30 FPS 阈值线 + CPU / 内存 / 温度趋势 + 采样明细表）和 `perf_samples.csv`（UTF-8 BOM，Excel 能直接打开）。`reports/latest_perf.html` 指向最近一次性能报告。

## 稳定性测试（Monkey）与报告

![稳定性报告](../docs/images/game_stability_report.png)

**模拟设备**（带偏向的随机事件）：

- 每个事件有 12% 概率是返回键，其余是点击：72% 从当前界面的热区里随机选点，28% 全屏随机点击；`seed` 固定时结果完全可复现。
- 事件执行前记录状态，统计登录页 / 新手引导 / 主城大厅 / 背包 / 道具详情 / 使用确认弹窗 / 商城 / 购买确认弹窗 8 个界面的触达次数，第一次进入某个界面时保存截图。
- 每个事件后检查截图是否正常，异常立即记为崩溃并停止。
- 默认 300 个事件大约 3~4 秒跑完。`seed=42` 的示例结果：300/300 事件，8/8 状态覆盖（大世界大厅 ×106、背包 ×64、商城 ×78、道具详情 ×33、购买确认 ×11、使用确认 ×6、登录 ×1、引导 ×1），0 崩溃 / 0 ANR。

**ADB 真机 / 模拟器**：

- 先清 logcat：`adb shell logcat -c`，然后执行：
  `adb shell monkey -p <pkg> --throttle 200 --pct-touch 45 --pct-motion 20 --pct-nav 10 --pct-majornav 10 --pct-appswitch 5 --pct-anyevent 10 -s <seed> --monitor-native-crashes <events>`
- 解析 monkey 输出里的 `Events injected` 和提前退出的信息；之后抓 `adb shell logcat -d -v brief`，提取 `FATAL EXCEPTION` / `ANR in` 附近的上下文作为崩溃 / ANR 证据，并保存结束时的截图到报告资产里。
- 报告产物：`stability_report.html`（事件数 / 执行数 / 状态覆盖 / 崩溃 ANR / 耗时指标卡，结论和发现，模拟设备模式下是状态覆盖截图网格，ADB 模式下是 logcat + monkey 输出）、`stability_result.json`、`assets/state_*.jpg`。`reports/latest_stability.html` 指向最近一次稳定性报告。

## 接入 ADB 真机 / 模拟器

1. 装好 Android SDK Platform-Tools，让 `adb` 在 PATH 里（或者设置 `ANDROID_HOME` / `ANDROID_SDK_ROOT`，工具也会探测常见路径）。运行 `adb devices` 应该能看到状态为 `device` 的设备（未授权时在手机上确认一下 USB 调试弹窗）。
2. 启动安卓模拟器（BlueStacks、MuMu、夜神等）或者连真机，打开被测游戏，确认停在能被截图的前台界面。
3. 在工作台左侧设备区切到「ADB 真机 / 模拟器」→ 点「刷新」→ 选设备 → 填游戏包名（例如 `com.example.game`，可以用 `adb shell dumpsys window | findstr mCurrentFocus` 查看）。
4. 先用实时预览确认能拿到画面，再把游戏截图裁剪成模板放进 `templates/`，复制或修改 `scripts/` 下的 YAML 就能回归。性能和稳定性页会自动使用当前 ADB 设备和包名。

**注意**

- 不同手机 / 模拟器分辨率不同，模板必须和当前设备分辨率一致；换设备要重新截模板。
- 部分 Android 12+ 机型或游戏引擎的 SurfaceFlinger 图层名不一样，可能取不到 FPS，这时报告里仍有 CPU / 内存 / 温度。可以看 `dumpsys SurfaceFlinger --list` 的输出，调整 `device.py` 里 `_find_layer` 的匹配关键字，或者先确认游戏确实在前台。
- 目前 ADB 路径在本机模拟器上验证过设备连接、整屏截图和电池温度采集；针对具体游戏的模板匹配、`monkey` 稳定性和完整的性能采集，需要按目标游戏的分辨率准备模板、填好包名后再实测。命令拼接和各解析函数有单元测试覆盖，如果遇到厂商 ROM 输出格式不同导致某项指标取不到，按实际 `dumpsys` / `logcat` 输出调一下解析正则即可。
- 稳定性测试本身是随机事件，不保证每次都能命中全部界面；可以换 `--seed` 或增加事件数再跑。

## 目录结构

```text
game_auto_test/
├── app.py            # tkinter 工作台（回归 / 性能 / 指南，引入稳定性页签）
├── stability_ui.py   # 稳定性测试页签（Mixin）
├── engine.py         # GameEngine：用例加载、步骤执行、截图、事件回调
├── device.py         # BaseDevice / DemoDevice / ADBDevice + 解析函数
├── vision.py         # TemplateStore、模板匹配、截图标注
├── perf.py           # 性能采集、分析、CSV、性能 HTML 报告
├── stability.py      # Monkey 随机事件、状态覆盖、logcat 检测、稳定性报告
├── report.py         # 回归 HTML 报告 + result.json + junit.xml
├── scripts/          # 5 条 YAML 用例
├── templates/        # 14 张模板图
├── demo_assets/      # 模拟设备画面（screens/）、浮层（overlay/）、热区（layout.json）
└── reports/          # 运行产物（gitignore）
```

## FAQ

**Q：模板明明存在，为什么匹配失败？**  
A：先看报告里失败步骤的「最高置信度」和红框位置。如果最高分很低，通常是分辨率不一致或者模板没裁完整；如果最高分在 0.7~0.85 之间，把这一步的 `threshold` 降到 0.78 左右试试；如果红框框到了别的相似控件，说明模板区分度不够（比如只裁了「使用」两个字，多个页面都有），把周围的底色、边框一起裁进去，或者换一个更有特点的区域。

**Q：模拟设备只能按固定脚本走吗？**  
A：不是。它是个可交互的状态机：点预览画面上的任意热区都会真的改变状态（登录 → 引导 → 大厅 → 背包 / 商城 → 详情 → 确认弹窗），货币和道具数量会变化，连续购买扣到 80 星晶后会拒绝再次打开确认框。自动化脚本和稳定性随机事件只是驱动它的两种方式。

**Q：怎么用到自己的游戏上？**  
A：引擎和报告不用改：准备同分辨率的模板 → 写 YAML → 用 `--device adb --serial <序列号> --package <包名>`，或者在界面里切到 ADB。稳定性测试同理，加 `--stability`。如果要做多设备并行，可以基于 `ADBDevice` 给每个 serial 建一个实例再用 `threading` 调度；弱网场景可以用 `shell` 动作执行设备网络命令，再在脚本里断言重连提示。

**Q：报告输出在哪里？**  
A：每次运行会生成 `game_auto_test/reports/run_YYYYMMDD_HHMMSS/`（稳定性是 `stability_*`，性能是 `perf_*`），里面有 `report.html` / `perf_report.html` / `stability_report.html`、`result.json`、`junit.xml`（回归）和 `assets/*.jpg`。`reports/latest.html`、`latest_perf.html`、`latest_stability.html` 分别指向最近一次报告。CLI 可以用 `--report-dir` 指定固定目录。
