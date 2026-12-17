# -*- coding: utf-8 -*-
"""pytest 封装：把 YAML 用例直接映射为 pytest 参数化测试用例。

运行：
    pytest tests_pytest/test_yaml_cases.py -q                 # 全部（含浏览器 UI 用例）
    pytest tests_pytest/test_yaml_cases.py -q -k game         # 只跑游戏用例
    pytest tests_pytest/test_yaml_cases.py -q -k api          # 只跑接口用例
    pytest tests_pytest/test_yaml_cases.py -q -k ui           # 只跑 UI 用例
"""
from __future__ import annotations

import glob
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GAME_CASES = sorted(glob.glob(str(ROOT / "game_auto_test" / "scripts" / "*.yaml")))
SOFT_CASES = sorted(glob.glob(str(ROOT / "soft_auto_test" / "cases" / "*.yaml")))


def _ids(paths):
    return [os.path.splitext(os.path.basename(p))[0] for p in paths]


@pytest.mark.parametrize("case_path", GAME_CASES, ids=_ids(GAME_CASES))
def test_game_yaml_case(case_path, out_dir):
    """GameAutoTest：每条 YAML 用例作为独立 pytest 用例执行（内置模拟设备）。"""
    from game_auto_test.device import DemoDevice
    from game_auto_test.engine import GameEngine
    from game_auto_test.report import build_report

    run = GameEngine(DemoDevice(), report_dir=str(out_dir)).run([case_path])
    build_report(run, str(out_dir))
    failed = [f"#{s.index} {s.name}: {s.message}" for c in run.cases for s in c.steps if s.status == "FAIL"]
    assert run.status == "PASS", f"用例失败：{failed}"
    assert (out_dir / "junit.xml").exists()


@pytest.mark.parametrize("case_path", SOFT_CASES, ids=_ids(SOFT_CASES))
def test_soft_yaml_case(case_path, out_dir):
    """SoftAutoTest：每条 YAML 用例（UI / API+SQL）作为独立 pytest 用例执行（演示站点独立实例）。"""
    from soft_auto_test.report import build_report
    from soft_auto_test.runner import SoftRunner

    run = SoftRunner(demo_mode=True, headless=True, report_dir=str(out_dir)).run([case_path])
    build_report(run, str(out_dir))
    failed = [f"#{s.index} {s.name}: {s.message}" for c in run.cases for s in c.steps if s.status == "FAIL"]
    assert run.status == "PASS", f"用例失败：{failed}"
    assert (out_dir / "junit.xml").exists()
