# -*- coding: utf-8 -*-
"""GameAutoTest 图形工作台「稳定性测试」页签（Monkey / 随机事件），以 Mixin 注入主窗口。"""
from __future__ import annotations

import os
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from common import ui
from .device import ADBDevice, create_device
from .stability import STATE_LABELS, STATE_ORDER, build_stability_report, run_stability

STAB_ACCENT = "#0e7490"
STAB_HOVER = "#155e75"
STAB_REPORTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports")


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


class StabilityMixin:
    def _init_stability_state(self):
        self._stab_running = False
        self._stab_stop = threading.Event()
        self._stab_report = ""
        self._stab_result = None
        self._stab_result_dir = ""
        self._stab_photos: list = []
        self._stab_widgets: list[tk.Widget] = []
        self.stab_events_var = tk.StringVar(value="300 次")
        self.stab_seed_var = tk.StringVar(value="42")

    # ----------------------------------------------------------------------------------
    def _build_stability_tab(self):
        tab = self.tab_stab
        tab.grid_columnconfigure(0, minsize=302)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        left = ui.card(tab)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=(4, 0))
        inner = tk.Frame(left, bg=ui.CARD)
        inner.pack(fill="both", expand=True, padx=16, pady=12)
        ui.section_title(inner, "稳定性测试（Monkey）", accent=STAB_ACCENT).pack(anchor="w")
        tk.Label(
            inner,
            text="随机执行点击、滑动与返回键，发现固定用例覆盖不到的崩溃、ANR 与界面异常，并统计状态覆盖。",
            font=ui.font(9), fg=ui.MUTED, bg=ui.CARD, anchor="w", justify="left", wraplength=264,
        ).pack(fill="x", pady=(8, 0))

        row = tk.Frame(inner, bg=ui.CARD)
        row.pack(fill="x", pady=(14, 0))
        tk.Label(row, text="随机事件数", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD).pack(side="left")
        self.stab_events_combo = ttk.Combobox(row, textvariable=self.stab_events_var, values=["100 次", "300 次", "500 次"],
                                              state="readonly", width=8, style="App.TCombobox", font=ui.font(9))
        self.stab_events_combo.pack(side="left", padx=(8, 0))
        self._stab_widgets.append(self.stab_events_combo)

        row2 = tk.Frame(inner, bg=ui.CARD)
        row2.pack(fill="x", pady=(10, 0))
        tk.Label(row2, text="随机种子", font=ui.font(9), fg=ui.MUTED, bg=ui.CARD).pack(side="left")
        self.stab_seed_entry = tk.Entry(
            row2, textvariable=self.stab_seed_var, font=ui.font(9), relief="flat", bg="#f8fafc", fg=ui.TEXT,
            disabledbackground="#f1f5f9", disabledforeground="#94a3b8", width=10,
            highlightthickness=1, highlightbackground="#dbe3ef", highlightcolor=STAB_ACCENT, justify="center",
        )
        self.stab_seed_entry.pack(side="left", padx=(8, 0), ipady=3)
        self._stab_widgets.append(self.stab_seed_entry)
        tk.Label(row2, text="相同种子可复现", font=ui.font(8), fg=ui.SUBTLE, bg=ui.CARD).pack(side="left", padx=(8, 0))

        self.btn_stab_start = ui.hover_button(inner, "▶  开始稳定性测试", self._start_stability, bg=STAB_ACCENT, hover=STAB_HOVER, size=11, padx=16, pady=9)
        self.btn_stab_start.pack(fill="x", pady=(18, 6))
        self.btn_stab_stop = ui.ghost_button(inner, "■  停止", self._stop_stability, state="disabled")
        self.btn_stab_stop.pack(fill="x", pady=(0, 6))
        self.btn_stab_report = ui.ghost_button(inner, "打开稳定性报告", lambda: _open_file(self._stab_report), state="disabled")
        self.btn_stab_report.pack(fill="x")

        self.stab_progress = ttk.Progressbar(inner, style="App.Horizontal.TProgressbar", maximum=100)
        self.stab_progress.pack(fill="x", pady=(16, 3))
        self.stab_state = tk.Label(inner, text="就绪，等待开始", font=ui.font(8), fg=ui.MUTED, bg=ui.CARD, anchor="w", justify="left", wraplength=264)
        self.stab_state.pack(fill="x")

        tip = tk.Frame(inner, bg="#f0fdfa", highlightthickness=1, highlightbackground="#ccfbf1")
        tip.pack(fill="x", pady=(16, 0))
        tk.Label(
            tip,
            text="演示设备：约 4~7 秒完成 300 个事件，统计 8 个核心界面的状态覆盖与触达次数。\nADB 真机：执行 adb shell monkey -p <包名>，并在执行前后采集 logcat 检测 FATAL EXCEPTION / ANR。",
            font=ui.font(8), fg="#0f766e", bg="#f0fdfa", justify="left", anchor="w", wraplength=244, padx=10, pady=9,
        ).pack(fill="x")

        # ---------------- 右侧 ----------------
        right = tk.Frame(tab, bg=ui.BG)
        right.grid(row=0, column=1, sticky="nsew", pady=(4, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)

        stat_row = tk.Frame(right, bg=ui.BG)
        stat_row.grid(row=0, column=0, sticky="ew")
        for i in range(4):
            stat_row.grid_columnconfigure(i, weight=1, uniform="sstat")
        self.sstat_events = ui.StatCard(stat_row, "执行事件", "--", accent=STAB_ACCENT, sub="已执行 / 计划")
        self.sstat_states = ui.StatCard(stat_row, "状态覆盖", "--", accent="#6d5efc", sub="核心界面触达")
        self.sstat_crash = ui.StatCard(stat_row, "崩溃 / ANR", "--", accent=ui.GREEN, sub="logcat 关键字检测")
        self.sstat_time = ui.StatCard(stat_row, "耗时", "--", accent=ui.AMBER, sub="随机种子 —")
        self._stab_cards = [self.sstat_events, self.sstat_states, self.sstat_crash, self.sstat_time]
        for i, card in enumerate(self._stab_cards):
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 5, 0))

        self.stab_verdict = tk.Label(right, text="等待开始稳定性测试…", font=ui.font(10, "bold"), bg="#ffffff", fg=ui.MUTED, anchor="w", padx=16, pady=11, highlightthickness=1, highlightbackground=ui.BORDER)
        self.stab_verdict.grid(row=1, column=0, sticky="ew", pady=(10, 0))

        cov_card = ui.card(right)
        cov_card.grid(row=2, column=0, sticky="nsew", pady=(10, 0))
        cov_card.grid_rowconfigure(1, weight=1)
        cov_card.grid_columnconfigure(0, weight=1)
        head = tk.Frame(cov_card, bg=ui.CARD)
        head.grid(row=0, column=0, sticky="ew", padx=16, pady=(10, 2))
        self._stab_cov_title = ui.section_title(head, "状态覆盖与现场", "演示设备展示各界面触达次数与首次截图；ADB 展示 logcat 检测结果", accent=STAB_ACCENT)
        self._stab_cov_title.pack(side="left")
        self.stab_cov_frame = tk.Frame(cov_card, bg=ui.CARD)
        self.stab_cov_frame.grid(row=1, column=0, sticky="nsew", padx=14, pady=(4, 12))
        tk.Label(self.stab_cov_frame, text="点击左侧「开始稳定性测试」，完成后在这里展示状态覆盖 / 日志检测结果",
                 font=ui.font(9), fg=ui.SUBTLE, bg=ui.CARD).pack(expand=True)

    # ----------------------------------------------------------------------------------
    def _set_stability_state(self, running: bool):
        self.btn_stab_start.configure(state="disabled" if running else "normal")
        self.btn_stab_stop.configure(state="normal" if running else "disabled")
        self.btn_stab_report.configure(state="disabled" if (running or not self._stab_report) else "normal")
        state = "disabled" if running else "normal"
        for rb in self._radio_buttons:
            rb.configure(state=state)
        self.btn_refresh.configure(state=state)
        for w in self._stab_widgets:
            w.configure(state="disabled" if running else ("readonly" if isinstance(w, ttk.Combobox) else "normal"))
        self.pkg_entry.configure(state="disabled" if (running or self.mode_var.get() == "demo") else "normal")

    def _start_stability(self):
        if self._stab_running:
            return
        if self._running or self._perf_running:
            messagebox.showinfo("提示", "自动化回归或性能采集正在执行中，请等待结束或先停止。", parent=self)
            return
        mode = self.mode_var.get()
        pkg = self.pkg_var.get().strip()
        if mode == "adb":
            if not self._adb_serial or self._preview_device is None:
                messagebox.showwarning("未连接设备", "请先切换到「ADB 真机 / 模拟器」并点击「刷新」确认设备在线。", parent=self)
                return
            if not pkg:
                messagebox.showwarning("缺少包名", "ADB 稳定性测试需要填写游戏包名。", parent=self)
                return
        try:
            events = int(self.stab_events_var.get().replace(" 次", "").strip())
            seed = int(self.stab_seed_var.get().strip())
        except ValueError:
            messagebox.showwarning("参数错误", "随机事件数或随机种子格式不正确。", parent=self)
            return
        self._stab_running = True
        self._stab_stop = threading.Event()
        self._stab_report = ""
        self._set_stability_state(True)
        self.stab_progress.configure(value=0)
        self.stab_state.configure(text="正在准备稳定性测试…")
        self.stab_verdict.configure(text="稳定性测试进行中…", bg="#ffffff", fg=ui.MUTED)
        for card in self._stab_cards:
            card.reset()
        for child in self.stab_cov_frame.winfo_children():
            child.destroy()
        tk.Label(self.stab_cov_frame, text="随机事件执行中，正在收集状态覆盖与异常信息…", font=ui.font(9), fg=ui.SUBTLE, bg=ui.CARD).pack(expand=True)
        self.sstat_events.set(f"0/{events}", "已执行 / 计划")
        run_dir = _unique_dir(STAB_REPORTS_DIR, "stability")
        stop = self._stab_stop
        q = self.q
        serial = self._adb_serial

        def worker():
            try:
                if mode == "adb":
                    device = ADBDevice(serial=serial, package=pkg)
                    device.connect()
                else:
                    device = create_device("demo")
                result = run_stability(device, package=pkg if mode == "adb" else None, events=events, seed=seed,
                                       report_dir=run_dir, on_event=lambda ev: q.put(ev), stop_event=stop)
                report = build_stability_report(result, run_dir)
                q.put({"type": "stab_done", "result": result, "report": report, "report_dir": run_dir})
            except Exception as exc:  # noqa: BLE001
                q.put({"type": "stab_fatal", "message": f"稳定性测试执行失败：{exc}"})

        threading.Thread(target=worker, daemon=True).start()

    def _stop_stability(self):
        if self._stab_running:
            self._stab_stop.set()
            self.btn_stab_stop.configure(state="disabled")
            self.stab_state.configure(text="正在停止，等待当前事件结束…")

    def _handle_stability_event(self, ev: dict):
        t = ev.get("type")
        if t == "stab_progress":
            done, total = ev.get("done", 0), max(1, ev.get("total", 1))
            self.stab_progress.configure(value=min(100, done / total * 100))
            self.sstat_events.set(f"{done}/{total}", "已执行 / 计划")
            if not ev.get("finished"):
                self.sstat_states.set(str(ev.get("states", 0)) + ("/8" if self.mode_var.get() == "demo" else ""), "核心界面触达")
                self.stab_state.configure(text=f"随机事件执行中：{done} / {total}")
        elif t == "stab_done":
            self._stab_running = False
            result = ev.get("result")
            self._stab_report = ev.get("report", "")
            self._stab_result = result
            self._stab_result_dir = ev.get("report_dir", "")
            if result is not None:
                self._apply_stability_result(result)
            self._set_stability_state(False)
            if self._stab_report and self.auto_open_var.get():
                self.after(220, lambda: _open_file(self._stab_report))
        elif t == "stab_fatal":
            self._stab_running = False
            self._set_stability_state(False)
            self.stab_state.configure(text="稳定性测试启动失败")
            self.stab_verdict.configure(text=f"✗  {ev.get('message', '未知错误')}", bg="#fef2f2", fg="#b91c1c")
            messagebox.showerror("稳定性测试失败", ev.get("message", "未知错误"), parent=self)

    def _apply_stability_result(self, result):
        self.stab_progress.configure(value=100)
        self.sstat_events.set(f"{result.events_sent}/{result.events_planned}", "已执行 / 计划")
        self.sstat_time.set(f"{result.duration_ms / 1000:.1f}s", f"随机种子 {result.seed}")
        is_demo = result.mode == "demo"
        if is_demo:
            self.sstat_states.set(f"{len(result.states_visited)}/{len(STATE_ORDER)}", "核心界面触达")
        else:
            self.sstat_states.set("—", "ADB 模式不统计状态")
        crash_text = "有" if (result.crashed or result.anr) else "无"
        self.sstat_crash.set(crash_text, "崩溃 / ANR 检测", color=ui.RED if (result.crashed or result.anr) else ui.GREEN)
        bad = result.crashed or result.anr
        incomplete = result.stopped or result.events_sent < result.events_planned or (is_demo and len(result.states_visited) < len(STATE_ORDER))
        if bad:
            bg, fg, ico, title = "#fef2f2", "#b91c1c", "✗", "稳定性测试未通过"
        elif incomplete:
            bg, fg, ico, title = "#fffbeb", "#b45309", "!", "稳定性测试完成，存在关注项"
        else:
            bg, fg, ico, title = "#ecfdf5", "#047857", "✓", "稳定性测试通过"
        detail = (f"执行 {result.events_sent} 个事件，崩溃 {sum(1 for l in result.crash_logs if 'FATAL' in l)} 处，"
                  f"状态覆盖 {len(result.states_visited)}/{len(STATE_ORDER)}") if is_demo else \
                 f"Monkey 注入 {result.events_sent} 个事件，logcat {'检测到异常' if bad else '未发现崩溃 / ANR'}"
        self.stab_verdict.configure(text=f"{ico}  {title}：{detail}", bg=bg, fg=fg)
        self.stab_state.configure(text=("已停止 · 报告已生成" if result.stopped else "稳定性测试完成 · 报告已生成"))

        for child in self.stab_cov_frame.winfo_children():
            child.destroy()
        self._stab_photos = []
        if is_demo:
            cols = 4
            for c in range(cols):
                self.stab_cov_frame.grid_columnconfigure(c, weight=1, uniform="cov")
            for idx, state in enumerate(STATE_ORDER):
                hits = result.state_hits.get(state, 0)
                card = tk.Frame(self.stab_cov_frame, bg="#f8fafc", highlightthickness=1, highlightbackground=ui.BORDER)
                card.grid(row=idx // cols, column=idx % cols, sticky="nsew", padx=4, pady=4)
                shot_rel = result.state_screenshots.get(state)
                if hits and shot_rel:
                    path = os.path.join(self._stab_result_dir, shot_rel)
                    try:
                        img = Image.open(path).resize((78, 139), Image.LANCZOS)
                        photo = ImageTk.PhotoImage(img)
                        self._stab_photos.append(photo)
                        tk.Label(card, image=photo, bg="#0b1026", cursor="hand2").pack(pady=(6, 4))
                    except Exception:  # noqa: BLE001
                        tk.Label(card, text="—", font=ui.font(12, "bold"), fg=ui.SUBTLE, bg="#f8fafc").pack(pady=(20, 12))
                else:
                    tk.Label(card, text="未触达", font=ui.font(9, "bold"), fg=ui.SUBTLE, bg="#f8fafc").pack(pady=(46, 46))
                label = STATE_LABELS.get(state, state)
                tk.Label(card, text=label, font=ui.font(9, "bold"), fg=ui.TEXT if hits else ui.SUBTLE, bg="#f8fafc").pack()
                tk.Label(card, text=f"触达 {hits} 次" if hits else "未覆盖", font=ui.font(8), fg="#4f46e5" if hits else ui.SUBTLE, bg="#f8fafc").pack(pady=(1, 8))
        else:
            self._stab_cov_title.pack_forget()
            box = tk.Text(self.stab_cov_frame, height=13, bg="#0b1220", fg="#cbd5e1", relief="flat", font=("Consolas", 9),
                          padx=12, pady=10, wrap="word", bd=0, highlightthickness=0)
            box.pack(fill="both", expand=True)
            lines = []
            lines.append(f"设备：{result.device}    包名：{result.package}    随机种子：{result.seed}")
            lines.append(f"Monkey 事件：计划 {result.events_planned}，实际注入 {result.events_sent}")
            lines.append(f"崩溃：{'是' if result.crashed else '否'}    ANR：{'是' if result.anr else '否'}")
            lines.append("-" * 64)
            if result.crash_logs:
                lines.extend(result.crash_logs)
            else:
                lines.append("logcat 未匹配到 FATAL EXCEPTION / ANR in 关键字。")
            lines.append("-" * 64)
            lines.append(result.monkey_output[-1500:] if result.monkey_output else "（无 monkey 输出）")
            box.insert("end", "\n".join(lines))
            box.configure(state="disabled")
