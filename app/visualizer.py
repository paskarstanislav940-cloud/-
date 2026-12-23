"""Рендер визуализатора: аналитическое сглаживание через расстояние до фигуры.

Для каждого пикселя один раз считаются координаты относительно ближайшего столбика,
а на кадр остаётся только подставить высоту. Поэтому края ровные без суперсэмплинга.
Ту же геометрию повторяет static/preview.js — при правках менять оба файла.
"""
from __future__ import annotations

import numpy as np

from .models import Visualizer


def band_count(v: Visualizer) -> int:
    """Круг зеркальный: слева и справа одни и те же полосы, поэтому их вдвое меньше."""
    return v.bars // 2 + 1 if v.shape == "circle" else v.bars


def _rgb(color: str) -> np.ndarray:
    return np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


class Renderer:
    """Рисует кадры поверх фона нижнего блока. box — (x, y, w, h) внутри блока."""

    def __init__(self, v: Visualizer, block_w: int, block_h: int, background: np.ndarray):
        self.v = v
        cx, cy = v.cx * block_w, v.cy * block_h
        if v.shape == "circle":
            w = h = v.size * min(block_w, block_h)
        else:
            w, h = v.size * block_w, v.height * block_h
        x0 = max(0, int(cx - w / 2) - 2) & ~1
        y0 = max(0, int(cy - h / 2) - 2) & ~1
        x1 = min(block_w, (int(cx + w / 2) + 4) & ~1)
        y1 = min(block_h, (int(cy + h / 2) + 4) & ~1)
        self.box = (x0, y0, max(2, x1 - x0), max(2, y1 - y0))
        x0, y0, bw, bh = self.box
        self.bg = background[y0:y0 + bh, x0:x0 + bw].astype(np.float32)
        px = np.arange(x0, x0 + bw, dtype=np.float32) + 0.5 - cx
        py = np.arange(y0, y0 + bh, dtype=np.float32) + 0.5 - cy
        self.w, self.h = w, h
        getattr(self, f"_init_{v.shape}")(px, py)

    def frame(self, lv: np.ndarray) -> np.ndarray:
        alpha = getattr(self, f"_alpha_{self.v.shape}")(lv)
        out = self.bg.copy()
        flat = out.reshape(-1, 3)
        flat[self.idx] += (self.color - flat[self.idx]) * alpha[:, None]
        return (out + 0.5).astype(np.uint8)

    def _mix(self, t: np.ndarray) -> np.ndarray:
        a, b = _rgb(self.v.color1), _rgb(self.v.color2)
        return a + (b - a) * np.clip(t, 0, 1)[:, None]

    def _capsules(self, u: np.ndarray, along: np.ndarray, half: float) -> None:
        """Общая подготовка: оставляем только пиксели, до которых столбик может достать."""
        keep = np.flatnonzero(np.abs(u) < half + 1)
        self.idx, self.u2, self.along = keep, u[keep] ** 2, along[keep]
        self.half = half

    # --- круг
    def _init_circle(self, px: np.ndarray, py: np.ndarray) -> None:
        n = self.v.bars
        R1 = self.w / 2 - 1
        R0 = R1 * self.v.inner
        slot = 2 * np.pi / n
        X, Y = np.meshgrid(px, py)
        r = np.hypot(X, Y).ravel()
        a = np.arctan2(X, -Y).ravel()  # 0 — вверх, по часовой
        i = np.rint(a / slot)
        d = a - i * slot
        half = max(0.75, self.v.thickness * 0.5 * slot * R0)
        u = np.where((r > R0 - 2) & (r < R1 + 2), r * np.sin(d), 1e6)
        self._capsules(u, r * np.cos(d), half)
        i = i.astype(int)[self.idx] % n
        self.bar = np.minimum(i, n - i)
        self.a0, self.span = R0 + half, max(0.0, R1 - R0 - 2 * half)
        self.color = self._mix((r[self.idx] - R0) / max(1.0, R1 - R0))

    def _alpha_circle(self, lv: np.ndarray) -> np.ndarray:
        end = self.a0 + lv[self.bar] * self.span
        v = self.along - np.clip(self.along, self.a0, end)
        return np.clip(self.half + 0.5 - np.sqrt(self.u2 + v * v), 0, 1)

    # --- столбики
    def _init_bars(self, px: np.ndarray, py: np.ndarray) -> None:
        n = self.v.bars
        slot = self.w / n
        half = max(0.75, self.v.thickness * 0.5 * slot)
        X, Y = np.meshgrid(px + self.w / 2, py)
        X, Y = X.ravel(), Y.ravel()
        i = np.clip(np.floor(X / slot), 0, n - 1)
        # координата вдоль столбика: от центра в обе стороны либо от нижнего края вверх
        along = np.abs(Y) if self.v.mirror else self.h / 2 - Y
        self._capsules(X - (i + 0.5) * slot, along, half)
        self.bar = i.astype(int)[self.idx]
        full = self.h / 2 if self.v.mirror else self.h
        self.a0 = 0.0 if self.v.mirror else half
        self.span = max(0.0, full - half - self.a0)
        self.color = self._mix(self.along / full)

    _alpha_bars = _alpha_circle

    # --- волна
    def _init_wave(self, px: np.ndarray, py: np.ndarray) -> None:
        n = self.v.bars
        pos = (px + self.w / 2) / self.w * (n - 1)
        self.cols = np.flatnonzero((pos >= 0) & (pos <= n - 1))
        p = pos[self.cols]
        self.i0 = np.minimum(p.astype(int), n - 2)
        f = p - self.i0
        self.ease = (1 - np.cos(np.pi * f)) / 2
        self.sign = np.where(np.arange(n) % 2, 1.0, -1.0) * np.sqrt(np.clip(np.sin(np.linspace(0, np.pi, n)), 0, 1))
        self.half = 1 + self.v.thickness * 11
        self.amp = max(0.0, self.h / 2 - self.half - 1)
        self.py = py[:, None]
        self.idx = (np.arange(len(py))[:, None] * len(px) + self.cols[None, :]).ravel()
        self.color = np.tile(self._mix(p / (n - 1)), (len(py), 1))

    def _alpha_wave(self, lv: np.ndarray) -> np.ndarray:
        pts = lv * self.sign * self.amp
        a, b = pts[self.i0], pts[self.i0 + 1]
        y = a + (b - a) * self.ease
        # Линия — след круга, катящегося по кривой: в каждой колонке это отрезок [lo, hi].
        # Расстояние по вертикали тут не годится: на острых пиках появляются зазубрины.
        n = int(self.half)
        ext = np.pad(y, n, mode="edge")
        views = np.lib.stride_tricks.sliding_window_view(ext, 2 * n + 1)
        cap = np.sqrt(self.half ** 2 - np.arange(-n, n + 1) ** 2)
        hi, lo = (views + cap).max(axis=1), (views - cap).min(axis=1)
        khi = 1 / np.sqrt(1 + np.gradient(hi) ** 2)
        klo = 1 / np.sqrt(1 + np.gradient(lo) ** 2)
        up = np.clip((hi - self.py) * khi + 0.5, 0, 1)
        down = np.clip((self.py - lo) * klo + 0.5, 0, 1)
        return (up * down).ravel()
