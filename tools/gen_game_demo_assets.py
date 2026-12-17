# -*- coding: utf-8 -*-
"""生成游戏自动化测试工具的内置演示素材（模拟手游界面、模板图、热区布局）。

仅在开发阶段运行，生成结果已随仓库提交：
    python tools/gen_game_demo_assets.py

产出：
    game_auto_test/demo_assets/screens/*.png   模拟设备各个状态的整屏截图
    game_auto_test/demo_assets/overlay/*.png   货币胶囊、Toast 贴片
    game_auto_test/templates/*.png             图像识别模板
    game_auto_test/demo_assets/layout.json     虚拟设备的热区坐标
"""
from __future__ import annotations

import json
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DIR = os.path.join(ROOT, "game_auto_test")
SCREEN_DIR = os.path.join(GAME_DIR, "demo_assets", "screens")
OVERLAY_DIR = os.path.join(GAME_DIR, "demo_assets", "overlay")
TPL_DIR = os.path.join(GAME_DIR, "templates")
FONT_DIR = r"C:\Windows\Fonts"
W, H = 720, 1280

for d in (SCREEN_DIR, OVERLAY_DIR, TPL_DIR):
    os.makedirs(d, exist_ok=True)

_font_cache: dict = {}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key not in _font_cache:
        name = "msyhbd.ttc" if bold else "msyh.ttc"
        _font_cache[key] = ImageFont.truetype(os.path.join(FONT_DIR, name), size)
    return _font_cache[key]


def rgb(h: str):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def vgrad(w: int, h: int, stops) -> Image.Image:
    ys = np.linspace(0, 1, h, dtype=np.float32)
    pos = [s[0] for s in stops]
    cols = np.array([rgb(s[1]) for s in stops], dtype=np.float32)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        arr[:, :, c] = np.interp(ys, pos, cols[:, c])[:, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def hgrad_arr(w: int, h: int, c1, c2) -> Image.Image:
    xs = np.linspace(0, 1, w, dtype=np.float32)
    cols = np.array([rgb(c1) if isinstance(c1, str) else c1,
                     rgb(c2) if isinstance(c2, str) else c2], dtype=np.float32)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        arr[:, :, c] = np.interp(xs, [0, 1], cols[:, c])[None, :]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def add_glow(img: Image.Image, cx, cy, rx, ry, color, alpha=90, blur=70):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(*color, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    img.alpha_composite(layer)


def add_stars(img: Image.Image, seed: int, n: int = 150, top=0, bottom=H):
    rnd = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(n):
        x = rnd.randint(0, W)
        y = rnd.randint(top, bottom)
        r = rnd.choice([0.7, 0.9, 1.2, 1.6, 2.2])
        a = rnd.randint(50, 190)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(226, 232, 255, a))
        if r > 2.0:
            d.line([x - 4, y, x + 4, y], fill=(226, 232, 255, a // 2), width=1)
            d.line([x, y - 4, x, y + 4], fill=(226, 232, 255, a // 2), width=1)
    img.alpha_composite(layer)


def glass(img: Image.Image, box, radius, fill=(255, 255, 255, 18), outline=(255, 255, 255, 48), width=1):
    x1, y1, x2, y2 = [int(v) for v in box]
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=fill, outline=outline, width=width)
    img.alpha_composite(layer)


def grad_round(img: Image.Image, box, radius, c1, c2, glow=None, glow_alpha=110):
    x1, y1, x2, y2 = [int(v) for v in box]
    w, h = x2 - x1, y2 - y1
    if glow:
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.rounded_rectangle([x1, y1 + 6, x2, y2 + 8], radius=radius, fill=(*rgb(glow), glow_alpha))
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(16)))
    grad = hgrad_arr(w, h, c1, c2)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    img.paste(grad, (x1, y1), mask)
    # 顶部柔和高光
    hl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hd.rounded_rectangle([3, 2, w - 4, h // 2], radius=radius - 2, fill=(255, 255, 255, 26))
    hm = Image.new("L", (w, h), 0)
    ImageDraw.Draw(hm).rounded_rectangle([3, 2, w - 4, int(h * 0.55)], radius=radius - 2, fill=255)
    img.paste(Image.alpha_composite(img.crop((x1, y1, x2, y2)), Image.composite(hl, Image.new("RGBA", (w, h), (0, 0, 0, 0)), hm)),
              (x1, y1))


def text_glow(img: Image.Image, xy, text, fnt, fill, glow_color, anchor="mm", blur=14, alpha=180, offset=(0, 0)):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((xy[0] + offset[0], xy[1] + offset[1]), text, font=fnt, fill=(*glow_color, alpha), anchor=anchor)
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(img).text((xy[0], xy[1]), text, font=fnt, fill=fill, anchor=anchor)


def pill_icon(img: Image.Image, cx: int, cy: int, r: int, c1, c2, char: str, char_size: int,
              char_color=(255, 255, 255, 255)):
    box = (cx - r, cy - r, cx + r, cy + r)
    grad_round(img, box, r, c1, c2)
    d = ImageDraw.Draw(img)
    d.text((cx, cy - 1), char, font=font(char_size, True), fill=char_color, anchor="mm")


def diamond(img: Image.Image, cx, cy, rx, ry, c_light, c_dark, glow=None, glow_alpha=140):
    if glow:
        add_glow(img, cx, cy, rx * 1.5, ry * 1.5, rgb(glow), glow_alpha, int(rx * 0.7))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    top, right, bottom, left = (cx, cy - ry), (cx + rx, cy), (cx, cy + ry), (cx - rx, cy)
    d.polygon([top, right, bottom, (cx, cy)], fill=rgb(c_light) + (255,))
    d.polygon([top, left, bottom, (cx, cy)], fill=rgb(c_dark) + (255,))
    d.line([top, right, bottom, left, top], fill=(255, 255, 255, 110), width=2)
    img.alpha_composite(layer)


# --------------------------------------------------------------------------------------
# 基础场景
# --------------------------------------------------------------------------------------
def base_bg(palette, seed=7, stars=150, glows=()):
    img = vgrad(W, H, palette)
    for g in glows:
        add_glow(img, *g[:5], g[5] if len(g) > 5 else 70)
    add_stars(img, seed, stars)
    return img


def draw_mountains(img, base_y, color, peaks, alpha=255):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = [(-40, base_y), (-40, base_y)]
    xs = np.linspace(-40, W + 40, peaks + 1)
    h = 2
    for i, x in enumerate(xs[1:]):
        y = base_y - (i % 2) * 70 - 40 * math.sin(i * 1.7) - 20
        pts.append((x, y))
    pts += [(W + 40, base_y)]
    d.polygon(pts, fill=(*rgb(color), alpha))
    img.alpha_composite(layer)


def draw_island(img, cx, cy, w, h, top_color="#24356b", body_color="#111c42"):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.polygon([(cx - w // 2, cy), (cx + w // 2, cy), (cx + w // 4, cy + h), (cx - w // 3, cy + h // 2)],
              fill=rgb(body_color) + (255,))
    d.ellipse([cx - w // 2, cy - h // 5, cx + w // 2, cy + h // 5], fill=rgb(top_color) + (255,))
    img.alpha_composite(layer)


def draw_crystal_cluster(img, cx, cy, scale=1.0):
    for dx, hh, rx, cl, cd in [(-26, 80, 15, "#93c5fd", "#3b82f6"), (8, 120, 20, "#c4b5fd", "#7c3aed"),
                               (44, 66, 13, "#67e8f9", "#0891b2")]:
        diamond(img, int(cx + dx * scale), int(cy - hh * scale / 2), int(rx * scale), int(hh * scale / 2), cl, cd)


def save_screen(img: Image.Image, name: str):
    img.convert("RGB").save(os.path.join(SCREEN_DIR, name), "PNG", optimize=True)


def save_template(img: Image.Image, name: str, box):
    x1, y1, x2, y2 = box
    img.convert("RGB").crop((x1, y1, x2, y2)).save(os.path.join(TPL_DIR, name), "PNG", optimize=True)


# --------------------------------------------------------------------------------------
# 1. 登录页
# --------------------------------------------------------------------------------------
def build_login():
    img = base_bg([(0, "#070b24"), (0.5, "#141044"), (1, "#2a1a5e")], seed=11, stars=160,
                  glows=[(110, 200, 260, 260, rgb("#7c3aed"), 90, 90),
                         (640, 560, 220, 220, rgb("#0891b2"), 70, 90),
                         (360, 1180, 320, 240, rgb("#a855f7"), 70, 110)])
    # 地平线星球
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([-160, 1040, 880, 2000], fill=(20, 24, 66, 255))
    d.ellipse([-160, 1040, 880, 2000], outline=(129, 140, 248, 90), width=3)
    img.alpha_composite(layer)
    add_glow(img, 360, 1080, 330, 60, rgb("#818cf8"), 60, 50)

    diamond(img, 360, 196, 34, 46, "#a5f3fc", "#38bdf8", glow="#22d3ee", glow_alpha=140)
    diamond(img, 322, 232, 13, 18, "#ddd6fe", "#8b5cf6", glow="#8b5cf6", glow_alpha=90)
    diamond(img, 402, 226, 10, 14, "#fbcfe8", "#ec4899", glow="#ec4899", glow_alpha=80)

    d = ImageDraw.Draw(img)
    d.text((360, 268), "S T A R L I G H T   J O U R N E Y", font=font(19, True), fill=(165, 180, 252, 255), anchor="mm")
    text_glow(img, (360, 356), "星旅幻想", font(98, True), (255, 255, 255, 255), rgb("#7c3aed"), blur=18, alpha=200)
    d = ImageDraw.Draw(img)
    d.text((360, 446), "星宠结伴  ·  幻想大世界", font=font(30), fill=(199, 210, 254, 255), anchor="mm")

    glass(img, (160, 700, 560, 764), 32, fill=(255, 255, 255, 20), outline=(255, 255, 255, 66))
    d = ImageDraw.Draw(img)
    d.ellipse([194, 722, 214, 742], fill=(74, 222, 128, 255))
    d.text((230, 731), "晨曦之境 · 流畅", font=font(25), fill=(224, 231, 255, 255), anchor="lm")

    grad_round(img, (110, 880, 610, 976), 30, "#7c3aed", "#2563eb", glow="#6366f1", glow_alpha=130)
    d = ImageDraw.Draw(img)
    d.text((360, 927), "开始游戏", font=font(40, True), fill=(255, 255, 255, 255), anchor="mm")
    d.text((360, 1190), "用户协议   |   隐私政策   |   健康游戏忠告", font=font(20), fill=(148, 163, 184, 255), anchor="mm")
    d.text((360, 1238), "Demo v1.0  ·  仅供自动化测试演示", font=font(17), fill=(100, 116, 139, 255), anchor="mm")

    save_screen(img, "login.png")
    save_template(img, "btn_start.png", (100, 860, 620, 996))
    return {"login": {"start": [110, 880, 500, 96]}}


# --------------------------------------------------------------------------------------
# 2. 大厅 & 引导
# --------------------------------------------------------------------------------------
NAV_CENTERS = [72, 216, 360, 504, 648]
NAV_ITEMS = [("战", "冒险", "#f59e0b", "#ea580c"), ("宠", "星宠", "#f472b6", "#db2777"),
             ("包", "背包", "#22d3ee", "#2563eb"), ("商", "商城", "#a78bfa", "#7c3aed"),
             ("家", "家园", "#34d399", "#059669")]


def build_lobby_base():
    img = base_bg([(0, "#0a1230"), (0.45, "#152a5e"), (1, "#0d1638")], seed=23, stars=120,
                  glows=[(560, 300, 260, 240, rgb("#f59e0b"), 60, 100),
                         (120, 480, 260, 260, rgb("#22d3ee"), 55, 110),
                         (400, 900, 300, 200, rgb("#7c3aed"), 60, 110)])
    # 太阳
    add_glow(img, 556, 302, 110, 110, rgb("#fcd34d"), 130, 40)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse([502, 248, 610, 356], fill=(253, 230, 138, 235))
    img.alpha_composite(layer)

    draw_mountains(img, 760, "#132554", 7)
    draw_mountains(img, 840, "#0e1c44", 6)

    # 云雾
    mist = Image.new("RGBA", img.size, (0, 0, 0, 0))
    md = ImageDraw.Draw(mist)
    for x, y, w, h in [(60, 700, 420, 90), (320, 760, 480, 100), (-40, 800, 380, 90)]:
        md.ellipse([x, y, x + w, y + h], fill=(226, 232, 255, 26))
    img.alpha_composite(mist.filter(ImageFilter.GaussianBlur(30)))

    draw_island(img, 170, 690, 330, 120)
    draw_island(img, 590, 600, 240, 90)
    draw_crystal_cluster(img, 170, 660, 0.9)
    draw_crystal_cluster(img, 590, 580, 0.62)

    # 中央星辉法阵
    for r, col, a in [(150, "#38bdf8", 80), (112, "#a78bfa", 110), (74, "#67e8f9", 140)]:
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        d.ellipse([360 - r, 610 - r, 360 + r, 610 + r], outline=(*rgb(col), a), width=3)
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(3)))
    add_glow(img, 360, 610, 110, 110, rgb("#22d3ee"), 80, 45)
    diamond(img, 360, 600, 40, 68, "#e0f2fe", "#38bdf8", glow="#22d3ee", glow_alpha=130)
    diamond(img, 398, 640, 18, 28, "#ede9fe", "#8b5cf6", glow="#8b5cf6", glow_alpha=100)

    # 顶部信息条
    bar = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(bar)
    bd.rectangle([0, 0, W, 108], fill=(7, 11, 32, 180))
    bd.line([0, 108, W, 108], fill=(148, 163, 255, 40), width=1)
    img.alpha_composite(bar)
    grad_round(img, (24, 22, 92, 90), 34, "#8b5cf6", "#ec4899")
    d = ImageDraw.Draw(img)
    d.text((58, 55), "临", font=font(30, True), fill=(255, 255, 255, 255), anchor="mm")
    d.text((108, 42), "星临者 · 舒", font=font(26, True), fill=(248, 250, 252, 255), anchor="lm")
    d.text((108, 74), "Lv.38  ·  晨曦港", font=font(19), fill=(165, 180, 252, 255), anchor="lm")
    glass(img, (536, 28, 696, 82), 27, fill=(255, 255, 255, 24), outline=(255, 255, 255, 60))
    d = ImageDraw.Draw(img)
    d.ellipse([550, 44, 572, 66], fill=(251, 191, 36, 255))
    d.text((582, 54), "1,280", font=font(22, True), fill=(254, 243, 199, 255), anchor="lm")
    d.text((642, 54), "星晶", font=font(17), fill=(253, 230, 138, 255), anchor="rm")

    # 地点标题
    text_glow(img, (360, 190), "晨曦港", font(60, True), (255, 255, 255, 255), rgb("#22d3ee"), blur=14, alpha=170)
    d = ImageDraw.Draw(img)
    d.text((360, 246), "—  主城 · 星临者的港湾  —", font=font(22), fill=(191, 219, 254, 255), anchor="mm")

    # 主线任务条
    glass(img, (56, 296, 664, 398), 22, fill=(255, 255, 255, 20), outline=(255, 255, 255, 55))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([74, 314, 148, 350], 18, fill=(251, 191, 36, 235))
    d.text((111, 331), "主线", font=font(19, True), fill=(41, 26, 4, 255), anchor="mm")
    d.text((162, 331), "第三章 · 星陨之夜", font=font(25, True), fill=(248, 250, 252, 255), anchor="lm")
    d.text((74, 374), "前往星陨峡谷，调查坠落的星辉", font=font(19), fill=(203, 213, 225, 255), anchor="lm")
    grad_round(img, (548, 324, 644, 372), 24, "#fbbf24", "#f59e0b")
    d = ImageDraw.Draw(img)
    d.text((596, 347), "前往", font=font(22, True), fill=(41, 26, 4, 255), anchor="mm")

    # 底部导航
    nav = Image.new("RGBA", img.size, (0, 0, 0, 0))
    nd = ImageDraw.Draw(nav)
    nd.rounded_rectangle([0, 1132, W, H + 40], 0, fill=(8, 12, 34, 240))
    nd.line([0, 1132, W, 1132], fill=(148, 163, 255, 55), width=1)
    img.alpha_composite(nav)
    for cx, (ch, label, c1, c2) in zip(NAV_CENTERS, NAV_ITEMS):
        add_glow(img, cx, 1182, 40, 34, rgb(c2), 55, 16)
        pill_icon(img, cx, 1182, 30, c1, c2, ch, 28)
        d = ImageDraw.Draw(img)
        d.text((cx, 1238), label, font=font(20), fill=(203, 213, 225, 255), anchor="mm")
    return img


def build_lobby(lobby):
    save_screen(lobby, "lobby.png")
    save_template(lobby, "nav_backpack.png", (284, 1130, 436, 1280))
    save_template(lobby, "nav_shop.png", (428, 1130, 580, 1280))
    save_template(lobby, "title_lobby.png", (246, 148, 474, 238))
    return {
        "lobby": {
            "nav_bag": [288, 1136, 144, 138],
            "nav_shop": [432, 1136, 144, 138],
        }
    }


def build_guide(lobby):
    img = lobby.copy()
    overlay = Image.new("RGBA", img.size, (5, 8, 25, 176))
    img.alpha_composite(overlay)
    # 高亮圈
    add_glow(img, 360, 1182, 70, 70, rgb("#22d3ee"), 130, 26)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([300, 1122, 420, 1242], outline=(103, 232, 249, 255), width=5)
    img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    d.text((360, 1090), "点这里打开背包", font=font(24, True), fill=(165, 243, 252, 255), anchor="mm")

    glass(img, (40, 790, 680, 1070), 30, fill=(20, 26, 64, 245), outline=(251, 191, 36, 170), width=3)
    # 导师头像
    grad_round(img, (72, 820, 140, 888), 34, "#fbbf24", "#f472b6")
    d = ImageDraw.Draw(img)
    d.text((106, 853), "露", font=font(30, True), fill=(41, 26, 4, 255), anchor="mm")
    d.text((156, 840), "星宠导师 · 露露", font=font(27, True), fill=(253, 224, 71, 255), anchor="lm")
    d.text((156, 874), "新手引导  1/3", font=font(19), fill=(148, 163, 184, 255), anchor="lm")
    d.text((76, 928), "欢迎来到晨曦港，星临者！", font=font(28), fill=(248, 250, 252, 255), anchor="lm")
    d.text((76, 975), "点击「背包」查看你的初始物资吧～", font=font(26), fill=(219, 234, 254, 255), anchor="lm")
    glass(img, (488, 1006, 648, 1054), 24, fill=(59, 130, 246, 90), outline=(147, 197, 253, 190))
    d = ImageDraw.Draw(img)
    d.text((568, 1029), "跳过引导", font=font(22), fill=(224, 242, 254, 255), anchor="mm")

    save_screen(img, "guide.png")
    save_template(img, "btn_skip_guide.png", (480, 998, 656, 1062))
    return {"guide": {"skip": [488, 1006, 160, 48], "bag": [288, 1136, 144, 138]}}


# --------------------------------------------------------------------------------------
# 3. 背包 / 道具详情
# --------------------------------------------------------------------------------------
CARD_W, CARD_H = 300, 246
CARD_X = [42, 378]
CARD_Y = [206, 468, 730]
POTION_RECT = [CARD_X[0], CARD_Y[0], CARD_W, CARD_H]

ITEMS = [
    ("药", "星能药剂", "消耗品", "#f472b6", "#fb7185"),
    ("捕", "捕捉胶囊", "消耗品", "#22d3ee", "#3b82f6"),
    ("石", "星辉石", "材料", "#fbbf24", "#f59e0b"),
    ("果", "回复果实", "消耗品", "#34d399", "#10b981"),
    ("尘", "强化晶尘", "材料", "#a78bfa", "#8b5cf6"),
    ("钥", "秘银钥匙", "道具", "#60a5fa", "#6366f1"),
]
ITEM_COUNTS = [None, 12, 5, 8, 2, 1]


def header(img, title):
    back = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(back)
    bd.rectangle([0, 0, W, 112], fill=(7, 11, 32, 90))
    img.alpha_composite(back)
    glass(img, (30, 32, 100, 102), 22, fill=(255, 255, 255, 22), outline=(255, 255, 255, 60))
    d = ImageDraw.Draw(img)
    d.text((62, 62), "‹", font=font(52, True), fill=(241, 245, 249, 255), anchor="mm")
    text_glow(img, (360, 64), title, font(44, True), (255, 255, 255, 255), rgb("#6366f1"), blur=10, alpha=140)
    # 货币胶囊占位背景（真正的数值由 overlay 动态叠加）
    glass(img, (522, 40, 688, 92), 26, fill=(255, 255, 255, 16), outline=(255, 255, 255, 45))


def tabs(img, labels, active=0):
    d = ImageDraw.Draw(img)
    centers = [100, 240, 380]
    for i, (cx, label) in enumerate(zip(centers, labels)):
        if i == active:
            d.text((cx, 150), label, font=font(26, True), fill=(255, 255, 255, 255), anchor="mm")
            bar = hgrad_arr(56, 5, "#22d3ee", "#818cf8")
            img.paste(bar, (cx - 28, 174))
        else:
            d.text((cx, 150), label, font=font(24), fill=(148, 163, 184, 255), anchor="mm")


def build_backpack(potion_count: int):
    img = base_bg([(0, "#0b1130"), (0.5, "#191b4e"), (1, "#131236")], seed=31, stars=80,
                  glows=[(120, 260, 240, 240, rgb("#7c3aed"), 55, 100),
                         (640, 900, 250, 250, rgb("#0891b2"), 50, 110)])
    header(img, "背包")
    tabs(img, ["道具", "装备", "材料"], 0)
    d = ImageDraw.Draw(img)
    counts = [potion_count] + ITEM_COUNTS[1:]
    for idx, (ch, name, typ, c1, c2) in enumerate(ITEMS):
        x = CARD_X[idx % 2]
        y = CARD_Y[idx // 2]
        glass(img, (x, y, x + CARD_W, y + CARD_H), 26, fill=(255, 255, 255, 16), outline=(255, 255, 255, 42))
        grad_round(img, (x + 106, y + 20, x + 194, y + 108), 24, c1, c2)
        d = ImageDraw.Draw(img)
        d.text((x + 150, y + 63), ch, font=font(42, True), fill=(255, 255, 255, 255), anchor="mm")
        d.text((x + 150, y + 148), name, font=font(27, True), fill=(248, 250, 252, 255), anchor="mm")
        d.ellipse([x + 26, y + 196, x + 34, y + 204], fill=(*rgb(c1), 255))
        d.text((x + 42, y + 200), typ, font=font(19), fill=(148, 163, 184, 255), anchor="lm")
        d.text((x + CARD_W - 24, y + 199), f"×{counts[idx]}", font=font(24, True), fill=(241, 245, 249, 255), anchor="rm")
    return img


def draw_currency_overlay(value: int):
    layer = Image.new("RGBA", (166, 52), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([0, 0, 165, 51], 26, fill=(255, 255, 255, 30), outline=(255, 255, 255, 70), width=1)
    d.ellipse([12, 13, 38, 39], fill=(251, 191, 36, 255))
    d.ellipse([17, 18, 33, 34], fill=(253, 224, 71, 255))
    d.text((48, 25), f"{value:,}", font=font(23, True), fill=(254, 243, 199, 255), anchor="lm")
    d.text((154, 26), "星晶", font=font(17), fill=(253, 230, 138, 255), anchor="rm")
    layer.save(os.path.join(OVERLAY_DIR, f"currency_{value}.png"))
    return layer


def composite_currency(img, value):
    layer = Image.open(os.path.join(OVERLAY_DIR, f"currency_{value}.png")).convert("RGBA")
    img.alpha_composite(layer, (522, 40))
    return img


def build_detail(potion_count: int):
    img = build_backpack(potion_count)
    dim = Image.new("RGBA", img.size, (5, 8, 25, 150))
    img.alpha_composite(dim)

    sheet = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheet)
    sd.rounded_rectangle([0, 470, W, H + 40], 38, fill=(19, 23, 56, 255), outline=(139, 124, 255, 110), width=2)
    img.alpha_composite(sheet)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([330, 488, 390, 495], 3, fill=(100, 116, 139, 255))
    add_glow(img, 360, 602, 105, 100, rgb("#fb7185"), 80, 40)
    grad_round(img, (285, 526, 435, 676), 36, "#f472b6", "#fb7185")
    d = ImageDraw.Draw(img)
    d.text((360, 600), "药", font=font(68, True), fill=(255, 255, 255, 255), anchor="mm")
    d.text((360, 736), "星能药剂", font=font(46, True), fill=(248, 250, 252, 255), anchor="mm")
    # 标签
    glass(img, (236, 784, 330, 822), 19, fill=(244, 114, 182, 40), outline=(244, 114, 182, 110))
    glass(img, (342, 784, 436, 822), 19, fill=(251, 191, 36, 32), outline=(251, 191, 36, 120))
    d = ImageDraw.Draw(img)
    d.text((283, 802), "消耗品", font=font(20), fill=(251, 207, 232, 255), anchor="mm")
    d.text((389, 802), "稀有", font=font(20, True), fill=(253, 224, 71, 255), anchor="mm")
    d.text((360, 864), "恢复 1 名星宠 30% 最大生命值", font=font(26), fill=(203, 213, 225, 255), anchor="mm")
    d.line([80, 908, 640, 908], fill=(148, 163, 184, 60), width=1)
    d.text((88, 952), "当前持有", font=font(24), fill=(148, 163, 184, 255), anchor="lm")
    d.text((632, 950), f"×{potion_count}", font=font(30, True), fill=(248, 250, 252, 255), anchor="rm")
    glass(img, (60, 992, 660, 1052), 18, fill=(124, 92, 255, 42), outline=(167, 139, 250, 90))
    d = ImageDraw.Draw(img)
    d.text((360, 1021), "效果：立即恢复生命，战斗内外均可使用", font=font(22), fill=(221, 214, 254, 255), anchor="mm")

    glass(img, (56, 1096, 336, 1200), 28, fill=(255, 255, 255, 14), outline=(148, 163, 184, 110))
    d = ImageDraw.Draw(img)
    d.text((196, 1147), "取消", font=font(30), fill=(226, 232, 240, 255), anchor="mm")
    if potion_count > 0:
        grad_round(img, (384, 1096, 664, 1200), 28, "#22d3ee", "#7c3aed", glow="#6366f1", glow_alpha=100)
        d = ImageDraw.Draw(img)
        d.text((524, 1147), "使用", font=font(32, True), fill=(255, 255, 255, 255), anchor="mm")
    else:
        glass(img, (384, 1096, 664, 1200), 28, fill=(71, 85, 105, 110), outline=(100, 116, 139, 120))
        d = ImageDraw.Draw(img)
        d.text((524, 1147), "数量不足", font=font(28, True), fill=(148, 163, 184, 255), anchor="mm")
    return img


def build_backpacks_and_detail():
    for c in range(4):
        # 底图不含货币胶囊，运行时由 DemoDevice 按当前星晶数量动态叠加
        save_screen(build_backpack(c), f"backpack_{c}.png")
        save_screen(build_detail(c), f"detail_{c}.png")
    base = composite_currency(build_backpack(3), 1280)
    save_template(base, "title_backpack.png", (284, 20, 436, 104))
    save_template(base, "item_potion.png", (38, 200, 346, 458))
    save_template(base, "item_potion.png", (38, 200, 346, 458))
    save_template(composite_currency(build_detail(3), 1280), "btn_use.png", (374, 1086, 674, 1210))
    return {
        "backpack": {"potion": POTION_RECT, "back": [30, 32, 70, 70]},
        "item_detail": {"use": [384, 1096, 280, 104], "cancel": [56, 1096, 280, 104]},
    }


def build_use_confirm():
    img = composite_currency(build_detail(3), 1280)
    dim = Image.new("RGBA", img.size, (4, 6, 18, 165))
    img.alpha_composite(dim)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([88, 388, 632, 892], 36, fill=(23, 28, 70, 252), outline=(167, 139, 250, 130), width=2)
    img.alpha_composite(layer)
    add_glow(img, 360, 488, 72, 72, rgb("#f472b6"), 85, 36)
    grad_round(img, (304, 432, 416, 544), 28, "#f472b6", "#fb7185")
    d = ImageDraw.Draw(img)
    d.text((360, 486), "药", font=font(48, True), fill=(255, 255, 255, 255), anchor="mm")
    d.text((360, 604), "使用道具", font=font(38, True), fill=(248, 250, 252, 255), anchor="mm")
    d.text((360, 668), "确定使用 1 个「星能药剂」吗？", font=font(26), fill=(203, 213, 225, 255), anchor="mm")
    d.text((360, 716), "使用后持有数量将减少 1", font=font(21), fill=(148, 163, 184, 255), anchor="mm")
    grad_round(img, (116, 776, 344, 864), 26, "#22d3ee", "#6366f1", glow="#6366f1", glow_alpha=90)
    d = ImageDraw.Draw(img)
    d.text((230, 820), "确认", font=font(29, True), fill=(255, 255, 255, 255), anchor="mm")
    glass(img, (376, 776, 604, 864), 26, fill=(255, 255, 255, 12), outline=(148, 163, 184, 110))
    d = ImageDraw.Draw(img)
    d.text((490, 820), "取消", font=font(29), fill=(226, 232, 240, 255), anchor="mm")
    save_screen(img, "use_confirm.png")
    save_template(img, "btn_confirm_use.png", (106, 766, 354, 874))
    return {"use_confirm": {"confirm": [116, 776, 228, 88], "cancel": [376, 776, 228, 88]}}


# --------------------------------------------------------------------------------------
# 4. 商城 / 购买确认
# --------------------------------------------------------------------------------------
SHOP_X = [44, 376]
SHOP_Y = [394, 722]
SHOP_W, SHOP_H = 300, 310
BUY_RECT = [SHOP_X[0] + 42, SHOP_Y[0] + 244, 216, 52]
SHOP_ITEMS = [
    ("礼", "星辉礼包", "星晶×300 · 星辉石×2", "¥30", "#fbbf24", "#fb7185"),
    ("补", "每日补给", "星能药剂×2 · 体力×60", "¥6", "#22d3ee", "#3b82f6"),
    ("晶", "星晶包", "星晶×680", "¥128", "#a78bfa", "#7c3aed"),
    ("进", "进阶礼包", "强化晶尘×10 · 金币×5万", "¥68", "#34d399", "#059669"),
]


def build_shop():
    img = base_bg([(0, "#0b1130"), (0.5, "#191b4e"), (1, "#131236")], seed=47, stars=80,
                  glows=[(90, 300, 250, 250, rgb("#2563eb"), 55, 100),
                         (650, 960, 260, 260, rgb("#9333ea"), 55, 110)])
    header(img, "商城")
    tabs(img, ["推荐", "礼包", "星晶"], 0)
    # Banner
    grad_round(img, (44, 198, 676, 372), 28, "#6d28d9", "#2563eb", glow="#4f46e5", glow_alpha=80)
    add_glow(img, 600, 250, 90, 90, rgb("#f0abfc"), 75, 40)
    diamond(img, 594, 262, 34, 46, "#f5d0fe", "#c084fc", glow="#e879f9", glow_alpha=120)
    diamond(img, 636, 300, 16, 24, "#fbcfe8", "#ec4899", glow="#ec4899", glow_alpha=90)
    d = ImageDraw.Draw(img)
    d.text((80, 242), "星辉限时礼包", font=font(36, True), fill=(255, 255, 255, 255), anchor="lm")
    d.text((80, 294), "每日限购 1 次  ·  超值 300% 返利", font=font(21), fill=(224, 231, 255, 255), anchor="lm")
    d.text((80, 338), "¥30", font=font(34, True), fill=(253, 224, 71, 255), anchor="lm")
    d.text((170, 342), "原价 ¥98", font=font(19), fill=(196, 181, 253, 255), anchor="lm")

    for idx, (ch, name, sub, price, c1, c2) in enumerate(SHOP_ITEMS):
        x = SHOP_X[idx % 2]
        y = SHOP_Y[idx // 2]
        glass(img, (x, y, x + SHOP_W, y + SHOP_H), 26, fill=(255, 255, 255, 16), outline=(255, 255, 255, 42))
        grad_round(img, (x + 106, y + 18, x + 194, y + 106), 24, c1, c2)
        d = ImageDraw.Draw(img)
        d.text((x + 150, y + 61), ch, font=font(40, True), fill=(255, 255, 255, 255), anchor="mm")
        d.text((x + 150, y + 140), name, font=font(26, True), fill=(248, 250, 252, 255), anchor="mm")
        d.text((x + 150, y + 174), sub, font=font(17), fill=(148, 163, 184, 255), anchor="mm")
        d.text((x + 150, y + 210), price, font=font(32, True), fill=(253, 224, 71, 255), anchor="mm")
        grad_round(img, (x + 42, y + 244, x + 258, y + 296), 26, "#7c3aed", "#2563eb")
        d = ImageDraw.Draw(img)
        d.text((x + 150, y + 270), "购买", font=font(23, True), fill=(255, 255, 255, 255), anchor="mm")
    return img


def build_shop_and_confirm():
    base = build_shop()
    save_screen(base, "shop.png")
    base_cur = composite_currency(base, 1280)
    save_template(base_cur, "title_shop.png", (284, 20, 436, 104))
    save_template(base_cur, "btn_buy.png", (78, 630, 312, 700))

    img = composite_currency(build_shop(), 1280)
    dim = Image.new("RGBA", img.size, (4, 6, 18, 170))
    img.alpha_composite(dim)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([88, 366, 632, 900], 36, fill=(23, 28, 70, 252), outline=(251, 191, 36, 130), width=2)
    img.alpha_composite(layer)
    add_glow(img, 360, 452, 68, 68, rgb("#f59e0b"), 85, 36)
    grad_round(img, (310, 402, 410, 502), 26, "#fbbf24", "#fb7185")
    d = ImageDraw.Draw(img)
    d.text((360, 452), "礼", font=font(44, True), fill=(41, 26, 4, 255), anchor="mm")
    d.text((360, 560), "确认购买", font=font(38, True), fill=(248, 250, 252, 255), anchor="mm")
    d.text((360, 624), "星辉礼包  ·  ¥30", font=font(28, True), fill=(253, 224, 71, 255), anchor="mm")
    d.text((360, 676), "将消耗 300 星晶完成兑换", font=font(24), fill=(203, 213, 225, 255), anchor="mm")
    d.text((360, 720), "购买后道具将发送至背包", font=font(20), fill=(148, 163, 184, 255), anchor="mm")
    grad_round(img, (116, 780, 344, 868), 26, "#fbbf24", "#f59e0b", glow="#f59e0b", glow_alpha=90)
    d = ImageDraw.Draw(img)
    d.text((230, 823), "确认购买", font=font(27, True), fill=(41, 26, 4, 255), anchor="mm")
    glass(img, (376, 780, 604, 868), 26, fill=(255, 255, 255, 12), outline=(148, 163, 184, 110))
    d = ImageDraw.Draw(img)
    d.text((490, 823), "取消", font=font(29), fill=(226, 232, 240, 255), anchor="mm")
    save_screen(img, "buy_confirm.png")
    save_template(img, "btn_confirm_buy.png", (106, 770, 354, 878))
    return {"shop": {"buy_first": BUY_RECT, "back": [30, 32, 70, 70]},
            "buy_confirm": {"confirm": [116, 780, 228, 88], "cancel": [376, 780, 228, 88]}}


# --------------------------------------------------------------------------------------
# 5. Toast 贴片
# --------------------------------------------------------------------------------------
def make_toast(base: Image.Image, text: str, name: str):
    box = (120, 1148, 600, 1250)  # 480 x 102
    img = base.copy()
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([150, 1160, 570, 1238], 39, fill=(16, 185, 129, 245))
    img.alpha_composite(layer)
    d = ImageDraw.Draw(img)
    d.ellipse([176, 1185, 204, 1213], fill=(255, 255, 255, 240))
    d.line([(184, 1199), (190, 1205), (198, 1194)], fill=(5, 150, 105, 255), width=3, joint="curve")
    d.text((378, 1200), text, font=font(23, True), fill=(255, 255, 255, 255), anchor="mm")
    patch = img.crop(box)
    patch.convert("RGB").save(os.path.join(OVERLAY_DIR, name + ".png"), "PNG", optimize=True)
    # 在完整画面里生成模板（模板 = 贴片本身，匹配时用带背景的整块）
    tpl_path = os.path.join(TPL_DIR, name + ".png")
    patch.convert("RGB").save(tpl_path, "PNG", optimize=True)


def main():
    if not os.path.exists(os.path.join(FONT_DIR, "msyhbd.ttc")):
        print("未找到微软雅黑字体，无法生成演示素材")
        sys.exit(1)
    layout = {}
    for old in (os.listdir(SCREEN_DIR) if os.path.isdir(SCREEN_DIR) else []):
        os.remove(os.path.join(SCREEN_DIR, old))
    for v in (1280, 980, 680, 380, 80):
        draw_currency_overlay(v)
    layout.update(build_login())
    lobby = build_lobby_base()
    layout.update(build_lobby(lobby))
    layout.update(build_guide(lobby))
    layout.update(build_backpacks_and_detail())
    layout.update(build_use_confirm())
    layout.update(build_shop_and_confirm())

    # Toast 区域位于底部纯背景处，不含货币胶囊，可直接从底图生成
    make_toast(build_backpack(3), "使用成功 · 星能药剂 -1", "toast_used")
    make_toast(build_shop(), "购买成功 · 星辉礼包已放入背包", "toast_bought")

    with open(os.path.join(GAME_DIR, "demo_assets", "layout.json"), "w", encoding="utf-8") as f:
        json.dump(layout, f, ensure_ascii=False, indent=2)
    print(json.dumps(layout, ensure_ascii=False, indent=2))
    print("演示素材生成完成")


if __name__ == "__main__":
    main()
