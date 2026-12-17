# -*- coding: utf-8 -*-
"""设备抽象层：DemoDevice（内置模拟设备）与 ADBDevice（真实 Android 设备/模拟器）。

两者暴露统一接口，引擎与性能采集模块只依赖 BaseDevice，不关心底层是模拟画面还是真机。
"""
from __future__ import annotations

import math
import os
import random
import re
import shutil
import subprocess
import time
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_assets")
SCREEN_DIR = os.path.join(ASSET_DIR, "screens")
OVERLAY_DIR = os.path.join(ASSET_DIR, "overlay")


class DeviceError(Exception):
    """设备连接或操作异常。"""


class BaseDevice:
    mode = "base"
    name = "设备"
    width = 0
    height = 0

    def connect(self) -> None:
        pass

    def launch(self, package: str | None = None) -> None:
        raise NotImplementedError

    def screenshot(self) -> np.ndarray:
        raise NotImplementedError

    def tap(self, x: int, y: int) -> None:
        raise NotImplementedError

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> None:
        pass

    def input_text(self, text: str) -> None:
        pass

    def keyevent(self, keycode: int) -> None:
        pass

    def shell(self, command: str) -> str:
        return ""

    def sample_perf(self, package: str | None = None) -> dict:
        return {"fps": None, "cpu": None, "mem_mb": None, "temp": None}


# ======================================================================================
# 内置模拟设备
# ======================================================================================
PERF_PROFILES = {
    "bag": {
        "label": "背包页签高频切换",
        "base_fps": 59.4, "fps_noise": 0.5, "dips": {5: 26.8, 11: 28.6},
        "cpu_base": 27.0, "cpu_amp": 5.0, "mem_start": 842.0, "mem_growth": 5.2,
        "temp_start": 35.4, "temp_slope": 0.36, "seed": 101,
    },
    "world": {
        "label": "大世界跑图",
        "base_fps": 59.2, "fps_noise": 0.4, "dips": {},
        "cpu_base": 31.0, "cpu_amp": 4.0, "mem_start": 1168.0, "mem_growth": 0.35,
        "temp_start": 36.2, "temp_slope": 0.33, "seed": 202,
    },
    "battle": {
        "label": "战斗副本技能连放",
        "base_fps": 53.6, "fps_noise": 1.6, "dips": {2: 24.0, 3: 27.5, 7: 22.4, 8: 28.0, 11: 25.2, 12: 30.0},
        "cpu_base": 47.0, "cpu_amp": 7.0, "mem_start": 1012.0, "mem_growth": 1.1,
        "temp_start": 38.0, "temp_slope": 0.44, "seed": 303,
    },
}


def _hit(rect, x: int, y: int) -> bool:
    rx, ry, rw, rh = rect
    return rx <= x < rx + rw and ry <= y < ry + rh


class DemoDevice(BaseDevice):
    """内置模拟设备：加载演示手游的整屏截图，按热区完成状态流转并合成动态数值。"""

    mode = "demo"
    name = "演示设备 · 星旅幻想"
    serial = "demo-001"
    width, height = 720, 1280

    def __init__(self, assets_dir: str = ASSET_DIR):
        self.assets_dir = assets_dir
        self.screen_dir = os.path.join(assets_dir, "screens")
        self.overlay_dir = os.path.join(assets_dir, "overlay")
        import json

        with open(os.path.join(assets_dir, "layout.json"), "r", encoding="utf-8") as f:
            self.layout = json.load(f)
        self._base_cache: dict[str, Image.Image] = {}
        self._currency_cache: dict[int, Image.Image] = {}
        self._toast_cache: dict[str, Image.Image] = {}
        self._perf_profile = "bag"
        self._perf_state = None
        self.reset()

    # ---------- 状态管理 ----------
    def reset(self, keep_profile: bool = True):
        self.state = "login"
        self.potion = 3
        self.currency = 1280
        self.toast: str | None = None
        if not keep_profile:
            self._perf_profile = "bag"
        self._reset_perf()

    def launch(self, package: str | None = None) -> None:
        self.reset()

    def _load_base(self, filename: str) -> Image.Image:
        if filename not in self._base_cache:
            self._base_cache[filename] = Image.open(os.path.join(self.screen_dir, filename)).convert("RGBA")
        return self._base_cache[filename].copy()

    def _base_image(self) -> Image.Image:
        mapping = {
            "login": "login.png",
            "guide": "guide.png",
            "lobby": "lobby.png",
            "backpack": f"backpack_{self.potion}.png",
            "item_detail": f"detail_{self.potion}.png",
            "use_confirm": "use_confirm.png",
            "shop": "shop.png",
            "buy_confirm": "buy_confirm.png",
        }
        return self._load_base(mapping[self.state])

    def _currency_layer(self, value: int) -> Image.Image:
        if value not in self._currency_cache:
            self._currency_cache[value] = Image.open(
                os.path.join(self.overlay_dir, f"currency_{value}.png")
            ).convert("RGBA")
        return self._currency_cache[value]

    def _toast_patch(self, name: str) -> Image.Image:
        if name not in self._toast_cache:
            self._toast_cache[name] = Image.open(os.path.join(self.overlay_dir, f"{name}.png")).convert("RGB")
        return self._toast_cache[name]

    def screenshot(self) -> np.ndarray:
        img = self._base_image()
        if self.state in ("backpack", "item_detail", "shop"):
            img.alpha_composite(self._currency_layer(self.currency), (522, 40))
        if self.toast == "used" and self.state == "backpack":
            img.paste(self._toast_patch("toast_used"), (120, 1148))
        elif self.toast == "bought" and self.state == "shop":
            img.paste(self._toast_patch("toast_bought"), (120, 1148))
        rgb = np.asarray(img.convert("RGB"))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR).copy()

    # ---------- 交互 ----------
    def tap(self, x: int, y: int) -> None:
        x, y = int(x), int(y)
        self.toast = None
        st = self.state
        if st == "login":
            if _hit(self.layout["login"]["start"], x, y):
                self.state = "guide"
        elif st == "guide":
            if _hit(self.layout["guide"]["skip"], x, y):
                self.state = "lobby"
            elif _hit(self.layout["guide"]["bag"], x, y):
                self.state = "backpack"
        elif st == "lobby":
            if _hit(self.layout["lobby"]["nav_bag"], x, y):
                self.state = "backpack"
            elif _hit(self.layout["lobby"]["nav_shop"], x, y):
                self.state = "shop"
        elif st == "backpack":
            if _hit(self.layout["backpack"]["potion"], x, y):
                self.state = "item_detail"
            elif _hit(self.layout["backpack"]["back"], x, y):
                self.state = "lobby"
        elif st == "item_detail":
            if _hit(self.layout["item_detail"]["use"], x, y):
                if self.potion > 0:
                    self.state = "use_confirm"
            elif _hit(self.layout["item_detail"]["cancel"], x, y):
                self.state = "backpack"
        elif st == "use_confirm":
            if _hit(self.layout["use_confirm"]["confirm"], x, y):
                self.potion = max(0, self.potion - 1)
                self.state = "backpack"
                self.toast = "used"
            elif _hit(self.layout["use_confirm"]["cancel"], x, y):
                self.state = "item_detail"
        elif st == "shop":
            if _hit(self.layout["shop"]["buy_first"], x, y):
                if self.currency >= 300:
                    self.state = "buy_confirm"
            elif _hit(self.layout["shop"]["back"], x, y):
                self.state = "lobby"
        elif st == "buy_confirm":
            if _hit(self.layout["buy_confirm"]["confirm"], x, y):
                self.currency = max(0, self.currency - 300)
                self.state = "shop"
                self.toast = "bought"
            elif _hit(self.layout["buy_confirm"]["cancel"], x, y):
                self.state = "shop"

    def keyevent(self, keycode: int) -> None:
        if keycode == 4:  # BACK
            back_map = {
                "backpack": "lobby", "item_detail": "backpack", "shop": "lobby",
                "guide": "lobby", "use_confirm": "item_detail", "buy_confirm": "shop",
            }
            self.toast = None
            if self.state in back_map:
                self.state = back_map[self.state]

    def input_text(self, text: str) -> None:
        return None

    def shell(self, command: str) -> str:
        return "演示设备不执行 shell 命令"

    # ---------- 性能模拟 ----------
    def set_perf_profile(self, profile: str) -> None:
        if profile not in PERF_PROFILES:
            raise ValueError(f"未知性能场景：{profile}")
        self._perf_profile = profile
        self._reset_perf()

    def _reset_perf(self):
        self._perf_state = {"index": 0, "rnd": random.Random(PERF_PROFILES[self._perf_profile]["seed"])}

    def sample_perf(self, package: str | None = None) -> dict:
        p = PERF_PROFILES[self._perf_profile]
        st = self._perf_state
        i = st["index"]
        rnd = st["rnd"]
        st["index"] += 1
        if i in p["dips"]:
            fps = p["dips"][i]
        else:
            fps = p["base_fps"] + rnd.gauss(0, p["fps_noise"])
        fps = round(max(0.0, min(120.0, fps)), 1)
        cpu = round(max(0.0, p["cpu_base"] + p["cpu_amp"] * math.sin(i / 2.1) + rnd.gauss(0, 1.4)), 1)
        mem = round(max(0.0, p["mem_start"] + p["mem_growth"] * i + rnd.gauss(0, 2.2)), 1)
        temp = round(p["temp_start"] + p["temp_slope"] * i + rnd.gauss(0, 0.08), 1)
        return {"fps": fps, "cpu": cpu, "mem_mb": mem, "temp": temp}


# ======================================================================================
# ADB 真机
# ======================================================================================
def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def find_adb() -> str:
    """在 PATH、ANDROID_HOME、常见安装目录中查找 adb 可执行文件。"""
    exe = shutil.which("adb")
    if exe:
        return exe
    names = ["adb.exe", "adb"] if os.name == "nt" else ["adb"]
    candidates: list[str] = []
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        base = os.environ.get(env)
        if base:
            candidates += [os.path.join(base, "platform-tools", n) for n in names]
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        candidates += [os.path.join(local, "Android", "Sdk", "platform-tools", n) for n in names]
    candidates += [
        r"D:\app2\platform-tools\adb.exe", r"D:\Android\platform-tools\adb.exe",
        r"D:\platform-tools\adb.exe", "/usr/local/bin/adb", "/usr/bin/adb",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    raise DeviceError("未找到 adb。请安装 Android SDK Platform-Tools，并把 platform-tools 加入 PATH。")


def list_adb_devices(adb_path: str | None = None) -> list[tuple[str, str]]:
    """返回 [(serial, state)]，state 通常为 device / unauthorized / offline。"""
    adb = adb_path or find_adb()
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        proc = subprocess.run([adb, "devices"], capture_output=True, timeout=15, creationflags=flags)
    except Exception as exc:  # noqa: BLE001
        raise DeviceError(f"执行 adb devices 失败：{exc}") from exc
    devices: list[tuple[str, str]] = []
    for line in _decode(proc.stdout).splitlines()[1:]:
        line = line.strip()
        if not line or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            devices.append((parts[0], parts[1]))
    return devices


# ------------------------------ 纯函数解析（可单元测试） ------------------------------
def parse_surfaceflinger_latency(text: str) -> float | None:
    """解析 `dumpsys SurfaceFlinger --latency <layer>` 输出，返回最近 1 秒的帧数（FPS）。"""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 3:
        return None
    present = []
    for ln in lines[1:]:
        parts = ln.split()
        if len(parts) < 3:
            continue
        try:
            actual = int(parts[1])
        except ValueError:
            continue
        if actual <= 0 or actual > 10 ** 17:  # 0 或哨兵值 9223372036854775807 视为无效帧
            continue
        present.append(actual)
    if len(present) < 2:
        return None
    present.sort()
    max_ts = present[-1]
    window_start = max_ts - 1_000_000_000
    span = (max_ts - present[0]) / 1e9
    count = sum(1 for ts in present if window_start < ts <= max_ts)
    if span < 0.25:
        # 帧太少时按实际时间跨度折算，避免无意义的虚高
        if span <= 0:
            return None
        return round(count / span, 1)
    return float(min(count, 120))


def parse_cpuinfo(text: str, package: str) -> float | None:
    """从 `dumpsys cpuinfo` 中汇总目标包名所有进程的 CPU 占用百分比。"""
    total = 0.0
    found = False
    for pct, proc in re.findall(r"([\d.]+)%\s+\d+/([^\s:]+)", text):
        if proc == package or proc.startswith(package + ":"):
            try:
                total += float(pct)
                found = True
            except ValueError:
                pass
    return round(total, 1) if found else None


def parse_meminfo(text: str) -> float | None:
    """从 `dumpsys meminfo <package>` 提取 TOTAL PSS（MB）。"""
    m = re.search(r"TOTAL PSS:\s+(\d+)", text)
    if not m:
        m = re.search(r"^\s*TOTAL\s+(\d+)", text, flags=re.M)
    if not m:
        return None
    return round(int(m.group(1)) / 1024.0, 1)


def parse_battery_temp(text: str) -> float | None:
    """从 `dumpsys battery` 读取电池温度（摄氏度）。"""
    m = re.search(r"temperature:\s*(-?\d+)", text)
    if not m:
        return None
    return round(int(m.group(1)) / 10.0, 1)


class ADBDevice(BaseDevice):
    mode = "adb"
    name = "ADB 设备"

    def __init__(self, serial: str | None = None, package: str | None = None, adb_path: str | None = None):
        self.adb = adb_path or find_adb()
        self.requested_serial = serial
        self.serial: str | None = None
        self.package = package or None
        self.width, self.height = 1080, 2400
        self.name = "ADB 设备"
        self._layer: str | None = None
        self._flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    # ---------- 连接 ----------
    def connect(self) -> None:
        devices = list_adb_devices(self.adb)
        online = [d for d in devices if d[1] == "device"]
        if self.requested_serial:
            matched = [d for d in online if d[0] == self.requested_serial]
            if not matched:
                raise DeviceError(f"设备 {self.requested_serial} 未连接或未授权。当前设备：{devices or '无'}")
            self.serial = self.requested_serial
        elif online:
            self.serial = online[0][0]
        elif devices:
            states = "、".join(f"{s}({st})" for s, st in devices)
            raise DeviceError(f"检测到设备但不可用：{states}。请在手机上确认 USB 调试授权。")
        else:
            raise DeviceError("未检测到已连接的 Android 设备。请启动模拟器或连接手机并开启 USB 调试。")
        self.name = f"ADB 设备 · {self.serial}"
        # 读取一次真实分辨率
        try:
            size = self._run(["shell", "wm size"], timeout=8)
            m = re.search(r"(\d+)x(\d+)", size)
            if m:
                self.width, self.height = int(m.group(1)), int(m.group(2))
        except DeviceError:
            pass

    def _run(self, args: list[str], timeout: float = 15, binary: bool = False):
        if self.serial is None:
            raise DeviceError("设备尚未连接")
        cmd = [self.adb, "-s", self.serial, *args]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=self._flags)
        except subprocess.TimeoutExpired as exc:
            raise DeviceError(f"adb 命令超时：{' '.join(args)}") from exc
        except FileNotFoundError as exc:
            raise DeviceError("找不到 adb 可执行文件") from exc
        if proc.returncode != 0 and not binary:
            msg = _decode(proc.stderr).strip() or _decode(proc.stdout).strip()
            raise DeviceError(f"adb 执行失败：{msg or '未知错误'}")
        return proc.stdout if binary else _decode(proc.stdout)

    # ---------- 操作 ----------
    def launch(self, package: str | None = None) -> None:
        pkg = package or self.package
        if not pkg:
            raise DeviceError("请先填写被测游戏包名（如 com.example.game）")
        self.package = pkg
        out = self._run(["shell", f"monkey -p {pkg} -c android.intent.category.LAUNCHER 1"], timeout=15)
        if "No activities found" in out or "aborted" in out.lower():
            raise DeviceError(f"启动失败，未找到可启动的 Activity：{pkg}")
        time.sleep(1.2)

    def screenshot(self) -> np.ndarray:
        png = self._run(["exec-out", "screencap", "-p"], timeout=20, binary=True)
        if not png.startswith(b"\x89PNG"):
            # 部分旧版 adb 的 exec-out 会破坏二进制流，回退到“设备内落盘再拉取”
            remote = "/sdcard/__qat_screen.png"
            self._run(["shell", f"screencap -p {remote}"], timeout=15)
            png = self._run(["exec-out", f"cat {remote}"], timeout=15, binary=True)
            try:
                self._run(["shell", f"rm -f {remote}"], timeout=8)
            except DeviceError:
                pass
        arr = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_COLOR)
        if arr is None:
            raise DeviceError("截图解析失败：设备返回的数据不是有效 PNG")
        self.height, self.width = arr.shape[:2]
        return arr

    def tap(self, x: int, y: int) -> None:
        self._run(["shell", f"input tap {int(x)} {int(y)}"], timeout=10)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> None:
        self._run(["shell", f"input swipe {int(x1)} {int(y1)} {int(x2)} {int(y2)} {int(duration_ms)}"], timeout=10)

    def input_text(self, text: str) -> None:
        # adb input text 仅支持 ASCII，空格需转义为 %s
        safe = text.replace(" ", "%s")
        self._run(["shell", f"input text {safe}"], timeout=10)

    def keyevent(self, keycode: int) -> None:
        self._run(["shell", f"input keyevent {int(keycode)}"], timeout=10)

    def shell(self, command: str, timeout: float = 20) -> str:
        return self._run(["shell", command], timeout=timeout).strip()

    # ---------- 性能采集 ----------
    def _find_layer(self, package: str) -> str | None:
        try:
            out = self.shell("dumpsys SurfaceFlinger --list")
        except DeviceError:
            return None
        candidates = [ln.strip() for ln in out.splitlines() if package in ln and "Background" not in ln]
        if not candidates:
            return None
        for key in ("SurfaceView", "UnityPlayer", "GameView", "GLSurfaceView"):
            for c in candidates:
                if key in c:
                    return c
        return candidates[-1]

    def get_fps(self, package: str) -> float | None:
        try:
            if not self._layer:
                self._layer = self._find_layer(package)
            if not self._layer:
                return None
            out = self._run(["shell", f'dumpsys SurfaceFlinger --latency "{self._layer}"'], timeout=8)
            fps = parse_surfaceflinger_latency(out)
            if fps is None:
                self._layer = self._find_layer(package)  # 图层可能随 Activity 切换而变化
            return fps
        except DeviceError:
            return None

    def sample_perf(self, package: str | None = None) -> dict:
        pkg = package or self.package
        if not pkg:
            return {"fps": None, "cpu": None, "mem_mb": None, "temp": None}
        result = {"fps": None, "cpu": None, "mem_mb": None, "temp": None}
        try:
            result["fps"] = self.get_fps(pkg)
        except DeviceError:
            pass
        try:
            result["cpu"] = parse_cpuinfo(self.shell("dumpsys cpuinfo"), pkg)
        except DeviceError:
            pass
        try:
            result["mem_mb"] = parse_meminfo(self.shell(f"dumpsys meminfo {pkg}"))
        except DeviceError:
            pass
        try:
            result["temp"] = parse_battery_temp(self.shell("dumpsys battery"))
        except DeviceError:
            pass
        return result


def create_device(mode: str = "demo", serial: str | None = None, package: str | None = None) -> BaseDevice:
    if mode == "adb":
        dev = ADBDevice(serial=serial, package=package)
        dev.connect()
        return dev
    return DemoDevice()
