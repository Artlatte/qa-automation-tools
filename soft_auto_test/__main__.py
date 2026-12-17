# -*- coding: utf-8 -*-
"""SoftAutoTest 入口：默认打开图形工作台，--cli 以命令行方式执行（便于 CI 集成）。"""
from __future__ import annotations

import argparse
import glob
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def run_cli(args) -> int:
    from .report import build_report
    from .runner import CASES_DIR, SoftRunner

    files = list(args.cases or [])
    if not files:
        files = sorted(glob.glob(os.path.join(CASES_DIR, "*.yaml")))
    if not files:
        print("未找到任何用例脚本")
        return 2
    demo_mode = not bool(args.url)
    base_url = args.url or ""
    report_dir = args.report_dir or os.path.join(BASE_DIR, "reports", "cli_run")

    def on_event(ev: dict):
        if ev.get("type") == "log":
            print(ev.get("message", ""), flush=True)

    runner = SoftRunner(
        base_url=base_url, demo_mode=demo_mode, headless=not args.headed,
        channel=args.channel, on_event=on_event, report_dir=report_dir, db_url=args.db,
    )
    run = runner.run(files)
    report = build_report(run, report_dir)
    print("\n========== 测试汇总 ==========")
    print(f"结果：{run.status}  用例：{run.passed_cases}/{len(run.cases)} 通过  "
          f"步骤：{run.passed_steps}/{run.total_steps} 通过  耗时：{run.duration_ms / 1000:.1f}s")
    print(f"HTML 报告：{report}")
    return 0 if run.status == "PASS" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="soft_auto_test", description="SoftAutoTest 软件自动化测试工具")
    parser.add_argument("--cli", action="store_true", help="以命令行模式运行（不打开图形界面）")
    parser.add_argument("--url", default=None, help="自定义被测系统地址；不填则使用内置演示站点星云商城（每用例独立实例）")
    parser.add_argument("--headed", action="store_true", help="CLI 下显示浏览器窗口（默认无头）")
    parser.add_argument("--channel", default=None, help="浏览器通道：msedge / chrome，不填自动探测")
    parser.add_argument("--cases", nargs="*", help="用例 YAML 路径列表，缺省运行 cases/ 下全部用例")
    parser.add_argument("--report-dir", default=None, help="报告输出目录")
    parser.add_argument("--db", default=None, help="自定义模式的数据库 DSN（SQL 校验步骤用），如 sqlite:///D:/data/app.db 或 mysql://user:pass@host:3306/db")
    args = parser.parse_args(argv)
    if args.cli:
        sys.exit(run_cli(args))
    from .app import main as gui_main
    gui_main()


if __name__ == "__main__":
    main()
