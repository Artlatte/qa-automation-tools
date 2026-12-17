# -*- coding: utf-8 -*-
"""SoftAutoTest 单元测试：变量插值、JSON 断言、用例校验、演示站点 API、执行器集成。"""
from __future__ import annotations

import glob
import os
import sys
import tempfile
import unittest

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from soft_auto_test.demo_site.server import start_server_in_thread  # noqa: E402
from soft_auto_test.report import build_report  # noqa: E402
from soft_auto_test.runner import (  # noqa: E402
    SoftRunner, json_path, load_case, mask_headers, mask_payload, render_vars, values_equal,
)


class TestHelpers(unittest.TestCase):
    def test_json_path(self):
        data = {"items": [{"id": 7, "name": "星能机械键盘", "tags": ["hot", "new"]}], "total": 1}
        self.assertEqual(json_path(data, "$.items[0].name"), "星能机械键盘")
        self.assertEqual(json_path(data, "items[0].tags[1]"), "new")
        self.assertEqual(json_path(data, "$.total"), 1)
        with self.assertRaises(KeyError):
            json_path(data, "$.items[1].name")
        with self.assertRaises(KeyError):
            json_path(data, "$.missing")

    def test_render_vars(self):
        spec = {"url": "/api/orders/${order_id}",
                "headers": {"Authorization": "Bearer ${token}"},
                "json": {"receiver": "测试", "nested": ["${order_id}", 1]}}
        out = render_vars(spec, {"order_id": "XY001", "token": "abc"})
        self.assertEqual(out["url"], "/api/orders/XY001")
        self.assertEqual(out["headers"]["Authorization"], "Bearer abc")
        self.assertEqual(out["json"]["nested"], ["XY001", 1])
        with self.assertRaises(KeyError):
            render_vars("Bearer ${unknown}", {})

    def test_values_equal_and_masks(self):
        self.assertTrue(values_equal(299, 299.0))
        self.assertTrue(values_equal(299.0000001, 299.0))
        self.assertFalse(values_equal(1, True))
        self.assertTrue(values_equal([], []))
        self.assertEqual(mask_payload({"username": "admin", "password": "secret", "nested": {"token": "t"}}),
                         {"username": "admin", "password": "••••••", "nested": {"token": "••••••"}})
        self.assertEqual(mask_headers({"Authorization": "Bearer abc", "X-Test": "1"}),
                         {"Authorization": "Bearer ••••••••", "X-Test": "1"})

    def test_all_demo_cases_valid(self):
        files = sorted(glob.glob(os.path.join(ROOT, "soft_auto_test", "cases", "*.yaml")))
        self.assertGreaterEqual(len(files), 6)
        ui = api = 0
        for f in files:
            case = load_case(f)
            if case["type"] == "ui":
                ui += 1
            else:
                api += 1
        self.assertGreaterEqual(ui, 3)
        self.assertGreaterEqual(api, 3)
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad_ui.yaml")
            with open(bad, "w", encoding="utf-8") as f:
                f.write("name: 双动作\nsteps:\n  - goto: /\n    click: \"#x\"\n")
            with self.assertRaises(ValueError):
                load_case(bad)
            bad_api = os.path.join(tmp, "bad_api.yaml")
            with open(bad_api, "w", encoding="utf-8") as f:
                f.write("name: 缺请求\ntype: api\nsteps:\n  - assert_status: 200\n")
            with self.assertRaises(ValueError):
                load_case(bad_api)


class TestDemoSiteApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd, cls.base, _ = start_server_in_thread()
        cls.s = requests.Session()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _login(self):
        r = self.s.post(self.base + "/api/login", json={"username": "admin", "password": "admin123"}, timeout=5)
        self.assertEqual(r.status_code, 200)
        return {"Authorization": "Bearer " + r.json()["token"]}

    def test_login_and_products(self):
        self.assertEqual(self.s.post(self.base + "/api/login", json={"username": "admin", "password": "bad"}, timeout=5).status_code, 401)
        self.assertEqual(self.s.get(self.base + "/api/products", params={"keyword": "星能"}, timeout=5).json()["total"], 1)
        self.assertEqual(self.s.get(self.base + "/api/products", timeout=5).json()["total"], 6)

    def test_cart_and_order(self):
        self.assertEqual(self.s.get(self.base + "/api/cart", timeout=5).status_code, 401)
        headers = self._login()
        cart = self.s.post(self.base + "/api/cart/items", json={"productId": 1, "qty": 2}, headers=headers, timeout=5).json()
        self.assertEqual((cart["count"], cart["total"]), (2, 598.0))
        bad = self.s.post(self.base + "/api/orders", json={"receiver": "", "phone": "13800138000", "address": "星云市高新区测试路1号"}, headers=headers, timeout=5)
        self.assertEqual((bad.status_code, bad.json()["error"]), (400, "收货人不能为空"))
        order = self.s.post(self.base + "/api/orders", json={"receiver": "测试用户", "phone": "13800138000", "address": "星云市高新区测试路1号"}, headers=headers, timeout=5)
        self.assertEqual(order.status_code, 201)
        oid = order.json()["id"]
        self.assertEqual(order.json()["total"], 598.0)
        self.assertEqual(self.s.get(self.base + f"/api/orders/{oid}", headers=headers, timeout=5).json()["receiver"], "测试用户")
        self.assertEqual(self.s.get(self.base + "/api/cart", headers=headers, timeout=5).json()["count"], 0)

    def test_index_served(self):
        r = self.s.get(self.base + "/", timeout=5)
        self.assertEqual(r.status_code, 200)
        self.assertIn("星云商城", r.text)


class TestSoftRunnerIntegration(unittest.TestCase):
    def test_api_case_and_report(self):
        case = os.path.join(ROOT, "soft_auto_test", "cases", "api_01_登录鉴权与查询.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            run = SoftRunner(demo_mode=True, headless=True, report_dir=tmp).run([case])
            self.assertEqual(run.status, "PASS")
            self.assertEqual(run.passed_steps, 7)
            self.assertEqual(run.total_steps, 7)
            html = build_report(run)
            self.assertTrue(os.path.exists(html))
            with open(html, encoding="utf-8") as f:
                text = f.read()
            self.assertIn("软件自动化测试报告", text)
            self.assertIn("Bearer ••••••••", text)
            self.assertNotIn("wrong-password", text)  # 敏感请求字段已脱敏
            self.assertTrue(os.path.exists(os.path.join(run.report_dir, "result.json")))

    def test_runner_failure_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            yaml_path = os.path.join(tmp, "fail_api.yaml")
            with open(yaml_path, "w", encoding="utf-8") as f:
                f.write(
                    "name: 断言失败示例\ntype: api\nsteps:\n"
                    "  - name: 登录\n    request: {method: POST, url: /api/login, json: {username: admin, password: admin123}}\n"
                    "    assert_status: 200\n"
                    "    save: {token: \"$.token\"}\n"
                    "  - name: 查询空购物车\n    request: {method: GET, url: /api/cart, headers: {Authorization: \"Bearer ${token}\"}}\n"
                    "    assert_status: 200\n"
                    "    assert_json: {\"$.count\": 1}\n"
                    "  - name: 不应执行\n    request: {method: GET, url: /api/cart}\n"
                )
            run = SoftRunner(demo_mode=True, headless=True, report_dir=tmp).run([yaml_path])
            self.assertEqual(run.status, "FAIL")
            steps = run.cases[0].steps
            self.assertEqual([s.status for s in steps], ["PASS", "FAIL", "SKIP"])
            self.assertIn("JSON 断言失败", steps[1].message)
            self.assertIn("$.count", steps[1].message)
            self.assertIsNotNone(steps[1].request)
            self.assertEqual(steps[1].response["status"], 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
