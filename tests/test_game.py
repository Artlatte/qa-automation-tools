# -*- coding: utf-8 -*-
"""GameAutoTest 单元测试：图像识别、模拟设备状态机、ADB 解析、执行引擎、性能分析。"""
from __future__ import annotations

import glob
import os
import sys
import tempfile
import unittest

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game_auto_test import perf  # noqa: E402
from game_auto_test.device import (  # noqa: E402
    ADBDevice, DemoDevice, DeviceError, list_adb_devices,
    parse_battery_temp, parse_cpuinfo, parse_meminfo, parse_surfaceflinger_latency,
)
from game_auto_test.engine import GameEngine, load_case  # noqa: E402
from game_auto_test.report import build_report  # noqa: E402
from game_auto_test.vision import TemplateStore, annotate, find_best, match_template  # noqa: E402


class TestVision(unittest.TestCase):
    def test_match_and_miss(self):
        screen = np.zeros((240, 180, 3), dtype=np.uint8)
        screen[:] = (60, 40, 120)
        cv2.rectangle(screen, (50, 90), (130, 140), (250, 240, 30), -1)
        cv2.circle(screen, (90, 115), 12, (20, 20, 200), -1)
        tpl = screen[90:141, 50:131].copy()
        m = match_template(screen, tpl, 0.9)
        self.assertIsNotNone(m)
        self.assertEqual((m.x, m.y, m.w, m.h), (50, 90, 81, 51))
        self.assertAlmostEqual(m.confidence, 1.0, places=4)
        self.assertEqual((m.cx, m.cy), (90, 115))
        other = np.random.RandomState(42).randint(0, 255, (51, 81, 3), dtype=np.uint8)
        self.assertIsNone(match_template(screen, other, 0.95))
        # 模板大于屏幕时安全返回 0
        big = np.zeros((300, 300, 3), dtype=np.uint8)
        score, best = find_best(screen, big)
        self.assertEqual(score, 0.0)
        self.assertIsNone(best)

    def test_demo_templates(self):
        store = TemplateStore(os.path.join(ROOT, "game_auto_test", "templates"))
        self.assertIn("btn_start.png", store.names())
        dev = DemoDevice()
        screen = dev.screenshot()
        score, match = find_best(screen, store.get("btn_start.png"))
        self.assertGreater(score, 0.98)
        self.assertIsNotNone(match)
        miss_score, _ = find_best(screen, store.get("btn_skip_guide.png"))
        self.assertLess(miss_score, 0.85)
        annotated = annotate(screen, match, ok=True)
        self.assertEqual(annotated.shape, screen.shape)
        self.assertEqual(annotated.dtype, np.uint8)


class TestDemoDevice(unittest.TestCase):
    def test_full_business_flow(self):
        dev = DemoDevice()
        self.assertEqual(dev.screenshot().shape, (1280, 720, 3))
        dev.launch("com.demo.starlight")
        self.assertEqual(dev.state, "login")
        dev.tap(360, 928)          # 开始游戏 -> 引导
        self.assertEqual(dev.state, "guide")
        dev.tap(568, 1029)         # 跳过引导 -> 大厅
        self.assertEqual(dev.state, "lobby")
        dev.tap(360, 1200)         # 背包
        self.assertEqual(dev.state, "backpack")
        dev.tap(150, 300)          # 星能药剂
        self.assertEqual(dev.state, "item_detail")
        dev.tap(520, 1148)         # 使用
        self.assertEqual(dev.state, "use_confirm")
        dev.tap(230, 820)          # 确认
        self.assertEqual(dev.state, "backpack")
        self.assertEqual(dev.potion, 2)
        self.assertEqual(dev.toast, "used")
        self.assertEqual(dev.screenshot().shape, (1280, 720, 3))
        # 再次打开详情并使用到 0 后，不应再弹出确认框
        dev.tap(150, 300)
        dev.tap(520, 1148)
        dev.tap(230, 820)
        self.assertEqual(dev.potion, 1)
        dev.tap(150, 300)
        dev.tap(520, 1148)
        self.assertEqual(dev.state, "use_confirm")
        dev.keyevent(4)
        self.assertEqual(dev.state, "item_detail")
        dev.keyevent(4)
        self.assertEqual(dev.state, "backpack")

    def test_shop_purchase_and_currency(self):
        dev = DemoDevice()
        dev.launch()
        dev.state = "shop"
        dev.tap(150, 664)          # 首个礼包「购买」
        self.assertEqual(dev.state, "buy_confirm")
        dev.tap(230, 824)          # 确认购买
        self.assertEqual(dev.state, "shop")
        self.assertEqual(dev.currency, 980)
        self.assertEqual(dev.toast, "bought")
        # 再买一次后货币不足 300，不应进入确认弹窗
        dev.tap(150, 664)
        dev.tap(230, 824)
        self.assertEqual(dev.currency, 680)
        dev.tap(150, 664)
        dev.tap(230, 824)
        self.assertEqual(dev.currency, 380)
        dev.tap(150, 664)
        dev.tap(230, 824)
        self.assertEqual(dev.currency, 80)
        dev.tap(150, 664)
        self.assertEqual(dev.state, "shop")
        self.assertEqual(dev.currency, 80)

    def test_perf_profiles(self):
        results = {}
        for profile in ("bag", "world", "battle"):
            dev = DemoDevice()
            dev.set_perf_profile(profile)
            samples = [{"t": float(i), **dev.sample_perf()} for i in range(15)]
            analysis = perf.analyze_perf(samples, 1.0)
            results[profile] = (samples, analysis)
        self.assertEqual(len({s["t"] for s in results["bag"][0][:3]}), 3)
        self.assertTrue(all(50 <= s["fps"] <= 70 for s in results["world"][0]))
        self.assertGreater(results["world"][1]["metrics"]["fps_avg"], results["battle"][1]["metrics"]["fps_avg"])
        self.assertEqual(results["world"][1]["level"], "ok")
        self.assertEqual(results["bag"][1]["level"], "warn")
        self.assertEqual(results["battle"][1]["level"], "bad")
        self.assertTrue(any("内存持续上涨" in f["text"] for f in results["bag"][1]["findings"]))
        self.assertTrue(any("帧率未达标" in f["text"] for f in results["battle"][1]["findings"]))


class TestAdbParsers(unittest.TestCase):
    def test_latency(self):
        rows = "\n".join(f"0\t{1_100_000_000 + i * 16_666_667}\t{1_100_000_000 + i * 16_666_667}" for i in range(60))
        self.assertEqual(parse_surfaceflinger_latency("16666666\n0\t0\t0\n" + rows), 60.0)
        rows50 = "\n".join(f"0\t{2_000_000_000 + i * 20_000_000}\t{2_000_000_000 + i * 20_000_000}" for i in range(50))
        self.assertEqual(parse_surfaceflinger_latency("16666666\n" + rows50), 50.0)
        self.assertIsNone(parse_surfaceflinger_latency("16666666\n0\t0\t0\n"))
        self.assertIsNone(parse_surfaceflinger_latency(""))
        # 哨兵值与 0 应被忽略
        self.assertIsNone(parse_surfaceflinger_latency("1\n0\t9223372036854775807\t0\n0\t0\t0\n"))

    def test_cpu_mem_temp(self):
        cpu = ("Users: 20% 100/200\n"
               "  18.5% 4321/com.demo.starlight: 12% user + 6% kernel\n"
               "  5% 4330/com.demo.starlight:remote: 3% user + 2% kernel\n"
               "  9% 999/com.other: 1% user\n")
        self.assertEqual(parse_cpuinfo(cpu, "com.demo.starlight"), 23.5)
        self.assertIsNone(parse_cpuinfo(cpu, "com.not.running"))
        mem = "** MEMINFO in pid 4321 [com.demo.starlight] **\n  TOTAL PSS:  845120  TOTAL RSS: 920000\n"
        self.assertEqual(parse_meminfo(mem), round(845120 / 1024, 1))
        self.assertEqual(parse_meminfo("TOTAL    512000    1000    2000"), 500.0)
        self.assertIsNone(parse_meminfo("no data"))
        self.assertEqual(parse_battery_temp("temperature: 372\nvoltage: 4000"), 37.2)
        self.assertIsNone(parse_battery_temp("temperature: N/A"))

    def test_adb_no_device_is_graceful(self):
        # 本测试环境无真机时，应抛出可读的 DeviceError；不依赖设备存在
        try:
            devices = list_adb_devices()
        except DeviceError:
            self.skipTest("本机未安装 adb")
        if any(state == "device" for _, state in devices):
            self.skipTest("本机存在在线设备，跳过无设备断言")
        dev = ADBDevice()
        with self.assertRaises(DeviceError) as ctx:
            dev.connect()
        msg = str(ctx.exception)
        self.assertTrue(any(k in msg for k in ("未检测到", "不可用", "未连接", "未找到")), msg)


class TestEngineAndReport(unittest.TestCase):
    def test_load_case_validation(self):
        case = load_case(os.path.join(ROOT, "game_auto_test", "scripts", "01_新手引导.yaml"))
        self.assertEqual(case["name"], "新手引导主流程")
        self.assertEqual(len(case["steps"]), 8)
        with tempfile.TemporaryDirectory() as tmp:
            bad = os.path.join(tmp, "bad.yaml")
            with open(bad, "w", encoding="utf-8") as f:
                f.write("name: 非法\nsteps:\n  - action: fly\n")
            with self.assertRaises(ValueError):
                load_case(bad)

    def test_engine_pass_and_fail(self):
        script = os.path.join(ROOT, "game_auto_test", "scripts", "01_新手引导.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            run = GameEngine(DemoDevice(), report_dir=os.path.join(tmp, "pass")).run([script])
            self.assertEqual(run.status, "PASS")
            self.assertEqual(run.passed_steps, 8)
            self.assertEqual(run.total_steps, 8)
            self.assertTrue(all(os.path.exists(os.path.join(run.report_dir, s.screenshot)) for s in run.cases[0].steps if s.screenshot))
            report = build_report(run)
            self.assertTrue(os.path.exists(report))
            self.assertTrue(os.path.exists(os.path.join(tmp, "latest.html")))
            self.assertTrue(os.path.exists(os.path.join(run.report_dir, "result.json")))

            # 失败用例：第一步成功，第二步断言失败并带截图，第三步跳过
            fail_yaml = os.path.join(tmp, "fail.yaml")
            with open(fail_yaml, "w", encoding="utf-8") as f:
                f.write(
                    "name: 失败示例\napp: com.demo.starlight\nsteps:\n"
                    "  - action: launch\n"
                    "  - action: assert_image\n    image: btn_skip_guide.png\n    timeout: 0.4\n"
                    "  - action: log\n    message: 不应执行\n"
                )
            run2 = GameEngine(DemoDevice(), report_dir=os.path.join(tmp, "fail")).run([fail_yaml])
            self.assertEqual(run2.status, "FAIL")
            steps = run2.cases[0].steps
            self.assertEqual([s.status for s in steps], ["PASS", "FAIL", "SKIP"])
            self.assertTrue(steps[1].screenshot and os.path.exists(os.path.join(run2.report_dir, steps[1].screenshot)))
            self.assertIn("未找到模板", steps[1].message)

    def test_perf_report_generation(self):
        dev = DemoDevice()
        dev.set_perf_profile("bag")
        samples = [{"t": float(i), **dev.sample_perf()} for i in range(15)]
        analysis = perf.analyze_perf(samples)
        with tempfile.TemporaryDirectory() as tmp:
            path = perf.build_perf_report(
                {"scenario": "背包页签高频切换", "device": dev.name, "mode": "单元测试", "interval": 1.0,
                 "started_at": "2026-01-01 00:00:00"}, samples, analysis, tmp)
            self.assertTrue(os.path.exists(path))
            self.assertTrue(os.path.exists(os.path.join(tmp, "perf_samples.csv")))
            html = open(path, encoding="utf-8").read()
            self.assertIn("性能采集报告", html)
            self.assertIn("<svg", html)
            csv_text = open(os.path.join(tmp, "perf_samples.csv"), encoding="utf-8-sig").read()
            self.assertEqual(len(csv_text.strip().splitlines()), 16)


if __name__ == "__main__":
    unittest.main(verbosity=2)
