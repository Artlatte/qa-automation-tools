# -*- coding: utf-8 -*-
"""游戏性能采集与分析：FPS / CPU / 内存 / 电池温度，生成 CSV 与 HTML 报告。"""
from __future__ import annotations

import csv
import math
import os
import statistics
import time
from datetime import datetime

from common.report_common import esc, html_page


# ======================================================================================
# 采集
# ======================================================================================
def collect_perf(device, duration_s: float, interval: float = 1.0, package: str | None = None,
                 stop_event=None, on_sample=None, on_log=None) -> list[dict]:
    """按固定间隔采样性能数据，直到达到时长或收到停止信号。"""
    samples: list[dict] = []
    t0 = time.time()
    i = 0
    while True:
        if stop_event is not None and stop_event.is_set():
            break
        t_req = time.time()
        data = device.sample_perf(package)
        sample = {
            "t": round(t_req - t0, 2),
            "fps": data.get("fps"),
            "cpu": data.get("cpu"),
            "mem_mb": data.get("mem_mb"),
            "temp": data.get("temp"),
        }
        samples.append(sample)
        if on_sample:
            on_sample(sample)
        i += 1
        next_t = t0 + i * interval
        # 等待到下一个采样时刻；期间保持对停止信号的响应
        while True:
            if stop_event is not None and stop_event.is_set():
                return samples
            remain = next_t - time.time()
            if remain <= 0:
                break
            time.sleep(min(0.08, remain))
        if time.time() - t0 >= duration_s:
            break
    return samples


# ======================================================================================
# 分析
# ======================================================================================
def _series(samples: list[dict], key: str) -> list[float]:
    return [float(s[key]) for s in samples if s.get(key) is not None]


def analyze_perf(samples: list[dict], interval: float = 1.0) -> dict:
    fps = _series(samples, "fps")
    cpu = _series(samples, "cpu")
    mem = _series(samples, "mem_mb")
    temp = _series(samples, "temp")

    metrics: dict = {"samples": len(samples)}
    if fps:
        metrics.update({
            "fps_avg": round(statistics.mean(fps), 1),
            "fps_min": round(min(fps), 1),
            "fps_max": round(max(fps), 1),
            "fps_std": round(statistics.pstdev(fps), 1) if len(fps) > 1 else 0.0,
            "fps_drops": sum(1 for v in fps if v < 30),
            "fps_low": sum(1 for v in fps if v < 45),
        })
    if cpu:
        metrics.update({"cpu_avg": round(statistics.mean(cpu), 1), "cpu_max": round(max(cpu), 1)})
    if mem:
        growth = round(mem[-1] - mem[0], 1) if len(mem) > 1 else 0.0
        metrics.update({
            "mem_avg": round(statistics.mean(mem), 1),
            "mem_max": round(max(mem), 1),
            "mem_start": round(mem[0], 1),
            "mem_end": round(mem[-1], 1),
            "mem_growth": growth,
            "mem_growth_pct": round(growth / mem[0] * 100, 1) if mem[0] else 0.0,
        })
    if temp:
        metrics.update({"temp_avg": round(statistics.mean(temp), 1), "temp_max": round(max(temp), 1)})

    findings: list[dict] = []
    level = "ok"

    def add(level_: str, text: str):
        findings.append({"level": level_, "text": text})

    # FPS 结论
    if fps:
        avg, drops, low = metrics["fps_avg"], metrics["fps_drops"], metrics["fps_low"]
        if avg >= 55 and drops == 0 and low == 0:
            add("ok", f"帧率表现优秀：平均 {avg} FPS，最低 {metrics['fps_min']} FPS，全程无明显掉帧。")
        elif avg >= 52 and drops == 0:
            add("warn", f"帧率整体流畅但存在波动：平均 {avg} FPS，有 {low} 次采样低于 45 FPS，最低 {metrics['fps_min']} FPS，建议关注高负载路径。")
        elif avg >= 45:
            add("warn", f"帧率偏低：平均 {avg} FPS，严重掉帧（<30 FPS）{drops} 次，最低 {metrics['fps_min']} FPS，建议排查渲染与同屏负载。")
        else:
            add("bad", f"帧率未达标：平均仅 {avg} FPS，严重掉帧（<30 FPS）{drops} 次，最低 {metrics['fps_min']} FPS，低于 45 FPS 流畅基线。")
    else:
        add("info", "未采集到 FPS 数据：请确认设备支持 SurfaceFlinger 图层查询，且游戏处于前台。")

    # 内存结论
    if mem and len(mem) >= 3:
        growth, pct = metrics["mem_growth"], metrics["mem_growth_pct"]
        if growth >= 40 or pct >= 5:
            add("warn", f"内存持续上涨：采集期间由 {metrics['mem_start']} MB 增至 {metrics['mem_end']} MB（+{growth} MB / +{pct}%），疑似资源未及时释放，建议延长采集并抓取内存快照对比。")
        else:
            add("ok", f"内存平稳：{metrics['mem_start']} → {metrics['mem_end']} MB（{growth:+} MB），无明显泄漏迹象。")
    elif mem:
        add("info", f"内存均值 {metrics['mem_avg']} MB（采样点较少，建议采集 ≥10 秒）。")

    # CPU 结论
    if cpu:
        if metrics["cpu_avg"] >= 45 or metrics["cpu_max"] >= 65:
            add("warn", f"CPU 占用偏高：平均 {metrics['cpu_avg']}%，峰值 {metrics['cpu_max']}%，建议排查同屏单位、特效与逻辑热点。")
        else:
            add("ok", f"CPU 占用正常：平均 {metrics['cpu_avg']}%，峰值 {metrics['cpu_max']}%。")

    # 温度结论
    if temp:
        if metrics["temp_max"] >= 43:
            add("warn", f"温度偏高：电池温度最高 {metrics['temp_max']}°C，长时间运行可能触发降频，建议关注温控。")
        else:
            add("ok", f"温控正常：电池温度最高 {metrics['temp_max']}°C。")

    # 综合等级
    if any(f["level"] == "bad" for f in findings):
        level = "bad"
    elif any(f["level"] == "warn" for f in findings):
        level = "warn"
    verdict = {
        "ok": ("性能表现良好", "各项指标处于合理区间，本次性能测试通过。"),
        "warn": ("整体可用，存在风险项", "部分指标需要关注，建议结合场景复测并跟进优化。"),
        "bad": ("性能未达标", "核心帧率指标低于基线，建议阻塞当前版本并跟进优化。"),
    }[level]
    return {"metrics": metrics, "findings": findings, "level": level, "verdict_title": verdict[0], "verdict_desc": verdict[1]}


# ======================================================================================
# CSV / 图表
# ======================================================================================
def save_perf_csv(samples: list[dict], path: str) -> str:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["时间(s)", "FPS", "CPU(%)", "内存(MB)", "电池温度(°C)"])
        for s in samples:
            writer.writerow([
                s.get("t", ""),
                "" if s.get("fps") is None else s.get("fps"),
                "" if s.get("cpu") is None else s.get("cpu"),
                "" if s.get("mem_mb") is None else s.get("mem_mb"),
                "" if s.get("temp") is None else s.get("temp"),
            ])
    return path


def _chart_svg(samples: list[dict], key: str, title: str, unit: str, color: str,
               y_min: float | None = None, y_max: float | None = None,
               threshold: float | None = None, threshold_label: str = "") -> str:
    pts = [(float(s["t"]), float(s[key])) for s in samples if s.get(key) is not None]
    if not pts:
        return (
            f'<div class="chart"><div class="chart-t">{esc(title)}</div>'
            f'<div class="chart-empty">暂无数据（设备未返回该指标）</div></div>'
        )
    W, H = 1000, 230
    L, R, T, B = 54, 22, 18, 34
    pw, ph = W - L - R, H - T - B
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x_min, x_max = min(xs), max(xs)
    if x_max - x_min < 1e-6:
        x_max = x_min + 1
    lo = min(ys) if y_min is None else y_min
    hi = max(ys) if y_max is None else y_max
    if key == "fps":
        lo, hi = 0, (80.0 if max(ys) <= 75 else float(math.ceil((max(ys) + 5) / 20) * 20))
    elif key == "cpu":
        lo, hi = 0, (80.0 if max(ys) <= 75 else float(math.ceil((max(ys) + 5) / 20) * 20))
    elif key == "mem_mb":
        lo = math.floor(min(ys) * 0.96 / 10) * 10
        hi = math.ceil(max(ys) * 1.02 / 10) * 10
        if hi - lo < 20:
            hi = lo + 20
    elif key == "temp":
        lo = math.floor(min(ys) - 1)
        hi = math.ceil(max(ys) + 1.5)

    def sx(x):
        return L + (x - x_min) / (x_max - x_min) * pw

    def sy(y):
        return T + (1 - (y - lo) / (hi - lo)) * ph

    parts = [f'<svg viewBox="0 0 {W} {H}" class="svg-chart" role="img" aria-label="{esc(title)}">']
    parts.append(
        f'<defs><linearGradient id="g-{key}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{color}" stop-opacity="0.26"/>'
        f'<stop offset="100%" stop-color="{color}" stop-opacity="0.01"/></linearGradient></defs>'
    )
    # 网格与 y 轴刻度
    for i in range(5):
        val = lo + (hi - lo) * i / 4
        y = sy(val)
        parts.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="#e8edf5" stroke-width="1"/>')
        label = f"{val:.0f}" if hi - lo >= 8 else f"{val:.1f}"
        parts.append(f'<text x="{L - 10}" y="{y + 4:.1f}" text-anchor="end" class="ax">{label}</text>')
    # x 轴刻度：首 / 中 / 末
    for frac in (0, 0.5, 1):
        xv = x_min + (x_max - x_min) * frac
        x = sx(xv)
        anchor = "start" if frac == 0 else "end" if frac == 1 else "middle"
        parts.append(f'<text x="{x:.1f}" y="{H - 10}" text-anchor="{anchor}" class="ax">{xv:.0f}s</text>')
    # 阈值线
    if threshold is not None and lo <= threshold <= hi:
        ty = sy(threshold)
        parts.append(f'<line x1="{L}" y1="{ty:.1f}" x2="{W - R}" y2="{ty:.1f}" stroke="#f59e0b" stroke-width="1.3" stroke-dasharray="6 5" opacity="0.9"/>')
        parts.append(f'<text x="{W - R - 6}" y="{ty - 6:.1f}" text-anchor="end" class="thr">{esc(threshold_label or f"阈值 {threshold:g}")}</text>')
    # 面积 + 折线
    coords = [(sx(x), sy(y)) for x, y in pts]
    area = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    parts.append(f'<polygon points="{L},{T + ph} {area} {L + pw},{T + ph}" fill="url(#g-{key})"/>')
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    parts.append(f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>')
    if len(coords) <= 32:
        for i, (x, y) in enumerate(coords):
            fill = "#ef4444" if (key == "fps" and ys[i] < 30) else "#ffffff"
            stroke = "#ef4444" if (key == "fps" and ys[i] < 30) else color
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
    # 最后一个点数值
    lx, ly = coords[-1]
    last_label = f"{ys[-1]:.0f}" if abs(ys[-1]) >= 100 or float(ys[-1]).is_integer() else f"{ys[-1]:.1f}"
    parts.append(f'<text x="{min(lx, W - R - 4):.1f}" y="{max(T + 2, ly - 9):.1f}" text-anchor="end" class="last" fill="{color}">{last_label}</text>')
    parts.append("</svg>")
    return (
        f'<div class="chart"><div class="chart-t"><span>{esc(title)}</span><em>{esc(unit)}</em></div>'
        + "".join(parts) + "</div>"
    )


# ======================================================================================
# 报告
# ======================================================================================
PERF_CSS = r"""
.verdict{display:flex;align-items:center;gap:14px;padding:18px 22px;border-radius:18px;margin-top:18px;border:1px solid var(--line);background:#fff}
.verdict .icon{width:44px;height:44px;border-radius:14px;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:800;flex:none}
.verdict h3{margin:0;font-size:17px}
.verdict p{margin:2px 0 0;font-size:12.5px;color:var(--muted)}
.verdict.ok .icon{background:#d1fae5;color:#047857}.verdict.warn .icon{background:#fef3c7;color:#b45309}.verdict.bad .icon{background:#fee2e2;color:#b91c1c}
.findings{margin-top:16px}
.finding{display:flex;gap:10px;align-items:flex-start;padding:11px 14px;border-radius:12px;background:#f8fafc;border:1px solid var(--line);margin-top:8px;font-size:13px}
.finding .dot{width:8px;height:8px;border-radius:50%;margin-top:6px;flex:none}
.finding.ok .dot{background:#10b981}.finding.warn .dot{background:#f59e0b}.finding.bad .dot{background:#ef4444}.finding.info .dot{background:#94a3b8}
.finding.warn{background:#fffbeb;border-color:#fde68a}.finding.bad{background:#fef2f2;border-color:#fecaca}
.charts{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:18px}
.chart{background:#fff;border:1px solid var(--line);border-radius:16px;padding:14px 16px 8px;box-shadow:0 10px 24px -24px rgba(15,23,42,.35)}
.chart.wide{grid-column:1 / -1}
.chart-t{display:flex;justify-content:space-between;align-items:center;font-weight:700;font-size:13.5px;margin-bottom:2px}
.chart-t em{font-style:normal;color:var(--subtle);font-weight:500;font-size:11.5px}
.chart-empty{height:160px;display:flex;align-items:center;justify-content:center;color:var(--subtle);font-size:12.5px}
.svg-chart{width:100%;height:auto;display:block}
.svg-chart .ax{font-size:11px;fill:#94a3b8}
.svg-chart .thr{font-size:10.5px;fill:#b45309}
.svg-chart .last{font-size:11.5px;font-weight:700}
.meta-note{background:linear-gradient(160deg,#0f172a,#1e293b);color:#e2e8f0;border-radius:16px;padding:16px 18px;display:flex;flex-direction:column;gap:8px;justify-content:center}
.meta-note .row{display:flex;justify-content:space-between;gap:12px;font-size:12.5px;color:#cbd5e1}
.meta-note .row b{color:#fff;font-weight:600}
table.perf{width:100%;border-collapse:collapse;font-size:12.5px}
table.perf th{text-align:right;font-weight:600;color:var(--muted);padding:8px 12px;border-bottom:1px solid var(--line);font-size:11.5px}
table.perf td{text-align:right;padding:6px 12px;border-bottom:1px solid #f1f5f9;font-variant-numeric:tabular-nums}
table.perf th:first-child,table.perf td:first-child{text-align:left}
table.perf tr.bad-row td{background:#fef2f2}
@media (max-width:760px){.charts{grid-template-columns:1fr}}
@media print{.chart,.chart.wide{break-inside:avoid}}
"""


def build_perf_report(meta: dict, samples: list[dict], analysis: dict, out_dir: str | None = None) -> str:
    """生成性能 HTML 报告与 CSV，返回 HTML 路径。"""
    base_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")
    out_dir = out_dir or os.path.join(base_dir, datetime.now().strftime("perf_%Y%m%d_%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)
    m = analysis["metrics"]
    level = analysis["level"]
    icon = {"ok": "✓", "warn": "!", "bad": "✗"}[level]

    cards = []
    if "fps_avg" in m:
        cards += [
            ("平均帧率", f"{m['fps_avg']}", "FPS", "ok" if m["fps_avg"] >= 55 else "warn" if m["fps_avg"] >= 45 else "bad"),
            ("最低帧率", f"{m['fps_min']}", "FPS · 严重掉帧 " + str(m["fps_drops"]) + " 次", "bad" if m["fps_drops"] else "ok"),
            ("帧率抖动", f"{m['fps_std']}", "标准差（越低越稳）", "ok" if m["fps_std"] < 3 else "warn"),
        ]
    if "cpu_avg" in m:
        cards.append(("CPU 占用", f"{m['cpu_avg']}%", f"峰值 {m['cpu_max']}%", "warn" if m["cpu_avg"] >= 45 or m["cpu_max"] >= 65 else "ok"))
    if "mem_max" in m:
        cards.append(("峰值内存", f"{m['mem_max']} MB", f"增长 {m['mem_growth']:+} MB（{m['mem_growth_pct']:+}%）", "warn" if (m["mem_growth"] >= 40 or m["mem_growth_pct"] >= 5) else "ok"))
    if "temp_max" in m:
        cards.append(("最高温度", f"{m['temp_max']}°C", "电池温度", "warn" if m["temp_max"] >= 43 else "ok"))
    cards_html = "".join(
        f'<div class="stat {cls}"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div><div class="d">{esc(d)}</div></div>'
        for k, v, d, cls in cards
    )
    findings_html = "".join(
        f'<div class="finding {f["level"]}"><span class="dot"></span><span>{esc(f["text"])}</span></div>'
        for f in analysis["findings"]
    )
    charts = [
        _chart_svg(samples, "fps", "帧率曲线", "FPS（<30 红点标记为严重掉帧）", "#6366f1",
                   threshold=30, threshold_label="严重掉帧线 30 FPS").replace('class="chart"', 'class="chart wide"', 1)
    ]
    charts.append(_chart_svg(samples, "cpu", "CPU 占用", "%", "#f59e0b"))
    charts.append(_chart_svg(samples, "mem_mb", "内存占用", "MB（PSS）", "#10b981"))
    charts.append(_chart_svg(samples, "temp", "电池温度", "°C", "#ef4444", threshold=43, threshold_label="高温提醒 43°C"))
    note = f"""
    <div class="meta-note">
      <div class="row"><span>采集场景</span><b>{esc(meta.get("scenario", "-"))}</b></div>
      <div class="row"><span>运行设备</span><b>{esc(meta.get("device", "-"))}</b></div>
      <div class="row"><span>数据来源</span><b>{esc(meta.get("mode", "-"))}</b></div>
      <div class="row"><span>采样间隔</span><b>{meta.get("interval", 1.0):g} 秒</b></div>
      <div class="row"><span>样本数量</span><b>{len(samples)} 个</b></div>
      <div class="row"><span>采集时间</span><b>{esc(meta.get("started_at", "-"))}</b></div>
    </div>"""
    charts.append(note)

    rows = []
    for i, s in enumerate(samples, 1):
        bad = s.get("fps") is not None and s["fps"] < 30
        def fmt(v, suffix=""):
            return "—" if v is None else f"{v}{suffix}"
        rows.append(
            f'<tr class="{"bad-row" if bad else ""}"><td>{i}</td><td>{s.get("t", 0):.1f}s</td>'
            f'<td>{fmt(s.get("fps"))}</td><td>{fmt(s.get("cpu"), "%")}</td>'
            f'<td>{fmt(s.get("mem_mb"))}</td><td>{fmt(s.get("temp"), "°C")}</td></tr>'
        )
    table_html = f"""
<section class="card">
  <div class="card-h"><h2>采样明细</h2><span class="hint">共 {len(samples)} 条采样 · FPS 低于 30 的行已高亮</span></div>
  <div class="card-b" style="padding-top:6px;overflow-x:auto">
    <table class="perf"><thead><tr><th>#</th><th>时间</th><th>FPS</th><th>CPU</th><th>内存 (MB)</th><th>电池温度</th></tr></thead>
    <tbody>{''.join(rows)}</tbody></table>
  </div>
</section>"""

    meta_items = [
        ("采集场景", meta.get("scenario", "-")),
        ("设备", meta.get("device", "-")),
        ("采样间隔", f"{meta.get('interval', 1.0):g} s"),
        ("样本数", str(len(samples))),
        ("开始时间", meta.get("started_at", "-")),
    ]
    meta_html = "".join(f"<span><b>{esc(k)}</b> {esc(v)}</span>" for k, v in meta_items)
    body = f"""
<div class="wrap">
  <header class="hero" style="background:radial-gradient(900px 340px at 88% -20%,rgba(255,255,255,.18),transparent 60%),linear-gradient(135deg,#06121f 0%,#0f2a3d 46%,#0e7490 135%)">
    <div class="eyebrow">PERFORMANCE TEST REPORT</div>
    <h1>游戏性能采集报告 <span style="font-weight:500;opacity:.65;font-size:18px">· 星旅幻想 Demo</span></h1>
    <p class="sub">采集 FPS、CPU、内存与电池温度，结合阈值自动识别掉帧、内存上涨与发热风险，并导出明细 CSV 供进一步分析。</p>
    <div class="meta">{meta_html}</div>
  </header>
  <section class="summary">{cards_html}</section>
  <div class="verdict {level}">
    <div class="icon">{icon}</div>
    <div><h3>{esc(analysis["verdict_title"])}</h3><p>{esc(analysis["verdict_desc"])}</p></div>
  </div>
  <div class="findings">{findings_html}</div>
  <div class="charts">{''.join(charts)}</div>
  {table_html}
  <div class="footer">由 GameAutoTest v1.1 性能模块生成 · {esc(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))}<br>数据文件：perf_samples.csv</div>
</div>"""
    html = html_page("性能采集报告 | GameAutoTest", body, accent="#0e7490", accent2="#22d3ee", extra_css=PERF_CSS)
    report_path = os.path.join(out_dir, "perf_report.html")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    save_perf_csv(samples, os.path.join(out_dir, "perf_samples.csv"))
    latest = os.path.join(os.path.dirname(out_dir), "latest_perf.html")
    rel = os.path.relpath(report_path, os.path.dirname(out_dir)).replace(os.sep, "/")
    with open(latest, "w", encoding="utf-8") as f:
        f.write(
            '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0; url={rel}"><title>最新性能报告</title></head>'
            f'<body style="font-family:sans-serif;padding:40px">正在打开最新性能报告… <a href="{rel}">点击查看</a></body></html>'
        )
    return report_path
