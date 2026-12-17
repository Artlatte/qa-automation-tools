# -*- coding: utf-8 -*-
"""pytest 单元测试补充：数据库校验步骤、压测聚合、稳定性结果与 JUnit 导出。"""
from __future__ import annotations

import glob
import os
import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_soft_db_step_assertions(tmp_path):
    """api_02 用例内的 db 步骤：验证订单主表 / 订单明细 / 购物车落库并生成 junit.xml。"""
    from soft_auto_test.report import build_report
    from soft_auto_test.runner import SoftRunner

    case = str(ROOT / "soft_auto_test" / "cases" / "api_02_购物车订单全链路.yaml")
    run = SoftRunner(demo_mode=True, headless=True, report_dir=str(tmp_path)).run([case])
    build_report(run, str(tmp_path))
    assert run.status == "PASS"
    db_steps = [s for c in run.cases for s in c.steps if s.action == "SQL"]
    assert len(db_steps) == 3
    assert all(s.status == "PASS" for s in db_steps)
    assert any("订单主表" in s.name for s in db_steps)
    assert (tmp_path / "junit.xml").exists()
    assert not list((ROOT / "soft_auto_test" / "reports" / ".runtime").glob("case_*"))  # 实例数据库文件已清理


def test_loadtest_aggregation_demo():
    """压测模块：内置演示站点短时压测，统计字段与时间线完整。"""
    from soft_auto_test.demo_site.server import start_server_in_thread
    from soft_auto_test.loadtest import build_loadtest_report, run_loadtest

    httpd, base, _ = start_server_in_thread()
    try:
        result = run_loadtest(base + "/api/products", concurrency=6, duration=1.5, timeout=3)
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert result.total_requests > 0
    assert result.success_requests + result.failed_requests == result.total_requests
    assert result.qps > 0
    assert 0 <= result.p50_ms <= result.p95_ms <= result.p99_ms <= result.max_ms + 0.1 or result.p99_ms >= result.p50_ms
    assert len(result.timeline) >= 1
    assert result.findings
    assert result.status == "PASS"
    report = build_loadtest_report(result, str(ROOT / "tests_pytest" / "_output" / "loadtest_demo"))
    assert os.path.exists(report)
    assert os.path.exists(os.path.join(os.path.dirname(report), "loadtest_result.json"))


def test_game_stability_demo():
    """稳定性模块：演示设备 100 个随机事件，预期无崩溃且覆盖 8 个核心界面。"""
    from game_auto_test.device import DemoDevice
    from game_auto_test.stability import STATE_ORDER, build_stability_report, run_stability

    out = ROOT / "tests_pytest" / "_output" / "stability_demo"
    result = run_stability(DemoDevice(), events=100, seed=42, report_dir=str(out))
    assert result.status == "PASS"
    assert result.events_sent == 100
    assert not result.crashed and not result.anr
    assert len(result.states_visited) == len(STATE_ORDER)
    report = build_stability_report(result, str(out))
    assert os.path.exists(report)
    assert os.path.exists(out / "stability_result.json")
