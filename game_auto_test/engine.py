# -*- coding: utf-8 -*-
"""游戏自动化测试执行引擎：YAML 用例 -> 设备操作 -> 步骤结果与截图资产。"""
from __future__ import annotations

import os
import time
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Callable

import cv2
import yaml

from .vision import Match, TemplateStore, annotate, find_best

ACTION_LABELS = {
    "launch": "启动应用",
    "wait_image": "等待图像",
    "click_image": "图像点击",
    "assert_image": "校验图像存在",
    "assert_not_image": "校验图像不存在",
    "tap": "点击坐标",
    "swipe": "滑动",
    "input": "输入文本",
    "back": "返回键",
    "keyevent": "按键事件",
    "sleep": "等待",
    "log": "输出日志",
    "screenshot": "保存截图",
    "shell": "执行命令",
}
SCREENSHOT_ACTIONS = {"launch", "tap", "swipe", "input", "back", "keyevent", "shell", "screenshot"}


class TestAborted(Exception):
    """用户主动停止测试。"""


@dataclass
class StepResult:
    index: int
    action: str
    desc: str
    status: str = "PASS"
    duration_ms: int = 0
    message: str = ""
    screenshot: str = ""          # 相对 report_dir 的路径，如 assets/c1_s02_xxx.png
    confidence: float | None = None


@dataclass
class CaseResult:
    name: str
    file: str
    description: str = ""
    tags: list = field(default_factory=list)
    status: str = "PASS"
    duration_ms: int = 0
    steps: list = field(default_factory=list)
    error: str = ""
    started_at: str = ""


@dataclass
class RunResult:
    cases: list = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""
    duration_ms: int = 0
    env: dict = field(default_factory=dict)
    report_dir: str = ""
    report_path: str = ""

    @property
    def total_steps(self) -> int:
        return sum(len(c.steps) for c in self.cases)

    @property
    def passed_steps(self) -> int:
        return sum(1 for c in self.cases for s in c.steps if s.status == "PASS")

    @property
    def failed_steps(self) -> int:
        return sum(1 for c in self.cases for s in c.steps if s.status == "FAIL")

    @property
    def skipped_steps(self) -> int:
        return sum(1 for c in self.cases for s in c.steps if s.status == "SKIP")

    @property
    def passed_cases(self) -> int:
        return sum(1 for c in self.cases if c.status == "PASS")

    @property
    def failed_cases(self) -> int:
        return sum(1 for c in self.cases if c.status == "FAIL")

    @property
    def aborted_cases(self) -> int:
        return sum(1 for c in self.cases if c.status == "ABORTED")

    @property
    def status(self) -> str:
        if self.failed_cases:
            return "FAIL"
        if self.aborted_cases:
            return "ABORTED"
        return "PASS"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["summary"] = {
            "status": self.status, "total_cases": len(self.cases), "passed_cases": self.passed_cases,
            "failed_cases": self.failed_cases, "total_steps": self.total_steps,
            "passed_steps": self.passed_steps, "failed_steps": self.failed_steps, "skipped_steps": self.skipped_steps,
        }
        return d


def load_case(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"用例格式错误（应为 YAML 映射）：{path}")
    if not data.get("name"):
        data["name"] = os.path.splitext(os.path.basename(path))[0]
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError(f"用例缺少 steps 列表：{path}")
    for i, step in enumerate(steps, 1):
        if not isinstance(step, dict) or "action" not in step:
            raise ValueError(f"第 {i} 步缺少 action：{path}")
        if step["action"] not in ACTION_LABELS:
            raise ValueError(f"第 {i} 步使用了不支持的 action：{step['action']}（{path}）")
    data["_path"] = path
    return data


def step_description(step: dict) -> str:
    if step.get("desc"):
        return str(step["desc"])
    action = step["action"]
    label = ACTION_LABELS.get(action, action)
    if action in ("wait_image", "click_image", "assert_image", "assert_not_image"):
        return f"{label} {step.get('image', '')}"
    if action == "sleep":
        return f"等待 {step.get('seconds', 1)} 秒"
    if action == "log":
        return f"日志：{step.get('message', '')}"
    if action == "screenshot":
        return f"保存截图 {step.get('name', '')}"
    return label


class GameEngine:
    def __init__(
        self,
        device,
        templates_dir: str | None = None,
        report_dir: str | None = None,
        on_event: Callable[[dict], None] | None = None,
        stop_event=None,
        default_timeout: float = 5.0,
        threshold: float = 0.85,
    ):
        self.device = device
        base_dir = os.path.dirname(os.path.abspath(__file__))
        self.templates_dir = templates_dir or os.path.join(base_dir, "templates")
        self.store = TemplateStore(self.templates_dir)
        self.report_dir = report_dir or os.path.join(base_dir, "reports", datetime.now().strftime("run_%Y%m%d_%H%M%S"))
        self.assets_dir = os.path.join(self.report_dir, "assets")
        os.makedirs(self.assets_dir, exist_ok=True)
        self.on_event = on_event
        self.stop_event = stop_event
        self.default_timeout = default_timeout
        self.threshold = threshold

    # ------------------------------ 事件 ------------------------------
    def _emit(self, **event):
        if self.on_event:
            try:
                self.on_event(event)
            except Exception:  # noqa: BLE001
                pass

    def log(self, message: str, level: str = "info"):
        self._emit(type="log", level=level, message=message)

    def _check_stop(self):
        if self.stop_event is not None and self.stop_event.is_set():
            raise TestAborted()

    # ------------------------------ 资产 ------------------------------
    def _save_shot(self, screen, tag: str, match: Match | None = None, ok: bool = True) -> str:
        filename = f"{tag}.jpg"
        path = os.path.join(self.assets_dir, filename)
        img = annotate(screen, match, ok)
        ok_write, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if ok_write:
            buf.tofile(path)
        return f"assets/{filename}"

    # ------------------------------ 主流程 ------------------------------
    def run(self, case_paths: list[str]) -> RunResult:
        started = datetime.now()
        result = RunResult(
            started_at=started.strftime("%Y-%m-%d %H:%M:%S"),
            env={
                "device": self.device.name,
                "mode": "ADB 真机" if getattr(self.device, "mode", "") == "adb" else "内置模拟设备",
                "resolution": f"{self.device.width} × {self.device.height}",
                "threshold": self.threshold,
                "default_timeout": self.default_timeout,
                "templates": len(self.store.names()),
            },
            report_dir=self.report_dir,
        )
        self.log(f"测试设备：{self.device.name}（{result.env['resolution']}）", "accent")
        self.log(f"共加载 {len(case_paths)} 条用例，模板阈值 {self.threshold}", "dim")
        for idx, path in enumerate(case_paths, 1):
            if self.stop_event is not None and self.stop_event.is_set():
                self.log("收到停止信号，后续用例不再执行", "warn")
                break
            try:
                case = load_case(path)
            except Exception as exc:  # noqa: BLE001
                cr = CaseResult(name=os.path.basename(path), file=path, status="FAIL", error=str(exc))
                result.cases.append(cr)
                self.log(f"加载用例失败：{exc}", "err")
                self._emit(type="case_end", case=asdict(cr))
                continue
            cr = self._run_case(case, idx)
            result.cases.append(cr)
            self._emit(type="case_end", case=asdict(cr))
            if cr.status == "ABORTED":
                break
        finished = datetime.now()
        result.finished_at = finished.strftime("%Y-%m-%d %H:%M:%S")
        result.duration_ms = int((finished - started).total_seconds() * 1000)
        self._emit(type="run_end", run=result)
        return result

    def _run_case(self, case: dict, case_no: int) -> CaseResult:
        cr = CaseResult(
            name=str(case.get("name")),
            file=case.get("_path", ""),
            description=str(case.get("description", "")),
            tags=list(case.get("tags") or []),
            started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        t_case = time.time()
        steps = case["steps"]
        self._emit(type="case_start", case=asdict(cr), total=len(steps))
        self.log(f"[用例 {case_no}] {cr.name}（{len(steps)} 步）", "step")
        failed_index: int | None = None
        stopped = False
        for i, step in enumerate(steps, 1):
            action = step["action"]
            desc = step_description(step)
            if stopped:
                cr.steps.append(StepResult(index=i, action=action, desc=desc, status="SKIP", message="用户已停止测试"))
                continue
            if failed_index is not None:
                cr.steps.append(StepResult(index=i, action=action, desc=desc, status="SKIP", message="前置步骤失败，未执行"))
                continue
            self._emit(type="step_start", case_no=case_no, index=i, action=action, desc=desc)
            t0 = time.time()
            sr = StepResult(index=i, action=action, desc=desc)
            try:
                info = self._exec_step(step, case, case_no, i)
                sr.status = info.get("status", "PASS")
                sr.message = info.get("message", "")
                sr.screenshot = info.get("screenshot", "")
                sr.confidence = info.get("confidence")
            except TestAborted:
                sr.status = "SKIP"
                sr.message = "用户已停止测试"
                stopped = True
                cr.status = "ABORTED"
            except Exception as exc:  # noqa: BLE001
                sr.status = "FAIL"
                sr.message = f"{type(exc).__name__}: {exc}"
                self.log(f"第 {i} 步执行异常：{exc}", "err")
            sr.duration_ms = int((time.time() - t0) * 1000)
            cr.steps.append(sr)
            if sr.status == "PASS":
                msg = f"  ✓ {i:02d} {desc}"
                if sr.message:
                    msg += f"  ·  {sr.message}"
                msg += f"  ({sr.duration_ms} ms)"
                self.log(msg, "ok")
            elif sr.status == "FAIL":
                failed_index = i
                cr.status = "FAIL"
                cr.error = sr.message
                self.log(f"  ✗ {i:02d} {desc}  ·  {sr.message}  ({sr.duration_ms} ms)", "err")
                self._emit(type="step_fail", step=asdict(sr))
            elif sr.status == "SKIP":
                self.log(f"  - {i:02d} {desc}  ·  {sr.message}", "warn")
            self._emit(type="step_end", step=asdict(sr))
        cr.duration_ms = int((time.time() - t_case) * 1000)
        if cr.status == "PASS":
            self.log(f"  用例通过：{cr.name}，耗时 {cr.duration_ms} ms", "ok")
        elif cr.status == "FAIL":
            self.log(f"  用例失败：{cr.name}，失败原因：{cr.error}", "err")
        else:
            self.log(f"  用例已停止：{cr.name}", "warn")
        return cr

    # ------------------------------ 单步执行 ------------------------------
    def _find_until(self, tpl, timeout: float, threshold: float):
        """轮询查找模板。返回 (screen, matched|None, best_match, best_score)。"""
        deadline = time.time() + max(0.0, timeout)
        best_score, best_match, best_screen = -1.0, None, None
        while True:
            self._check_stop()
            screen = self.device.screenshot()
            score, match = find_best(screen, tpl)
            if best_score < score:
                best_score, best_match, best_screen = score, match, screen
            if match is not None and score >= threshold:
                return screen, match, match, score
            if time.time() >= deadline:
                return best_screen, None, best_match, best_score
            time.sleep(min(0.18, max(0.0, deadline - time.time())))

    def _exec_step(self, step: dict, case: dict, case_no: int, step_no: int) -> dict:
        action = step["action"]
        tag = f"c{case_no}_s{step_no:02d}"
        threshold = float(step.get("threshold", self.threshold))
        timeout = float(step.get("timeout", self.default_timeout))

        if action == "launch":
            pkg = step.get("app") or case.get("app")
            self.device.launch(pkg)
            time.sleep(float(step.get("wait_after", 0.35)))
            return self._after_action(tag, "启动应用" + (f" {pkg}" if pkg else ""), case_no, step_no)

        if action in ("wait_image", "click_image", "assert_image"):
            name = step.get("image")
            if not name:
                raise ValueError(f"{action} 缺少 image 参数")
            tpl = self.store.get(str(name))
            screen, matched, best_match, score = self._find_until(tpl, timeout, threshold)
            if matched is None:
                shot = self._save_shot(screen, tag, best_match, ok=False) if screen is not None else ""
                return {
                    "status": "FAIL",
                    "message": f"在 {timeout:.1f}s 内未找到模板 {name}（最高置信度 {max(score, 0):.3f}，阈值 {threshold:.2f}）",
                    "screenshot": shot,
                    "confidence": round(max(score, 0), 3),
                }
            shot = self._save_shot(screen, tag, matched, ok=True)
            if action == "click_image":
                self.device.tap(matched.cx, matched.cy)
                time.sleep(float(step.get("wait_after", 0.28)))
                return {
                    "status": "PASS",
                    "message": f"命中 {name}，置信度 {matched.confidence:.3f}，点击 ({matched.cx}, {matched.cy})",
                    "screenshot": shot,
                    "confidence": round(matched.confidence, 3),
                }
            if action == "wait_image":
                return {
                    "status": "PASS",
                    "message": f"已出现 {name}，置信度 {matched.confidence:.3f}，位置 ({matched.x}, {matched.y})",
                    "screenshot": shot,
                    "confidence": round(matched.confidence, 3),
                }
            return {
                "status": "PASS",
                "message": f"{name} 存在，置信度 {matched.confidence:.3f}",
                "screenshot": shot,
                "confidence": round(matched.confidence, 3),
            }

        if action == "assert_not_image":
            name = step.get("image")
            if not name:
                raise ValueError("assert_not_image 缺少 image 参数")
            tpl = self.store.get(str(name))
            screen = self.device.screenshot()
            score, match = find_best(screen, tpl)
            if match is not None and score >= threshold:
                shot = self._save_shot(screen, tag, match, ok=False)
                return {
                    "status": "FAIL",
                    "message": f"不应出现的模板 {name} 仍然存在（置信度 {score:.3f}）",
                    "screenshot": shot,
                    "confidence": round(score, 3),
                }
            shot = self._save_shot(screen, tag, None, ok=True)
            return {"status": "PASS", "message": f"{name} 不存在（最高置信度 {max(score, 0):.3f}）", "screenshot": shot, "confidence": round(max(score, 0), 3)}

        if action == "tap":
            if "x" not in step or "y" not in step:
                raise ValueError("tap 缺少 x / y 参数")
            self.device.tap(int(step["x"]), int(step["y"]))
            time.sleep(float(step.get("wait_after", 0.28)))
            return self._after_action(tag, f"点击坐标 ({step['x']}, {step['y']})", case_no, step_no)

        if action == "swipe":
            self.device.swipe(
                int(step["x1"]), int(step["y1"]), int(step["x2"]), int(step["y2"]), int(step.get("duration", 300))
            )
            time.sleep(float(step.get("wait_after", 0.3)))
            return self._after_action(tag, "滑动完成", case_no, step_no)

        if action == "input":
            text = str(step.get("text", ""))
            self.device.input_text(text)
            time.sleep(float(step.get("wait_after", 0.25)))
            return self._after_action(tag, f"输入文本「{text}」", case_no, step_no)

        if action == "back":
            self.device.keyevent(4)
            time.sleep(float(step.get("wait_after", 0.28)))
            return self._after_action(tag, "按下返回键", case_no, step_no)

        if action == "keyevent":
            code = int(step.get("code", 4))
            self.device.keyevent(code)
            time.sleep(float(step.get("wait_after", 0.2)))
            return self._after_action(tag, f"按键事件 {code}", case_no, step_no)

        if action == "sleep":
            seconds = float(step.get("seconds", 1))
            end = time.time() + seconds
            while time.time() < end:
                self._check_stop()
                time.sleep(min(0.1, max(0.0, end - time.time())))
            return {"status": "PASS", "message": f"等待 {seconds:g}s", "screenshot": ""}

        if action == "log":
            msg = str(step.get("message", ""))
            return {"status": "PASS", "message": msg, "screenshot": ""}

        if action == "screenshot":
            name = str(step.get("name", tag))
            screen = self.device.screenshot()
            shot = self._save_shot(screen, f"{tag}_shot", None, ok=True)
            return {"status": "PASS", "message": f"已保存截图：{name}", "screenshot": shot}

        if action == "shell":
            cmd = str(step.get("command", "")).strip()
            if not cmd:
                raise ValueError("shell 缺少 command 参数")
            out = self.device.shell(cmd)
            time.sleep(float(step.get("wait_after", 0.2)))
            shot_info = self._after_action(tag, f"执行命令：{cmd}", case_no, step_no)
            if out:
                shot_info["message"] += f" → {out[:160]}"
            return shot_info

        raise ValueError(f"不支持的 action：{action}")

    def _after_action(self, tag: str, message: str, case_no: int, step_no: int) -> dict:
        self._check_stop()
        screen = self.device.screenshot()
        shot = self._save_shot(screen, tag, None, ok=True)
        return {"status": "PASS", "message": message, "screenshot": shot}
