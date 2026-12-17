# -*- coding: utf-8 -*-
"""游戏自动化测试 HTML 报告生成。"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, is_dataclass
from datetime import datetime

from common.junit import write_junit
from common.report_common import esc, html_page, pill

EXTRA_CSS = r"""
.case{margin-top:18px;border-radius:18px;overflow:hidden;background:var(--card);border:1px solid var(--line);box-shadow:0 12px 30px -26px rgba(15,23,42,.4)}
.case.fail{border-color:#fecaca;box-shadow:0 12px 30px -24px rgba(239,68,68,.35)}
.case.aborted{border-color:#fde68a}
.case-h{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;padding:18px 22px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.case-h h2{font-size:17px;margin:0;font-weight:800}
.case-h .desc{font-size:12.5px;color:var(--muted);margin-top:4px;max-width:760px}
.case-h .line1{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
.case-meta{display:flex;gap:18px;align-items:center;color:var(--muted);font-size:12px;white-space:nowrap}
.case-meta b{display:block;font-size:16px;color:var(--ink);text-align:right;line-height:1.3}
.steps{padding:0}
.step{display:grid;grid-template-columns:38px minmax(0,1fr) 118px;gap:14px;padding:14px 22px;border-top:1px solid var(--line);align-items:start}
.step:first-child{border-top:0}
.step.noimg{grid-template-columns:38px minmax(0,1fr)}
.step.fail{background:linear-gradient(90deg,#fff1f2,#ffffff 75%)}
.step.skip{opacity:.55}
.idx{width:28px;height:28px;border-radius:50%;background:#eef2ff;color:#4338ca;font-weight:800;font-size:12px;display:flex;align-items:center;justify-content:center;margin-top:1px}
.step.fail .idx{background:#fee2e2;color:#b91c1c}
.step.skip .idx{background:#f1f5f9;color:#64748b}
.step-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.act{display:inline-flex;align-items:center;padding:2px 9px;border-radius:7px;font-size:11px;font-weight:700;background:#f1f5f9;color:#475569;white-space:nowrap}
.step.fail .act{background:#fee2e2;color:#b91c1c}
.desc-text{font-weight:700;font-size:14px}
.msg{font-size:12.5px;color:#475569;margin-top:4px;word-break:break-word}
.step.fail .msg{color:#b91c1c;font-weight:600}
.step .sub{display:flex;gap:12px;margin-top:6px;color:var(--subtle);font-size:11.5px;flex-wrap:wrap}
.conf{color:#0e7490;background:#ecfeff;border-radius:6px;padding:0 6px;font-weight:600}
.shot{width:118px;border-radius:10px;border:1px solid var(--line);display:block;box-shadow:0 8px 18px -14px rgba(15,23,42,.55);transition:transform .15s ease}
.shot:hover{transform:scale(1.04)}
.step.fail .shot{border-color:#fca5a5}
.noshots{width:118px}
.fail-banner{margin-top:8px;padding:9px 12px;border-radius:10px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:12.5px;display:flex;gap:8px;align-items:flex-start}
.verdict{display:flex;align-items:center;gap:12px;padding:16px 22px;border-radius:16px;margin-top:18px;font-weight:600}
.verdict.ok{background:#ecfdf5;border:1px solid #a7f3d0;color:#065f46}
.verdict.bad{background:#fef2f2;border:1px solid #fecaca;color:#991b1b}
.verdict.aborted{background:#fffbeb;border:1px solid #fde68a;color:#92400e}
@media (max-width:640px){.step{grid-template-columns:30px minmax(0,1fr)}.step .shot-wrap{grid-column:2}.noshots{display:none}.case-meta{gap:14px}}
"""


def _step_html(step: dict) -> str:
    status = step.get("status", "PASS")
    cls = "step"
    if status == "FAIL":
        cls += " fail"
    elif status == "SKIP":
        cls += " skip"
    shot = step.get("screenshot")
    if not shot:
        cls += " noimg"
    parts = [
        f'<div class="{cls}">',
        f'<div class="idx">{step.get("index", "")}</div>',
        "<div>",
        f'<div class="step-top"><span class="act">{esc(step.get("action", ""))}</span>'
        f'<span class="desc-text">{esc(step.get("desc", ""))}</span>{pill(status)}</div>',
    ]
    if step.get("message"):
        parts.append(f'<div class="msg">{esc(step["message"])}</div>')
    sub = [f'<span>耗时 {step.get("duration_ms", 0)} ms</span>']
    if step.get("confidence") is not None:
        sub.append(f'<span class="conf">匹配度 {step["confidence"]:.3f}</span>')
    parts.append(f'<div class="sub">{"".join(sub)}</div>')
    parts.append("</div>")
    if shot:
        parts.append(
            f'<div class="shot-wrap"><img class="shot" src="{esc(shot)}" '
            f'data-zoom="{esc(shot)}" alt="步骤 {step.get("index", "")} 截图"></div>'
        )
    else:
        parts.append('<div class="noshots"></div>')
    parts.append("</div>")
    return "".join(parts)


def _case_html(case: dict, index: int) -> str:
    status = case.get("status", "PASS")
    steps = case.get("steps", [])
    total = len(steps)
    passed = sum(1 for s in steps if s.get("status") == "PASS")
    cls = "case" + (" fail" if status == "FAIL" else " aborted" if status == "ABORTED" else "")
    status_text = {"PASS": None, "FAIL": "失败", "ABORTED": "已停止"}.get(status, status)
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in case.get("tags", []))
    step_html = "".join(_step_html(s) for s in steps)
    banner = ""
    if case.get("error"):
        banner = f'<div style="padding:0 22px 14px"><div class="fail-banner"><b>失败原因</b><span>{esc(case["error"])}</span></div></div>'
    return f"""
<section class="{cls}">
  <div class="case-h">
    <div>
      <div class="line1">{pill(status, status_text)}<h2>用例 {index:02d} · {esc(case.get("name", ""))}</h2>{tags}</div>
      <div class="desc">{esc(case.get("description", "")) or "—"}</div>
    </div>
    <div class="case-meta">
      <div><b>{passed}/{total}</b>步骤通过</div>
      <div><b>{case.get("duration_ms", 0) / 1000:.2f}s</b>用例耗时</div>
    </div>
  </div>
  <div class="steps">{step_html}</div>
  {banner}
</section>"""


def build_report(run, report_dir: str | None = None) -> str:
    """生成 report.html、result.json 与 latest.html 跳转页，返回 report.html 绝对路径。"""
    report_dir = report_dir or run.report_dir
    os.makedirs(report_dir, exist_ok=True)
    env = run.env or {}
    case_dicts = [asdict(c) if is_dataclass(c) else c for c in run.cases]
    total_cases = len(case_dicts)
    total_steps = run.total_steps
    pass_steps = run.passed_steps
    step_rate = (pass_steps / total_steps * 100) if total_steps else 0.0
    failed_cases = run.failed_cases
    aborted = run.aborted_cases

    if run.status == "PASS":
        verdict_cls, verdict_icon, verdict_text = "ok", "✓", "回归通过：所有用例与断言均符合预期"
    elif run.status == "FAIL":
        verdict_cls, verdict_icon, verdict_text = "bad", "✗", f"回归未通过：{failed_cases} 条用例失败，请查看下方失败步骤与截图"
    else:
        verdict_cls, verdict_icon, verdict_text = "aborted", "■", "测试被手动停止，部分用例未执行完成"

    stats = [
        ("用例总数", str(total_cases), "本次回归执行的用例数", "", ""),
        ("通过用例", str(run.passed_cases), "全部步骤通过", "ok" if run.passed_cases == total_cases else "", ""),
        ("失败用例", str(failed_cases), "存在失败步骤" if failed_cases else "无失败用例", "bad" if failed_cases else "", ""),
        ("步骤通过率", f"{step_rate:.1f}%", f"{pass_steps} / {total_steps} 步通过", "ok" if step_rate == 100 else "", ""),
        ("总耗时", f"{run.duration_ms / 1000:.1f}s", f"平均 {(run.duration_ms / max(1, total_steps)):.0f} ms / 步", "", ""),
    ]
    stats_html = "".join(
        f'<div class="stat {cls}"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div><div class="d">{esc(d)}</div></div>'
        for k, v, d, cls, _ in stats
    )
    cases_html = "".join(_case_html(c, i) for i, c in enumerate(case_dicts, 1))
    if not case_dicts:
        cases_html = '<div class="card"><div class="card-b muted">没有执行任何用例。</div></div>'

    meta_items = [
        ("测试设备", env.get("device", "-")),
        ("运行模式", env.get("mode", "-")),
        ("分辨率", env.get("resolution", "-")),
        ("模板阈值", f"{env.get('threshold', 0.85):.2f}"),
        ("开始时间", run.started_at or "-"),
        ("总耗时", f"{run.duration_ms / 1000:.2f} s"),
    ]
    meta_html = "".join(f"<span><b>{esc(k)}</b> {esc(v)}</span>" for k, v in meta_items)

    body = f"""
<div class="wrap">
  <header class="hero">
    <div class="eyebrow">GAME AUTOMATION TEST REPORT</div>
    <h1>游戏自动化测试报告 <span style="font-weight:500;opacity:.65;font-size:18px">· 星旅幻想 Demo</span></h1>
    <p class="sub">基于 ADB / 模拟设备的图像识别 UI 自动化回归：自动执行 YAML 用例、逐步骤留痕截图，并在失败时保留现场与最高置信度候选位置。</p>
    <div class="meta">{meta_html}</div>
  </header>
  <section class="summary">{stats_html}</section>
  <div class="verdict {verdict_cls}"><span style="font-size:18px">{verdict_icon}</span><span>{esc(verdict_text)}</span></div>
  {cases_html}
  <div class="footer">由 GameAutoTest v1.1 自动生成 · {esc(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))}<br>报告目录：{esc(report_dir)}</div>
</div>
"""
    html = html_page("游戏自动化测试报告 | GameAutoTest", body, accent="#6d5efc", accent2="#22d3ee", extra_css=EXTRA_CSS)
    report_path = os.path.join(report_dir, "report.html")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    data = run.to_dict()
    with open(os.path.join(report_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    write_junit(data, os.path.join(report_dir, "junit.xml"), "GameAutoTest")

    # 稳定的最新报告入口
    latest = os.path.join(os.path.dirname(report_dir), "latest.html")
    rel = os.path.relpath(report_path, os.path.dirname(report_dir)).replace(os.sep, "/")
    with open(latest, "w", encoding="utf-8") as f:
        f.write(
            '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
            f'<meta http-equiv="refresh" content="0; url={rel}"><title>最新测试报告</title></head>'
            f'<body style="font-family:sans-serif;padding:40px">正在打开最新报告… <a href="{rel}">点击查看</a></body></html>'
        )
    run.report_path = report_path
    return report_path
