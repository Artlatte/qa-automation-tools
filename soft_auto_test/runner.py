# -*- coding: utf-8 -*-
"""SoftAutoTest 执行引擎：YAML 用例 -> UI（Playwright）+ 接口（requests）关键字驱动。"""
from __future__ import annotations

import json
import os
import platform
import re
import sqlite3
import time
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Callable
from urllib.parse import unquote, urlparse

import requests
import yaml
from playwright.sync_api import sync_playwright

from .demo_site.server import start_server_in_thread

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CASES_DIR = os.path.join(BASE_DIR, "cases")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")

UI_ACTIONS = {
    "goto", "fill", "click", "press", "reload",
    "expect_text", "expect_visible", "expect_hidden", "expect_disabled", "expect_enabled",
    "expect_value", "expect_url", "expect_title",
    "wait", "screenshot",
}
META_KEYS = {"name", "timeout"}
VAR_RE = re.compile(r"\$\{([A-Za-z_]\w*)\}")


class StopTest(Exception):
    pass


@dataclass
class StepResult:
    index: int
    name: str
    action: str
    target: str = ""
    status: str = "PASS"
    duration_ms: int = 0
    message: str = ""
    screenshot: str = ""
    request: dict | None = None
    response: dict | None = None


@dataclass
class CaseResult:
    name: str
    type: str = "ui"
    file: str = ""
    description: str = ""
    tags: list = field(default_factory=list)
    status: str = "PASS"
    duration_ms: int = 0
    started_at: str = ""
    error: str = ""
    steps: list = field(default_factory=list)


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
    def ui_cases(self) -> int:
        return sum(1 for c in self.cases if c.type == "ui")

    @property
    def api_cases(self) -> int:
        return sum(1 for c in self.cases if c.type == "api")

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
            "failed_cases": self.failed_cases, "ui_cases": self.ui_cases, "api_cases": self.api_cases,
            "total_steps": self.total_steps, "passed_steps": self.passed_steps,
            "failed_steps": self.failed_steps, "skipped_steps": self.skipped_steps,
        }
        return d


# ======================================================================================
# 用例解析与校验
# ======================================================================================
def split_ui_step(step: dict) -> tuple[str, object]:
    keys = [k for k in step if k not in META_KEYS]
    if len(keys) != 1:
        raise ValueError(f"UI 步骤必须且只能包含一个动作（当前包含：{keys or '无'}）")
    action = keys[0]
    if action not in UI_ACTIONS:
        raise ValueError(f"不支持的 UI 动作：{action}")
    return action, step[action]


def ui_step_desc(action: str, value) -> str:
    if action == "goto":
        return f"打开页面 {value}"
    if action == "fill":
        text = "••••••" if "pass" in str(value[0]).lower() else str(value[1])
        return f"在 {value[0]} 输入「{text}」"
    if action == "click":
        return f"点击 {value}"
    if action == "press":
        return f"在 {value[0]} 按下 {value[1]}"
    if action == "reload":
        return "刷新页面"
    if action == "expect_text":
        return f"断言 {value[0]} 包含文本「{value[1]}」"
    if action == "expect_visible":
        return f"断言 {value} 可见"
    if action == "expect_hidden":
        return f"断言 {value} 不可见"
    if action == "expect_disabled":
        return f"断言 {value} 处于禁用状态"
    if action == "expect_enabled":
        return f"断言 {value} 处于可用状态"
    if action == "expect_value":
        return f"断言 {value[0]} 的值为「{value[1]}」"
    if action == "expect_url":
        return f"断言当前 URL 包含 {value}"
    if action == "expect_title":
        return f"断言页面标题包含 {value}"
    if action == "wait":
        return f"等待 {value} 秒"
    if action == "screenshot":
        return f"截图检查点：{value}"
    return action


def load_case(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"用例格式错误（应为 YAML 映射）：{path}")
    name = data.get("name") or os.path.splitext(os.path.basename(path))[0]
    data["name"] = str(name)
    ctype = data.get("type", "ui")
    if ctype not in ("ui", "api"):
        raise ValueError(f"type 必须为 ui 或 api（当前：{ctype}）")
    data["type"] = ctype
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("用例缺少 steps 列表")
    for i, step in enumerate(steps, 1):
        if not isinstance(step, dict):
            raise ValueError(f"第 {i} 步格式错误（应为映射）")
        if ctype == "ui":
            try:
                split_ui_step(step)
            except ValueError as exc:
                raise ValueError(f"第 {i} 步：{exc}") from exc
        else:
            has_request = isinstance(step.get("request"), dict)
            has_db = isinstance(step.get("db"), dict)
            if not has_request and not has_db:
                raise ValueError(f"第 {i} 步需要 request 或 db 映射")
            if has_request:
                req = step["request"]
                if not req.get("method") or not req.get("url"):
                    raise ValueError(f"第 {i} 步 request 缺少 method 或 url")
            elif not str(step["db"].get("sql") or "").strip():
                raise ValueError(f"第 {i} 步 db 步骤缺少 sql")
    data["_path"] = path
    return data


# ======================================================================================
# JSONPath 简化实现 / 变量插值
# ======================================================================================
def json_path(data, path: str):
    """支持 $.a.b[0].c 形式（也允许省略开头的 $）。"""
    p = path.strip()
    if p.startswith("$"):
        p = p[1:]
    tokens = re.findall(r"([^.\[\]]+)|\[(\d+)\]", p)
    cur = data
    walked = "$"
    for key, idx in tokens:
        if key:
            if not isinstance(cur, dict) or key not in cur:
                raise KeyError(f"JSON 路径 {path} 在 {walked} 处不存在字段「{key}」")
            cur = cur[key]
            walked += f".{key}"
        else:
            i = int(idx)
            if not isinstance(cur, list) or i >= len(cur):
                raise KeyError(f"JSON 路径 {path} 在 {walked} 处无法访问下标 [{i}]")
            cur = cur[i]
            walked += f"[{i}]"
    return cur


def render_vars(obj, variables: dict):
    """递归替换 ${name} 变量；变量不存在时抛出异常。"""
    if isinstance(obj, str):
        def repl(m):
            key = m.group(1)
            if key not in variables:
                raise KeyError(f"变量 ${{{key}}} 未定义（请先在上一步通过 save 保存）")
            return str(variables[key])
        return VAR_RE.sub(repl, obj)
    if isinstance(obj, list):
        return [render_vars(v, variables) for v in obj]
    if isinstance(obj, dict):
        return {k: render_vars(v, variables) for k, v in obj.items()}
    return obj


def values_equal(expected, actual) -> bool:
    if isinstance(expected, bool) or isinstance(actual, bool):
        # 布尔与数字在 Python 中 1 == True，这里要求严格区分
        return isinstance(expected, bool) and isinstance(actual, bool) and expected == actual
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return abs(float(expected) - float(actual)) < 1e-6
    return expected == actual


def mask_payload(obj):
    """报告中隐藏密码等敏感字段。"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k.lower() in ("password", "passwd", "token"):
                out[k] = "••••••"
            else:
                out[k] = mask_payload(v)
        return out
    if isinstance(obj, list):
        return [mask_payload(v) for v in obj]
    return obj


def mask_headers(headers: dict) -> dict:
    out = {}
    for k, v in headers.items():
        if k.lower() == "authorization":
            out[k] = "Bearer ••••••••"
        else:
            out[k] = v
    return out


def mask_dsn(dsn: str) -> str:
    """隐藏数据库 DSN 中的密码 / 绝对路径，用于报告与环境信息展示。"""
    if not dsn:
        return ""
    d = dsn.strip()
    if d.startswith("sqlite:///"):
        return "SQLite · " + os.path.basename(d[len("sqlite:///"):].replace("\\", "/"))
    if d.lower().endswith((".db", ".sqlite", ".sqlite3")):
        return "SQLite · " + os.path.basename(d.replace("\\", "/"))
    try:
        p = urlparse(dsn)
        if p.scheme.startswith("mysql") and p.password:
            host = p.hostname or ""
            port = f":{p.port}" if p.port else ""
            netloc = f"{p.username}:••••••@{host}{port}"
            return p._replace(netloc=netloc).geturl()
    except Exception:  # noqa: BLE001
        pass
    return dsn


def connect_db(dsn: str):
    """按 DSN 建立数据库连接，返回 (connection, dialect)。支持 SQLite 与 MySQL（需安装 pymysql）。"""
    if not dsn or not dsn.strip():
        raise ValueError("未配置数据库连接：演示模式会自动使用站点 SQLite 库；自定义地址模式请通过运行配置 / --db 指定 DSN，或在步骤中填写 db.dsn")
    d = dsn.strip()
    if d.startswith("sqlite:///"):
        path = d[len("sqlite:///"):]
        if os.name == "nt" and re.match(r"^/[A-Za-z]:", path):
            path = path[1:]
        if path in ("", ":memory:"):
            raise ValueError("SQLite 需使用文件路径（不支持 :memory:，因为每个步骤会重新连接）")
        path = os.path.abspath(path)
        if not os.path.exists(path):
            raise ValueError(f"SQLite 数据库文件不存在：{path}")
        conn = sqlite3.connect(path, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn, "sqlite"
    if d.startswith(("mysql://", "mysql+pymysql://")):
        try:
            import pymysql
        except ImportError as exc:
            raise ValueError("连接 MySQL 需要安装 pymysql：pip install pymysql") from exc
        p = urlparse(d)
        dbname = p.path.lstrip("/")
        if not p.hostname or not p.username or not dbname:
            raise ValueError("MySQL DSN 格式应为 mysql://user:password@host:3306/database")
        conn = pymysql.connect(
            host=p.hostname, port=p.port or 3306, user=unquote(p.username), password=unquote(p.password or ""),
            database=dbname, charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
            connect_timeout=5, read_timeout=20, write_timeout=20,
        )
        return conn, "mysql"
    if d.lower().endswith((".db", ".sqlite", ".sqlite3")):
        path = os.path.abspath(d)
        if not os.path.exists(path):
            raise ValueError(f"SQLite 数据库文件不存在：{path}")
        conn = sqlite3.connect(path, timeout=5)
        conn.row_factory = sqlite3.Row
        return conn, "sqlite"
    raise ValueError("不支持的数据库 DSN：请使用 sqlite:///绝对或相对路径.db 或 mysql://user:pass@host:3306/db")


def launch_browser(pw, headless: bool = True, channel: str | None = None, slow_mo: int = 0):
    """按 Edge / Chrome / 内置 Chromium 顺序尝试启动，返回 (browser, 描述)。"""
    candidates = [channel] if channel else ["msedge", "chrome", None]
    errors = []
    for ch in candidates:
        try:
            kwargs = {"headless": headless, "slow_mo": slow_mo}
            if ch:
                kwargs["channel"] = ch
            browser = pw.chromium.launch(**kwargs)
            label = {"msedge": "Microsoft Edge", "chrome": "Google Chrome"}.get(ch, "Playwright Chromium")
            return browser, f"{label} {browser.version}"
        except Exception as exc:  # noqa: BLE001
            first = (str(exc).splitlines() or [""])[0][:140]
            errors.append(f"{ch or 'chromium'}: {first}")
    raise RuntimeError("未找到可用的 Chromium 内核浏览器，请安装 Edge / Chrome，或在虚拟环境执行 playwright install chromium。"
                       + "；".join(errors[:2]))


# ======================================================================================
# 执行器
# ======================================================================================
class SoftRunner:
    def __init__(
        self,
        base_url: str = "",
        demo_mode: bool = True,
        headless: bool = True,
        slow_mo: int | None = None,
        channel: str | None = None,
        ui_timeout: float = 5.0,
        api_timeout: float = 15.0,
        on_event: Callable[[dict], None] | None = None,
        stop_event=None,
        report_dir: str | None = None,
        db_url: str | None = None,
    ):
        self.base_url = (base_url or "").rstrip("/")
        self.demo_mode = demo_mode
        self.headless = headless
        self.slow_mo = slow_mo if slow_mo is not None else (120 if not headless else 0)
        self.channel = channel
        self.ui_timeout = ui_timeout
        self.api_timeout = api_timeout
        self.on_event = on_event
        self.stop_event = stop_event
        self.db_url = db_url or ""
        self.report_dir = report_dir or os.path.join(REPORTS_DIR, datetime.now().strftime("run_%Y%m%d_%H%M%S"))
        self.assets_dir = os.path.join(self.report_dir, "assets")
        os.makedirs(self.assets_dir, exist_ok=True)

    # ---------- 事件 ----------
    def _emit(self, **ev):
        if self.on_event:
            try:
                self.on_event(ev)
            except Exception:  # noqa: BLE001
                pass

    def log(self, message: str, level: str = "info"):
        self._emit(type="log", level=level, message=message)

    def _is_stopped(self) -> bool:
        return self.stop_event is not None and self.stop_event.is_set()

    def _check_stop(self):
        if self._is_stopped():
            raise StopTest()

    # ---------- 主流程 ----------
    def run(self, case_paths: list[str]) -> RunResult:
        started = datetime.now()
        result = RunResult(started_at=started.strftime("%Y-%m-%d %H:%M:%S"), report_dir=self.report_dir)
        loaded = []
        for path in case_paths:
            try:
                loaded.append((path, load_case(path), None))
            except Exception as exc:  # noqa: BLE001
                loaded.append((path, None, str(exc)))
        has_ui = any(case is not None and case["type"] == "ui" for _, case, _ in loaded)

        self.log(f"被测目标：{'内置演示站点 星云商城（每用例独立数据）' if self.demo_mode else self.base_url}", "accent")
        self.log(f"共加载 {len(loaded)} 条用例，其中 UI {sum(1 for _, c, _ in loaded if c and c['type'] == 'ui')} 条 / 接口 {sum(1 for _, c, _ in loaded if c and c['type'] == 'api')} 条", "dim")

        with sync_playwright() as pw:
            browser, browser_label, browser_error = None, "", None
            if has_ui:
                try:
                    browser, browser_label = launch_browser(pw, headless=self.headless, channel=self.channel, slow_mo=self.slow_mo)
                    self.log(f"浏览器已就绪：{browser_label}（{'无头模式' if self.headless else '可见窗口 · 演示模式'}）", "dim")
                except Exception as exc:  # noqa: BLE001
                    browser_error = str(exc)
                    self.log(f"浏览器启动失败：{browser_error}", "err")
            result.env = {
                "target": "星云商城 · 内置演示站点（每用例独立数据）" if self.demo_mode else "自定义被测系统",
                "base_url": "自动分配空闲端口 / 每用例重启干净实例" if self.demo_mode else self.base_url,
                "browser": browser_label or ("启动失败" if browser_error else "未使用（纯接口用例）"),
                "mode": "可见窗口（演示）" if not self.headless else "无头（后台）",
                "ui_timeout": self.ui_timeout,
                "api_timeout": self.api_timeout,
                "database": ("SQLite · 每用例独立库文件（自动注入）" if self.demo_mode
                             else (mask_dsn(self.db_url) if self.db_url else "未配置（可在步骤内写 db.dsn）")),
                "python": platform.python_version(),
            }
            for idx, (path, case, err) in enumerate(loaded, 1):
                if self._is_stopped():
                    self.log("收到停止信号，后续用例不再执行", "warn")
                    break
                if err:
                    cr = CaseResult(name=os.path.basename(path), type="—", file=path, status="FAIL",
                                    error=f"用例加载失败：{err}", started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                    result.cases.append(cr)
                    self.log(f"[用例 {idx}] 加载失败：{err}", "err")
                    self._emit(type="case_end", case=asdict(cr), case_no=idx)
                    continue
                httpd = None
                target_base = self.base_url
                case_dsn = self.db_url
                if self.demo_mode:
                    try:
                        httpd, target_base, _ = start_server_in_thread()
                        case_dsn = "sqlite:///" + str(httpd.db_path).replace("\\", "/")
                    except Exception as exc:  # noqa: BLE001
                        cr = CaseResult(name=case["name"], type=case["type"], file=path, description=case.get("description", ""),
                                        tags=list(case.get("tags") or []), status="FAIL", error=f"演示站点启动失败：{exc}",
                                        started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                        result.cases.append(cr)
                        self.log(f"[用例 {idx}] 演示站点启动失败：{exc}", "err")
                        self._emit(type="case_end", case=asdict(cr), case_no=idx)
                        continue
                try:
                    if case["type"] == "ui":
                        cr = self._run_ui_case(case, idx, target_base, browser, browser_error)
                    else:
                        cr = self._run_api_case(case, idx, target_base, case_dsn)
                finally:
                    if httpd is not None:
                        try:
                            httpd.shutdown()
                            httpd.server_close()
                        except Exception:  # noqa: BLE001
                            pass
                result.cases.append(cr)
                self._emit(type="case_end", case=asdict(cr), case_no=idx)
                if cr.status == "ABORTED":
                    break
            if browser is not None:
                try:
                    browser.close()
                except Exception:  # noqa: BLE001
                    pass
        finished = datetime.now()
        result.finished_at = finished.strftime("%Y-%m-%d %H:%M:%S")
        result.duration_ms = int((finished - started).total_seconds() * 1000)
        return result

    # ==================================================================================
    # UI 用例
    # ==================================================================================
    def _run_ui_case(self, case: dict, case_no: int, base_url: str, browser, browser_error) -> CaseResult:
        steps_src = case["steps"]
        cr = CaseResult(name=case["name"], type="ui", file=case.get("_path", ""), description=case.get("description", ""),
                        tags=list(case.get("tags") or []), started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self._emit(type="case_start", case={"name": case["name"], "type": "ui", "steps": len(steps_src), "description": case.get("description", "")}, case_no=case_no)
        self.log(f"[用例 {case_no}] {case['name']}（UI · {len(steps_src)} 步）", "step")
        t_case = time.time()

        if browser is None:
            cr.status = "FAIL"
            cr.error = f"浏览器不可用：{browser_error or '未启动'}"
            for i, step in enumerate(steps_src, 1):
                action, value = split_ui_step(step)
                desc = step.get("name") or ui_step_desc(action, value)
                sr = StepResult(index=i, name=desc, action=action, status="SKIP", message="浏览器不可用，未执行")
                cr.steps.append(sr)
                self._emit(type="step_end", step=asdict(sr), case_no=case_no)
            cr.duration_ms = int((time.time() - t_case) * 1000)
            self.log(f"  用例失败：{cr.error}", "err")
            return cr

        context = browser.new_context(viewport={"width": 1366, "height": 860}, locale="zh-CN")
        page = context.new_page()
        page.set_default_timeout(self.ui_timeout * 1000)
        failed_at: int | None = None
        stopped = False
        try:
            for i, step in enumerate(steps_src, 1):
                action, value = split_ui_step(step)
                desc = str(step.get("name") or ui_step_desc(action, value))
                timeout = float(step.get("timeout", self.ui_timeout))
                if failed_at is not None or stopped:
                    sr = StepResult(index=i, name=desc, action=action, status="SKIP",
                                    message="前置步骤失败，未执行" if failed_at is not None else "用户已停止测试")
                    cr.steps.append(sr)
                    self._emit(type="step_end", step=asdict(sr), case_no=case_no)
                    continue
                if self._is_stopped():
                    stopped = True
                    cr.status = "ABORTED"
                    sr = StepResult(index=i, name=desc, action=action, status="SKIP", message="用户已停止测试")
                    cr.steps.append(sr)
                    self._emit(type="step_end", step=asdict(sr), case_no=case_no)
                    continue
                t0 = time.time()
                sr = StepResult(index=i, name=desc, action=action)
                self._emit(type="step_start", case_no=case_no, index=i, desc=desc, action=action)
                try:
                    container = None
                    if action == "goto":
                        container = value
                    elif action in ("click", "expect_visible", "expect_hidden", "expect_disabled", "expect_enabled"):
                        container = value if isinstance(value, str) else value[0]
                    elif action in ("fill", "press", "expect_text", "expect_value"):
                        container = value[0]
                    sr.target = str(container or "")
                    message = self._exec_ui(page, action, value, base_url, timeout)
                    sr.status = "PASS"
                    sr.message = message
                except StopTest:
                    sr.status = "SKIP"
                    sr.message = "用户已停止测试"
                    stopped = True
                    cr.status = "ABORTED"
                except Exception as exc:  # noqa: BLE001
                    sr.status = "FAIL"
                    sr.message = " ".join(str(exc).split())[:360] or type(exc).__name__
                    cr.status = "FAIL"
                    cr.error = sr.message
                    failed_at = i
                    if action in ("click", "fill", "press", "expect_visible", "expect_hidden", "expect_text",
                                  "expect_disabled", "expect_enabled", "expect_value") and sr.target:
                        self._mark_selector(page, sr.target)
                if action != "wait":
                    sr.screenshot = self._shot(page, case_no, i)
                sr.duration_ms = int((time.time() - t0) * 1000)
                cr.steps.append(sr)
                if sr.status == "PASS":
                    self.log(f"  ✓ {i:02d} {desc}  ·  {sr.message}  ({sr.duration_ms} ms)", "ok")
                elif sr.status == "FAIL":
                    self.log(f"  ✗ {i:02d} {desc}  ·  {sr.message}  ({sr.duration_ms} ms)", "err")
                else:
                    self.log(f"  - {i:02d} {desc}  ·  {sr.message}", "warn")
                self._emit(type="step_end", step=asdict(sr), case_no=case_no)
        finally:
            try:
                context.close()
            except Exception:  # noqa: BLE001
                pass
        cr.duration_ms = int((time.time() - t_case) * 1000)
        if cr.status == "PASS":
            self.log(f"  用例通过：{cr.name}，耗时 {cr.duration_ms} ms", "ok")
        elif cr.status == "FAIL":
            self.log(f"  用例失败：{cr.name}，失败原因：{cr.error}", "err")
        else:
            self.log(f"  用例已停止：{cr.name}", "warn")
        return cr

    def _exec_ui(self, page, action: str, value, base_url: str, timeout: float) -> str:
        to_ms = max(0.2, timeout) * 1000
        if action == "goto":
            url = self._resolve_url(base_url, str(value))
            page.goto(url, wait_until="domcontentloaded", timeout=to_ms)
            page.wait_for_timeout(120)
            return f"已打开 {url}"
        if action == "fill":
            sel, text = str(value[0]), str(value[1])
            page.fill(sel, text, timeout=to_ms)
            page.wait_for_timeout(80)
            shown = "••••••" if "pass" in sel.lower() else text
            return f"已输入「{shown}」"
        if action == "click":
            sel = str(value)
            page.click(sel, timeout=to_ms)
            page.wait_for_timeout(160)
            return f"已点击 {sel}"
        if action == "press":
            sel, key = str(value[0]), str(value[1])
            page.press(sel, key, timeout=to_ms)
            page.wait_for_timeout(120)
            return f"已按下 {key}"
        if action == "reload":
            page.reload(wait_until="domcontentloaded", timeout=to_ms)
            return "页面已刷新"
        if action == "expect_text":
            sel, expected = str(value[0]), str(value[1])
            actual = self._wait_ui(lambda: page.locator(sel).first.inner_text(timeout=350),
                                   lambda t: expected in t, timeout,
                                   f"断言失败：{sel} 的文本未包含「{expected}」")
            return f"文本匹配，实际「{str(actual).strip()[:40]}」"
        if action == "expect_visible":
            sel = str(value)
            try:
                page.locator(sel).first.wait_for(state="visible", timeout=to_ms)
            except Exception as exc:  # noqa: BLE001
                raise AssertionError(f"断言失败：{sel} 在 {timeout:g}s 内不可见") from exc
            return f"{sel} 可见"
        if action == "expect_hidden":
            sel = str(value)
            try:
                page.locator(sel).first.wait_for(state="hidden", timeout=to_ms)
            except Exception as exc:  # noqa: BLE001
                raise AssertionError(f"断言失败：{sel} 在 {timeout:g}s 内仍然可见") from exc
            return f"{sel} 已隐藏"
        if action == "expect_disabled":
            sel = str(value)
            self._wait_ui(lambda: (page.locator(sel).count() > 0) and page.locator(sel).first.is_disabled(),
                          bool, timeout, f"断言失败：{sel} 未处于禁用状态")
            return f"{sel} 已禁用"
        if action == "expect_enabled":
            sel = str(value)
            self._wait_ui(lambda: page.locator(sel).first.is_enabled(), bool, timeout,
                          f"断言失败：{sel} 未处于可用状态")
            return f"{sel} 可用"
        if action == "expect_value":
            sel, expected = str(value[0]), str(value[1])
            actual = self._wait_ui(lambda: page.input_value(sel, timeout=350),
                                   lambda v: v == expected, timeout,
                                   f"断言失败：{sel} 的值不等于「{expected}」")
            return f"输入值匹配「{actual}」"
        if action == "expect_url":
            expected = str(value)
            actual = self._wait_ui(lambda: page.url, lambda u: expected in u, timeout,
                                   f"断言失败：当前 URL 不包含「{expected}」")
            return f"URL 匹配 {actual}"
        if action == "expect_title":
            expected = str(value)
            actual = self._wait_ui(lambda: page.title(), lambda t: expected in t, timeout,
                                   f"断言失败：页面标题不包含「{expected}」")
            return f"标题匹配「{actual}」"
        if action == "wait":
            page.wait_for_timeout(max(0.0, float(value)) * 1000)
            return f"等待 {value}s"
        if action == "screenshot":
            return f"截图检查点：{value}"
        raise ValueError(f"不支持的 UI 动作：{action}")

    def _wait_ui(self, fn, ok, timeout: float, fail_prefix: str):
        deadline = time.time() + timeout
        last, last_err = None, None
        while True:
            try:
                last = fn()
                if ok(last):
                    return last
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                last = None
            if time.time() >= deadline:
                if last is not None:
                    detail = f"实际值「{str(last).strip()[:100]}」"
                elif last_err is not None:
                    detail = f"异常：{' '.join(str(last_err).split())[:140]}"
                else:
                    detail = "无返回值"
                raise AssertionError(f"{fail_prefix}（超时 {timeout:g}s，{detail}）")
            time.sleep(0.1)

    def _resolve_url(self, base_url: str, path: str) -> str:
        if path.startswith(("http://", "https://", "file://")):
            return path
        return base_url.rstrip("/") + "/" + path.lstrip("/")

    def _mark_selector(self, page, selector: str):
        """失败时尝试给定位元素加红框，方便在报告截图里一眼看到问题位置。"""
        for s in [selector] + ([selector.split(" ")[0]] if " " in selector else []):
            try:
                page.locator(s.strip()).first.evaluate(
                    "el => { el.style.outline = '3px solid #ef4444'; el.style.outlineOffset = '2px'; }"
                )
                return
            except Exception:  # noqa: BLE001
                continue

    def _shot(self, page, case_no: int, step_no: int) -> str:
        filename = f"c{case_no}_s{step_no:02d}.jpg"
        try:
            page.screenshot(path=os.path.join(self.assets_dir, filename), type="jpeg", quality=80)
            return f"assets/{filename}"
        except Exception:  # noqa: BLE001
            return ""

    # ==================================================================================
    # 接口用例
    # ==================================================================================
    def _run_api_case(self, case: dict, case_no: int, base_url: str, db_dsn: str = "") -> CaseResult:
        steps_src = case["steps"]
        cr = CaseResult(name=case["name"], type="api", file=case.get("_path", ""), description=case.get("description", ""),
                        tags=list(case.get("tags") or []), started_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self._emit(type="case_start", case={"name": case["name"], "type": "api", "steps": len(steps_src), "description": case.get("description", "")}, case_no=case_no)
        self.log(f"[用例 {case_no}] {case['name']}（接口 · {len(steps_src)} 步）", "step")
        t_case = time.time()
        variables: dict = {}
        failed_at: int | None = None
        stopped = False
        session = requests.Session()
        session.headers.update({"User-Agent": "SoftAutoTest/1.0"})

        for i, step in enumerate(steps_src, 1):
            is_db = isinstance(step.get("db"), dict)
            if is_db:
                sql_raw = " ".join(str(step["db"].get("sql", "")).split())
                action = "SQL"
                target = sql_raw[:120]
                desc = str(step.get("name") or f"SQL 校验：{sql_raw[:64]}")
            else:
                req_spec = step.get("request", {})
                method = str(req_spec.get("method", "GET")).upper()
                raw_url = str(req_spec.get("url", ""))
                action = "API"
                target = f"{method} {raw_url}"
                desc = str(step.get("name") or f"{method} {raw_url}")
            timeout = float(step.get("timeout", self.api_timeout))
            if failed_at is not None or stopped:
                sr = StepResult(index=i, name=desc, action=action, target=target, status="SKIP",
                                message="前置步骤失败，未执行" if failed_at is not None else "用户已停止测试")
                cr.steps.append(sr)
                self._emit(type="step_end", step=asdict(sr), case_no=case_no)
                continue
            if self._is_stopped():
                stopped = True
                cr.status = "ABORTED"
                sr = StepResult(index=i, name=desc, action=action, target=target, status="SKIP", message="用户已停止测试")
                cr.steps.append(sr)
                self._emit(type="step_end", step=asdict(sr), case_no=case_no)
                continue
            t0 = time.time()
            sr = StepResult(index=i, name=desc, action=action)
            self._emit(type="step_start", case_no=case_no, index=i, desc=desc, action=action)
            try:
                if is_db:
                    self._exec_db_step(step, db_dsn, variables, timeout, sr)
                else:
                    self._exec_api_step(step, base_url, variables, session, timeout, sr)
                sr.status = "PASS"
            except StopTest:
                sr.status = "SKIP"
                sr.message = "用户已停止测试"
                stopped = True
                cr.status = "ABORTED"
            except Exception as exc:  # noqa: BLE001
                sr.status = "FAIL"
                sr.message = " ".join(str(exc).split())[:480] or type(exc).__name__
                cr.status = "FAIL"
                cr.error = sr.message
                failed_at = i
            sr.duration_ms = int((time.time() - t0) * 1000)
            cr.steps.append(sr)
            if sr.status == "PASS":
                self.log(f"  ✓ {i:02d} {desc}  ·  {sr.message}  ({sr.duration_ms} ms)", "ok")
            elif sr.status == "FAIL":
                self.log(f"  ✗ {i:02d} {desc}  ·  {sr.message}  ({sr.duration_ms} ms)", "err")
            else:
                self.log(f"  - {i:02d} {desc}  ·  {sr.message}", "warn")
            self._emit(type="step_end", step=asdict(sr), case_no=case_no)
        cr.duration_ms = int((time.time() - t_case) * 1000)
        if cr.status == "PASS":
            self.log(f"  用例通过：{cr.name}，耗时 {cr.duration_ms} ms", "ok")
        elif cr.status == "FAIL":
            self.log(f"  用例失败：{cr.name}，失败原因：{cr.error}", "err")
        else:
            self.log(f"  用例已停止：{cr.name}", "warn")
        return cr

    def _exec_api_step(self, step: dict, base_url: str, variables: dict, session: requests.Session, timeout: float, sr: StepResult):
        spec = render_vars(step["request"], variables)
        method = str(spec.get("method", "GET")).upper()
        url = self._resolve_url(base_url, str(spec["url"]))
        headers = {str(k): str(v) for k, v in (spec.get("headers") or {}).items()}
        params = spec.get("params") or None
        body = spec.get("json")
        data = spec.get("data")
        shown_body = mask_payload(body) if body is not None else data
        sr.target = f"{method} {url}"
        sr.request = {"method": method, "url": url, "headers": mask_headers(headers), "params": params, "body": shown_body}
        t0 = time.time()
        try:
            resp = session.request(method, url, headers=headers, params=params, json=body, data=data, timeout=timeout)
        except requests.RequestException as exc:
            sr.request["url"] = url
            raise AssertionError(f"请求发送失败：{exc}") from exc
        elapsed = int((time.time() - t0) * 1000)
        parsed = None
        try:
            parsed = resp.json()
        except ValueError:
            parsed = None
        sr.response = {
            "status": resp.status_code,
            "json": parsed,
            "text": "" if parsed is not None else resp.text[:2000],
            "elapsed_ms": elapsed,
        }
        checks = []
        # 状态码断言
        if "assert_status" in step:
            expected_status = step["assert_status"]
            allowed = expected_status if isinstance(expected_status, list) else [expected_status]
            allowed = [int(s) for s in allowed]
            if resp.status_code not in allowed:
                raise AssertionError(f"状态码断言失败：期望 {allowed}，实际 {resp.status_code}（响应：{resp.text[:140]}）")
            checks.append(f"状态码 {resp.status_code}")
        elif resp.status_code >= 400:
            raise AssertionError(f"请求返回异常状态码 {resp.status_code}（响应：{resp.text[:140]}）")
        # JSON 断言
        if "assert_json" in step:
            expects = render_vars(step["assert_json"] or {}, variables)
            if not isinstance(expects, dict):
                raise AssertionError("assert_json 必须为「JSON 路径: 期望值」映射")
            if parsed is None:
                raise AssertionError("响应不是合法 JSON，无法执行 assert_json 断言")
            for path, expected in expects.items():
                actual = json_path(parsed, str(path))
                if not values_equal(expected, actual):
                    raise AssertionError(f"JSON 断言失败：{path} 期望 {expected!r}，实际 {actual!r}")
                checks.append(str(path))
        # 保存变量
        saved = []
        for var, path in (step.get("save") or {}).items():
            if parsed is None:
                raise AssertionError(f"响应不是合法 JSON，无法保存变量 {var}")
            value = json_path(parsed, str(path))
            variables[str(var)] = value
            saved.append(str(var))
        msg = f"HTTP {resp.status_code}"
        if checks:
            msg += f" · 断言通过 {len(checks)} 项"
        if saved:
            msg += f" · 保存变量 {', '.join(saved)}"
        sr.message = msg

    def _exec_db_step(self, step: dict, db_dsn: str, variables: dict, timeout: float, sr: StepResult):
        """执行数据库步骤：db.sql 查询/变更 + assert_row / assert_rows / assert_rowcount 断言 + save 提取。"""
        spec = step.get("db") or {}
        sql = render_vars(str(spec.get("sql") or "").strip(), variables)
        if not sql:
            raise AssertionError("db 步骤缺少 sql")
        params = render_vars(spec.get("params") or [], variables)
        if params is None:
            params = []
        if not isinstance(params, (list, tuple)):
            params = [params]
        params = list(params)
        dsn = render_vars(str(spec.get("dsn") or db_dsn or "").strip(), variables)
        sr.target = " ".join(sql.split())[:160]
        sr.request = {"sql": sql, "params": params, "database": mask_dsn(dsn)}
        t0 = time.time()
        try:
            conn, _dialect = connect_db(dsn)
        except Exception as exc:  # noqa: BLE001
            raise AssertionError(str(exc)) from exc
        try:
            cur = conn.cursor()
            try:
                cur.execute(sql, params)
            except Exception as exc:  # noqa: BLE001
                raise AssertionError(f"SQL 执行失败：{exc}") from exc
            columns: list[str] = []
            rows: list[dict] = []
            if cur.description:
                columns = [d[0] for d in cur.description]
                for r in cur.fetchall():
                    if isinstance(r, dict):
                        rows.append({k: r.get(k) for k in (columns or list(r.keys()))})
                    else:
                        rows.append({columns[i]: r[i] for i in range(len(columns))})
                rowcount = len(rows)
            else:
                rowcount = cur.rowcount if cur.rowcount is not None else 0
            elapsed = int((time.time() - t0) * 1000)
            sr.response = {"columns": columns, "rows": rows[:100], "rowcount": rowcount,
                           "elapsed_ms": elapsed, "truncated": len(rows) > 100}
            checks: list[str] = []

            def check_row(actual_row: dict, expected: dict, label: str):
                for col, expected_val in expected.items():
                    if col not in actual_row:
                        raise AssertionError(f"{label}断言：结果中不存在列「{col}」（实际列：{columns or list(actual_row.keys())}）")
                    actual_val = actual_row[col]
                    if not values_equal(expected_val, actual_val):
                        raise AssertionError(f"{label}断言：{col} 期望 {expected_val!r}，实际 {actual_val!r}")
                checks.append(label)

            if "assert_rowcount" in step:
                expected_n = int(render_vars(step["assert_rowcount"], variables))
                if rowcount != expected_n:
                    raise AssertionError(f"行数断言失败：期望 {expected_n}，实际 {rowcount}")
                checks.append(f"行数 {rowcount}")
            if "assert_row" in step:
                expected = render_vars(step["assert_row"] or {}, variables)
                if not isinstance(expected, dict):
                    raise AssertionError("assert_row 必须为「列名: 期望值」映射")
                if not rows:
                    raise AssertionError("首行断言失败：查询无结果")
                check_row(rows[0], expected, "首行")
            if "assert_rows" in step:
                expected_rows = render_vars(step["assert_rows"] or [], variables)
                if not isinstance(expected_rows, list):
                    raise AssertionError("assert_rows 必须为「行字典」列表")
                if len(rows) != len(expected_rows):
                    raise AssertionError(f"结果行数不符：期望 {len(expected_rows)} 行，实际 {len(rows)} 行")
                for idx, (actual_row, expected) in enumerate(zip(rows, expected_rows), 1):
                    if not isinstance(expected, dict):
                        raise AssertionError("assert_rows 的每一项必须为「列名: 期望值」映射")
                    check_row(actual_row, expected, f"第 {idx} 行")
            saved: list[str] = []
            for var, col in (step.get("save") or {}).items():
                if not rows:
                    raise AssertionError(f"查询无结果，无法保存变量 {var}")
                if col not in rows[0]:
                    raise AssertionError(f"结果中不存在列「{col}」，无法保存变量 {var}")
                variables[str(var)] = rows[0][col]
                saved.append(str(var))
            parts = [f"影响 {rowcount} 行"] if not columns else [f"返回 {len(rows)} 行"]
            if checks:
                parts.append(f"断言通过 {len(checks)} 项")
            if saved:
                parts.append(f"保存变量 {', '.join(saved)}")
            sr.message = "，".join(parts)
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
