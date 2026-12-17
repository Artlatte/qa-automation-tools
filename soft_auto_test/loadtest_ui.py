# -*- coding: utf-8 -*-
"""SoftAutoTest 图形工作台「接口压测」页签（以 Mixin 形式注入主窗口，保持 app.py 职责清晰）。"""
from __future__ import annotations

import json
import os
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from common import ui
from .demo_site.server import start_server_in_thread
from .loadtest import build_loadtest_report, run_loadtest

LOAD_ACCENT = "#4338ca"
LOAD_CYAN = "#0891b2"
LOAD_REPORTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")


def _unique_dir(parent: str, prefix: str) -> str:
    os.makedirs(parent, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(parent, f"{prefix}_{stamp}")
    n = 2
    while os.path.exists(path):
        path = os.path.join(parent, f"{prefix}_{stamp}_{n}")
        n += 1
    return path


def _open_file(path: str):
    if path and os.path.exists(path):
        webbrowser.open(Path(path).resolve().as_uri())


class LoadTestMixin:
    def _init_loadtest_state(self):
        self._load_running = False
        self._load_stop = threading.Event()
        self._load_report = ""
        self._load_history: list[tuple[float, float, int]] = []
        self._load_duration = 10.0
        self._load_widgets: list[tk.Widget] = []
        self.load_mode_var = tk.StringVar(value="demo")
        self.load_target_var = tk.StringVar(value="/api/products")
        self.load_method_var = tk.StringVar(value="GET")
        self.load_body_var = tk.StringVar(value="")
        self.load_conc_var = tk.StringVar(value="20")
        self.load_dur_var = tk.StringVar(value="10 秒")

    # ----------------------------------------------------------------------------------
    def _build_loadtest_tab(self):
        tab = self.tab_load
        tab.grid_columnconfigure(0, minsize=302)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        left = ui.card(tab)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=(4, 0))
        inner = tk.Frame(left, bg=ui.CARD)
        inner.pack(fill="both", expand=True, padx=16, pady=12)
        ui.section_title(inner, "压测设置", accent=LOAD_ACCENT).pack(anchor="w")

        for value, text in (("demo", "内置演示站点（自动启动）"), ("custom", "自定义 HTTP 接口")):
            rb = tk.Radiobutton(
                inner, text=text, value=value, variable=self.load_mode_var, command=self._on_load_mode_change,
                bg=ui.CARD, activebackground=ui.CARD, selectcolor=ui.CARD, font=ui.font(9),
                fg=ui.TEXT, highlightthickness=0, bd=0, cursor="hand2", anchor="w",
            )
            rb.pack(fill="x", pady=(5, 0))
            self._load_widgets.append(rb)

        tk.Label(inner, text="请求路径 / URL", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD).pack(anchor="w", pady=(10, 3))
        self.load_target_entry = tk.Entry(
            inner, textvariable=self.load_target_var, font=ui.font(9), relief="flat", bg="#f8fafc", fg=ui.TEXT,
            disabledbackground="#f1f5f9", disabledforeground="#94a3b8", insertbackground=ui.TEXT,
            highlightthickness=1, highlightbackground="#dbe3ef", highlightcolor=LOAD_ACCENT,
        )
        self.load_target_entry.pack(fill="x", ipady=4)
        self._load_widgets.append(self.load_target_entry)
        tk.Label(inner, text="演示模式填相对路径（如 /api/products、/api/health）；自定义填完整 http(s) URL",
                 font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD, anchor="w", justify="left", wraplength=262).pack(fill="x", pady=(3, 0))

        row = tk.Frame(inner, bg=ui.CARD)
        row.pack(fill="x", pady=(10, 0))
        tk.Label(row, text="方法", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD).pack(side="left")
        self.load_method_combo = ttk.Combobox(row, textvariable=self.load_method_var, values=["GET", "POST"], state="readonly", width=6, style="App.TCombobox", font=ui.font(9))
        self.load_method_combo.pack(side="left", padx=(6, 12))
        tk.Label(row, text="并发", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD).pack(side="left")
        self.load_conc_combo = ttk.Combobox(row, textvariable=self.load_conc_var, values=["5", "10", "20", "50", "100"], state="readonly", width=5, style="App.TCombobox", font=ui.font(9))
        self.load_conc_combo.pack(side="left", padx=(6, 0))
        self._load_widgets += [self.load_method_combo, self.load_conc_combo]

        row2 = tk.Frame(inner, bg=ui.CARD)
        row2.pack(fill="x", pady=(8, 0))
        tk.Label(row2, text="时长", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD).pack(side="left")
        self.load_dur_combo = ttk.Combobox(row2, textvariable=self.load_dur_var, values=["5 秒", "10 秒", "15 秒", "30 秒"], state="readonly", width=7, style="App.TCombobox", font=ui.font(9))
        self.load_dur_combo.pack(side="left", padx=(6, 0))
        tk.Label(row2, text="单请求超时 5 秒", font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD).pack(side="left", padx=(12, 0))
        self._load_widgets.append(self.load_dur_combo)

        tk.Label(inner, text="JSON 请求体（POST 可选）", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD).pack(anchor="w", pady=(8, 3))
        self.load_body_entry = tk.Entry(
            inner, textvariable=self.load_body_var, font=ui.font(8), relief="flat", bg="#f8fafc", fg=ui.TEXT,
            disabledbackground="#f1f5f9", disabledforeground="#94a3b8", insertbackground=ui.TEXT,
            highlightthickness=1, highlightbackground="#dbe3ef", highlightcolor=LOAD_ACCENT,
        )
        self.load_body_entry.pack(fill="x", ipady=4)
        self._load_widgets.append(self.load_body_entry)

        self.btn_load_start = ui.hover_button(inner, "▶  开始压测", self._start_loadtest, bg=LOAD_ACCENT, hover="#3730a3", size=11, padx=18, pady=9)
        self.btn_load_start.pack(fill="x", pady=(14, 6))
        self.btn_load_stop = ui.ghost_button(inner, "■  停止压测", self._stop_loadtest, state="disabled")
        self.btn_load_stop.pack(fill="x", pady=(0, 6))
        self.btn_load_report = ui.ghost_button(inner, "打开压测报告", lambda: _open_file(self._load_report), state="disabled")
        self.btn_load_report.pack(fill="x")

        self.load_progress = ttk.Progressbar(inner, style="App.Horizontal.TProgressbar", maximum=100)
        self.load_progress.pack(fill="x", pady=(14, 3))
        self.load_state = tk.Label(inner, text="就绪，等待开始压测", font=ui.font(8), fg=ui.MUTED, bg=ui.CARD, anchor="w", justify="left", wraplength=268)
        self.load_state.pack(fill="x")
        tip = tk.Frame(inner, bg="#f8fafc", highlightthickness=1, highlightbackground=ui.BORDER)
        tip.pack(fill="x", pady=(12, 0))
        tk.Label(tip, text="线程并发 + 每线程独立连接池，输出 QPS、成功率、P50/P90/P95/P99、逐秒吞吐与错误样本。\n演示默认压测 GET /api/products；可切换 POST /api/login 等接口。",
                 font=ui.font(8), fg=ui.MUTED, bg="#f8fafc", justify="left", anchor="w", wraplength=238, padx=10, pady=8).pack(fill="x")

        # ---------------- 右侧 ----------------
        right = tk.Frame(tab, bg=ui.BG)
        right.grid(row=0, column=1, sticky="nsew", pady=(4, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)

        stat_row = tk.Frame(right, bg=ui.BG)
        stat_row.grid(row=0, column=0, sticky="ew")
        for i in range(4):
            stat_row.grid_columnconfigure(i, weight=1, uniform="lstat")
        self.lstat_qps = ui.StatCard(stat_row, "实时 QPS", "--", accent=LOAD_ACCENT, sub="请求 / 秒")
        self.lstat_total = ui.StatCard(stat_row, "累计请求", "--", accent=ui.CYAN, sub="成功 / 失败")
        self.lstat_err = ui.StatCard(stat_row, "错误率", "--", accent=ui.RED, sub="阈值 ≤ 5%")
        self.lstat_avg = ui.StatCard(stat_row, "平均响应", "--", accent=ui.GREEN, sub="毫秒")
        self._load_cards = [self.lstat_qps, self.lstat_total, self.lstat_err, self.lstat_avg]
        for i, card in enumerate(self._load_cards):
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 5, 0))

        self.load_verdict = tk.Label(right, text="等待开始压测…", font=ui.font(10, "bold"), bg="#ffffff", fg=ui.MUTED, anchor="w", padx=16, pady=11, highlightthickness=1, highlightbackground=ui.BORDER)
        self.load_verdict.grid(row=1, column=0, sticky="ew", pady=(10, 0))

        chart_card = ui.card(right)
        chart_card.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        chart_card.grid_rowconfigure(1, weight=1)
        chart_card.grid_columnconfigure(0, weight=1)
        head = tk.Frame(chart_card, bg=ui.CARD)
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(10, 0))
        ui.section_title(head, "实时 QPS 曲线", "每 0.35 秒采样一次", accent=LOAD_ACCENT).pack(side="left")
        self.load_chart = tk.Canvas(chart_card, bg=ui.CARD, highlightthickness=0, height=280)
        self.load_chart.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.load_chart.bind("<Configure>", lambda e: self._draw_load_chart())

    # ----------------------------------------------------------------------------------
    def _on_load_mode_change(self):
        if self._load_running:
            return
        if self.load_mode_var.get() == "demo":
            if self.load_target_var.get().startswith("http"):
                self.load_target_var.set("/api/products")
        else:
            if self.load_target_var.get().startswith("/"):
                self.load_target_var.set("http://127.0.0.1:8765/api/health")

    def _set_load_state(self, running: bool):
        self.btn_load_start.configure(state="disabled" if running else "normal")
        self.btn_load_stop.configure(state="normal" if running else "disabled")
        self.btn_load_report.configure(state="disabled" if (running or not self._load_report) else "normal")
        for w in self._load_widgets:
            if isinstance(w, tk.Radiobutton) or w in (self.load_target_entry, self.load_body_entry):
                w.configure(state="disabled" if running else "normal")
            else:
                w.configure(state="disabled" if running else "readonly")

    def _start_loadtest(self):
        if self._load_running:
            return
        if getattr(self, "_running", False):
            messagebox.showinfo("提示", "自动化测试正在执行中，请等待结束或先停止后再开始压测。", parent=self)
            return
        mode = self.load_mode_var.get()
        target = self.load_target_var.get().strip()
        if mode == "custom":
            if not target.startswith(("http://", "https://")):
                messagebox.showwarning("地址无效", "自定义压测目标需为完整 URL，例如 http://127.0.0.1:8765/api/health", parent=self)
                return
        elif not target:
            messagebox.showwarning("缺少路径", "请输入演示站点内的请求路径，例如 /api/products", parent=self)
            return
        method = self.load_method_var.get().upper()
        json_body = None
        raw_body = self.load_body_var.get().strip()
        if raw_body:
            try:
                json_body = json.loads(raw_body)
            except json.JSONDecodeError as exc:
                messagebox.showwarning("请求体无效", f"JSON 请求体格式错误：{exc}", parent=self)
                return
        try:
            concurrency = int(self.load_conc_var.get())
            duration = float(self.load_dur_var.get().replace(" 秒", "").strip())
        except ValueError:
            messagebox.showwarning("配置错误", "并发数或时长格式不正确", parent=self)
            return

        self._load_running = True
        self._load_stop = threading.Event()
        self._load_report = ""
        self._load_history = []
        self._load_duration = duration
        self._set_load_state(True)
        self.load_progress.configure(value=0)
        self.load_state.configure(text="正在启动压测…")
        self.load_verdict.configure(text="压测进行中，实时统计持续更新…", bg="#ffffff", fg=ui.MUTED)
        for card in self._load_cards:
            card.reset()
        self._draw_load_chart()
        run_dir = _unique_dir(LOAD_REPORTS_DIR, "loadtest")
        stop = self._load_stop
        q = self.q
        timeout = 5.0

        def worker():
            httpd = None
            try:
                if mode == "demo":
                    httpd, base, _ = start_server_in_thread()
                    path = target if target.startswith("/") else "/" + target
                    url = base + path
                else:
                    url = target

                def progress_cb(stats: dict):
                    q.put({"type": "load_progress", "stats": stats})

                result = run_loadtest(
                    url, method=method, headers={"User-Agent": "SoftAutoTest-LoadTest/1.1"}, json_body=json_body,
                    concurrency=concurrency, duration=duration, timeout=timeout, stop_event=stop, progress_cb=progress_cb,
                )
                report = ""
                try:
                    report = build_loadtest_report(result, run_dir)
                except Exception as exc:  # noqa: BLE001
                    q.put({"type": "load_log", "message": f"生成压测报告失败：{exc}"})
                q.put({"type": "load_done", "result": result, "report": report})
            except Exception as exc:  # noqa: BLE001
                q.put({"type": "load_fatal", "message": f"压测启动失败：{exc}"})
            finally:
                if httpd is not None:
                    try:
                        httpd.shutdown()
                        httpd.server_close()
                    except Exception:  # noqa: BLE001
                        pass

        threading.Thread(target=worker, daemon=True).start()

    def _stop_loadtest(self):
        if self._load_running:
            self._load_stop.set()
            self.btn_load_stop.configure(state="disabled")
            self.load_state.configure(text="正在停止压测，等待在途请求结束…")

    def _handle_load_event(self, ev: dict):
        t = ev.get("type")
        if t == "load_progress":
            s = ev.get("stats", {})
            elapsed, total, success, failed = s.get("elapsed", 0.0), s.get("total", 0), s.get("success", 0), s.get("failed", 0)
            self._load_history.append((elapsed, s.get("qps", 0.0), failed))
            err_rate = (failed / total * 100.0) if total else 0.0
            self.lstat_qps.set(f"{s.get('qps', 0.0):.1f}")
            self.lstat_total.set(str(total), f"成功 {success} / 失败 {failed}")
            self.lstat_err.set(f"{err_rate:.2f}%", color=None if failed == 0 else (ui.RED if err_rate > 5 else ui.AMBER))
            self.lstat_avg.set(f"{s.get('avg_ms', 0.0):.1f} ms")
            self.load_progress.configure(value=min(100, elapsed / max(0.1, self._load_duration) * 100))
            self.load_state.configure(text=f"压测进行中 · 已运行 {elapsed:.1f}s / {self._load_duration:.0f}s · 累计 {total} 请求")
            self._draw_load_chart()
        elif t == "load_done":
            self._load_running = False
            result = ev.get("result")
            self._load_report = ev.get("report", "")
            if result is not None:
                self.lstat_qps.set(f"{result.qps}")
                self.lstat_total.set(str(result.total_requests), f"成功 {result.success_requests} / 失败 {result.failed_requests}")
                self.lstat_err.set(f"{result.error_rate}%", color=None if result.error_rate == 0 else (ui.RED if result.error_rate > 5 else ui.AMBER))
                self.lstat_avg.set(f"{result.avg_ms} ms", f"P95 {result.p95_ms} / P99 {result.p99_ms} ms")
                bg, fg, ico = {
                    "ok": ("#ecfdf5", "#047857", "✓"), "warn": ("#fffbeb", "#b45309", "!"), "bad": ("#fef2f2", "#b91c1c", "✗"),
                }.get(result.level, ("#ecfdf5", "#047857", "✓"))
                title = {"ok": "压测结果良好", "warn": "压测完成，存在关注项", "bad": "压测结果异常"}.get(result.level, "压测完成")
                self.load_verdict.configure(text=f"{ico}  {title}：{result.total_requests} 请求，QPS {result.qps}，成功率 {100 - result.error_rate:.2f}%，P95 {result.p95_ms} ms", bg=bg, fg=fg)
                self.load_progress.configure(value=100)
                self.load_state.configure(text=("已停止 · 已采集数据并生成报告" if result.stopped else "压测完成 · 报告已生成"))
            self._draw_load_chart()
            self._set_load_state(False)
            if self._load_report and getattr(self, "auto_open_var", None) is not None and self.auto_open_var.get():
                self.after(220, lambda: _open_file(self._load_report))
        elif t == "load_fatal":
            self._load_running = False
            self._set_load_state(False)
            self.load_state.configure(text="压测启动失败")
            self.load_verdict.configure(text=f"✗  {ev.get('message', '未知错误')}", bg="#fef2f2", fg="#b91c1c")
            messagebox.showerror("压测失败", ev.get("message", "未知错误"), parent=self)
        elif t == "load_log":
            self.load_state.configure(text=ev.get("message", ""))

    def _draw_load_chart(self):
        cv = self.load_chart
        try:
            w, h = cv.winfo_width(), cv.winfo_height()
        except tk.TclError:
            return
        if w < 60 or h < 60:
            w, h = 720, 280
        cv.delete("all")
        L, R, T, B = 50, 22, 20, 30
        pw, ph = w - L - R, h - T - B
        hist = self._load_history
        max_qps = max([q for _, q, _ in hist] + [10.0])
        y_max = max(20.0, max_qps * 1.25)
        dur = max(self._load_duration, 1.0)
        for i in range(5):
            val = y_max * i / 4
            y = T + (1 - i / 4) * ph
            cv.create_line(L, y, w - R, y, fill="#eef2f7")
            cv.create_text(L - 8, y, text=f"{val:.0f}", anchor="e", fill="#94a3b8", font=("Segoe UI", 8))
        for frac in (0, 0.25, 0.5, 0.75, 1.0):
            x = L + frac * pw
            cv.create_line(x, T, x, T + ph, fill="#f8fafc")
            cv.create_text(x, h - 14, text=f"{frac * dur:.0f}s", fill="#94a3b8", font=("Segoe UI", 8))
        if not hist:
            cv.create_text((L + w - R) / 2, T + ph / 2, text="点击左侧「开始压测」，实时 QPS 曲线将在这里绘制", fill="#94a3b8", font=ui.font(9))
            return

        def sx(t):
            return L + min(1.0, t / dur) * pw

        def sy(v):
            return T + (1 - min(v, y_max) / y_max) * ph

        pts = [(sx(t), sy(q)) for t, q, _ in hist]
        poly = [L, T + ph]
        for x, y in pts:
            poly += [x, y]
        poly += [pts[-1][0], T + ph]
        cv.create_polygon(*poly, fill="#eef2ff", outline="")
        if len(pts) >= 2:
            flat = [c for p in pts for c in p]
            cv.create_line(*flat, fill=LOAD_ACCENT, width=3, capstyle="round", joinstyle="round")
        for x, y in pts[-80:]:
            cv.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#ffffff", outline=LOAD_ACCENT, width=2)
        lx, ly = pts[-1]
        cv.create_text(min(lx, w - R - 6), max(T + 4, ly - 12), text=f"{hist[-1][1]:.1f} QPS", anchor="e", fill=LOAD_ACCENT, font=ui.font(9, "bold"))
