# -*- coding: utf-8 -*-
"""SoftAutoTest 接口压测模块：并发压测、吞吐/响应时间分位统计、HTML 报告与 CLI。

特点：
  * 纯 Python 线程 + requests.Session，每线程独立连接池；支持固定并发、固定时长、随时停止
  * 输出 QPS、成功率、平均 / P50 / P90 / P95 / P99 / 最大响应时间、逐秒时间线、状态码分布与错误样本
  * 可直接压测内置演示站点（`--demo`）或任意 HTTP 接口；结果输出 loadtest_report.html / loadtest_result.json
  * 定位：回归与提测前自助接口压测；更复杂的阶梯加压 / 分布式压测可对接 JMeter、Locust、k6
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Callable

import requests

from common.report_common import esc, html_page

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


@dataclass
class LoadTestResult:
    url: str = ""
    method: str = "GET"
    concurrency: int = 10
    planned_duration_s: float = 10.0
    actual_duration_s: float = 0.0
    timeout_s: float = 5.0
    total_requests: int = 0
    success_requests: int = 0
    failed_requests: int = 0
    error_rate: float = 0.0
    qps: float = 0.0
    avg_ms: float = 0.0
    min_ms: float = 0.0
    max_ms: float = 0.0
    p50_ms: float = 0.0
    p90_ms: float = 0.0
    p95_ms: float = 0.0
    p99_ms: float = 0.0
    status_counts: dict = field(default_factory=dict)
    timeline: list = field(default_factory=list)
    error_samples: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    level: str = "ok"
    status: str = "PASS"
    stopped: bool = False
    started_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = math.ceil(p / 100.0 * len(sorted_vals)) - 1
    return sorted_vals[max(0, min(len(sorted_vals) - 1, k))]


def run_loadtest(url: str, method: str = "GET", headers: dict | None = None,
                 params: dict | None = None, json_body=None, concurrency: int = 10,
                 duration: float = 10.0, timeout: float = 5.0, stop_event=None,
                 progress_cb: Callable[[dict], None] | None = None, progress_interval: float = 0.35,
                 started_at: str | None = None) -> LoadTestResult:
    """固定并发、固定时长的 HTTP 压测（阻塞直到完成或收到 stop_event）。"""
    concurrency = max(1, int(concurrency))
    duration = max(0.5, float(duration))
    result = LoadTestResult(url=url, method=method.upper(), concurrency=concurrency,
                            planned_duration_s=float(duration), timeout_s=float(timeout),
                            started_at=started_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    records: list[tuple[float, float, bool, int, str]] = []   # (elapsed, latency_ms, ok, status, error)
    errors: list[str] = []
    lock = threading.Lock()
    start_evt = threading.Event()
    t0 = [0.0]

    def worker():
        session = requests.Session()
        start_evt.wait()
        while True:
            if stop_event is not None and stop_event.is_set():
                break
            now = time.perf_counter()
            if now - t0[0] >= duration:
                break
            t_req = time.perf_counter()
            ok, status, err = False, 0, ""
            try:
                resp = session.request(method.upper(), url, headers=headers, params=params,
                                       json=json_body if json_body is not None else None, timeout=timeout)
                status = resp.status_code
                ok = 200 <= status < 400
                if not ok:
                    err = f"HTTP {status}：{resp.text[:120]}"
            except Exception as exc:  # noqa: BLE001
                err = f"{type(exc).__name__}: {str(exc)[:120]}"
            elapsed = time.perf_counter() - t0[0]
            lat_ms = (time.perf_counter() - t_req) * 1000.0
            with lock:
                records.append((elapsed, lat_ms, ok, status, err))
                if err and len(errors) < 200:
                    errors.append(err)
        session.close()

    threads = [threading.Thread(target=worker, name=f"load-{i}", daemon=True) for i in range(concurrency)]
    t0[0] = time.perf_counter()
    result.started_at = started_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for th in threads:
        th.start()
    start_evt.set()

    last_progress = 0.0
    while any(th.is_alive() for th in threads):
        time.sleep(0.08)
        now = time.perf_counter()
        if progress_cb and (now - last_progress) >= progress_interval:
            last_progress = now
            with lock:
                snap = list(records)
            total = len(snap)
            success = sum(1 for r in snap if r[2])
            failed = total - success
            elapsed = now - t0[0]
            avg_ms = (sum(r[1] for r in snap) / total) if total else 0.0
            try:
                progress_cb({"elapsed": elapsed, "total": total, "success": success, "failed": failed,
                             "qps": total / max(elapsed, 1e-6), "avg_ms": avg_ms})
            except Exception:  # noqa: BLE001
                pass
    for th in threads:
        th.join(timeout=timeout + 3)
    actual = time.perf_counter() - t0[0]
    with lock:
        snap = list(records)
        errs = list(errors)
    result.stopped = bool(stop_event is not None and stop_event.is_set())
    result.total_requests = len(snap)
    result.actual_duration_s = round(max(actual, 1e-6), 2)
    if not snap:
        result.level = "bad"
        result.status = "FAIL"
        result.findings = [{"level": "bad", "text": "未发送任何请求，请检查目标地址、网络与超时设置。"}]
        return result

    latencies = sorted(r[1] for r in snap)
    success_records = [r for r in snap if r[2]]
    result.success_requests = len(success_records)
    result.failed_requests = len(snap) - len(success_records)
    result.error_rate = round(result.failed_requests / len(snap) * 100, 2)
    result.qps = round(len(snap) / max(result.actual_duration_s, 1e-6), 1)
    result.avg_ms = round(sum(latencies) / len(latencies), 1)
    result.min_ms = round(latencies[0], 1)
    result.max_ms = round(latencies[-1], 1)
    result.p50_ms = round(_percentile(latencies, 50), 1)
    result.p90_ms = round(_percentile(latencies, 90), 1)
    result.p95_ms = round(_percentile(latencies, 95), 1)
    result.p99_ms = round(_percentile(latencies, 99), 1)
    counts: dict[str, int] = {}
    for r in snap:
        key = str(r[3]) if r[3] else "ERR"
        counts[key] = counts.get(key, 0) + 1
    result.status_counts = counts
    # 错误样本：按错误信息去重
    seen = set()
    for e in errs:
        if e not in seen:
            seen.add(e)
            result.error_samples.append(e)
        if len(result.error_samples) >= 8:
            break

    # 逐秒时间线
    buckets = max(1, int(math.floor(result.actual_duration_s)))
    tl = [{"sec": i, "total": 0, "success": 0, "failed": 0, "avg_ms": 0.0, "lat_sum": 0.0} for i in range(buckets)]
    for elapsed, lat, ok, _status, _err in snap:
        idx = min(buckets - 1, max(0, int(elapsed)))
        b = tl[idx]
        b["total"] += 1
        b["success" if ok else "failed"] += 1
        b["lat_sum"] += lat
    for b in tl:
        avg = b["lat_sum"] / b["total"] if b["total"] else 0.0
        b["avg_ms"] = round(avg, 1)
        del b["lat_sum"]
    result.timeline = tl

    # 结论与发现
    findings: list[dict] = []
    if result.failed_requests == 0:
        findings.append({"level": "ok", "text": f"全部 {result.total_requests} 个请求成功（2xx/3xx），无错误。"})
    elif result.error_rate <= 5:
        findings.append({"level": "warn", "text": f"存在 {result.failed_requests} 个失败请求，错误率 {result.error_rate}%（≤5% 容忍阈值），请查看错误样本。"})
    else:
        findings.append({"level": "bad", "text": f"错误率 {result.error_rate}% 超过 5% 阈值（失败 {result.failed_requests} / {result.total_requests}），建议排查服务端与超时配置。"})
    if result.p95_ms > 2000:
        findings.append({"level": "bad", "text": f"P95 响应时间 {result.p95_ms} ms 超过 2000 ms，接口响应明显偏慢。"})
    elif result.p95_ms > 800:
        findings.append({"level": "warn", "text": f"P95 响应时间 {result.p95_ms} ms 偏高（>800 ms），建议关注慢请求与服务端瓶颈。"})
    else:
        findings.append({"level": "ok", "text": f"响应时间表现良好：平均 {result.avg_ms} ms，P95 {result.p95_ms} ms，P99 {result.p99_ms} ms。"})
    findings.append({"level": "info", "text": f"并发 {concurrency}，实际持续 {result.actual_duration_s}s，平均吞吐 {result.qps} req/s；耗时最长请求 {result.max_ms} ms。"})
    result.findings = findings
    if any(f["level"] == "bad" for f in findings):
        result.level = "bad"
    elif any(f["level"] == "warn" for f in findings):
        result.level = "warn"
    else:
        result.level = "ok"
    # 退出码语义：有请求完成且错误率 ≤5% 即视为可用；bad 级别（错误率>5% 或 0 请求）失败
    result.status = "FAIL" if (result.total_requests == 0 or result.error_rate > 5) else "PASS"
    return result


# ======================================================================================
# 报告
# ======================================================================================
LOAD_CSS = r"""
.verdict{display:flex;gap:14px;align-items:center;padding:18px 22px;border-radius:18px;margin-top:18px;border:1px solid var(--line);background:#fff}
.verdict .icon{width:44px;height:44px;border-radius:14px;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:800;flex:none}
.verdict h3{margin:0;font-size:17px}.verdict p{margin:2px 0 0;color:var(--muted);font-size:12.5px}
.verdict.ok .icon{background:#d1fae5;color:#047857}.verdict.warn .icon{background:#fef3c7;color:#b45309}.verdict.bad .icon{background:#fee2e2;color:#b91c1c}
.findings{margin-top:16px}
.finding{display:flex;gap:10px;align-items:flex-start;padding:11px 14px;border-radius:12px;background:#f8fafc;border:1px solid var(--line);margin-top:8px;font-size:13px}
.finding .dot{width:8px;height:8px;border-radius:50%;margin-top:6px;flex:none}
.finding.ok .dot{background:#10b981}.finding.warn .dot{background:#f59e0b}.finding.bad .dot{background:#ef4444}.finding.info .dot{background:#94a3b8}
.finding.warn{background:#fffbeb;border-color:#fde68a}.finding.bad{background:#fef2f2;border-color:#fecaca}
.charts{display:grid;grid-template-columns:1.25fr .75fr;gap:14px;margin-top:18px}
.chart{background:#fff;border:1px solid var(--line);border-radius:16px;padding:14px 16px 10px;box-shadow:0 10px 24px -24px rgba(15,23,42,.35)}
.chart-t{display:flex;justify-content:space-between;align-items:center;font-weight:700;font-size:13.5px;margin-bottom:4px}
.chart-t em{font-style:normal;color:var(--subtle);font-weight:500;font-size:11.5px}
.svg-chart{width:100%;height:auto;display:block}
.svg-chart .ax{font-size:11px;fill:#94a3b8}
.lat-list{display:flex;flex-direction:column;gap:9px;margin-top:8px}
.lat-row{display:grid;grid-template-columns:46px 1fr 74px;gap:8px;align-items:center;font-size:12px}
.lat-row .k{color:var(--muted);font-weight:600}
.lat-row .track{height:12px;background:#eef2f7;border-radius:99px;overflow:hidden}
.lat-row .track i{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#6366f1,#22d3ee)}
.lat-row.mx .track i{background:linear-gradient(90deg,#f59e0b,#ef4444)}
.lat-row .v{text-align:right;font-weight:700;font-variant-numeric:tabular-nums;color:var(--ink)}
table.lt{width:100%;border-collapse:collapse;font-size:12.5px}
table.lt th{text-align:right;font-weight:600;color:var(--muted);padding:8px 12px;border-bottom:1px solid var(--line);font-size:11.5px}
table.lt td{text-align:right;padding:6px 12px;border-bottom:1px solid #f1f5f9;font-variant-numeric:tabular-nums}
table.lt th:first-child,table.lt td:first-child{text-align:left}
pre.err{margin:0;background:#0b1220;color:#cbd5e1;border-radius:12px;padding:12px 14px;font-family:"Cascadia Code",Consolas,monospace;font-size:11.5px;line-height:1.65;white-space:pre-wrap;word-break:break-word}
@media (max-width:760px){.charts{grid-template-columns:1fr}}
"""


def _throughput_svg(timeline: list[dict]) -> str:
    if not timeline:
        return '<div class="chart-empty">无时间线数据</div>'
    W, H = 1000, 240
    L, R, T, B = 50, 16, 18, 32
    pw, ph = W - L - R, H - T - B
    max_total = max(1, max(b["total"] for b in timeline))
    top = max(4, int(math.ceil(max_total / 4.0) * 4)) if max_total > 4 else 4
    n = len(timeline)
    slot = pw / n
    bar_w = max(3.0, slot * 0.62)
    parts = [f'<svg viewBox="0 0 {W} {H}" class="svg-chart" role="img" aria-label="每秒吞吐量">']
    for i in range(5):
        val = top * i / 4
        y = T + (1 - val / top) * ph
        parts.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="#e8edf5" stroke-width="1"/>')
        parts.append(f'<text x="{L - 8}" y="{y + 4:.1f}" text-anchor="end" class="ax">{val:.0f}</text>')
    step_label = max(1, math.ceil(n / 8))
    for idx, b in enumerate(timeline):
        x = L + idx * slot + (slot - bar_w) / 2
        total_h = b["total"] / top * ph
        fail_h = b["failed"] / top * ph
        succ_h = total_h - fail_h
        if total_h <= 0:
            continue
        base_y = T + ph
        if succ_h > 0:
            parts.append(f'<rect x="{x:.1f}" y="{base_y - succ_h:.1f}" width="{bar_w:.1f}" height="{succ_h:.1f}" rx="3" fill="#6366f1"/>')
        if fail_h > 0:
            parts.append(f'<rect x="{x:.1f}" y="{base_y - total_h:.1f}" width="{bar_w:.1f}" height="{fail_h:.1f}" rx="3" fill="#ef4444"/>')
        if idx % step_label == 0 or idx == n - 1:
            parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{H - 10}" text-anchor="middle" class="ax">{b["sec"]}s</text>')
    parts.append(f'<rect x="{W - 232}" y="{T - 10}" width="10" height="10" rx="2" fill="#6366f1"/><text x="{W - 216}" y="{T - 1}" class="ax">成功请求</text>')
    parts.append(f'<rect x="{W - 136}" y="{T - 10}" width="10" height="10" rx="2" fill="#ef4444"/><text x="{W - 120}" y="{T - 1}" class="ax">失败请求</text>')
    parts.append("</svg>")
    return "".join(parts)


def _latency_bars(result: LoadTestResult) -> str:
    mx = max(1.0, result.max_ms)
    rows = [("P50", result.p50_ms, ""), ("P90", result.p90_ms, ""), ("P95", result.p95_ms, ""),
            ("P99", result.p99_ms, ""), ("Max", result.max_ms, "mx")]
    html = []
    for label, val, cls in rows:
        pct = min(100.0, val / mx * 100)
        html.append(
            f'<div class="lat-row {cls}"><span class="k">{label}</span>'
            f'<div class="track"><i style="width:{max(1.5, pct):.1f}%"></i></div>'
            f'<span class="v">{val:.1f} ms</span></div>'
        )
    return "".join(html)


def build_loadtest_report(result: LoadTestResult, out_dir: str | None = None) -> str:
    out_dir = out_dir or os.path.join(BASE_DIR, "reports", datetime.now().strftime("loadtest_%Y%m%d_%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)
    success_rate = 100.0 - result.error_rate if result.total_requests else 0.0
    cards = [
        ("总请求数", str(result.total_requests), f"并发 {result.concurrency} · 持续 {result.actual_duration_s}s", ""),
        ("成功率", f"{success_rate:.2f}%", f"成功 {result.success_requests} / 失败 {result.failed_requests}", "ok" if result.failed_requests == 0 else "bad" if result.error_rate > 5 else "warn"),
        ("平均 QPS", f"{result.qps}", "请求 / 秒", ""),
        ("平均响应", f"{result.avg_ms} ms", f"最小 {result.min_ms} / 最大 {result.max_ms} ms", ""),
        ("P95 响应", f"{result.p95_ms} ms", "95% 请求不超过该值", "warn" if result.p95_ms > 800 else "ok"),
        ("P99 响应", f"{result.p99_ms} ms", "长尾延迟", "warn" if result.p99_ms > 1500 else ""),
        ("错误率", f"{result.error_rate}%", "阈值 ≤ 5%", "bad" if result.error_rate > 5 else ("warn" if result.error_rate > 0 else "ok")),
    ]
    cards_html = "".join(
        f'<div class="stat {cls}"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div><div class="d">{esc(d)}</div></div>'
        for k, v, d, cls in cards
    )
    findings_html = "".join(
        f'<div class="finding {f["level"]}"><span class="dot"></span><span>{esc(f["text"])}</span></div>'
        for f in result.findings
    )
    icon = {"ok": "✓", "warn": "!", "bad": "✗"}.get(result.level, "✓")
    verdict_title = {"ok": "压测结果良好", "warn": "压测完成，存在关注项", "bad": "压测结果异常"}.get(result.level, "压测完成")
    verdict_desc = {
        "ok": "接口在本次并发与时长下保持稳定，无错误且延迟处于合理区间。",
        "warn": "接口可用，但存在失败请求或延迟偏高，建议结合错误样本与服务端监控进一步分析。",
        "bad": "错误率超过阈值或请求全部失败，建议排查服务端承载能力、连接池与超时配置。",
    }.get(result.level, "")
    tl_rows = []
    for b in result.timeline:
        tl_rows.append(
            f'<tr><td>{b["sec"]}s</td><td>{b["total"]}</td><td>{b["success"]}</td><td>{b["failed"]}</td>'
            f'<td>{b["avg_ms"]:.1f}</td><td>{b["total"]}</td></tr>'
        )
    table_html = f"""
<section class="card">
  <div class="card-h"><h2>逐秒时间线</h2><span class="hint">共 {len(result.timeline)} 秒 · 每秒请求数即该秒吞吐</span></div>
  <div class="card-b" style="padding-top:6px;overflow-x:auto">
    <table class="lt"><thead><tr><th>时间</th><th>总请求</th><th>成功</th><th>失败</th><th>平均响应 (ms)</th><th>吞吐 (req/s)</th></tr></thead>
    <tbody>{''.join(tl_rows)}</tbody></table>
  </div>
</section>"""
    error_html = ""
    if result.error_samples:
        error_html = f"""
<section class="card">
  <div class="card-h"><h2>错误样本</h2><span class="hint">按错误信息去重，最多展示 8 条</span></div>
  <div class="card-b"><pre class="err">{esc(chr(10).join(result.error_samples))}</pre></div>
</section>"""
    status_badges = "".join(
        f'<span class="tag">{esc(str(k))} × {v}</span>' for k, v in sorted(result.status_counts.items())
    )
    meta = [
        ("目标接口", f"{result.method} {result.url}"),
        ("并发数", str(result.concurrency)),
        ("计划时长", f"{result.planned_duration_s:g} s"),
        ("单请求超时", f"{result.timeout_s:g} s"),
        ("开始时间", result.started_at),
    ]
    meta_html = "".join(f"<span><b>{esc(k)}</b> {esc(v)}</span>" for k, v in meta)
    body = f"""
<div class="wrap">
  <header class="hero" style="background:radial-gradient(900px 340px at 88% -20%,rgba(255,255,255,.22),transparent 60%),linear-gradient(135deg,#111827 0%,#312e81 48%,#0e7490 135%)">
    <div class="eyebrow">API LOAD TEST REPORT</div>
    <h1>接口压测报告 <span style="font-weight:500;opacity:.65;font-size:18px">· {esc(result.method)} {esc(result.url.split('?')[0][:80])}</span></h1>
    <p class="sub">固定并发 + 固定时长压测，统计吞吐（QPS）、成功率、平均与 P50/P90/P95/P99 响应时间，并输出逐秒时间线、状态码分布与错误样本。</p>
    <div class="meta">{meta_html}</div>
  </header>
  <section class="summary">{cards_html}</section>
  <div class="verdict {result.level}"><div class="icon">{icon}</div><div><h3>{esc(verdict_title)}</h3><p>{esc(verdict_desc)}</p></div></div>
  <div class="findings">{findings_html}</div>
  <div class="charts">
    <div class="chart"><div class="chart-t"><span>每秒吞吐量（成功 / 失败）</span><em>req/s</em></div>{_throughput_svg(result.timeline)}</div>
    <div class="chart"><div class="chart-t"><span>响应时间分位分布</span><em>ms</em></div><div class="lat-list">{_latency_bars(result)}</div>
      <div style="margin-top:14px;font-size:12px;color:#64748b">状态码分布</div><div style="margin-top:8px">{status_badges}</div></div>
  </div>
  {table_html}
  {error_html}
  <div class="footer">由 SoftAutoTest v1.1 压测模块生成 · {esc(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))}</div>
</div>"""
    html = html_page("接口压测报告 | SoftAutoTest", body, accent="#4338ca", accent2="#22d3ee", extra_css=LOAD_CSS)
    report_path = os.path.join(out_dir, "loadtest_report.html")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(out_dir, "loadtest_result.json"), "w", encoding="utf-8") as f:
        json.dump(result.to_dict(), f, ensure_ascii=False, indent=2)
    latest = os.path.join(os.path.dirname(out_dir), "latest_loadtest.html")
    rel = os.path.relpath(report_path, os.path.dirname(out_dir)).replace(os.sep, "/")
    with open(latest, "w", encoding="utf-8") as f:
        f.write(
            '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0; url={rel}"><title>最新压测报告</title></head>'
            f'<body style="font-family:sans-serif;padding:40px">正在打开最新压测报告… <a href="{rel}">点击查看</a></body></html>'
        )
    return report_path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="SoftAutoTest 接口压测")
    parser.add_argument("--url", default=None, help="完整目标 URL，如 http://127.0.0.1:8765/api/products")
    parser.add_argument("--demo", action="store_true", help="压测内置演示站点（自动启动，随机端口）")
    parser.add_argument("--path", default="/api/products", help="配合 --demo 使用的路径，默认 /api/products")
    parser.add_argument("--method", default="GET")
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--duration", type=float, default=10.0, help="压测时长（秒）")
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument("--header", action="append", default=[], help="请求头 Key:Value，可重复")
    parser.add_argument("--body", default=None, help="JSON 请求体字符串")
    parser.add_argument("--report-dir", default=None)
    args = parser.parse_args(argv)
    headers = {}
    for h in args.header:
        if ":" in h:
            k, v = h.split(":", 1)
            headers[k.strip()] = v.strip()
    body = None
    if args.body:
        try:
            body = json.loads(args.body)
        except json.JSONDecodeError as exc:
            print(f"--body 不是合法 JSON：{exc}")
            return 2
    httpd = None
    try:
        if args.demo or not args.url:
            from .demo_site.server import start_server_in_thread
            httpd, base, _ = start_server_in_thread()
            target = base + args.path
        else:
            target = args.url
        print(f"接口压测开始：{args.method.upper()} {target}  并发 {args.concurrency}  时长 {args.duration:g}s", flush=True)
        result = run_loadtest(target, method=args.method, headers=headers or None, json_body=body,
                              concurrency=args.concurrency, duration=args.duration, timeout=args.timeout)
        report = build_loadtest_report(result, args.report_dir)
        print("\n========== 压测汇总 ==========")
        print(f"结果：{result.status}（{result.level}）  请求：{result.total_requests}  成功率：{100 - result.error_rate:.2f}%  "
              f"QPS：{result.qps}  平均：{result.avg_ms}ms  P95：{result.p95_ms}ms  P99：{result.p99_ms}ms")
        print(f"HTML 报告：{report}")
        return 0 if result.status == "PASS" else 1
    finally:
        if httpd is not None:
            try:
                httpd.shutdown()
                httpd.server_close()
            except Exception:  # noqa: BLE001
                pass


if __name__ == "__main__":
    sys.exit(main())
