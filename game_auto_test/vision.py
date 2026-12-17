# -*- coding: utf-8 -*-
"""图像识别：OpenCV 模板匹配 + 结果标注。"""
from __future__ import annotations

import os
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Match:
    x: int          # 左上角 x
    y: int          # 左上角 y
    w: int
    h: int
    confidence: float

    @property
    def cx(self) -> int:
        return self.x + self.w // 2

    @property
    def cy(self) -> int:
        return self.y + self.h // 2


class TemplateStore:
    """模板图片按需加载并缓存。"""

    def __init__(self, templates_dir: str):
        self.templates_dir = templates_dir
        self._cache: dict[str, np.ndarray] = {}

    def get(self, name: str) -> np.ndarray:
        if name not in self._cache:
            path = name if os.path.isabs(name) else os.path.join(self.templates_dir, name)
            if not os.path.exists(path):
                raise FileNotFoundError(f"模板文件不存在：{path}")
            img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError(f"模板图片无法解析：{path}")
            self._cache[name] = img
        return self._cache[name]

    def names(self) -> list[str]:
        if not os.path.isdir(self.templates_dir):
            return []
        return sorted(f for f in os.listdir(self.templates_dir) if f.lower().endswith((".png", ".jpg", ".jpeg")))


def find_best(screen: np.ndarray, template: np.ndarray) -> tuple[float, Match | None]:
    """在屏幕截图中查找模板最佳位置，返回 (最高置信度, 最佳位置)。"""
    if screen is None or template is None:
        return 0.0, None
    sh, sw = screen.shape[:2]
    th, tw = template.shape[:2]
    if th > sh or tw > sw or th < 2 or tw < 2:
        return 0.0, None
    if screen.ndim == 2:
        screen = cv2.cvtColor(screen, cv2.COLOR_GRAY2BGR)
    if template.ndim == 2:
        template = cv2.cvtColor(template, cv2.COLOR_GRAY2BGR)
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    match = Match(x=int(max_loc[0]), y=int(max_loc[1]), w=tw, h=th, confidence=float(max_val))
    return float(max_val), match


def match_template(screen: np.ndarray, template: np.ndarray, threshold: float = 0.85) -> Match | None:
    """模板匹配，置信度达到阈值时返回命中位置，否则返回 None。"""
    score, match = find_best(screen, template)
    if match is not None and score >= threshold:
        return match
    return None


def annotate(screen: np.ndarray, match: Match | None = None, ok: bool = True, border: int = 8) -> np.ndarray:
    """给截图加结果标记：绿色=通过，红色=失败；命中模板时框出位置与中心点。"""
    img = screen.copy()
    h, w = img.shape[:2]
    color = (94, 197, 34) if ok else (68, 68, 239)      # BGR: 绿 / 红
    thick = max(3, w // 180)
    # 外边框
    cv2.rectangle(img, (0, 0), (w - 1, h - 1), color, border)
    if match is not None:
        cv2.rectangle(img, (match.x, match.y), (match.x + match.w, match.y + match.h), color, thick)
        cv2.circle(img, (match.cx, match.cy), max(6, w // 90), color, -1)
        cv2.circle(img, (match.cx, match.cy), max(12, w // 45), color, thick)
        cv2.line(img, (match.cx - 22, match.cy), (match.cx + 22, match.cy), color, max(2, w // 240))
        cv2.line(img, (match.cx, match.cy - 22), (match.cx, match.cy + 22), color, max(2, w // 240))
    return img
