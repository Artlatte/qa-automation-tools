# -*- coding: utf-8 -*-
"""稳定性测试（Monkey / 随机事件）：状态覆盖统计 + 崩溃 / ANR 检测 + HTML 报告。

两种模式共用同一结果模型：
  * 演示设备：带偏向的随机事件（当前界面热区 72% + 全屏随机 + 返回键），可确定性地复现，
              统计登录页、引导、主城、背包、详情、商城、确认弹窗等状态覆盖与触达次数。
  * ADB 真机：调用 `adb shell monkey -p <pkg> ...` 注入随机事件，并在执行前后采集 logcat，
              检测 FATAL EXCEPTION / ANR in 等稳定性问题。
"""
from __future__ import annotations

import json
import os
import random
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime

import cv2

from common.report_common import esc, html_page
from .device import DeviceError

STATE_ORDER = ["login", "guide", "lobby", "backpack", "item_detail", "use_confirm", "shop", "buy_confirm"]
STATE_LABELS = {
    "login": "登录页",
    "guide": "新手引导",
    "lobby": "主城大厅",
    "backpack": "背包",
    "item_detail": "道具详情",
    "use_confirm": "使用确认弹窗",
    "shop": "商城",
    "buy_confirm": "购买确认弹窗",
}


@dataclass
class StabilityResult:
    mode: str = "demo"
    device: str = ""
    package: str = ""
    seed: int = 42
    events_planned: int = 0
    events_sent: int = 0
    duration_ms: int = 0
    crashed: bool = False
    anr: bool = False
    stopped: bool = False
    crash_logs: list = field(default_factory=list)
    states_visited: list = field(default_factory=list)
    state_hits: dict = field(default_factory=dict)
    state_screenshots: dict = field(default_factory=dict)
    screenshots: list = field(default_factory=list)
    monkey_output: str = ""
    started_at: str = ""
    status: str = "PASS"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["coverage"] = f"{len(self.states_visited)}/{len(STATE_ORDER)}" if self.mode == "demo" else "—"
        return d


def _emit(cb, ev: dict):
    if cb:
        try:
            cb(ev)
        except Exception:  # noqa: BLE001
            pass


def _save_jpg(screen, path: str) -> bool:
    try:
        ok, buf = cv2.imencode(".jpg", screen, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if ok:
            buf.tofile(path)
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def run_demo_stability(device, events: int = 300, seed: int = 42, report_dir: str | None = None,
                       on_event=None, stop_event=None) -> StabilityResult:
    started = datetime.now()
    t0 = time.time()
    rng = random.Random(seed)
    result = StabilityResult(mode="demo", device=device.name, package="com.demo.starlight", seed=seed,
                             events_planned=events, started_at=started.strftime("%Y-%m-%d %H:%M:%S"))
    assets_dir = os.path.join(report_dir, "assets") if report_dir else None
    if assets_dir:
        os.makedirs(assets_dir, exist_ok=True)
    device.reset()
    executed = 0
    _emit(on_event, {"type": "stab_progress", "done": 0, "total": events, "states": 0})
    while executed < events:
        if stop_event is not None and stop_event.is_set():
            result.stopped = True
            break
        state = device.state
        if state not in result.state_hits:
            result.states_visited.append(state)
            result.state_hits[state] = 0
            if assets_dir:
                rel = f"assets/state_{state}.jpg"
                if _save_jpg(device.screenshot(), os.path.join(report_dir, rel)):
                    result.state_screenshots[state] = rel
        result.state_hits[state] += 1
        try:
            if rng.random() < 0.12:
                device.keyevent(4)
            else:
                rects = list(device.layout.get(state, {}).values())
                if rects and rng.random() < 0.72:
                    rx, ry, rw, rh = rng.choice(rects)
                    x = rng.randint(rx + 4, rx + rw - 5)
                    y = rng.randint(ry + 4, ry + rh - 5)
                else:
                    x = rng.randint(2, device.width - 3)
                    y = rng.randint(2, device.height - 3)
                device.tap(x, y)
            screen = device.screenshot()
            if screen is None or getattr(screen, "size", 0) == 0:
                raise RuntimeError("设备返回空截图（无响应）")
        except Exception as exc:  # noqa: BLE001
            result.crashed = True
            result.crash_logs.append(f"事件 #{executed + 1} 执行异常：{type(exc).__name__}: {exc}")
            break
        executed += 1
        if executed % 10 == 0 or executed == events:
            _emit(on_event, {"type": "stab_progress", "done": executed, "total": events, "states": len(result.state_hits)})
    result.events_sent = executed
    result.states_visited = [s for s in STATE_ORDER if s in result.state_hits] + [s for s in result.state_hits if s not in STATE_ORDER]
    result.duration_ms = int((time.time() - t0) * 1000)
    result.status = "PASS" if not (result.crashed or result.anr) else "FAIL"
    return result


def run_adb_stability(device, package: str, events: int = 300, seed: int = 42, throttle_ms: int = 200,
                      report_dir: str | None = None, on_event=None, stop_event=None) -> StabilityResult:
    if not package:
        raise ValueError("ADB 稳定性测试需要在运行配置中填写游戏包名")
    started = datetime.now()
    t0 = time.time()
    result = StabilityResult(mode="adb", device=device.name, package=package, seed=seed,
                             events_planned=events, started_at=started.strftime("%Y-%m-%d %H:%M:%S"))
    assets_dir = os.path.join(report_dir, "assets") if report_dir else None
    if assets_dir:
        os.makedirs(assets_dir, exist_ok=True)
    _emit(on_event, {"type": "stab_progress", "done": 0, "total": events, "states": 0})
    try:
        device.shell("logcat -c", timeout=8)
    except DeviceError:
        pass
    cmd = (
        f"monkey -p {package} --throttle {int(throttle_ms)} --pct-touch 45 --pct-motion 20 "
        f"--pct-nav 10 --pct-majornav 10 --pct-appswitch 5 --pct-anyevent 10 "
        f"-s {int(seed)} --monitor-native-crashes {int(events)}"
    )
    out = ""
    try:
        out = device.shell(cmd, timeout=max(60.0, events * throttle_ms / 1000.0 + 90.0))
    except DeviceError as exc:
        out = str(exc)
    result.monkey_output = out[-4000:]
    m = re.search(r"Events injected:\s*(\d+)", out)
    result.events_sent = int(m.group(1)) if m else (events if "Monkey finished" in out else 0)
    # 采集 logcat 并抽取崩溃 / ANR 上下文
    log_text = ""
    try:
        log_text = device.shell("logcat -d -v brief", timeout=25)
    except DeviceError as exc:
        log_text = ""
        result.crash_logs.append(f"logcat 采集失败：{exc}")
    lines = log_text.splitlines()
    picked: list[str] = []
    for i, ln in enumerate(lines):
        if "FATAL EXCEPTION" in ln or "ANR in " in ln:
            picked.extend(lines[max(0, i - 1):min(len(lines), i + 16)])
    seen = set()
    crash_logs = []
    for ln in picked:
        ln = ln.rstrip()
        if ln and ln not in seen:
            seen.add(ln)
            crash_logs.append(ln)
    result.crash_logs.extend(crash_logs[:60])
    upper_out = out.upper()
    result.crashed = any("FATAL EXCEPTION" in ln for ln in crash_logs) or "CRASH:" in upper_out or (
        "MONKEY ABORTED" in upper_out and "CRASH" in upper_out)
    result.anr = any("ANR IN " in ln for ln in crash_logs) or ("MONKEY ABORTED" in upper_out and "ANR" in upper_out)
    try:
        if assets_dir:
            rel = "assets/final_screen.jpg"
            if _save_jpg(device.screenshot(), os.path.join(report_dir, rel)):
                result.screenshots.append(rel)
    except Exception:  # noqa: BLE001
        pass
    result.duration_ms = int((time.time() - t0) * 1000)
    result.status = "PASS" if not (result.crashed or result.anr) else "FAIL"
    _emit(on_event, {"type": "stab_progress", "done": result.events_sent, "total": events,
                     "states": 0, "finished": True})
    return result


def run_stability(device, package: str | None = None, events: int = 300, seed: int = 42, throttle_ms: int = 200,
                  report_dir: str | None = None, on_event=None, stop_event=None) -> StabilityResult:
    if getattr(device, "mode", "demo") == "adb":
        return run_adb_stability(device, package or getattr(device, "package", "") or "", events, seed,
                                 throttle_ms, report_dir, on_event, stop_event)
    return run_demo_stability(device, events, seed, report_dir, on_event, stop_event)


# ======================================================================================
# 报告
# ======================================================================================
STAB_CSS = r"""
.verdict{display:flex;gap:14px;align-items:center;padding:18px 22px;border-radius:18px;margin-top:18px;border:1px solid var(--line);background:#fff}
.verdict .icon{width:44px;height:44px;border-radius:14px;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:800;flex:none}
.verdict h3{margin:0;font-size:17px}.verdict p{margin:2px 0 0;color:var(--muted);font-size:12.5px}
.verdict.ok .icon{background:#d1fae5;color:#047857}.verdict.warn .icon{background:#fef3c7;color:#b45309}.verdict.bad .icon{background:#fee2e2;color:#b91c1c}
.findings{margin-top:16px}
.finding{display:flex;gap:10px;align-items:flex-start;padding:11px 14px;border-radius:12px;background:#f8fafc;border:1px solid var(--line);margin-top:8px;font-size:13px}
.finding .dot{width:8px;height:8px;border-radius:50%;margin-top:6px;flex:none}
.finding.ok .dot{background:#10b981}.finding.warn .dot{background:#f59e0b}.finding.bad .dot{background:#ef4444}.finding.info .dot{background:#94a3b8}
.finding.warn{background:#fffbeb;border-color:#fde68a}.finding.bad{background:#fef2f2;border-color:#fecaca}
.cov-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.cov-card{background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden;box-shadow:0 10px 24px -22px rgba(15,23,42,.4)}
.cov-card.miss{opacity:.45;filter:grayscale(1)}
.cov-shot{aspect-ratio:9/16;background:#0b1026;overflow:hidden;position:relative}
.cov-shot img{width:100%;height:100%;object-fit:cover;object-position:top;display:block;cursor:zoom-in}
.cov-body{padding:10px 12px 12px}
.cov-name{font-weight:800;font-size:13.5px;display:flex;justify-content:space-between;align-items:center;gap:6px}
.cov-name em{font-style:normal;font-size:11.5px;color:#4f46e5;background:#eef2ff;border-radius:999px;padding:1px 8px;font-weight:700}
.cov-bar{height:5px;border-radius:99px;background:#eef2f7;margin-top:8px;overflow:hidden}
.cov-bar i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#6366f1,#22d3ee)}
pre.log{margin:0;background:#0b1220;color:#cbd5e1;border-radius:12px;padding:14px 16px;font-family:"Cascadia Code",Consolas,monospace;font-size:11.5px;line-height:1.6;overflow:auto;max-height:360px;white-space:pre-wrap;word-break:break-word}
.two{display:grid;grid-template-columns:1.2fr .8fr;gap:14px;align-items:start}
.shot-final{width:100%;border-radius:14px;border:1px solid var(--line);display:block;cursor:zoom-in;box-shadow:0 12px 26px -20px rgba(15,23,42,.5)}
@media (max-width:760px){.cov-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.two{grid-template-columns:1fr}}
"""


def build_stability_report(result: StabilityResult, report_dir: str | None = None) -> str:
    out_dir = report_dir or os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports", "stability_run")
    os.makedirs(out_dir, exist_ok=True)
    is_demo = result.mode == "demo"
    planned, sent = result.events_planned, result.events_sent
    findings: list[dict] = []
    if result.crashed or result.anr:
        problems = []
        if result.crashed:
            problems.append("崩溃（FATAL EXCEPTION）")
        if result.anr:
            problems.append("ANR")
        findings.append({"level": "bad", "text": f"稳定性异常：检测到 {' / '.join(problems)}，详见下方日志，建议提交缺陷并跟进修复。"})
    else:
        findings.append({"level": "ok", "text": f"随机事件执行 {sent} 次，未发现崩溃（FATAL EXCEPTION）与 ANR，应用保持可响应。"})
    coverage_ratio = 0.0
    if is_demo:
        n = len(result.states_visited)
        coverage_ratio = n / len(STATE_ORDER)
        if n >= len(STATE_ORDER):
            findings.append({"level": "ok", "text": f"状态覆盖 {n}/{len(STATE_ORDER)}：登录页、引导、主城、背包、道具详情、使用确认、商城、购买确认全部触达。"})
        else:
            missing = "、".join(STATE_LABELS.get(s, s) for s in STATE_ORDER if s not in result.states_visited)
            findings.append({"level": "warn", "text": f"状态覆盖 {n}/{len(STATE_ORDER)}，未触达：{missing}。可增加事件数、调整随机种子或补充定向路径。"})
    if result.stopped:
        findings.append({"level": "warn", "text": f"测试被手动停止：已执行 {sent}/{planned} 个事件。"})
    elif sent < planned and not (result.crashed or result.anr):
        findings.append({"level": "warn", "text": f"Monkey 提前结束：计划 {planned} 个事件，实际注入 {sent} 个，建议检查 logcat 或设备连接状态。"})

    level = "bad" if (result.crashed or result.anr) else ("warn" if (result.stopped or sent < planned or (is_demo and coverage_ratio < 1.0)) else "ok")
    verdict_map = {
        "ok": ("稳定性测试通过", "未发现崩溃 / ANR，关键界面覆盖完整。"),
        "warn": ("稳定性测试完成，存在关注项", "未发现崩溃 / ANR，但覆盖或事件执行存在缺口，建议复测确认。"),
        "bad": ("稳定性测试未通过", "检测到崩溃或 ANR，请结合日志定位并提交缺陷。"),
    }
    v_title, v_desc = verdict_map[level]
    icon = {"ok": "✓", "warn": "!", "bad": "✗"}[level]

    cards = [
        ("计划事件数", str(planned), "随机 Monkey 事件", ""),
        ("实际执行事件", str(sent), f"完成率 {sent / planned * 100 if planned else 0:.0f}%", "warn" if sent < planned else "ok"),
        ("状态覆盖" if is_demo else "崩溃 / ANR", f"{len(result.states_visited)}/{len(STATE_ORDER)}" if is_demo else ("有" if (result.crashed or result.anr) else "无"),
         "核心界面触达数" if is_demo else "logcat 关键字检测", ("bad" if (result.crashed or result.anr) else "ok") if not is_demo else ("ok" if coverage_ratio >= 1 else "warn")),
        ("耗时", f"{result.duration_ms / 1000:.1f}s", f"随机种子 {result.seed}", ""),
    ]
    cards_html = "".join(
        f'<div class="stat {cls}"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div><div class="d">{esc(d)}</div></div>'
        for k, v, d, cls in cards
    )
    findings_html = "".join(
        f'<div class="finding {f["level"]}"><span class="dot"></span><span>{esc(f["text"])}</span></div>' for f in findings
    )
    meta = [
        ("测试设备", result.device),
        ("运行模式", "内置模拟设备（带偏向随机事件）" if is_demo else "ADB 真机 / 模拟器（monkey + logcat）"),
        ("包名" if not is_demo else "演示应用", result.package),
        ("随机种子", str(result.seed)),
        ("开始时间", result.started_at),
    ]
    meta_html = "".join(f"<span><b>{esc(k)}</b> {esc(v)}</span>" for k, v in meta)

    if is_demo:
        max_hits = max(result.state_hits.values()) if result.state_hits else 1
        cov_cards = []
        for state in STATE_ORDER:
            hits = result.state_hits.get(state, 0)
            label = STATE_LABELS.get(state, state)
            if hits:
                shot = result.state_screenshots.get(state)
                img = (f'<img src="{esc(shot)}" data-zoom="{esc(shot)}" alt="{esc(label)}">' if shot else "")
                cov_cards.append(
                    f'<div class="cov-card"><div class="cov-shot">{img}</div><div class="cov-body">'
                    f'<div class="cov-name"><span>{esc(label)}</span><em>触达 {hits} 次</em></div>'
                    f'<div class="cov-bar"><i style="width:{hits / max_hits * 100:.1f}%"></i></div></div></div>'
                )
            else:
                cov_cards.append(
                    f'<div class="cov-card miss"><div class="cov-shot"></div><div class="cov-body">'
                    f'<div class="cov-name"><span>{esc(label)}</span><em>未触达</em></div>'
                    f'<div class="cov-bar"><i style="width:0%"></i></div></div></div>'
                )
        body_sections = f"""
<section class="card">
  <div class="card-h"><h2>状态覆盖</h2><span class="hint">演示设备为带偏向的随机事件：72% 命中当前界面热区 + 全屏随机点击 + 12% 返回键</span></div>
  <div class="card-b"><div class="cov-grid">{''.join(cov_cards)}</div></div>
</section>"""
        if result.crash_logs:
            crash_text = "\n".join(result.crash_logs)
            body_sections += f"""
<section class="card"><div class="card-h"><h2>异常信息</h2></div><div class="card-b"><pre class="log">{esc(crash_text)}</pre></div></section>"""
    else:
        log_text = "\n".join(result.crash_logs) if result.crash_logs else ("（logcat 中未匹配到 FATAL EXCEPTION / ANR in 关键字）")
        shot_html = ""
        if result.screenshots:
            s = result.screenshots[-1]
            shot_html = f'<div><h3 style="font-size:14px;margin:0 0 8px">执行结束画面</h3><img class="shot-final" src="{esc(s)}" data-zoom="{esc(s)}" alt="结束画面"></div>'
        body_sections = f"""
<section class="card">
  <div class="card-h"><h2>logcat 崩溃 / ANR 检测</h2><span class="hint">匹配 FATAL EXCEPTION 与 ANR in 关键字并截取上下文</span></div>
  <div class="card-b"><div class="two"><pre class="log">{esc(log_text)}</pre>{shot_html}</div></div>
</section>
<section class="card">
  <div class="card-h"><h2>Monkey 输出摘要</h2></div>
  <div class="card-b"><pre class="log">{esc(result.monkey_output or "（无输出）")}</pre></div>
</section>"""

    body = f"""
<div class="wrap">
  <header class="hero" style="background:radial-gradient(900px 340px at 88% -20%,rgba(255,255,255,.2),transparent 60%),linear-gradient(135deg,#0b1220 0%,#132a3f 46%,#0e7490 135%)">
    <div class="eyebrow">STABILITY / MONKEY TEST REPORT</div>
    <h1>稳定性测试报告 <span style="font-weight:500;opacity:.65;font-size:18px">· 随机事件 / Monkey</span></h1>
    <p class="sub">通过随机点击、滑动与返回键模拟真实玩家操作，统计界面覆盖与异常日志，发现崩溃（FATAL EXCEPTION）、ANR 与难以通过固定用例覆盖的边界问题。</p>
    <div class="meta">{meta_html}</div>
  </header>
  <section class="summary">{cards_html}</section>
  <div class="verdict {level}"><div class="icon">{icon}</div><div><h3>{esc(v_title)}</h3><p>{esc(v_desc)}</p></div></div>
  <div class="findings">{findings_html}</div>
  {body_sections}
  <div class="footer">由 GameAutoTest v1.1 稳定性模块生成 · {esc(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))}</div>
</div>"""
    html = html_page("稳定性测试报告 | GameAutoTest", body, accent="#0e7490", accent2="#22d3ee", extra_css=STAB_CSS)
    report_path = os.path.join(out_dir, "stability_report.html")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(out_dir, "stability_result.json"), "w", encoding="utf-8") as f:
        json.dump(result.to_dict(), f, ensure_ascii=False, indent=2)
    latest = os.path.join(os.path.dirname(out_dir), "latest_stability.html")
    rel = os.path.relpath(report_path, os.path.dirname(out_dir)).replace(os.sep, "/")
    with open(latest, "w", encoding="utf-8") as f:
        f.write(
            '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0; url={rel}"><title>最新稳定性报告</title></head>'
            f'<body style="font-family:sans-serif;padding:40px">正在打开最新稳定性报告… <a href="{rel}">点击查看</a></body></html>'
        )
    return report_path
