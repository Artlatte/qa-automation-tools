# -*- coding: utf-8 -*-
"""HTML 测试报告公共样式与脚本：两个工具共用一套视觉语言。"""
from __future__ import annotations

import html

BASE_CSS = r"""
:root{
  --accent:#6d5efc; --accent-2:#22d3ee; --ink:#0f172a; --muted:#64748b; --subtle:#94a3b8;
  --line:#e3e8f2; --bg:#f2f5fb; --card:#ffffff; --ok:#10b981; --bad:#ef4444; --warn:#f59e0b;
  --ok-bg:#ecfdf5; --bad-bg:#fef2f2; --warn-bg:#fffbeb; --code:#0b1220;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei UI","Microsoft YaHei",sans-serif;font-size:14px;line-height:1.6;-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none}
.wrap{max-width:1180px;margin:0 auto;padding:26px 22px 60px}
.hero{position:relative;overflow:hidden;border-radius:22px;padding:34px 38px 30px;color:#fff;background:radial-gradient(900px 340px at 88% -20%,rgba(255,255,255,.22),transparent 60%),linear-gradient(135deg,#090e24 0%,#161a44 46%,var(--accent) 130%);box-shadow:0 22px 45px -28px rgba(15,23,42,.65)}
.hero:before{content:"";position:absolute;inset:0;background-image:radial-gradient(rgba(255,255,255,.20) 1px,transparent 1px);background-size:22px 22px;opacity:.32;-webkit-mask-image:linear-gradient(115deg,#000,transparent 72%);mask-image:linear-gradient(115deg,#000,transparent 72%)}
.hero:after{content:"";position:absolute;width:320px;height:320px;right:-90px;top:-130px;border-radius:50%;background:radial-gradient(circle,var(--accent-2),transparent 68%);opacity:.35;filter:blur(8px)}
.hero>*{position:relative;z-index:1}
.eyebrow{font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:rgba(255,255,255,.62);font-weight:700}
.hero h1{font-size:30px;line-height:1.28;margin:8px 0 8px;letter-spacing:.01em;font-weight:800}
.hero .sub{color:rgba(255,255,255,.82);font-size:14px;max-width:840px;margin:0}
.hero .meta{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}
.hero .meta span{display:inline-flex;align-items:center;gap:6px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.18);padding:4px 12px;border-radius:999px;font-size:12px;color:#eef2ff}
.hero .meta b{font-weight:600;color:#fff}
.summary{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin-top:18px}
.stat{position:relative;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 18px 14px;box-shadow:0 10px 24px -22px rgba(15,23,42,.35);overflow:hidden}
.stat:before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--c,var(--accent))}
.stat .k{font-size:12px;color:var(--muted)}
.stat .v{font-size:26px;font-weight:800;line-height:1.3;margin-top:2px;color:var(--c,var(--ink));letter-spacing:.01em}
.stat .d{font-size:11px;color:var(--subtle);margin-top:1px}
.stat.ok{--c:var(--ok)} .stat.bad{--c:var(--bad)} .stat.warn{--c:var(--warn)}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;box-shadow:0 12px 30px -26px rgba(15,23,42,.4);margin-top:18px;overflow:hidden}
.card-h{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:18px 22px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.card-h h2{font-size:17px;margin:0;font-weight:800;letter-spacing:.01em}
.card-h .hint{font-size:12px;color:var(--muted)}
.card-b{padding:20px 22px}
.pill{display:inline-flex;align-items:center;gap:5px;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:700;white-space:nowrap}
.pill.ok{background:var(--ok-bg);color:#047857}
.pill.bad{background:var(--bad-bg);color:#b91c1c}
.pill.skip{background:#f1f5f9;color:#64748b}
.pill.warn{background:var(--warn-bg);color:#b45309}
.pill.info{background:#eef2ff;color:#4338ca}
.tag{display:inline-flex;align-items:center;padding:1px 8px;border-radius:6px;background:#f1f5f9;color:#475569;font-size:11px;font-weight:600;margin-right:5px}
.tag.ui{background:#e0f2fe;color:#0369a1}.tag.api{background:#fef3c7;color:#92400e}
.muted{color:var(--muted)} .subtle{color:var(--subtle)}
.mono{font-family:"JetBrains Mono","Cascadia Code",Consolas,Menlo,monospace}
.footer{text-align:center;color:var(--subtle);font-size:12px;margin-top:28px;line-height:1.8}
.lightbox{position:fixed;inset:0;background:rgba(2,6,23,.86);backdrop-filter:blur(4px);display:none;align-items:center;justify-content:center;z-index:99;padding:28px;cursor:zoom-out}
.lightbox.open{display:flex}
.lightbox img{max-width:94vw;max-height:92vh;border-radius:12px;box-shadow:0 30px 80px rgba(0,0,0,.55);background:#fff}
.lightbox .x{position:fixed;right:22px;top:16px;color:#fff;font-size:30px;line-height:1;opacity:.8;font-family:Arial,sans-serif}
[data-zoom]{cursor:zoom-in}
@media (max-width:720px){.hero{padding:24px 22px}.hero h1{font-size:23px}.wrap{padding:16px 12px 40px}.card-b{padding:14px}}
@media print{body{background:#fff}.hero{box-shadow:none}.lightbox{display:none!important}}
"""

BASE_JS = r"""
(function(){
  var lb=document.getElementById('lightbox'); if(!lb) return;
  var img=lb.querySelector('img');
  document.addEventListener('click',function(e){
    var t=e.target.closest('[data-zoom]');
    if(t){ img.src=t.getAttribute('data-zoom')||t.getAttribute('src'); lb.classList.add('open'); }
    else if(e.target===lb||e.target.classList.contains('x')){ lb.classList.remove('open'); }
  });
  document.addEventListener('keydown',function(e){ if(e.key==='Escape') lb.classList.remove('open'); });
})();
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def pill(status: str, text: str | None = None) -> str:
    s = status.upper()
    cls = {"PASS": "ok", "PASSED": "ok", "OK": "ok", "FAIL": "bad", "FAILED": "bad", "ERROR": "bad",
           "SKIP": "skip", "SKIPPED": "skip", "WARN": "warn", "WARNING": "warn"}.get(s, "info")
    label = text if text is not None else {"PASS": "通过", "FAIL": "失败", "SKIP": "跳过", "WARN": "警告", "PASSED": "通过", "FAILED": "失败"}.get(s, s)
    return f'<span class="pill {cls}">{esc(label)}</span>'


def html_page(title: str, body: str, accent: str = "#6d5efc", accent2: str = "#22d3ee", extra_css: str = "") -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>:root{{--accent:{accent};--accent-2:{accent2}}}
{BASE_CSS}
{extra_css}
</style>
</head>
<body>
{body}
<div class="lightbox" id="lightbox"><span class="x">×</span><img alt="预览"></div>
<script>{BASE_JS}</script>
</body>
</html>
"""
