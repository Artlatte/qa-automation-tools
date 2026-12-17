# -*- coding: utf-8 -*-
"""SoftAutoTest 图形工作台：用例勾选、运行配置、执行日志、一键出报告。"""
from __future__ import annotations

import glob
import os
import queue
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from common import ui
from .loadtest_ui import LoadTestMixin
from .report import build_report
from .runner import CASES_DIR, REPORTS_DIR, SoftRunner, load_case

ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
CYAN = "#0891b2"


def _open_report(path: str):
    if path and os.path.exists(path):
        webbrowser.open(Path(path).resolve().as_uri())


def _unique_dir(parent: str, prefix: str) -> str:
    os.makedirs(parent, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(parent, f"{prefix}_{stamp}")
    n = 2
    while os.path.exists(path):
        path = os.path.join(parent, f"{prefix}_{stamp}_{n}")
        n += 1
    return path


class SoftAutoTestApp(LoadTestMixin, tk.Tk):
    def __init__(self, auto_open: bool = True):
        super().__init__()
        self.title("SoftAutoTest · 软件自动化测试工作台")
        self.configure(bg=ui.BG)
        self.minsize(1120, 720)
        ui.center_window(self, 1200, 790)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.q: queue.Queue = queue.Queue()
        self._running = False
        self._stop = threading.Event()
        self._last_report = ""
        self._selected_paths: list[str] = []
        self._case_items: list[dict] = []
        self._case_vars: list[tk.BooleanVar] = []
        self._case_checks: list[tk.Checkbutton] = []
        self._steps_total = 0
        self._steps_done = 0
        self._steps_passed = 0
        self._steps_failed = 0
        self._case_results: list[dict] = []

        self.site_mode_var = tk.StringVar(value="demo")
        self.url_var = tk.StringVar(value="http://127.0.0.1:8765")
        self.db_var = tk.StringVar(value="")
        self.headed_var = tk.BooleanVar(value=True)
        self.auto_open_var = tk.BooleanVar(value=auto_open)
        self.selected_text = tk.StringVar(value="")
        self.progress_text = tk.StringVar(value="就绪，等待开始执行")
        self._radio_buttons: list[tk.Radiobutton] = []
        self._init_loadtest_state()

        ui.style_ttk(self, accent=ACCENT)
        self._build_header()
        self._build_body()
        self._load_cases()
        self._update_selected()
        self.after(60, self._drain_queue)

    # ==================================================================================
    # 顶部
    # ==================================================================================
    def _build_header(self):
        bar = tk.Frame(self, bg="#081326", height=66)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        left = tk.Frame(bar, bg="#081326")
        left.pack(side="left", padx=18, pady=10)
        tk.Label(left, text="SA", font=ui.font(15, "bold"), bg=ACCENT, fg="white", width=3, pady=4).pack(side="left")
        titles = tk.Frame(left, bg="#081326")
        titles.pack(side="left", padx=12)
        tk.Label(titles, text="SoftAutoTest", font=ui.font(15, "bold"), fg="white", bg="#081326").pack(anchor="w")
        tk.Label(titles, text="软件自动化测试工作台  ·  Web UI（Playwright）× REST API（requests）× SQL 校验  ·  接口压测  ·  YAML 驱动",
                 font=ui.font(8), fg="#94a3b8", bg="#081326").pack(anchor="w")
        right = tk.Frame(bar, bg="#081326")
        right.pack(side="right", padx=18)
        for text in ("UI + API + SQL", "接口压测", "YAML 驱动", "HTML 报告"):
            tk.Label(right, text=text, font=ui.font(8), bg="#1e293b", fg="#93c5fd", padx=8, pady=4).pack(side="left", padx=3)
        tk.Label(right, text="v1.1.0", font=ui.font(8, "bold"), bg="#1e3a8a", fg="#dbeafe", padx=8, pady=4).pack(side="left", padx=(3, 0))

    # ==================================================================================
    # 主体
    # ==================================================================================
    def _build_body(self):
        wrap = tk.Frame(self, bg=ui.BG)
        wrap.pack(fill="both", expand=True, padx=16, pady=(8, 12))
        self.notebook = ttk.Notebook(wrap, style="App.TNotebook")
        self.notebook.pack(fill="both", expand=True)
        self.tab_run = tk.Frame(self.notebook, bg=ui.BG)
        self.tab_load = tk.Frame(self.notebook, bg=ui.BG)
        self.tab_guide = tk.Frame(self.notebook, bg=ui.BG)
        self.notebook.add(self.tab_run, text="  ① 自动化测试  ")
        self.notebook.add(self.tab_load, text="  ② 接口压测  ")
        self.notebook.add(self.tab_guide, text="  ③ 使用指南  ")
        self._build_run_tab()
        self._build_loadtest_tab()
        self._build_guide_tab()

    def _build_run_tab(self):
        tab = self.tab_run
        tab.grid_columnconfigure(0, minsize=408)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        left = tk.Frame(tab, bg=ui.BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=(4, 0))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(0, weight=1)

        # ---------------- 用例列表 ----------------
        cases_card = ui.card(left)
        cases_card.grid(row=0, column=0, sticky="nsew")
        head = tk.Frame(cases_card, bg=ui.CARD)
        head.pack(fill="x", padx=14, pady=(10, 4))
        ui.section_title(head, "测试用例", "cases/*.yaml", accent=ACCENT).pack(side="left")
        self.selected_label = tk.Label(head, textvariable=self.selected_text, font=ui.font(9), fg=ui.MUTED, bg=ui.CARD)
        self.selected_label.pack(side="right")
        ui.ghost_button(head, "清空", self._clear_all, padx=8, pady=2).pack(side="right", padx=(0, 12))
        ui.ghost_button(head, "全选", self._select_all, padx=8, pady=2).pack(side="right", padx=(0, 6))
        list_wrap = tk.Frame(cases_card, bg=ui.CARD)
        list_wrap.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.case_canvas = tk.Canvas(list_wrap, bg=ui.CARD, highlightthickness=0, height=226)
        self.case_canvas.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(list_wrap, orient="vertical", command=self.case_canvas.yview, style="App.Vertical.TScrollbar")
        sb.pack(side="right", fill="y")
        self.case_canvas.configure(yscrollcommand=sb.set)
        self.case_inner = tk.Frame(self.case_canvas, bg=ui.CARD)
        self._case_win = self.case_canvas.create_window((0, 0), window=self.case_inner, anchor="nw")
        self.case_inner.bind("<Configure>", lambda e: self.case_canvas.configure(scrollregion=self.case_canvas.bbox("all")))
        self.case_canvas.bind("<Configure>", lambda e: self.case_canvas.itemconfigure(self._case_win, width=e.width))
        self.case_canvas.bind("<Enter>", lambda e: self.case_canvas.bind_all("<MouseWheel>", self._on_wheel))
        self.case_canvas.bind("<Leave>", lambda e: self.case_canvas.unbind_all("<MouseWheel>"))

        # ---------------- 运行配置 ----------------
        cfg = ui.card(left)
        cfg.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        inner = tk.Frame(cfg, bg=ui.CARD)
        inner.pack(fill="x", padx=14, pady=10)
        ui.section_title(inner, "运行配置", accent=ACCENT).pack(anchor="w")
        for value, text in (("demo", "内置演示站点（星云商城 · 每用例独立数据）"), ("custom", "自定义被测地址（不再自动启动演示站点）")):
            rb = tk.Radiobutton(
                inner, text=text, value=value, variable=self.site_mode_var, command=self._on_site_mode_change,
                bg=ui.CARD, activebackground=ui.CARD, selectcolor=ui.CARD, font=ui.font(9),
                fg=ui.TEXT, highlightthickness=0, bd=0, cursor="hand2", anchor="w",
            )
            rb.pack(fill="x", pady=(5, 0))
            self._radio_buttons.append(rb)
        url_row = tk.Frame(inner, bg=ui.CARD)
        url_row.pack(fill="x", pady=(7, 0))
        tk.Label(url_row, text="地址", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD, width=5, anchor="w").pack(side="left")
        self.url_entry = tk.Entry(
            url_row, textvariable=self.url_var, font=ui.font(9), relief="flat", bg="#f8fafc", fg=ui.TEXT,
            disabledbackground="#f1f5f9", disabledforeground="#94a3b8", insertbackground=ui.TEXT,
            highlightthickness=1, highlightbackground="#dbe3ef", highlightcolor=ACCENT,
        )
        self.url_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.url_entry.configure(state="disabled")

        db_row = tk.Frame(inner, bg=ui.CARD)
        db_row.pack(fill="x", pady=(5, 0))
        tk.Label(db_row, text="数据库", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD, width=5, anchor="w").pack(side="left")
        self.db_entry = tk.Entry(
            db_row, textvariable=self.db_var, font=ui.font(8), relief="flat", bg="#f8fafc", fg=ui.TEXT,
            disabledbackground="#f1f5f9", disabledforeground="#94a3b8", insertbackground=ui.TEXT,
            highlightthickness=1, highlightbackground="#dbe3ef", highlightcolor=ACCENT,
        )
        self.db_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.db_entry.configure(state="disabled")
        tk.Label(inner, text="SQL 校验用 DSN（自定义模式可选）：sqlite:///D:/data/app.db 或 mysql://user:pass@host:3306/db；演示模式自动注入站点 SQLite 库",
                 font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD, anchor="w", justify="left", wraplength=375).pack(fill="x", pady=(2, 0))

        opt_row = tk.Frame(inner, bg=ui.CARD)
        opt_row.pack(fill="x", pady=(6, 0))
        self.headed_cb = tk.Checkbutton(
            opt_row, text="显示浏览器界面（演示模式，执行过程更直观）", variable=self.headed_var,
            bg=ui.CARD, activebackground=ui.CARD, selectcolor=ui.CARD, font=ui.font(9),
            fg=ui.TEXT, highlightthickness=0, bd=0, cursor="hand2",
        )
        self.headed_cb.pack(anchor="w")
        self.auto_open_cb = tk.Checkbutton(
            opt_row, text="完成后自动打开 HTML 测试报告", variable=self.auto_open_var,
            bg=ui.CARD, activebackground=ui.CARD, selectcolor=ui.CARD, font=ui.font(9),
            fg=ui.TEXT, highlightthickness=0, bd=0, cursor="hand2",
        )
        self.auto_open_cb.pack(anchor="w", pady=(2, 0))

        btn_row = tk.Frame(inner, bg=ui.CARD)
        btn_row.pack(fill="x", pady=(10, 0))
        self.btn_start = ui.hover_button(btn_row, "▶  开始执行", self._start_run, bg=ACCENT, hover=ACCENT_DARK, size=11, padx=18, pady=8)
        self.btn_start.pack(side="left")
        self.btn_stop = ui.ghost_button(btn_row, "■  停止", self._stop_run, padx=12, pady=8, state="disabled")
        self.btn_stop.pack(side="left", padx=(8, 0))
        self.btn_report = ui.ghost_button(btn_row, "打开测试报告", lambda: _open_report(self._last_report), padx=12, pady=8, state="disabled")
        self.btn_report.pack(side="left", padx=(8, 0))

        self.progress = ttk.Progressbar(inner, style="App.Horizontal.TProgressbar", maximum=100)
        self.progress.pack(fill="x", pady=(12, 2))
        tk.Label(inner, textvariable=self.progress_text, font=ui.font(8), fg=ui.MUTED, bg=ui.CARD, anchor="w", justify="left", wraplength=370).pack(fill="x", pady=(2, 0))

        # ---------------- 右侧：概览 + 日志 ----------------
        right = tk.Frame(tab, bg=ui.BG)
        right.grid(row=0, column=1, sticky="nsew", pady=(4, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        stat_row = tk.Frame(right, bg=ui.BG)
        stat_row.grid(row=0, column=0, sticky="ew")
        for i in range(4):
            stat_row.grid_columnconfigure(i, weight=1, uniform="stat")
        self.stat_cases = ui.StatCard(stat_row, "用例进度", "--", accent=ACCENT, sub="已完成 / 已选")
        self.stat_pass = ui.StatCard(stat_row, "通过用例", "--", accent=ui.GREEN, sub="全部步骤通过")
        self.stat_fail = ui.StatCard(stat_row, "失败用例", "--", accent=ui.RED, sub="存在失败步骤")
        self.stat_rate = ui.StatCard(stat_row, "步骤通过率", "--", accent=CYAN, sub="0 / 0 步")
        for i, card in enumerate((self.stat_cases, self.stat_pass, self.stat_fail, self.stat_rate)):
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 5, 0))

        self.console = ui.LogConsole(right, height=20)
        self.console.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self.console.write("欢迎使用 SoftAutoTest 软件自动化测试工作台。", "accent")
        self.console.write("已加载 cases/ 下的演示用例，覆盖 UI（Playwright）、接口（requests）与数据库 SQL 校验；被测系统为内置演示站点「星云商城」。", "dim")
        self.console.write("默认勾选全部用例，点击左侧「开始执行」即可看到浏览器自动操作并生成测试报告；「接口压测」页可做 QPS / 响应时间分位压测。", "dim")

    def _build_guide_tab(self):
        tab = self.tab_guide
        tab.grid_columnconfigure(0, weight=45, uniform="guide")
        tab.grid_columnconfigure(1, weight=55, uniform="guide")
        tab.grid_rowconfigure(0, weight=1)

        left = ui.card(tab)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(4, 0))
        lf = tk.Frame(left, bg=ui.CARD)
        lf.pack(fill="both", expand=True, padx=18, pady=14)
        ui.section_title(lf, "五步掌握 SoftAutoTest", accent=ACCENT).pack(anchor="w", pady=(0, 6))
        items = [
            ("1", "零配置体验", "默认勾选全部 7 条用例，内置演示站点「星云商城」随用例自动启动（SQLite + 随机端口），无需手工部署被测系统。"),
            ("2", "看见自动化", "保持勾选「显示浏览器界面」，执行时弹出真实浏览器逐步骤操作：登录、搜索、加购、改量、下单、校验错误提示。"),
            ("3", "UI / API / DB 三层校验", "type: ui 用 Playwright 操作真实浏览器；type: api 用 requests 调接口并用 JSONPath 断言；api 用例中的 db 步骤直接执行 SQL 校验订单、订单明细与购物车落库数据。"),
            ("4", "稳定可重复", "每条用例使用独立干净实例（独立 SQLite 库文件与随机端口），用例之间互不污染；数据库断言自动注入当前实例的 SQLite 连接。"),
            ("5", "压测与工程化", "「接口压测」页支持并发 QPS / P95 / P99 压测与报告；回归输出 report.html、result.json、junit.xml，可接入 pytest 与 CI 流水线。"),
        ]
        for num, title, text in items:
            row = tk.Frame(lf, bg=ui.CARD)
            row.pack(fill="x", pady=5)
            tk.Label(row, text=num, font=ui.font(10, "bold"), bg="#dbeafe", fg="#1d4ed8", width=3, pady=3).pack(side="left", anchor="n")
            body = tk.Frame(row, bg=ui.CARD)
            body.pack(side="left", fill="x", expand=True, padx=(10, 0))
            tk.Label(body, text=title, font=ui.font(10, "bold"), fg=ui.TEXT, bg=ui.CARD, anchor="w").pack(fill="x")
            tk.Label(body, text=text, font=ui.font(9), fg=ui.MUTED, bg=ui.CARD, anchor="w", justify="left", wraplength=385).pack(fill="x", pady=(2, 0))
        tk.Label(lf, text="提示：reports/latest.html 指向最近一次测试报告，junit.xml 可接入 Jenkins / GitLab CI / GitHub Actions；tests_pytest/ 下提供 pytest 用例封装与数据驱动示例。",
                 font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD, anchor="w", justify="left", wraplength=410).pack(side="bottom", pady=(6, 0))

        right = ui.card(tab)
        right.grid(row=0, column=1, sticky="nsew", pady=(4, 0))
        rf = tk.Frame(right, bg=ui.CARD)
        rf.pack(fill="both", expand=True, padx=18, pady=14)
        ui.section_title(rf, "YAML 关键字速查", "UI 与接口统一用 steps 描述", accent=ACCENT).pack(anchor="w", pady=(0, 4))
        rows = [
            ("goto / reload", "打开相对路径或完整 URL / 刷新页面"),
            ("fill / click / press", "输入文本 / 点击元素 / 按下按键，参数为 CSS 选择器"),
            ("expect_text", "[选择器, 文本] 轮询断言元素文本包含指定内容"),
            ("expect_visible / hidden", "断言元素可见 / 不可见（支持等待，适合弹窗、抽屉）"),
            ("expect_disabled / enabled", "断言按钮禁用 / 可用，例如空购物车不可结算"),
            ("expect_value / url / title", "断言输入框值 / 当前 URL 包含 / 页面标题包含"),
            ("wait / screenshot", "等待指定秒数 / 记录截图检查点（每步自动截图）"),
            ("API 步骤", "request: {method, url, headers, params, json} + assert_status / assert_json / save"),
            ("db 步骤", "db: {sql, params} + assert_row / assert_rows / assert_rowcount / save"),
        ]
        table = tk.Frame(rf, bg=ui.CARD)
        table.pack(fill="x", pady=(4, 0))
        for i, (act, desc) in enumerate(rows):
            bg = "#f8fafc" if i % 2 == 0 else ui.CARD
            r = tk.Frame(table, bg=bg)
            r.pack(fill="x")
            tk.Label(r, text=act, font=("Consolas", 8, "bold"), fg="#1d4ed8", bg=bg, anchor="w", width=26, padx=6, pady=4).pack(side="left")
            tk.Label(r, text=desc, font=ui.font(9), fg="#475569", bg=bg, anchor="w", justify="left", wraplength=285).pack(side="left", fill="x", expand=True, pady=4)
        tk.Label(rf, text="示例（节选）：", font=ui.font(9, "bold"), fg=ui.TEXT, bg=ui.CARD, anchor="w").pack(anchor="w", pady=(12, 4))
        sample = tk.Text(rf, height=11, bg="#0b1220", fg="#cbd5e1", relief="flat", font=("Consolas", 9), padx=12, pady=8, wrap="none", bd=0, highlightthickness=0)
        sample.pack(fill="both", expand=True)
        sample.insert("end",
                      "name: 加购改量与下单主流程\n"
                      "type: ui          # ui=浏览器  api=接口 + 数据库\n"
                      "steps:\n"
                      "  - goto: \"/\"\n"
                      "  - fill: [\"#username\", \"admin\"]\n"
                      "  - click: \"#btn-login\"\n"
                      "  - click: \"[data-id='1'] .btn-add\"\n"
                      "  - expect_text: [\"#cart-total\", \"¥299.00\"]\n"
                      "  - screenshot: \"购物车金额\"\n"
                      "# API + DB 用例：\n"
                      "  - request: {method: POST, url: /api/orders, json: {...}}\n"
                      "    assert_status: 201\n"
                      "    save: {order_id: \"$.id\"}\n"
                      "  - db:\n"
                      "      sql: \"SELECT total, status FROM orders WHERE id = ?\"\n"
                      "      params: [\"${order_id}\"]\n"
                      "    assert_row: {total: 299.0, status: 已支付}\n")
        sample.configure(state="disabled")

    def _on_wheel(self, event):
        try:
            self.case_canvas.yview_scroll(int(-event.delta / 120), "units")
        except tk.TclError:
            pass

    # ==================================================================================
    # 用例列表
    # ==================================================================================
    def _load_cases(self):
        paths = sorted(glob.glob(os.path.join(CASES_DIR, "*.yaml")))
        for idx, path in enumerate(paths):
            try:
                data = load_case(path)
                title, ctype, tags, steps, desc, err = data["name"], data["type"], list(data.get("tags") or []), len(data["steps"]), data.get("description", ""), ""
            except Exception as exc:  # noqa: BLE001
                data, title, ctype, tags, steps, desc, err = None, os.path.basename(path), "ui", ["配置错误"], 0, str(exc), str(exc)
            item = {"path": path, "case": data, "title": title, "type": ctype, "tags": tags, "steps": steps, "desc": desc, "error": err}
            self._case_items.append(item)
            var = tk.BooleanVar(value=True)
            self._case_vars.append(var)
            self._add_row(idx, item, var)

    def _add_row(self, idx: int, item: dict, var: tk.BooleanVar):
        row = tk.Frame(self.case_inner, bg=ui.CARD, cursor="hand2")
        row.pack(fill="x", padx=3, pady=1)
        cb = tk.Checkbutton(row, variable=var, bg=ui.CARD, activebackground="#f5f7ff", selectcolor=ui.CARD,
                            highlightthickness=0, bd=0, cursor="hand2", command=self._on_toggle)
        cb.pack(side="left", padx=(6, 2), pady=3)
        is_ui = item["type"] == "ui"
        badge = tk.Label(row, text="UI" if is_ui else "API", font=("Consolas", 8, "bold"),
                         fg="#0369a1" if is_ui else "#92400e", bg="#e0f2fe" if is_ui else "#fef3c7", width=4, pady=1)
        badge.pack(side="left", padx=(2, 7), pady=3)
        name = tk.Label(row, text=item["title"], font=ui.font(9, "bold"), fg=ui.TEXT, bg=ui.CARD, anchor="w", cursor="hand2")
        name.pack(side="left", pady=3)
        steps_lbl = tk.Label(row, text=f"{item['steps']} 步", font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD)
        steps_lbl.pack(side="right", padx=(0, 8))
        self._case_checks.append(cb)

        def toggle(_e=None):
            if self._running:
                return
            var.set(not var.get())
            self._on_toggle()

        for w in (name, steps_lbl):
            w.bind("<Button-1>", toggle)

    def _on_toggle(self):
        if self._running:
            return
        self._update_selected()

    def _update_selected(self):
        total = len(self._case_vars)
        chosen = sum(1 for v in self._case_vars if v.get())
        self.selected_text.set(f"已选 {chosen} / {total}")
        self.stat_cases.set(f"{len(self._case_results)}/{total}" if total else "--", "已完成 / 已选")

    def _select_all(self):
        if self._running:
            return
        for v in self._case_vars:
            v.set(True)
        self._update_selected()

    def _clear_all(self):
        if self._running:
            return
        for v in self._case_vars:
            v.set(False)
        self._update_selected()

    def _on_site_mode_change(self):
        if self._running:
            return
        if self.site_mode_var.get() == "custom":
            self.url_entry.configure(state="normal")
            self.url_entry.focus_set()
            self.db_entry.configure(state="normal")
        else:
            self.url_entry.configure(state="disabled")
            self.db_entry.configure(state="disabled")

    # ==================================================================================
    # 执行
    # ==================================================================================
    def _set_running_state(self, running: bool):
        self.btn_start.configure(state="disabled" if running else "normal")
        self.btn_stop.configure(state="normal" if running else "disabled")
        self.btn_report.configure(state="disabled" if (running or not self._last_report) else "normal")
        state = "disabled" if running else "normal"
        for rb in self._radio_buttons:
            rb.configure(state=state)
        for cb in self._case_checks:
            cb.configure(state=state)
        self.headed_cb.configure(state=state)
        editable = "normal" if (not running and self.site_mode_var.get() == "custom") else "disabled"
        self.url_entry.configure(state=editable)
        self.db_entry.configure(state=editable)

    def _start_run(self):
        if self._running:
            return
        if self._load_running:
            messagebox.showinfo("提示", "接口压测正在进行中，请等待压测结束或先停止压测。", parent=self)
            return
        chosen = [item for item, var in zip(self._case_items, self._case_vars) if var.get()]
        if not chosen:
            messagebox.showinfo("提示", "请至少勾选一条测试用例。", parent=self)
            return
        demo_mode = self.site_mode_var.get() == "demo"
        base_url = ""
        if not demo_mode:
            base_url = self.url_var.get().strip()
            if not base_url.startswith(("http://", "https://")):
                messagebox.showwarning("地址无效", "自定义被测地址需以 http:// 或 https:// 开头，例如 http://127.0.0.1:8765", parent=self)
                return
        self._selected_paths = [item["path"] for item in chosen]
        self._steps_total = sum(item["steps"] for item in chosen)
        self._steps_done = self._steps_passed = self._steps_failed = 0
        self._case_results = []
        self._last_report = ""
        self._running = True
        self._stop = threading.Event()
        self._set_running_state(True)
        self.console.clear()
        self.console.write(f"开始执行：{len(chosen)} 条用例（UI {sum(1 for i in chosen if i['type']=='ui')} / 接口 {sum(1 for i in chosen if i['type']=='api')}），共 {self._steps_total} 步", "accent")
        self.progress.configure(value=0)
        self.progress_text.set("正在启动浏览器与演示站点…")
        for card in (self.stat_cases, self.stat_pass, self.stat_fail, self.stat_rate):
            card.reset()
        run_dir = _unique_dir(REPORTS_DIR, "run")
        paths = list(self._selected_paths)
        headless = not self.headed_var.get()
        stop = self._stop
        q = self.q
        total = self._steps_total
        db_url = self.db_var.get().strip() or None

        def on_event(ev: dict):
            q.put(ev)

        def worker():
            try:
                runner = SoftRunner(
                    base_url=base_url, demo_mode=demo_mode, headless=headless,
                    on_event=on_event, stop_event=stop, report_dir=run_dir,
                    db_url=(db_url if not demo_mode else None),
                )
                run = runner.run(paths)
                report = ""
                try:
                    report = build_report(run, run_dir)
                except Exception as exc:  # noqa: BLE001
                    q.put({"type": "log", "level": "err", "message": f"生成报告失败：{exc}"})
                q.put({"type": "done", "run": run, "report": report, "total": total})
            except Exception as exc:  # noqa: BLE001
                q.put({"type": "fatal", "message": f"执行异常：{exc}"})

        threading.Thread(target=worker, daemon=True).start()

    def _stop_run(self):
        if self._running:
            self._stop.set()
            self.btn_stop.configure(state="disabled")
            self.console.write("已发送停止信号，当前步骤结束后停止…", "warn")

    def _drain_queue(self):
        try:
            while True:
                ev = self.q.get_nowait()
                if str(ev.get("type", "")).startswith("load_"):
                    self._handle_load_event(ev)
                else:
                    self._handle_event(ev)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if self.winfo_exists():
            self.after(60, self._drain_queue)

    def _handle_event(self, ev: dict):
        t = ev.get("type")
        if t == "log":
            self.console.write(ev.get("message", ""), ev.get("level", "info"))
        elif t == "step_start":
            pass
        elif t == "step_end":
            step = ev.get("step", {})
            if step.get("status") in ("PASS", "FAIL", "SKIP"):
                self._steps_done += 1
                if step.get("status") == "PASS":
                    self._steps_passed += 1
                elif step.get("status") == "FAIL":
                    self._steps_failed += 1
                total = max(1, self._steps_total)
                self.progress.configure(value=min(100, self._steps_done / total * 100))
                self.progress_text.set(f"正在执行：{self._steps_done} / {self._steps_total} 步")
                passed_denom = max(1, self._steps_passed + self._steps_failed)
                self.stat_rate.set(f"{self._steps_passed / passed_denom * 100:.1f}%",
                                   f"{self._steps_passed} 通过 / {self._steps_done} 已执行")
        elif t == "case_end":
            case = ev.get("case", {})
            self._case_results.append(case)
            done = len(self._case_results)
            passed = sum(1 for c in self._case_results if c.get("status") == "PASS")
            failed = sum(1 for c in self._case_results if c.get("status") == "FAIL")
            self.stat_cases.set(f"{done}/{len(self._selected_paths)}", "已完成 / 已选")
            self.stat_pass.set(str(passed))
            self.stat_fail.set(str(failed))
        elif t == "done":
            self._running = False
            run = ev.get("run")
            self._last_report = ev.get("report", "")
            if run is not None:
                total = run.total_steps
                self._steps_done = run.passed_steps + run.failed_steps + run.skipped_steps
                self.progress.configure(value=100 if total else 0)
                if run.status == "PASS":
                    self.progress_text.set(f"执行完成：{run.passed_cases}/{len(run.cases)} 条用例通过 · {run.passed_steps}/{total} 步通过 · 耗时 {run.duration_ms / 1000:.1f}s")
                elif run.status == "FAIL":
                    self.progress_text.set(f"执行完成：{run.failed_cases} 条用例失败 · {run.passed_steps}/{total} 步通过 · 耗时 {run.duration_ms / 1000:.1f}s")
                else:
                    self.progress_text.set(f"已停止：完成 {len(run.cases)} 条用例 · 耗时 {run.duration_ms / 1000:.1f}s")
                self.stat_cases.set(f"{len(run.cases)}/{len(self._selected_paths)}", "已完成 / 已选")
                self.stat_pass.set(str(run.passed_cases))
                self.stat_fail.set(str(run.failed_cases))
                rate = run.passed_steps / total * 100 if total else 0
                self.stat_rate.set(f"{rate:.1f}%", f"{run.passed_steps} / {total} 步通过")
                self.console.write("—— 本次自动化测试结束 ——", "accent")
                if self._last_report:
                    self.console.write(f"报告已生成：{self._last_report}", "ok")
                if run.status == "PASS":
                    self.console.write(f"全部通过，共耗时 {run.duration_ms / 1000:.1f} 秒。", "ok")
                elif run.status == "FAIL":
                    self.console.write(f"存在 {run.failed_cases} 条失败用例，请打开报告查看失败步骤截图与响应。", "err")
            self._set_running_state(False)
            if self._last_report and self.auto_open_var.get():
                self.after(220, lambda: _open_report(self._last_report))
        elif t == "fatal":
            self._running = False
            self._set_running_state(False)
            self.console.write(ev.get("message", "未知错误"), "err")
            self.progress_text.set("执行失败，请查看控制台日志")
            messagebox.showerror("执行失败", ev.get("message", "未知错误"), parent=self)

    def _on_close(self):
        if self._running or getattr(self, "_load_running", False):
            if not messagebox.askokcancel("退出", "测试正在执行中，确定要停止并退出吗？", parent=self):
                return
            self._stop.set()
            self._load_stop.set()
        self.destroy()


def main():
    app = SoftAutoTestApp()
    app.mainloop()


if __name__ == "__main__":
    main()
