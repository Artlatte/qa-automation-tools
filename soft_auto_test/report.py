# -*- coding: utf-8 -*-
"""SoftAutoTest HTML 测试报告：UI 步骤截图 + 接口请求/响应详情。"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, is_dataclass
from datetime import datetime

from common.junit import write_junit
from common.report_common import esc, html_page, pill

EXTRA_CSS = r"""
.verdict{display:flex;align-items:center;gap:14px;padding:18px 22px;border-radius:18px;margin-top:18px;border:1px solid var(--line);background:#fff}
.verdict .icon{width:44px;height:44px;border-radius:14px;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:800;flex:none}
.verdict h3{margin:0;font-size:17px}
.verdict p{margin:2px 0 0;font-size:12.5px;color:var(--muted)}
.verdict.ok .icon{background:#d1fae5;color:#047857}.verdict.warn .icon{background:#fef3c7;color:#b45309}.verdict.bad .icon{background:#fee2e2;color:#b91c1c}
.case{margin-top:18px;border-radius:18px;overflow:hidden;background:var(--card);border:1px solid var(--line);box-shadow:0 12px 30px -26px rgba(15,23,42,.4)}
.case.fail{border-color:#fecaca;box-shadow:0 12px 30px -24px rgba(239,68,68,.35)}
.case.aborted{border-color:#fde68a}
.case-h{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;padding:18px 22px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.case-h h2{font-size:17px;margin:0;font-weight:800}
.case-h .desc{font-size:12.5px;color:var(--muted);margin-top:4px;max-width:780px}
.case-h .line1{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.case-meta{display:flex;gap:18px;align-items:center;color:var(--muted);font-size:12px;white-space:nowrap}
.case-meta b{display:block;font-size:16px;color:var(--ink);text-align:right;line-height:1.3}
.tag.ui{background:#e0f2fe;color:#0369a1}.tag.api{background:#fef3c7;color:#92400e}
.tag.type{font-weight:800;letter-spacing:.02em}
.step{display:grid;grid-template-columns:34px minmax(0,1fr);gap:12px;padding:14px 22px;border-top:1px solid var(--line);align-items:start}
.step:first-child{border-top:0}
.step.ui{grid-template-columns:34px minmax(0,1fr) 212px}
.step.fail{background:linear-gradient(90deg,#fff1f2,#ffffff 78%)}
.step.skip{opacity:.55}
.idx{width:26px;height:26px;border-radius:50%;background:#eef2ff;color:#4338ca;font-weight:800;font-size:11.5px;display:flex;align-items:center;justify-content:center;margin-top:1px}
.step.fail .idx{background:#fee2e2;color:#b91c1c}
.step.skip .idx{background:#f1f5f9;color:#64748b}
.step-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.act{display:inline-flex;align-items:center;padding:2px 8px;border-radius:7px;font-size:11px;font-weight:700;background:#eef2ff;color:#4338ca;white-space:nowrap;font-family:"Cascadia Code",Consolas,monospace}
.step.fail .act{background:#fee2e2;color:#b91c1c}
.desc-text{font-weight:700;font-size:14px}
.msg{font-size:12.5px;color:#475569;margin-top:4px;word-break:break-word}
.step.fail .msg{color:#b91c1c;font-weight:600}
.step .sub{display:flex;gap:10px;margin-top:5px;color:var(--subtle);font-size:11.5px;flex-wrap:wrap}
.target{font-family:"Cascadia Code",Consolas,monospace;font-size:11.5px;color:#64748b;word-break:break-all}
.shotwrap{margin:0}
.shot{width:100%;aspect-ratio:1366/860;object-fit:cover;object-position:top left;border-radius:10px;border:1px solid var(--line);display:block;box-shadow:0 10px 22px -16px rgba(15,23,42,.5);transition:transform .15s ease}
.shot:hover{transform:scale(1.025)}
.step.fail .shot{border-color:#fca5a5;box-shadow:0 0 0 2px #fecaca}
.api-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px;margin-top:9px}
.http{background:#f8fafc;border:1px solid var(--line);border-radius:11px;overflow:hidden;min-width:0}
.http-h{display:flex;align-items:center;gap:8px;padding:7px 10px;flex-wrap:wrap;font-size:12px}
.http-label{font-size:10.5px;font-weight:700;color:#94a3b8;letter-spacing:.06em}
.method{font-family:"Cascadia Code",Consolas,monospace;font-size:11px;font-weight:800;padding:1px 7px;border-radius:5px;color:#fff}
.method.GET{background:#2563eb}.method.POST{background:#059669}.method.PUT{background:#d97706}.method.DELETE{background:#dc2626}.method.PATCH{background:#7c3aed}
.http-url{font-family:"Cascadia Code",Consolas,monospace;font-size:11.5px;color:#334155;word-break:break-all}
.code{font-family:"Cascadia Code",Consolas,monospace;font-size:11px;font-weight:800;padding:1px 7px;border-radius:5px}
.code.ok{background:#dcfce7;color:#166534}.code.bad{background:#fee2e2;color:#991b1b}
.sql-badge{font-family:"Cascadia Code",Consolas,monospace;font-size:11px;font-weight:800;padding:1px 7px;border-radius:5px;background:#e0e7ff;color:#3730a3}
.http pre.sql{color:#1e1b4b;background:#f5f7ff}
.http-time{margin-left:auto;font-size:11px;color:#94a3b8;white-space:nowrap}
.http pre{margin:0;padding:8px 10px;border-top:1px solid #e8edf5;font-family:"Cascadia Code",Consolas,"Courier New",monospace;font-size:11px;line-height:1.55;color:#334155;white-space:pre-wrap;word-break:break-word;max-height:210px;overflow:auto}
.http pre.muted{color:#94a3b8;font-style:italic}
.fail-banner{margin:0 22px 16px;padding:9px 12px;border-radius:10px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;font-size:12.5px;display:flex;gap:8px;align-items:flex-start}
@media (max-width:760px){.step.ui{grid-template-columns:30px minmax(0,1fr)}.step.ui .shotwrap{grid-column:2}.api-grid{grid-template-columns:1fr}}
@media print{.case,.step{break-inside:avoid}}
"""


def _pretty(obj, limit: int = 2200) -> str:
    if isinstance(obj, str):
        text = obj
    else:
        try:
            text = json.dumps(obj, ensure_ascii=False, indent=2)
        except (TypeError, ValueError):
            text = str(obj)
    if len(text) > limit:
        text = text[:limit] + "\n…（已截断）"
    return text


def _http_box(kind: str, step: dict) -> str:
    if kind == "req":
        req = step.get("request") or {}
        if "sql" in req:
            sql_text = str(req.get("sql", ""))
            params = req.get("params") or []
            database = str(req.get("database") or "database")
            return (
                f'<div class="http"><div class="http-h"><span class="http-label">SQL</span>'
                f'<span class="sql-badge">DB</span><span class="http-url">{esc(database)}</span></div>'
                f'<pre class="sql">{esc(sql_text)}</pre>'
                f'<pre class="muted">params = {esc(_pretty(params, 500))}</pre></div>'
            )
        method = str(req.get("method", "GET")).upper()
        url = str(req.get("url", ""))
        path = url
        # 报告里只展示路径，域名太占宽度
        for prefix in ("http://127.0.0.1:", "http://localhost:"):
            if url.startswith(prefix):
                seg = url[len(prefix):]
                idx = seg.find("/")
                path = seg[idx:] if idx >= 0 else "/"
                break
        block = {}
        if req.get("params"):
            block["params"] = req["params"]
        if req.get("body") is not None:
            block["body"] = req["body"]
        if req.get("headers"):
            block["headers"] = req["headers"]
        if block:
            body_html = f"<pre>{esc(_pretty(block))}</pre>"
        else:
            body_html = '<pre class="muted">（无请求体 / 参数）</pre>'
        return (
            f'<div class="http"><div class="http-h"><span class="http-label">REQUEST</span>'
            f'<span class="method {esc(method)}">{esc(method)}</span>'
            f'<span class="http-url">{esc(path)}</span></div>{body_html}</div>'
        )
    resp = step.get("response") or {}
    elapsed = resp.get("elapsed_ms")
    time_html = f'<span class="http-time">{elapsed} ms</span>' if elapsed is not None else ""
    # 数据库步骤响应：{columns, rows, rowcount}
    if "rows" in resp or ("rowcount" in resp and "status" not in resp):
        columns = resp.get("columns") or []
        rows = resp.get("rows") or []
        rowcount = resp.get("rowcount", len(rows))
        summary = f"rows {rowcount}" if columns else f"affected {rowcount}"
        if rows:
            body_html = f"<pre>{esc(_pretty(rows))}</pre>"
        else:
            body_html = '<pre class="muted">（无数据行）</pre>'
        return (
            f'<div class="http"><div class="http-h"><span class="http-label">RESULT</span>'
            f'<span class="sql-badge">{esc(summary)}</span>{time_html}</div>{body_html}</div>'
        )
    status = resp.get("status")
    code_cls = "ok" if isinstance(status, int) and 200 <= status < 400 else "bad"
    if resp.get("json") is not None:
        body_html = f"<pre>{esc(_pretty(resp['json']))}</pre>"
    elif resp.get("text"):
        body_html = f"<pre>{esc(_pretty(resp['text']))}</pre>"
    else:
        body_html = '<pre class="muted">（无响应数据）</pre>'
    return (
        f'<div class="http"><div class="http-h"><span class="http-label">RESPONSE</span>'
        f'<span class="code {code_cls}">HTTP {esc(status if status is not None else "—")}</span>{time_html}'
        f'</div>{body_html}</div>'
    )


def _step_html(step: dict, case_type: str) -> str:
    status = step.get("status", "PASS")
    action = str(step.get("action", ""))
    cls = "step"
    if case_type == "ui":
        cls += " ui"
    if status == "FAIL":
        cls += " fail"
    elif status == "SKIP":
        cls += " skip"
    shot = step.get("screenshot")
    api_html = ""
    if case_type == "api" or step.get("request"):
        api_html = (
            '<div class="api-grid">' + _http_box("req", step) + _http_box("res", step) + "</div>"
        )
    shot_html = ""
    if case_type == "ui":
        if shot:
            shot_html = (
                f'<div class="shotwrap"><img class="shot" src="{esc(shot)}" '
                f'data-zoom="{esc(shot)}" alt="步骤 {step.get("index", "")} 截图"></div>'
            )
        else:
            shot_html = "<div></div>"
    sub = [f'<span>耗时 {step.get("duration_ms", 0)} ms</span>']
    if step.get("target") and case_type == "ui":
        sub.append(f'<span class="target">{esc(step["target"])}</span>')
    parts = [
        f'<div class="{cls}">',
        f'<div class="idx">{step.get("index", "")}</div>',
        "<div>",
        f'<div class="step-top"><span class="act">{esc(action)}</span>'
        f'<span class="desc-text">{esc(step.get("name", ""))}</span>{pill(status)}</div>',
    ]
    if step.get("message"):
        parts.append(f'<div class="msg">{esc(step["message"])}</div>')
    parts.append(f'<div class="sub">{"".join(sub)}</div>')
    if api_html:
        parts.append(api_html)
    parts.append("</div>")
    if shot_html:
        parts.append(shot_html)
    parts.append("</div>")
    return "".join(parts)


def _case_html(case: dict, index: int) -> str:
    status = case.get("status", "PASS")
    steps = case.get("steps", [])
    total = len(steps)
    passed = sum(1 for s in steps if s.get("status") == "PASS")
    ctype = case.get("type", "ui")
    cls = "case" + (" fail" if status == "FAIL" else " aborted" if status == "ABORTED" else "")
    status_text = {"PASS": None, "FAIL": "失败", "ABORTED": "已停止"}.get(status, status)
    tags = f'<span class="tag type {esc(ctype)}">{esc("UI 自动化" if ctype == "ui" else "接口自动化")}</span>'
    tags += "".join(f'<span class="tag">{esc(t)}</span>' for t in case.get("tags", []))
    steps_html = "".join(_step_html(s, ctype) for s in steps)
    banner = ""
    if case.get("error"):
        banner = f'<div class="fail-banner"><b>失败原因</b><span>{esc(case["error"])}</span></div>'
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
  <div class="steps">{steps_html}</div>
  {banner}
</section>"""


def build_report(run, report_dir: str | None = None) -> str:
    """生成 report.html / result.json / latest.html，返回 report.html 绝对路径。"""
    report_dir = report_dir or run.report_dir
    os.makedirs(report_dir, exist_ok=True)
    case_dicts = [asdict(c) if is_dataclass(c) else c for c in run.cases]
    env = run.env or {}
    total_cases = len(case_dicts)
    total_steps = run.total_steps
    pass_steps = run.passed_steps
    failed_cases = run.failed_cases
    step_rate = (pass_steps / total_steps * 100) if total_steps else 0.0

    if run.status == "PASS":
        v_cls, v_icon, v_text = "ok", "✓", "全部通过：UI 与接口用例均符合预期，可点击步骤截图查看执行现场"
    elif run.status == "FAIL":
        v_cls, v_icon, v_text = "bad", "✗", f"存在失败用例：{failed_cases} 条用例未通过，请查看下方标红的失败步骤、截图与响应体"
    else:
        v_cls, v_icon, v_text = "aborted", "■", "测试被手动停止，部分用例未执行完成"

    stats = [
        ("用例总数", str(total_cases), f"UI {run.ui_cases} 条 / 接口 {run.api_cases} 条", ""),
        ("通过用例", str(run.passed_cases), "全部步骤通过", "ok" if run.passed_cases == total_cases else ""),
        ("失败用例", str(failed_cases), "存在失败步骤" if failed_cases else "无失败用例", "bad" if failed_cases else ""),
        ("步骤通过率", f"{step_rate:.1f}%", f"{pass_steps} / {total_steps} 步通过", "ok" if step_rate == 100 else ""),
        ("总耗时", f"{run.duration_ms / 1000:.1f}s", f"平均 {(run.duration_ms / max(1, total_steps)):.0f} ms / 步", ""),
    ]
    stats_html = "".join(
        f'<div class="stat {cls}"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div><div class="d">{esc(d)}</div></div>'
        for k, v, d, cls in stats
    )
    cases_html = "".join(_case_html(c, i) for i, c in enumerate(case_dicts, 1)) or '<div class="card"><div class="card-b muted">没有执行任何用例。</div></div>'
    meta_items = [
        ("被测系统", env.get("target", "-")),
        ("浏览器", env.get("browser", "-")),
        ("运行模式", env.get("mode", "-")),
        ("数据库", env.get("database", "-")),
        ("开始时间", run.started_at or "-"),
        ("总耗时", f"{run.duration_ms / 1000:.2f} s"),
    ]
    meta_html = "".join(f"<span><b>{esc(k)}</b> {esc(v)}</span>" for k, v in meta_items)
    body = f"""
<div class="wrap">
  <header class="hero">
    <div class="eyebrow">SOFTWARE AUTOMATION TEST REPORT</div>
    <h1>软件自动化测试报告 <span style="font-weight:500;opacity:.65;font-size:18px">· 星云商城 Demo</span></h1>
    <p class="sub">同一套 YAML 关键字引擎驱动 Web UI（Playwright 真实浏览器）、REST API（requests）与数据库 SQL 校验：自动断言、逐步截图、记录请求与响应，失败时高亮问题元素并保留现场。</p>
    <div class="meta">{meta_html}</div>
  </header>
  <section class="summary">{stats_html}</section>
  <div class="verdict {v_cls}"><div class="icon">{v_icon}</div><div><h3>{esc(v_text)}</h3><p>{esc(env.get("base_url", ""))}</p></div></div>
  {cases_html}
  <div class="footer">由 SoftAutoTest v1.1 自动生成 · {esc(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))}<br>报告目录：{esc(report_dir)}</div>
</div>"""
    html = html_page("软件自动化测试报告 | SoftAutoTest", body, accent="#2563eb", accent2="#0ea5e9", extra_css=EXTRA_CSS)
    report_path = os.path.join(report_dir, "report.html")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    data = run.to_dict()
    with open(os.path.join(report_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    write_junit(data, os.path.join(report_dir, "junit.xml"), "SoftAutoTest")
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
