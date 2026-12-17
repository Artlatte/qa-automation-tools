# -*- coding: utf-8 -*-
"""tkinter 通用主题组件：卡片、扁平按钮、统计卡、深色日志控制台。"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import ttk

FONT_FAMILY = "Microsoft YaHei UI"
FALLBACK_FAMILY = "Microsoft YaHei"

BG = "#f1f4fa"
CARD = "#ffffff"
BORDER = "#e2e8f2"
TEXT = "#0f172a"
MUTED = "#64748b"
SUBTLE = "#94a3b8"

GREEN = "#10b981"
RED = "#ef4444"
AMBER = "#f59e0b"
CYAN = "#06b6d4"


def font(size: int = 10, weight: str = "normal"):
    return (FONT_FAMILY, size, weight)


def style_ttk(root: tk.Misc, accent: str = "#6d5efc"):
    """统一 ttk 控件风格（Notebook / Combobox / Scrollbar / Progressbar 等）。"""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure("App.TNotebook", background=BG, borderwidth=0, tabmargins=[0, 4, 0, 0])
    style.configure(
        "App.TNotebook.Tab",
        font=font(11, "bold"),
        padding=[20, 9],
        background="#e3e8f4",
        foreground="#5b6b82",
        borderwidth=0,
        focuscolor=BG,
    )
    style.map(
        "App.TNotebook.Tab",
        background=[("selected", CARD), ("active", "#eef2fb")],
        foreground=[("selected", accent), ("active", TEXT)],
        expand=[("selected", [0, 0, 0, 0])],
    )

    style.configure(
        "App.TCombobox",
        fieldbackground="#ffffff",
        background="#ffffff",
        foreground=TEXT,
        arrowcolor="#475569",
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        padding=[8, 5, 6, 5],
        font=font(10),
    )
    style.map("App.TCombobox", fieldbackground=[("readonly", "#ffffff")], selectbackground=[("readonly", "#ffffff")], selectforeground=[("readonly", TEXT)])

    style.configure(
        "App.Vertical.TScrollbar",
        background="#cbd5e1",
        troughcolor="#f1f5f9",
        bordercolor="#f1f5f9",
        arrowcolor="#64748b",
        gripcount=0,
        relief="flat",
        width=10,
    )
    style.map("App.Vertical.TScrollbar", background=[("active", "#94a3b8"), ("pressed", "#64748b")])

    style.configure(
        "App.Horizontal.TProgressbar",
        troughcolor="#e6ebf5",
        background=accent,
        bordercolor="#e6ebf5",
        lightcolor=accent,
        darkcolor=accent,
        thickness=8,
    )


def center_window(win: tk.Tk, width: int, height: int, x: int | None = None, y: int | None = None):
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    if x is None:
        x = max(0, (sw - width) // 2)
    if y is None:
        y = max(0, (sh - height) // 2 - 12)
    win.geometry(f"{width}x{height}+{x}+{y}")


def card(parent: tk.Misc, bg: str = CARD, radius: int = 0, **kwargs) -> tk.Frame:
    return tk.Frame(
        parent,
        bg=bg,
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=BORDER,
        bd=0,
        **kwargs,
    )


def hover_button(
    parent: tk.Misc,
    text: str,
    command,
    bg: str,
    fg: str = "#ffffff",
    hover: str | None = None,
    size: int = 11,
    weight: str = "bold",
    padx: int = 18,
    pady: int = 9,
    state: str = "normal",
    **kwargs,
) -> tk.Button:
    btn = tk.Button(
        parent,
        text=text,
        command=command,
        bg=bg,
        fg=fg,
        activebackground=hover or bg,
        activeforeground=fg,
        disabledforeground="#cbd5e1",
        font=font(size, weight),
        relief="flat",
        bd=0,
        highlightthickness=0,
        cursor="hand2",
        padx=padx,
        pady=pady,
        state=state,
        **kwargs,
    )
    normal_bg = bg

    def on_enter(_e):
        if btn["state"] == "normal":
            btn.configure(bg=hover or normal_bg)

    def on_leave(_e):
        if btn["state"] == "normal":
            btn.configure(bg=normal_bg)

    btn.bind("<Enter>", on_enter)
    btn.bind("<Leave>", on_leave)
    return btn


def ghost_button(parent, text, command, fg="#334155", hover="#e2e8f0", bg="#ffffff", padx=14, pady=8, **kwargs) -> tk.Button:
    btn = hover_button(parent, text, command, bg=bg, fg=fg, hover=hover, size=10, weight="normal", padx=padx, pady=pady, **kwargs)
    btn.configure(highlightthickness=1, highlightbackground="#d7deea", highlightcolor="#d7deea")
    return btn


class StatCard(tk.Frame):
    """顶部指标卡：小标题 + 大数字 + 说明。"""

    def __init__(self, parent, title: str, value: str = "--", accent: str = "#6366f1", sub: str = "", bg: str = CARD):
        super().__init__(parent, bg=bg, highlightthickness=1, highlightbackground=BORDER, bd=0)
        self.accent = accent
        self._bar = tk.Frame(self, bg=accent, width=4)
        self._bar.pack(side="left", fill="y")
        body = tk.Frame(self, bg=bg)
        body.pack(side="left", fill="both", expand=True, padx=12, pady=9)
        self._title = tk.Label(body, text=title, font=font(9), fg=MUTED, bg=bg, anchor="w")
        self._title.pack(fill="x")
        self._value = tk.Label(body, text=value, font=font(19, "bold"), fg=TEXT, bg=bg, anchor="w")
        self._value.pack(fill="x")
        self._sub = tk.Label(body, text=sub, font=font(8), fg=SUBTLE, bg=bg, anchor="w")
        self._sub.pack(fill="x")

    def set(self, value: str, sub: str | None = None, color: str | None = None):
        self._value.configure(text=value, fg=color or TEXT)
        if sub is not None:
            self._sub.configure(text=sub)

    def reset(self, value: str = "--", sub: str = ""):
        self._value.configure(text=value, fg=TEXT)
        self._sub.configure(text=sub)


class LogConsole(tk.Frame):
    """深色终端风格日志区，线程安全写入请由主线程调用 write()。"""

    TAGS = {
        "info": ("#cbd5e1", "normal"),
        "dim": ("#64748b", "normal"),
        "ok": ("#34d399", "bold"),
        "warn": ("#fbbf24", "normal"),
        "err": ("#f87171", "bold"),
        "step": ("#93c5fd", "bold"),
        "accent": ("#c4b5fd", "bold"),
    }

    def __init__(self, parent, height: int = 12, bg: str = "#0b1220", **kwargs):
        super().__init__(parent, bg=bg, highlightthickness=1, highlightbackground="#1e293b", bd=0, **kwargs)
        self.text = tk.Text(
            self,
            bg=bg,
            fg="#cbd5e1",
            insertbackground="#cbd5e1",
            relief="flat",
            bd=0,
            wrap="word",
            font=("Consolas", 9),
            padx=12,
            pady=10,
            height=height,
            spacing1=1,
            spacing3=2,
            state="disabled",
            highlightthickness=0,
        )
        self.text.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.text.yview, style="App.Vertical.TScrollbar")
        sb.pack(side="right", fill="y", padx=(0, 4), pady=4)
        self.text.configure(yscrollcommand=sb.set)
        for tag, (color, weight) in self.TAGS.items():
            self.text.tag_configure(tag, foreground=color, font=("Consolas", 9, weight))

    def clear(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")

    def write(self, message: str, tag: str = "info", stamp: bool = True):
        self.text.configure(state="normal")
        if stamp:
            self.text.insert("end", datetime.now().strftime("%H:%M:%S  "), "dim")
        self.text.insert("end", message + "\n", tag)
        self.text.see("end")
        self.text.configure(state="disabled")


def section_title(parent, title: str, sub: str = "", bg: str = CARD, accent: str = "#6d5efc"):
    wrap = tk.Frame(parent, bg=bg)
    bar = tk.Frame(wrap, bg=accent, width=4, height=18)
    bar.pack(side="left", padx=(0, 8))
    bar.pack_propagate(False)
    tk.Label(wrap, text=title, font=font(11, "bold"), fg=TEXT, bg=bg).pack(side="left")
    if sub:
        tk.Label(wrap, text=sub, font=font(9), fg=SUBTLE, bg=bg).pack(side="left", padx=(8, 0), pady=(2, 0))
    return wrap
