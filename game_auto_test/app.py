# -*- coding: utf-8 -*-
"""GameAutoTest 图形工作台：设备预览、用例勾选、回归执行、性能采集。"""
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

import cv2
from PIL import Image, ImageTk

from common import ui
from . import perf as perf_mod
from .device import ADBDevice, DemoDevice, DeviceError, create_device, list_adb_devices
from .engine import GameEngine, load_case
from .report import build_report
from .stability_ui import StabilityMixin

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")

ACCENT = "#6d5efc"
ACCENT_DARK = "#5546e0"
CYAN = "#0891b2"
PREVIEW_W, PREVIEW_H = 190, 338

SCENARIOS = [
    ("背包页签高频切换（演示）", "bag"),
    ("大世界跑图（演示）", "world"),
    ("战斗副本技能连放（演示）", "battle"),
]
SCENARIO_ADB = "当前游戏前台运行（ADB 真机）"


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


class GameAutoTestApp(StabilityMixin, tk.Tk):
    def __init__(self, auto_open: bool = True):
        super().__init__()
        self.title("GameAutoTest · 游戏自动化测试工作台")
        self.configure(bg=ui.BG)
        self.minsize(1120, 720)
        ui.center_window(self, 1200, 790)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.q: queue.Queue = queue.Queue()
        self._auto_open = auto_open
        self._running = False
        self._perf_running = False
        self._case_items: list[dict] = []
        self._case_vars: list[tk.BooleanVar] = []
        self._case_rows: list[tk.Frame] = []
        self._case_labels: list[tk.Label] = []
        self._case_tag_labels: list[tk.Label] = []
        self._case_checks: list[tk.Checkbutton] = []
        self._run_stop = threading.Event()
        self._run_steps_total = 0
        self._run_steps_done = 0
        self._case_results: list[dict] = []
        self._selected_paths: list[str] = []
        self._last_report = ""
        self._preview_photo = None
        self._preview_device = None
        self._adb_serial = ""
        self._adb_devices: list[tuple[str, str]] = []
        self._preview_busy = False

        self._perf_stop = threading.Event()
        self._perf_samples: list[dict] = []
        self._perf_duration = 15.0
        self._perf_report = ""

        self.mode_var = tk.StringVar(value="demo")
        self.serial_var = tk.StringVar(value="")
        self.pkg_var = tk.StringVar(value="com.demo.starlight")
        self.scenario_var = tk.StringVar(value=SCENARIOS[0][0])
        self.duration_var = tk.StringVar(value="15 秒")
        self.auto_open_var = tk.BooleanVar(value=auto_open)
        self.status_var = tk.StringVar(value="演示设备就绪 · 720 × 1280")
        self.progress_text = tk.StringVar(value="就绪，等待开始")
        self.selected_text = tk.StringVar(value="")
        self._radio_buttons: list[tk.Radiobutton] = []
        self._run_buttons: list[tk.Button] = []
        self._perf_buttons: list[tk.Button] = []
        self._init_stability_state()

        ui.style_ttk(self, accent=ACCENT)
        self._build_header()
        self._build_body()
        self._load_scripts()
        self._init_preview_device()
        self._refresh_perf_scenarios()
        self._update_selected_count()
        self._draw_perf_chart()
        self.after(60, self._drain_queue)

    # ==================================================================================
    # 顶部栏
    # ==================================================================================
    def _build_header(self):
        bar = tk.Frame(self, bg="#0b1026", height=66)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        left = tk.Frame(bar, bg="#0b1026")
        left.pack(side="left", padx=18, pady=10)
        logo = tk.Label(left, text="GA", font=ui.font(15, "bold"), bg=ACCENT, fg="white", width=3, pady=4)
        logo.pack(side="left")
        titles = tk.Frame(left, bg="#0b1026")
        titles.pack(side="left", padx=12)
        tk.Label(titles, text="GameAutoTest", font=ui.font(15, "bold"), fg="white", bg="#0b1026").pack(anchor="w")
        tk.Label(titles, text="游戏自动化测试工作台  ·  ADB / 模拟设备  ·  OpenCV 图像识别  ·  性能采集  ·  Monkey 稳定性",
                 font=ui.font(8), fg="#94a3b8", bg="#0b1026").pack(anchor="w")
        right = tk.Frame(bar, bg="#0b1026")
        right.pack(side="right", padx=18)
        for text in ("YAML 驱动", "图像识别", "性能采集", "稳定性"):
            tk.Label(right, text=text, font=ui.font(8), bg="#1e293b", fg="#a5b4fc", padx=8, pady=4).pack(side="left", padx=3)
        tk.Label(right, text="v1.1.0", font=ui.font(8, "bold"), bg="#312e81", fg="#e0e7ff", padx=8, pady=4).pack(side="left", padx=(3, 0))

    # ==================================================================================
    # 主体
    # ==================================================================================
    def _build_body(self):
        wrap = tk.Frame(self, bg=ui.BG)
        wrap.pack(fill="both", expand=True, padx=16, pady=(8, 12))
        self.notebook = ttk.Notebook(wrap, style="App.TNotebook")
        self.notebook.pack(fill="both", expand=True)
        self.tab_run = tk.Frame(self.notebook, bg=ui.BG)
        self.tab_perf = tk.Frame(self.notebook, bg=ui.BG)
        self.tab_stab = tk.Frame(self.notebook, bg=ui.BG)
        self.tab_guide = tk.Frame(self.notebook, bg=ui.BG)
        self.notebook.add(self.tab_run, text="  ① 自动化回归  ")
        self.notebook.add(self.tab_perf, text="  ② 性能采集  ")
        self.notebook.add(self.tab_stab, text="  ③ 稳定性测试  ")
        self.notebook.add(self.tab_guide, text="  ④ 使用指南  ")
        self._build_run_tab()
        self._build_perf_tab()
        self._build_stability_tab()
        self._build_guide_tab()

    # ----------------------------------------------------------------------------------
    # Tab 1：自动化回归
    # ----------------------------------------------------------------------------------
    def _build_run_tab(self):
        tab = self.tab_run
        tab.grid_columnconfigure(0, minsize=302)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        # 左侧：设备卡
        left = ui.card(tab)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=(4, 0))
        inner = tk.Frame(left, bg=ui.CARD)
        inner.pack(fill="both", expand=True, padx=14, pady=10)
        ui.section_title(inner, "设备连接", accent=ACCENT).pack(anchor="w")
        mode_row = tk.Frame(inner, bg=ui.CARD)
        mode_row.pack(fill="x", pady=(8, 4))
        for value, text in (("demo", "内置演示设备"), ("adb", "ADB 真机 / 模拟器")):
            rb = tk.Radiobutton(
                mode_row, text=text, value=value, variable=self.mode_var, command=self._on_mode_change,
                bg=ui.CARD, activebackground=ui.CARD, selectcolor=ui.CARD, font=ui.font(9),
                fg=ui.TEXT, highlightthickness=0, bd=0, cursor="hand2",
            )
            rb.pack(side="left", padx=(0, 10))
            self._radio_buttons.append(rb)

        adb_row = tk.Frame(inner, bg=ui.CARD)
        adb_row.pack(fill="x", pady=(4, 2))
        tk.Label(adb_row, text="设备", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD, width=5, anchor="w").pack(side="left")
        self.serial_combo = ttk.Combobox(adb_row, textvariable=self.serial_var, state="disabled", width=15, style="App.TCombobox", font=ui.font(9))
        self.serial_combo.pack(side="left", fill="x", expand=True)
        self.btn_refresh = ui.ghost_button(adb_row, "刷新", self._on_refresh_adb, padx=8, pady=3)
        self.btn_refresh.pack(side="left", padx=(6, 0))

        pkg_row = tk.Frame(inner, bg=ui.CARD)
        pkg_row.pack(fill="x", pady=(4, 2))
        tk.Label(pkg_row, text="包名", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD, width=5, anchor="w").pack(side="left")
        self.pkg_entry = tk.Entry(
            pkg_row, textvariable=self.pkg_var, font=ui.font(9), relief="flat", bg="#f8fafc",
            fg=ui.TEXT, insertbackground=ui.TEXT, highlightthickness=1, highlightbackground="#dbe3ef",
            highlightcolor=ACCENT, disabledbackground="#f1f5f9", disabledforeground="#94a3b8",
        )
        self.pkg_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.pkg_entry.configure(state="disabled")  # 演示模式无需包名

        status_row = tk.Frame(inner, bg=ui.CARD)
        status_row.pack(fill="x", pady=(6, 2))
        self.status_dot = tk.Canvas(status_row, width=12, height=12, bg=ui.CARD, highlightthickness=0)
        self.status_dot.pack(side="left")
        self._dot_id = self.status_dot.create_oval(2, 2, 10, 10, fill=ui.GREEN, outline="")
        self.status_label = tk.Label(status_row, textvariable=self.status_var, font=ui.font(9), fg=ui.MUTED, bg=ui.CARD, anchor="w", wraplength=235, justify="left")
        self.status_label.pack(side="left", padx=(4, 0))

        prev_wrap = tk.Frame(inner, bg=ui.CARD)
        prev_wrap.pack(pady=(8, 2))
        self.preview_canvas = tk.Canvas(prev_wrap, width=PREVIEW_W, height=PREVIEW_H, bg="#0b1026", highlightthickness=0, cursor="hand2")
        self.preview_canvas.pack()
        self.preview_canvas.bind("<Button-1>", self._on_preview_click)
        tk.Label(inner, text="实时预览 · 点击画面可手动操作设备", font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD).pack(anchor="center", pady=(6, 0))

        # 右侧
        right = tk.Frame(tab, bg=ui.BG)
        right.grid(row=0, column=1, sticky="nsew", pady=(4, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(3, weight=1)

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

        # 用例列表卡
        case_card = ui.card(right)
        case_card.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        ch = tk.Frame(case_card, bg=ui.CARD)
        ch.pack(fill="x", padx=14, pady=(9, 4))
        ui.section_title(ch, "测试用例", "脚本目录 game_auto_test/scripts", accent=ACCENT).pack(side="left")
        self.selected_label = tk.Label(ch, textvariable=self.selected_text, font=ui.font(9), fg=ui.MUTED, bg=ui.CARD)
        self.selected_label.pack(side="right")
        ui.ghost_button(ch, "清空", self._clear_all, padx=8, pady=2).pack(side="right", padx=(0, 12))
        ui.ghost_button(ch, "全选", self._select_all, padx=8, pady=2).pack(side="right", padx=(0, 6))

        list_wrap = tk.Frame(case_card, bg=ui.CARD)
        list_wrap.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.case_canvas = tk.Canvas(list_wrap, bg=ui.CARD, highlightthickness=0, height=162)
        self.case_canvas.pack(side="left", fill="both", expand=True)
        self.case_scroll = ttk.Scrollbar(list_wrap, orient="vertical", command=self.case_canvas.yview, style="App.Vertical.TScrollbar")
        self.case_scroll.pack(side="right", fill="y")
        self.case_canvas.configure(yscrollcommand=self.case_scroll.set)
        self.case_inner = tk.Frame(self.case_canvas, bg=ui.CARD)
        self._case_window = self.case_canvas.create_window((0, 0), window=self.case_inner, anchor="nw")
        self.case_inner.bind("<Configure>", lambda e: self.case_canvas.configure(scrollregion=self.case_canvas.bbox("all")))
        self.case_canvas.bind("<Configure>", lambda e: self.case_canvas.itemconfigure(self._case_window, width=e.width))
        self.case_canvas.bind("<Enter>", lambda e: self.case_canvas.bind_all("<MouseWheel>", self._on_case_wheel))
        self.case_canvas.bind("<Leave>", lambda e: self.case_canvas.unbind_all("<MouseWheel>"))

        # 控制区
        ctrl = tk.Frame(right, bg=ui.BG)
        ctrl.grid(row=2, column=0, sticky="ew", pady=(10, 4))
        self.btn_start = ui.hover_button(ctrl, "▶  开始执行", self._start_run, bg=ACCENT, hover=ACCENT_DARK, size=11, padx=20, pady=8)
        self.btn_start.pack(side="left")
        self.btn_stop = ui.ghost_button(ctrl, "■  停止", self._stop_run, padx=14, pady=8, state="disabled")
        self.btn_stop.pack(side="left", padx=(8, 0))
        self.btn_report = ui.ghost_button(ctrl, "打开测试报告", lambda: _open_report(self._last_report), padx=14, pady=8, state="disabled")
        self.btn_report.pack(side="left", padx=(8, 0))
        tk.Checkbutton(
            ctrl, text="完成后自动打开报告", variable=self.auto_open_var, bg=ui.BG, activebackground=ui.BG,
            selectcolor=ui.CARD, font=ui.font(9), fg=ui.MUTED, highlightthickness=0, bd=0, cursor="hand2",
        ).pack(side="right")
        self.progress = ttk.Progressbar(right, style="App.Horizontal.TProgressbar", maximum=100)
        self.progress.grid(row=4, column=0, sticky="ew", pady=(2, 0))
        tk.Label(right, textvariable=self.progress_text, font=ui.font(8), fg=ui.MUTED, bg=ui.BG, anchor="w").grid(row=5, column=0, sticky="w", pady=(2, 6))

        self.console = ui.LogConsole(right, height=10)
        self.console.grid(row=3, column=0, sticky="nsew")
        self.console.write("欢迎使用 GameAutoTest 游戏自动化测试工作台。", "accent")
        self.console.write("默认已勾选全部演示用例，点击「开始执行」即可体验完整回归；切换「ADB 真机」可连接 Android 设备 / 模拟器。", "dim")

    def _on_case_wheel(self, event):
        try:
            self.case_canvas.yview_scroll(int(-event.delta / 120), "units")
        except tk.TclError:
            pass

    # ----------------------------------------------------------------------------------
    # Tab 2：性能采集
    # ----------------------------------------------------------------------------------
    def _build_perf_tab(self):
        tab = self.tab_perf
        tab.grid_columnconfigure(0, minsize=302)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        left = ui.card(tab)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=(4, 0))
        inner = tk.Frame(left, bg=ui.CARD)
        inner.pack(fill="both", expand=True, padx=16, pady=12)
        ui.section_title(inner, "采集设置", accent=CYAN).pack(anchor="w")

        tk.Label(inner, text="测试场景", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD).pack(anchor="w", pady=(14, 4))
        self.scenario_combo = ttk.Combobox(inner, textvariable=self.scenario_var, values=[s[0] for s in SCENARIOS], state="readonly", style="App.TCombobox", font=ui.font(9))
        self.scenario_combo.pack(fill="x")

        tk.Label(inner, text="采集时长", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD).pack(anchor="w", pady=(12, 4))
        self.duration_combo = ttk.Combobox(inner, textvariable=self.duration_var, values=["10 秒", "15 秒", "30 秒", "60 秒"], state="readonly", style="App.TCombobox", font=ui.font(9))
        self.duration_combo.pack(fill="x")

        tk.Label(inner, text="采样间隔   1 秒 / 次（FPS · CPU · 内存 · 电池温度）", font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD).pack(anchor="w", pady=(8, 0))

        self.btn_perf_start = ui.hover_button(inner, "▶  开始采集", self._start_perf, bg=CYAN, hover="#0e7490", size=11, padx=18, pady=9)
        self.btn_perf_start.pack(fill="x", pady=(18, 6))
        self.btn_perf_stop = ui.ghost_button(inner, "■  停止采集", self._stop_perf, state="disabled")
        self.btn_perf_stop.pack(fill="x", pady=(0, 6))
        self.btn_perf_report = ui.ghost_button(inner, "打开性能报告", lambda: _open_report(self._perf_report), state="disabled")
        self.btn_perf_report.pack(fill="x")

        self.perf_progress = ttk.Progressbar(inner, style="App.Horizontal.TProgressbar", maximum=100)
        self.perf_progress.pack(fill="x", pady=(16, 4))
        self.perf_state = tk.Label(inner, text="就绪，等待开始采集", font=ui.font(8), fg=ui.MUTED, bg=ui.CARD, anchor="w")
        self.perf_state.pack(fill="x")

        tip = tk.Frame(inner, bg="#f8fafc", highlightthickness=1, highlightbackground=ui.BORDER)
        tip.pack(fill="x", pady=(18, 0))
        tk.Label(
            tip, text="演示模式使用带真实波动的仿真指标，串起「采集 → 分析 → 图表 → 结论」全流程；\nADB 模式通过 dumpsys 读取真机 FPS / CPU / 内存 / 温度。",
            font=ui.font(8), fg=ui.MUTED, bg="#f8fafc", justify="left", anchor="w", wraplength=238, padx=10, pady=9,
        ).pack(fill="x")

        # 右侧
        right = tk.Frame(tab, bg=ui.BG)
        right.grid(row=0, column=1, sticky="nsew", pady=(4, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)

        stat_row = tk.Frame(right, bg=ui.BG)
        stat_row.grid(row=0, column=0, sticky="ew")
        for i in range(5):
            stat_row.grid_columnconfigure(i, weight=1, uniform="pstat")
        self.pstat_fps = ui.StatCard(stat_row, "平均帧率", "--", accent=ACCENT, sub="FPS")
        self.pstat_min = ui.StatCard(stat_row, "最低帧率", "--", accent=ui.AMBER, sub="严重掉帧 0 次")
        self.pstat_cpu = ui.StatCard(stat_row, "CPU 均值", "--", accent="#f59e0b", sub="峰值 --")
        self.pstat_mem = ui.StatCard(stat_row, "内存峰值", "--", accent=ui.GREEN, sub="增长 --")
        self.pstat_temp = ui.StatCard(stat_row, "最高温度", "--", accent=ui.RED, sub="电池温度")
        self._perf_stat_cards = [self.pstat_fps, self.pstat_min, self.pstat_cpu, self.pstat_mem, self.pstat_temp]
        for i, card in enumerate(self._perf_stat_cards):
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 5, 0))

        self.perf_verdict = tk.Label(right, text="等待开始采集…", font=ui.font(10, "bold"), bg="#ffffff", fg=ui.MUTED, anchor="w", padx=16, pady=11, highlightthickness=1, highlightbackground=ui.BORDER)
        self.perf_verdict.grid(row=1, column=0, sticky="ew", pady=(10, 0))

        chart_card = ui.card(right)
        chart_card.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        chart_card.grid_rowconfigure(1, weight=1)
        chart_card.grid_columnconfigure(0, weight=1)
        ch_head = tk.Frame(chart_card, bg=ui.CARD)
        ch_head.grid(row=0, column=0, sticky="ew", padx=16, pady=(10, 0))
        ui.section_title(ch_head, "实时帧率曲线", "红色虚线为严重掉帧线 30 FPS", accent=CYAN).pack(side="left")
        self.perf_chart_canvas = tk.Canvas(chart_card, bg=ui.CARD, highlightthickness=0, height=280)
        self.perf_chart_canvas.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.perf_chart_canvas.bind("<Configure>", lambda e: self._draw_perf_chart())

    # ----------------------------------------------------------------------------------
    # Tab 3：使用指南
    # ----------------------------------------------------------------------------------
    def _build_guide_tab(self):
        tab = self.tab_guide
        tab.grid_columnconfigure(0, weight=45, uniform="guide")
        tab.grid_columnconfigure(1, weight=55, uniform="guide")
        tab.grid_rowconfigure(0, weight=1)

        left = ui.card(tab)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(4, 0))
        lf = tk.Frame(left, bg=ui.CARD)
        lf.pack(fill="both", expand=True, padx=18, pady=14)
        ui.section_title(lf, "四步开始使用", accent=ACCENT).pack(anchor="w", pady=(0, 8))
        steps = [
            ("1", "零配置体验", "默认使用「内置演示设备」并已勾选全部用例。点击「开始执行」，约 11 秒后自动生成并打开测试报告，每一步都有截图留痕。"),
            ("2", "连接真实设备", "切换到「ADB 真机 / 模拟器」，启动模拟器或连接手机并授权 USB 调试，点击「刷新」选择设备并填写游戏包名。"),
            ("3", "沉淀自己的用例", "把设备截图裁剪成按钮/图标模板放入 game_auto_test/templates/，再到 game_auto_test/scripts/ 新建 YAML 用例即可扩展。"),
            ("4", "性能与稳定性", "「性能采集」实时查看 FPS 曲线并分析掉帧 / 内存 / 温度；「稳定性测试」执行随机 Monkey 事件，统计状态覆盖并检测崩溃与 ANR，分别输出 HTML 报告与 CSV/JSON。"),
        ]
        for num, title, text in steps:
            row = tk.Frame(lf, bg=ui.CARD)
            row.pack(fill="x", pady=6)
            badge = tk.Label(row, text=num, font=ui.font(10, "bold"), bg="#ede9fe", fg="#5b21b6", width=3, pady=3)
            badge.pack(side="left", anchor="n")
            body = tk.Frame(row, bg=ui.CARD)
            body.pack(side="left", fill="x", expand=True, padx=(10, 0))
            tk.Label(body, text=title, font=ui.font(10, "bold"), fg=ui.TEXT, bg=ui.CARD, anchor="w").pack(fill="x")
            tk.Label(body, text=text, font=ui.font(9), fg=ui.MUTED, bg=ui.CARD, anchor="w", justify="left", wraplength=390).pack(fill="x", pady=(2, 0))
        tk.Label(lf, text="提示：reports/latest.html、latest_perf.html、latest_stability.html 分别指向最近一次回归 / 性能 / 稳定性报告；result.json 与 junit.xml 可接入 CI。",
                 font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD, anchor="w", justify="left", wraplength=410).pack(side="bottom", pady=(6, 0))

        right = ui.card(tab)
        right.grid(row=0, column=1, sticky="nsew", pady=(4, 0))
        rf = tk.Frame(right, bg=ui.CARD)
        rf.pack(fill="both", expand=True, padx=18, pady=14)
        ui.section_title(rf, "YAML 步骤速查", "scripts/*.yaml", accent=ACCENT).pack(anchor="w", pady=(0, 6))
        rows = [
            ("launch", "启动应用；包名取用例顶部 app 字段"),
            ("wait_image", "轮询等待模板出现：image / timeout / threshold"),
            ("click_image", "等待并点击模板中心：image / wait_after"),
            ("assert_image", "断言模板存在，缺失则失败并保留现场截图"),
            ("assert_not_image", "断言模板不存在，验证弹窗关闭 / 状态切换"),
            ("tap / swipe", "坐标点击 (x, y) / 滑动 (x1, y1, x2, y2, duration)"),
            ("input", "输入文本 (text)，ADB 模式仅支持 ASCII"),
            ("back / keyevent", "返回键 / 指定按键 (code)"),
            ("sleep / log", "等待秒数 / 输出自定义日志"),
            ("screenshot", "保存当前画面到报告资产 (name)"),
            ("shell", "执行 adb shell 命令 (command)，仅 ADB 模式"),
        ]
        table = tk.Frame(rf, bg=ui.CARD)
        table.pack(fill="x", pady=(4, 0))
        for i, (act, desc) in enumerate(rows):
            bg = "#f8fafc" if i % 2 == 0 else ui.CARD
            r = tk.Frame(table, bg=bg)
            r.pack(fill="x")
            tk.Label(r, text=act, font=("Consolas", 9, "bold"), fg="#5b21b6", bg=bg, anchor="w", width=18, padx=8, pady=4).pack(side="left")
            tk.Label(r, text=desc, font=ui.font(9), fg="#475569", bg=bg, anchor="w", justify="left", wraplength=330).pack(side="left", fill="x", expand=True, pady=4)
        tk.Label(rf, text="示例（节选）：", font=ui.font(9, "bold"), fg=ui.TEXT, bg=ui.CARD, anchor="w").pack(anchor="w", pady=(12, 4))
        sample = tk.Text(rf, height=7, bg="#0b1220", fg="#cbd5e1", relief="flat", font=("Consolas", 9), padx=12, pady=8, wrap="none", bd=0, highlightthickness=0)
        sample.pack(fill="both", expand=True)
        sample.insert("end", "name: 背包使用道具主流程\napp: com.demo.starlight\nsteps:\n  - action: launch\n  - action: click_image\n    image: nav_backpack.png\n  - action: assert_image\n    image: title_backpack.png\n")
        sample.configure(state="disabled")

    # ==================================================================================
    # 用例列表
    # ==================================================================================
    def _load_scripts(self):
        paths = sorted(glob.glob(os.path.join(SCRIPTS_DIR, "*.yaml")))
        self._case_items = []
        for idx, path in enumerate(paths):
            try:
                data = load_case(path)
                title = data["name"]
                tags = list(data.get("tags") or [])
                desc = data.get("description", "")
                steps = len(data["steps"])
                error = ""
            except Exception as exc:  # noqa: BLE001
                data = {"name": os.path.basename(path), "steps": []}
                title, tags, desc, steps, error = data["name"], ["配置错误"], str(exc), 0, str(exc)
            item = {"path": path, "case": data, "title": title, "tags": tags, "desc": desc, "steps": steps, "error": error}
            self._case_items.append(item)
            var = tk.BooleanVar(value=True)
            self._case_vars.append(var)
            self._add_case_row(idx, item, var)

    def _add_case_row(self, idx: int, item: dict, var: tk.BooleanVar):
        row = tk.Frame(self.case_inner, bg=ui.CARD, cursor="hand2")
        row.pack(fill="x", padx=4, pady=1)
        cb = tk.Checkbutton(
            row, variable=var, bg=ui.CARD, activebackground="#f5f7ff", selectcolor=ui.CARD,
            highlightthickness=0, bd=0, cursor="hand2", command=self._on_row_toggle,
        )
        cb.pack(side="left", padx=(6, 2), pady=3)
        name = tk.Label(row, text=f"{idx + 1:02d}  {item['title']}", font=ui.font(10, "bold"), fg=ui.TEXT, bg=ui.CARD, anchor="w", cursor="hand2")
        name.pack(side="left", pady=3)
        tags_text = " · ".join(item["tags"][:2]) if item["tags"] else ""
        tag = tk.Label(row, text=tags_text, font=ui.font(8), fg="#5b21b6", bg="#ede9fe", padx=7, pady=1)
        tag.pack(side="right", padx=(4, 10))
        steps_lbl = tk.Label(row, text=f"{item['steps']} 步", font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD)
        steps_lbl.pack(side="right", padx=(0, 6))
        self._case_rows.append(row)
        self._case_labels.append(name)
        self._case_checks.append(cb)

        def toggle(_e=None):
            var.set(not var.get())
            self._on_row_toggle()

        for w in (name, steps_lbl):
            w.bind("<Button-1>", toggle)
        row._widgets = (cb, name, tag, steps_lbl)  # type: ignore[attr-defined]

    def _on_row_toggle(self):
        if self._running:
            return
        self._update_selected_count()

    def _update_selected_count(self):
        total = len(self._case_vars)
        chosen = sum(1 for v in self._case_vars if v.get())
        self.selected_text.set(f"已选 {chosen} / {total}")
        self.stat_cases.set(f"{len(self._case_results)}/{total}" if total else "--", "已完成 / 已选")

    def _select_all(self):
        if self._running:
            return
        for v in self._case_vars:
            v.set(True)
        self._update_selected_count()

    def _clear_all(self):
        if self._running:
            return
        for v in self._case_vars:
            v.set(False)
        self._update_selected_count()

    # ==================================================================================
    # 设备预览 / ADB 操作
    # ==================================================================================
    def _init_preview_device(self):
        self._preview_device = DemoDevice()
        self._set_preview_status("演示设备就绪 · 720 × 1280", ui.GREEN)
        self._show_preview(self._preview_device.screenshot())

    def _set_preview_status(self, text: str, color: str = ui.MUTED):
        self.status_var.set(text)
        self.status_label.configure(fg=color if color != ui.GREEN else ui.MUTED)
        self.status_dot.itemconfigure(self._dot_id, fill=color)

    def _show_preview(self, bgr):
        if bgr is None:
            return
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb).resize((PREVIEW_W, PREVIEW_H), Image.LANCZOS)
        self._preview_photo = ImageTk.PhotoImage(pil)
        self.preview_canvas.delete("all")
        self.preview_canvas.create_image(0, 0, anchor="nw", image=self._preview_photo)
        self.preview_canvas.create_rectangle(0, 0, PREVIEW_W - 1, PREVIEW_H - 1, outline="#1e293b")

    def _show_preview_placeholder(self, text: str):
        self.preview_canvas.delete("all")
        self.preview_canvas.create_text(PREVIEW_W // 2, PREVIEW_H // 2, text=text, fill="#64748b", font=ui.font(9), width=PREVIEW_W - 24, justify="center")

    def _on_preview_click(self, event):
        if self._preview_device is None or self._preview_busy:
            return
        x = int(event.x / PREVIEW_W * self._preview_device.width)
        y = int(event.y / PREVIEW_H * self._preview_device.height)
        dev = self._preview_device
        if getattr(dev, "mode", "") == "demo":
            dev.tap(x, y)
            self._show_preview(dev.screenshot())
        else:
            self._preview_busy = True

            def work():
                try:
                    dev.tap(x, y)
                    time.sleep(0.45)
                    screen = dev.screenshot()
                    self.q.put({"type": "preview_img", "img": screen})
                except Exception as exc:  # noqa: BLE001
                    self.q.put({"type": "preview_err", "message": str(exc)})
                finally:
                    self._preview_busy = False

            threading.Thread(target=work, daemon=True).start()

    def _on_mode_change(self):
        mode = self.mode_var.get()
        if self._running or self._perf_running:
            return
        self._refresh_perf_scenarios()
        if mode == "demo":
            self.pkg_entry.configure(state="disabled")
            self.serial_combo.configure(state="disabled", values=[])
            self.btn_refresh.configure(state="normal")
            self._init_preview_device()
            self.progress_text.set("就绪，等待开始")
            self.console.write("已切换到内置演示设备（星旅幻想 Demo）", "accent")
        else:
            self.pkg_entry.configure(state="normal")
            self._adb_serial = ""
            self.serial_combo.configure(state="readonly")
            self._connect_adb_preview(verbose=True)

    def _on_refresh_adb(self):
        if self._running or self._perf_running:
            return
        if self.mode_var.get() != "adb":
            messagebox.showinfo("提示", "当前为演示设备模式；切换到「ADB 真机 / 模拟器」后可刷新 ADB 设备。", parent=self)
            return
        self._connect_adb_preview(verbose=True)

    def _connect_adb_preview(self, verbose: bool = False):
        self._set_preview_status("正在查找 ADB 设备…", ui.AMBER)
        self.update_idletasks()
        try:
            devices = list_adb_devices()
        except DeviceError as exc:
            self._adb_devices = []
            self._preview_device = None
            self.serial_combo.configure(values=[])
            self.serial_var.set("")
            self._set_preview_status(str(exc), ui.RED)
            self._show_preview_placeholder("未找到 ADB\n请安装 platform-tools\n并加入 PATH")
            if verbose:
                self.console.write(str(exc), "err")
            return
        self._adb_devices = devices
        online = [s for s, st in devices if st == "device"]
        self.serial_combo.configure(values=online)
        if not online:
            self._preview_device = None
            self.serial_var.set("")
            self._set_preview_status("未检测到已授权设备，请连接 USB / 启动模拟器后点击「刷新」", ui.RED)
            self._show_preview_placeholder("未连接设备\n连接手机或启动模拟器\n开启 USB 调试后点「刷新」")
            if verbose:
                self.console.write("未检测到状态为 device 的 ADB 设备（模拟器需先启动并开启 USB 调试）。", "warn")
            return
        serial = self.serial_var.get() if self.serial_var.get() in online else online[0]
        self.serial_var.set(serial)
        try:
            dev = ADBDevice(serial=serial, package=self.pkg_var.get().strip() or None)
            dev.connect()
            self._preview_device = dev
            self._adb_serial = serial
            self._set_preview_status(f"ADB 已连接 · {serial} · {dev.width}×{dev.height}", ui.GREEN)
            self._show_preview(dev.screenshot())
            self.console.write(f"ADB 设备已连接：{serial}（{dev.width}×{dev.height}）", "ok")
        except Exception as exc:  # noqa: BLE001
            self._preview_device = None
            self._adb_serial = ""
            self._set_preview_status(f"连接失败：{exc}", ui.RED)
            self._show_preview_placeholder("设备截图失败\n请确认已解锁并授权\nUSB 调试")
            if verbose:
                self.console.write(f"ADB 连接失败：{exc}", "err")

    # ==================================================================================
    # 回归执行
    # ==================================================================================
    def _start_run(self):
        if self._running:
            return
        if self._perf_running or self._stab_running:
            messagebox.showinfo("提示", "性能采集或稳定性测试正在进行中，请等待结束或先停止。", parent=self)
            return
        chosen = [item for item, var in zip(self._case_items, self._case_vars) if var.get()]
        if not chosen:
            messagebox.showinfo("提示", "请至少勾选一条测试用例。", parent=self)
            return
        mode = self.mode_var.get()
        if mode == "adb":
            if not self._adb_serial or self._preview_device is None:
                messagebox.showwarning("未连接设备", "请先连接 Android 设备或启动模拟器，并在左侧点击「刷新」确认设备在线。", parent=self)
                return
            if not self.pkg_var.get().strip():
                messagebox.showwarning("缺少包名", "ADB 模式下请在左侧填写被测游戏的包名。", parent=self)
                return
        self._selected_paths = [item["path"] for item in chosen]
        self._run_steps_total = sum(item["steps"] for item in chosen)
        self._run_steps_done = 0
        self._case_results = []
        self._last_report = ""
        self._running = True
        self._run_stop = threading.Event()
        self._set_regression_state(running=True)
        self.console.clear()
        self.console.write(f"开始执行回归测试：{len(chosen)} 条用例，共 {self._run_steps_total} 步", "accent")
        self.progress.configure(value=0)
        self.progress_text.set("正在启动…")
        for card in (self.stat_cases, self.stat_pass, self.stat_fail, self.stat_rate):
            card.reset()
        run_dir = _unique_dir(REPORTS_DIR, "run")
        mode_val = mode
        serial = self._adb_serial
        pkg = self.pkg_var.get().strip() or None
        paths = list(self._selected_paths)
        stop = self._run_stop
        q = self.q
        total_steps = self._run_steps_total

        def on_event(ev: dict):
            q.put(ev)

        def worker():
            try:
                device = create_device(mode_val, serial if mode_val == "adb" else None, pkg if mode_val == "adb" else None)
            except Exception as exc:  # noqa: BLE001
                q.put({"type": "fatal", "message": f"设备初始化失败：{exc}"})
                return
            engine = GameEngine(device, report_dir=run_dir, on_event=on_event, stop_event=stop, default_timeout=5.0, threshold=0.85)
            run = engine.run(paths)
            report = ""
            try:
                report = build_report(run, run_dir)
            except Exception as exc:  # noqa: BLE001
                q.put({"type": "log", "level": "err", "message": f"生成报告失败：{exc}"})
            q.put({"type": "done", "run": run, "report": report, "total_steps": total_steps})

        threading.Thread(target=worker, daemon=True).start()

    def _stop_run(self):
        if self._running:
            self._run_stop.set()
            self.btn_stop.configure(state="disabled")
            self.console.write("已发送停止信号，正在等待当前步骤结束…", "warn")

    def _set_regression_state(self, running: bool):
        self.btn_start.configure(state="disabled" if running else "normal")
        self.btn_stop.configure(state="normal" if running else "disabled")
        self.btn_report.configure(state="disabled" if (running or not self._last_report) else "normal")
        state = "disabled" if running else "normal"
        for rb in self._radio_buttons:
            rb.configure(state=state)
        self.btn_refresh.configure(state=state)
        for cb in self._case_checks:
            cb.configure(state=state)

    def _handle_event(self, ev: dict):
        t = ev.get("type")
        if t == "log":
            self.console.write(ev.get("message", ""), ev.get("level", "info"))
        elif t == "step_end":
            step = ev.get("step", {})
            if step.get("status") in ("PASS", "FAIL", "SKIP"):
                self._run_steps_done += 1
                total = max(1, self._run_steps_total)
                pct = min(100, self._run_steps_done / total * 100)
                self.progress.configure(value=pct)
                self.progress_text.set(f"正在执行：{self._run_steps_done} / {self._run_steps_total} 步")
        elif t == "case_end":
            self._case_results.append(ev.get("case", {}))
            self._refresh_run_stats(ev.get("case", {}).get("name"))
        elif t == "done":
            self._running = False
            run = ev.get("run")
            self._last_report = ev.get("report", "")
            if run is not None:
                total = run.total_steps
                self._run_steps_done = run.passed_steps + run.failed_steps + run.skipped_steps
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
                self.stat_rate.set(f"{rate:.1f}%", f"{run.passed_steps} / {total} 步")
                self.console.write("—— 本次回归结束 ——", "accent")
                self.console.write(f"报告已生成：{self._last_report}", "ok")
            self._set_regression_state(running=False)
            if self._last_report and self.auto_open_var.get():
                self.after(200, lambda: _open_report(self._last_report))
        elif t == "fatal":
            self._running = False
            self._set_regression_state(running=False)
            self.console.write(ev.get("message", "未知错误"), "err")
            self.progress_text.set("启动失败，请检查设备连接")
            messagebox.showerror("执行失败", ev.get("message", "未知错误"), parent=self)
        elif t == "preview_img":
            self._show_preview(ev.get("img"))
        elif t == "preview_err":
            self.console.write(f"预览操作失败：{ev.get('message')}", "err")

    def _refresh_run_stats(self, current_name: str = ""):
        cases = self._case_results
        done = len(cases)
        passed = sum(1 for c in cases if c.get("status") == "PASS")
        failed = sum(1 for c in cases if c.get("status") == "FAIL")
        steps_passed = sum(1 for c in cases for s in c.get("steps", []) if s.get("status") == "PASS")
        steps_done = self._run_steps_done
        self.stat_cases.set(f"{done}/{len(self._selected_paths)}", "已完成 / 已选")
        self.stat_pass.set(str(passed))
        self.stat_fail.set(str(failed))
        rate = steps_passed / steps_done * 100 if steps_done else 0
        self.stat_rate.set(f"{rate:.1f}%", f"{steps_passed} / {steps_done} 步")
        if current_name:
            self.progress_text.set(f"已完成：{current_name}（{done}/{len(self._selected_paths)}）")

    # ==================================================================================
    # 性能采集
    # ==================================================================================
    def _refresh_perf_scenarios(self):
        if self.mode_var.get() == "adb":
            self.scenario_combo.configure(values=[SCENARIO_ADB])
            self.scenario_var.set(SCENARIO_ADB)
        else:
            self.scenario_combo.configure(values=[s[0] for s in SCENARIOS])
            if self.scenario_var.get() not in [s[0] for s in SCENARIOS]:
                self.scenario_var.set(SCENARIOS[0][0])

    def _start_perf(self):
        if self._perf_running:
            return
        if self._running or self._stab_running:
            messagebox.showinfo("提示", "回归测试或稳定性测试正在执行中，请等待结束或先停止。", parent=self)
            return
        mode = self.mode_var.get()
        try:
            duration = float(self.duration_var.get().replace(" 秒", "").strip() or "15")
        except ValueError:
            duration = 15.0
        if mode == "adb":
            if not self._adb_serial or self._preview_device is None:
                messagebox.showwarning("未连接设备", "请先在左侧切换到 ADB 模式并连接设备。", parent=self)
                return
            if not self.pkg_var.get().strip():
                messagebox.showwarning("缺少包名", "ADB 模式下请在左侧填写被测游戏包名。", parent=self)
                return
            profile = None
        else:
            profile = next((p for label, p in SCENARIOS if label == self.scenario_var.get()), "bag")
        self._perf_running = True
        self._perf_stop = threading.Event()
        self._perf_samples = []
        self._perf_duration = duration
        self._perf_report = ""
        self._set_perf_state(running=True)
        self.perf_progress.configure(value=0)
        self.perf_state.configure(text="正在连接并开始采集…")
        self.perf_verdict.configure(text="采集中，请稍候…", bg="#ffffff", fg=ui.MUTED)
        for card in self._perf_stat_cards:
            card.reset()
        self._draw_perf_chart()
        serial = self._adb_serial
        pkg = self.pkg_var.get().strip() or None
        scenario_label = self.scenario_var.get()
        stop = self._perf_stop
        q = self.q
        out_dir = _unique_dir(REPORTS_DIR, "perf")
        started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        def worker():
            try:
                if mode == "adb":
                    device = ADBDevice(serial=serial, package=pkg)
                    device.connect()
                    data_source = "ADB 真机（dumpsys 实测）"
                else:
                    device = DemoDevice()
                    device.set_perf_profile(profile or "bag")
                    data_source = "内置模拟设备（仿真数据）"
            except Exception as exc:  # noqa: BLE001
                q.put({"type": "perf_fatal", "message": f"设备初始化失败：{exc}"})
                return
            samples = perf_mod.collect_perf(
                device, duration, 1.0, pkg,
                stop_event=stop,
                on_sample=lambda s: q.put({"type": "perf_sample", "sample": s}),
            )
            analysis = perf_mod.analyze_perf(samples, 1.0) if samples else None
            meta = {"scenario": scenario_label, "device": device.name, "mode": data_source, "interval": 1.0, "started_at": started_at}
            report = ""
            if samples and analysis is not None:
                try:
                    report = perf_mod.build_perf_report(meta, samples, analysis, out_dir)
                except Exception as exc:  # noqa: BLE001
                    q.put({"type": "perf_error", "message": f"生成性能报告失败：{exc}"})
            q.put({"type": "perf_done", "samples": samples, "analysis": analysis, "report": report, "meta": meta, "stopped": stop.is_set()})

        threading.Thread(target=worker, daemon=True).start()

    def _stop_perf(self):
        if self._perf_running:
            self._perf_stop.set()
            self.btn_perf_stop.configure(state="disabled")
            self.perf_state.configure(text="正在停止采集…")

    def _set_perf_state(self, running: bool):
        self.btn_perf_start.configure(state="disabled" if running else "normal")
        self.btn_perf_stop.configure(state="normal" if running else "disabled")
        self.btn_perf_report.configure(state="disabled" if (running or not self._perf_report) else "normal")
        self.scenario_combo.configure(state="disabled" if running else "readonly")
        self.duration_combo.configure(state="disabled" if running else "readonly")
        state = "disabled" if running else "normal"
        for rb in self._radio_buttons:
            rb.configure(state=state)
        self.btn_refresh.configure(state=state)

    def _update_live_perf_cards(self):
        s = self._perf_samples
        fps = [x["fps"] for x in s if x.get("fps") is not None]
        cpu = [x["cpu"] for x in s if x.get("cpu") is not None]
        mem = [x["mem_mb"] for x in s if x.get("mem_mb") is not None]
        temp = [x["temp"] for x in s if x.get("temp") is not None]
        if fps:
            avg = sum(fps) / len(fps)
            drops = sum(1 for v in fps if v < 30)
            self.pstat_fps.set(f"{avg:.1f}", color=ui.GREEN if avg >= 55 else ui.AMBER if avg >= 45 else ui.RED)
            self.pstat_min.set(f"{min(fps):.1f}", sub=f"严重掉帧 {drops} 次", color=None if drops == 0 else ui.RED)
        if cpu:
            self.pstat_cpu.set(f"{sum(cpu) / len(cpu):.1f}%", sub=f"峰值 {max(cpu):.1f}%")
        if mem:
            self.pstat_mem.set(f"{max(mem):.0f} MB", sub=f"增长 {mem[-1] - mem[0]:+.1f} MB")
        if temp:
            self.pstat_temp.set(f"{max(temp):.1f}°C", color=None if max(temp) < 43 else ui.AMBER)

    def _handle_perf_event(self, ev: dict):
        t = ev.get("type")
        if t == "perf_sample":
            self._perf_samples.append(ev["sample"])
            s = ev["sample"]
            self._update_live_perf_cards()
            self.perf_progress.configure(value=min(100, s["t"] / max(1.0, self._perf_duration) * 100))
            self.perf_state.configure(text=f"采集中 · 已采集 {len(self._perf_samples)} 个样本 · {s['t']:.0f}s / {self._perf_duration:.0f}s")
            self._draw_perf_chart()
        elif t == "perf_done":
            self._perf_running = False
            samples = ev.get("samples", [])
            analysis = ev.get("analysis")
            self._perf_report = ev.get("report", "")
            stopped = ev.get("stopped", False)
            if samples and analysis:
                self._perf_samples = samples
                self._update_live_perf_cards()
                m = analysis["metrics"]
                if "fps_avg" in m:
                    self.pstat_fps.set(f"{m['fps_avg']}", color=ui.GREEN if m["fps_avg"] >= 55 else ui.AMBER if m["fps_avg"] >= 45 else ui.RED)
                    self.pstat_min.set(f"{m['fps_min']}", sub=f"严重掉帧 {m['fps_drops']} 次", color=None if m["fps_drops"] == 0 else ui.RED)
                if "cpu_avg" in m:
                    self.pstat_cpu.set(f"{m['cpu_avg']}%", sub=f"峰值 {m['cpu_max']}%")
                if "mem_max" in m:
                    self.pstat_mem.set(f"{m['mem_max']:.0f} MB", sub=f"增长 {m['mem_growth']:+.1f} MB")
                if "temp_max" in m:
                    self.pstat_temp.set(f"{m['temp_max']}°C", color=None if m["temp_max"] < 43 else ui.AMBER)
                level = analysis["level"]
                bg, fg, ico = {
                    "ok": ("#ecfdf5", "#047857", "✓"), "warn": ("#fffbeb", "#b45309", "!"), "bad": ("#fef2f2", "#b91c1c", "✗"),
                }[level]
                prefix = "已停止采集 · " if stopped else ""
                self.perf_verdict.configure(text=f"{prefix}{ico}  {analysis['verdict_title']}：{analysis['verdict_desc']}", bg=bg, fg=fg)
                self.perf_progress.configure(value=100 if not stopped else min(100, samples[-1]["t"] / max(1.0, self._perf_duration) * 100))
                self.perf_state.configure(text=f"采集完成 · {len(samples)} 个样本 · 报告已生成" if not stopped else f"已停止 · 已采集 {len(samples)} 个样本")
            else:
                self.perf_state.configure(text="未采集到任何样本，未生成报告")
                self.perf_verdict.configure(text="未采集到数据，请检查设备连接后重试", bg="#fef2f2", fg="#b91c1c")
            self._draw_perf_chart()
            self._set_perf_state(running=False)
        elif t == "perf_fatal":
            self._perf_running = False
            self._set_perf_state(running=False)
            self.perf_state.configure(text="采集启动失败")
            self.perf_verdict.configure(text=f"✗  {ev.get('message', '未知错误')}", bg="#fef2f2", fg="#b91c1c")
            messagebox.showerror("采集失败", ev.get("message", "未知错误"), parent=self)
        elif t == "perf_error":
            self.perf_state.configure(text="采集完成，但报告生成失败")
            messagebox.showerror("报告生成失败", ev.get("message", "未知错误"), parent=self)

    def _draw_perf_chart(self):
        cv = self.perf_chart_canvas
        try:
            w, h = cv.winfo_width(), cv.winfo_height()
        except tk.TclError:
            return
        if w < 60 or h < 60:
            w, h = 720, 280
        cv.delete("all")
        samples = self._perf_samples
        L, R, T, B = 48, 22, 20, 30
        pw, ph = w - L - R, h - T - B
        y_max = 80.0
        duration = max(self._perf_duration, 1.0)

        def sx(t):
            return L + min(1.0, t / duration) * pw

        def sy(v):
            return T + (1 - max(0.0, min(v, y_max)) / y_max) * ph

        # 网格
        for i in range(5):
            val = y_max * i / 4
            y = sy(val)
            cv.create_line(L, y, w - R, y, fill="#eef2f7")
            cv.create_text(L - 8, y, text=f"{val:.0f}", anchor="e", fill="#94a3b8", font=("Segoe UI", 8))
        for frac in (0, 0.25, 0.5, 0.75, 1.0):
            x = L + frac * pw
            cv.create_line(x, T, x, T + ph, fill="#f8fafc")
            cv.create_text(x, h - 14, text=f"{frac * duration:.0f}s", fill="#94a3b8", font=("Segoe UI", 8))
        # 30 FPS 阈值线
        y30 = sy(30)
        cv.create_line(L, y30, w - R, y30, fill="#f59e0b", dash=(6, 5), width=1)
        cv.create_text(L + 8, y30 - 10, text="严重掉帧线 30 FPS", anchor="w", fill="#b45309", font=ui.font(8))
        if not samples:
            cv.create_text((L + w - R) / 2, (T + T + ph) / 2, text="点击左侧「开始采集」，实时帧率曲线将在这里绘制", fill="#94a3b8", font=ui.font(9))
            return
        fps_pts = [(s["t"], s["fps"]) for s in samples if s.get("fps") is not None]
        if not fps_pts:
            cv.create_text((L + w - R) / 2, (T + T + ph) / 2, text="当前设备未返回 FPS 数据（支持 SurfaceFlinger 图层的机型可采集）", fill="#94a3b8", font=ui.font(9))
            return
        coords = [(sx(t), sy(v)) for t, v in fps_pts]
        # 面积
        poly = [L, T + ph]
        for x, y in coords:
            poly += [x, y]
        poly += [coords[-1][0], T + ph]
        cv.create_polygon(*poly, fill="#eef2ff", outline="")
        # 折线
        flat = [c for pt in coords for c in pt]
        if len(coords) >= 2:
            cv.create_line(*flat, fill=ACCENT, width=3, smooth=False, capstyle="round", joinstyle="round")
        for (t, v), (x, y) in zip(fps_pts, coords):
            bad = v < 30
            cv.create_oval(x - 4, y - 4, x + 4, y + 4, fill="#ef4444" if bad else "#ffffff", outline="#ef4444" if bad else ACCENT, width=2)
        lx, ly = coords[-1]
        lv = fps_pts[-1][1]
        cv.create_text(min(lx, w - R - 4), max(T + 4, ly - 12), text=f"{lv:.1f}", anchor="e", fill=ACCENT, font=ui.font(9, "bold"))

    # ==================================================================================
    # 队列轮询 / 生命周期
    # ==================================================================================
    def _drain_queue(self):
        try:
            while True:
                ev = self.q.get_nowait()
                t = ev.get("type", "")
                if t.startswith("perf_"):
                    self._handle_perf_event(ev)
                elif t.startswith("stab_"):
                    self._handle_stability_event(ev)
                else:
                    self._handle_event(ev)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if self.winfo_exists():
            self.after(60, self._drain_queue)

    def _on_close(self):
        if self._running or self._perf_running or self._stab_running:
            if not messagebox.askokcancel("退出", "测试任务正在执行中，确定要停止并退出吗？", parent=self):
                return
            self._run_stop.set()
            self._perf_stop.set()
            self._stab_stop.set()
        self.destroy()


def main():
    app = GameAutoTestApp()
    app.mainloop()


if __name__ == "__main__":
    main()
