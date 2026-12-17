# -*- coding: utf-8 -*-
"""pytest 公共 fixture：产物写入项目内 tests_pytest/_output（已 gitignore），避免占用系统临时目录。"""
from __future__ import annotations

import itertools
import os
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_ROOT = ROOT / "tests_pytest" / "_output"
_counter = itertools.count(1)


@pytest.fixture
def out_dir(request):
    """为每个测试用例生成独立输出目录（每次运行前清空同名旧目录）。"""
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in request.node.name)[:80]
    path = OUTPUT_ROOT / f"{next(_counter):03d}_{safe}"
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True, exist_ok=True)
    return path
