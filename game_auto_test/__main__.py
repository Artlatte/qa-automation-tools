# -*- coding: utf-8 -*-
"""GameAutoTest 入口：默认启动图形工作台，加 --cli 以命令行方式执行用例（便于 CI）。"""
from __future__ import annotations

import argparse
import glob
import os
import sys
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def run_cli(args) -> int:
    from .device import create_device

    if args.stability:
        from .stability import build_stability_report, run_stability

        try:
            device = create_device(args.device, args.serial, args.package)
        except Exception as exc:  # noqa: BLE001
            print(f"设备初始化失败：{exc}")
            return 2
        report_dir = args.report_dir or os.path.join(BASE_DIR, "reports", datetime.now().strftime("stability_%Y%m%d_%H%M%S"))

        def on_progress(ev: dict):
            if ev.get("type") == "stab_progress":
                done, total = ev.get("done", 0), ev.get("total", 1)
                if done in (0, total) or done % 50 == 0:
                    print(f"  随机事件进度：{done}/{total}，已覆盖状态 {ev.get('states', 0)}", flush=True)

        print(f"稳定性测试（Monkey）：{'ADB 真机' if args.device == 'adb' else '内置演示设备'}，计划 {args.events} 个随机事件，seed={args.seed}", flush=True)
        try:
            result = run_stability(device, package=args.package, events=args.events, seed=args.seed,
                                   throttle_ms=args.throttle, report_dir=report_dir, on_event=on_progress)
        except Exception as exc:  # noqa: BLE001
            print(f"稳定性测试启动失败：{exc}")
            return 2
        report_path = build_stability_report(result, report_dir)
        print("\n========== 稳定性测试汇总 ==========")
        print(f"结果：{result.status}  事件：{result.events_sent}/{result.events_planned}  崩溃：{'是' if result.crashed else '否'}  "
              f"ANR：{'是' if result.anr else '否'}  耗时：{result.duration_ms / 1000:.1f}s")
        if result.mode == "demo":
            print(f"状态覆盖：{len(result.states_visited)}/{len(['login', 'guide', 'lobby', 'backpack', 'item_detail', 'use_confirm', 'shop', 'buy_confirm'])}  "
                  f"{', '.join(f'{k}×{v}' for k, v in result.state_hits.items())}")
        print(f"HTML 报告：{report_path}")
        return 0 if result.status == "PASS" else 1

    from .engine import GameEngine
    from .report import build_report

    files = list(args.cases or [])
    if not files:
        files = sorted(glob.glob(os.path.join(BASE_DIR, "scripts", "*.yaml")))
    if not files:
        print("未找到任何用例脚本")
        return 2
    try:
        device = create_device(args.device, args.serial, args.package)
    except Exception as exc:  # noqa: BLE001
        print(f"设备初始化失败：{exc}")
        return 2

    def on_event(ev: dict):
        if ev.get("type") == "log":
            print(ev.get("message", ""), flush=True)

    report_dir = args.report_dir or os.path.join(BASE_DIR, "reports", "cli_run")
    engine = GameEngine(device, report_dir=report_dir, on_event=on_event, default_timeout=args.timeout, threshold=args.threshold)
    result = engine.run(files)
    report_path = build_report(result, report_dir)
    print("\n========== 测试汇总 ==========")
    print(f"结果：{result.status}  用例：{result.passed_cases}/{len(result.cases)} 通过  步骤：{result.passed_steps}/{result.total_steps} 通过  耗时：{result.duration_ms / 1000:.1f}s")
    print(f"HTML 报告：{report_path}")
    return 0 if result.status == "PASS" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="game_auto_test", description="GameAutoTest 游戏自动化测试工具")
    parser.add_argument("--cli", action="store_true", help="以命令行模式运行（不打开图形界面）")
    parser.add_argument("--device", choices=["demo", "adb"], default="demo", help="demo=内置模拟设备，adb=真实安卓设备")
    parser.add_argument("--serial", default=None, help="ADB 设备序列号（多设备时指定）")
    parser.add_argument("--package", default=None, help="ADB 模式下的游戏包名，如 com.example.game")
    parser.add_argument("--cases", nargs="*", help="用例 YAML 路径列表，缺省运行 scripts/ 下全部用例")
    parser.add_argument("--report-dir", default=None, help="报告输出目录")
    parser.add_argument("--threshold", type=float, default=0.85, help="模板匹配置信度阈值，默认 0.85")
    parser.add_argument("--timeout", type=float, default=5.0, help="图像查找默认超时（秒）")
    parser.add_argument("--stability", action="store_true", help="运行稳定性 / Monkey 随机事件测试（配合 --events / --seed）")
    parser.add_argument("--events", type=int, default=300, help="稳定性测试随机事件数量，默认 300")
    parser.add_argument("--seed", type=int, default=42, help="稳定性测试随机种子，默认 42（相同种子可复现）")
    parser.add_argument("--throttle", type=int, default=200, help="ADB Monkey 事件间隔毫秒数，默认 200")
    args = parser.parse_args(argv)
    if args.cli or args.stability:
        sys.exit(run_cli(args))
    from .app import main as gui_main
    gui_main()


if __name__ == "__main__":
    main()
