# -*- coding: utf-8 -*-
"""pytest + requests 数据驱动示例：读取 CSV 参数化执行登录接口测试。

对应用人单位常见要求：pytest 参数化 / requests 接口测试 / 数据与代码分离。
"""
from __future__ import annotations

import csv
from pathlib import Path

import pytest
import requests

from soft_auto_test.demo_site.server import start_server_in_thread

DATA_FILE = Path(__file__).resolve().parent / "data" / "login_cases.csv"


def _load_rows():
    with open(DATA_FILE, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return rows


ROWS = _load_rows()
IDS = [f"{r['username'] or '空'}-{r['expected_status']}" for r in ROWS]


@pytest.fixture(scope="module")
def base_url():
    httpd, url, _ = start_server_in_thread()
    yield url
    httpd.shutdown()
    httpd.server_close()


@pytest.mark.parametrize("row", ROWS, ids=IDS)
def test_login_api_data_driven(base_url, row):
    payload = {"username": row["username"], "password": row["password"]}
    resp = requests.post(base_url + "/api/login", json=payload, timeout=5)
    assert resp.status_code == int(row["expected_status"])
    body = resp.json()
    if row["expected_status"] == "200":
        assert body["token"] and body["username"] == row["username"]
    else:
        assert body["error"] == row["expected_error"]
