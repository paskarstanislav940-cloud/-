"""Поиск границ вебки на записи стрима.

Картинка игры меняется, а край вебки всегда на одном месте. Поэтому берём кадры из разных
моментов и ищем прямые линии, на которых перепад яркости держится почти во всех кадрах.
"""
from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

from .config import tool

FRAMES = 18
EDGE = 5.0      # перепад яркости, который считаем границей
LINES = 28      # сколько линий-кандидатов каждого направления перебираем


def _gray(path: str, t: float, w: int, h: int) -> np.ndarray | None:
    r = subprocess.run(
        [tool("ffmpeg"), "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-an",
         "-vf", f"scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "pipe:1"],
        stdin=subprocess.DEVNULL, capture_output=True)
    if len(r.stdout) < w * h:
        return None
    return np.frombuffer(r.stdout[:w * h], np.uint8).reshape(h, w).astype(np.int16)


@lru_cache(maxsize=4)
def _edges(path: str, _mtime: float, w: int, h: int, start: float, end: float):
    """Доля кадров, где в точке есть вертикальная (V) и горизонтальная (H) граница.

    V[y, x] — граница между столбцами x-1 и x, H[y, x] — между строками y-1 и y.
    """
    times = start + (np.arange(FRAMES) + 0.5) / FRAMES * (end - start)
    with ThreadPoolExecutor(4) as pool:
        frames = [f for f in pool.map(lambda t: _gray(path, t, w, h), times) if f is not None]
    if not frames:
        raise RuntimeError("Не удалось прочитать кадры видео")
    v, hor = np.zeros((h, w), np.float32), np.zeros((h, w), np.float32)
    for f in frames:
        v[:, 1:] += np.abs(np.diff(f, axis=1)) > EDGE
        hor[1:] += np.abs(np.diff(f, axis=0)) > EDGE
    return v / len(frames), hor / len(frames)


def edges(path: Path, meta: dict, start: float, end: float):
    """Карты границ и масштаб: сколько пикселей исходника в одном пикселе карты."""
    k = max(1.0, meta["width"] / 1920)
    w, h = round(meta["width"] / k), round(meta["height"] / k)
    v, hor = _edges(str(path), path.stat().st_mtime, w, h, round(start, 1), round(end, 1))
    return v, hor, k


def _sums(v: np.ndarray, hor: np.ndarray):
    """Накопленные суммы: покрытие любого отрезка линии считается за O(1)."""
    solid_v, solid_h = (v > 0.6).astype(np.float32), (hor > 0.6).astype(np.float32)
    cv = np.zeros((v.shape[0] + 1, v.shape[1] + 1), np.float32)
    cv[1:, :-1] = np.cumsum(solid_v, axis=0)
    ch = np.zeros((hor.shape[1] + 1, hor.shape[0] + 1), np.float32)
    ch[1:, :-1] = np.cumsum(solid_h.T, axis=0)
    return cv, ch


def _lines(cum: np.ndarray, min_len: int) -> np.ndarray:
    """Позиции с самыми длинными устойчивыми отрезками, без соседних дублей."""
    n = cum.shape[0] - 1
    best = np.zeros(cum.shape[1])
    for span in (min_len, min_len * 2, min_len * 3):
        if span <= n:
            best = np.maximum(best, ((cum[span:] - cum[:-span]) / span).max(axis=0) * (1 + 0.1 * span / min_len))
    out: list[int] = []
    for p in np.argsort(-best, kind="stable"):
        if best[p] < 0.5 or len(out) >= LINES:
            break
        if 2 < p < len(best) - 3 and all(abs(p - q) > 2 for q in out):
            out.append(int(p))
    return np.array(sorted([0, *out, len(best) - 1]))


def detect(path: Path, meta: dict, start: float, end: float) -> list[dict]:
    """До трёх прямоугольников, похожих на вебку, в долях кадра; лучший первый."""
    v, hor, _ = edges(path, meta, start, end)
    h, w = v.shape
    cv, ch = _sums(v, hor)
    xs, ys = _lines(cv, h // 9), _lines(ch, w // 12)
    x0, x1 = (a.ravel() for a in np.meshgrid(xs, xs, indexing="ij"))
    ok = (x1 - x0 > w * 0.1) & (x1 - x0 < w * 0.75)
    x0, x1 = x0[ok], x1[ok]
    y0, y1 = (a.ravel() for a in np.meshgrid(ys, ys, indexing="ij"))
    ok = (y1 - y0 > h * 0.12) & (y1 - y0 < h * 0.9)
    y0, y1 = y0[ok], y1[ok]
    if not len(x0) or not len(y0):
        return []
    X0, X1, Y0, Y1 = x0[:, None], x1[:, None], y0[None], y1[None]
    W, H = X1 - X0, Y1 - Y0

    def side(cum, line, a, b, limit):
        c = (cum[b, line] - cum[a, line]) / (b - a)
        return np.where((line == 0) | (line == limit), 0.72, c)  # край кадра — тоже граница

    s = np.stack([side(cv, X0, Y0, Y1, w), side(cv, X1, Y0, Y1, w),
                  side(ch, Y0, X0, X1, h), side(ch, Y1, X0, X1, h)])
    borders = (X0 == 0).astype(int) + (X1 == w) + (Y0 == 0) + (Y1 == h)
    aspect, area = W / H, W * H / (w * h)
    score = s.min(axis=0) + 0.35 * s.mean(axis=0) + 0.12 * np.log2(np.minimum(area, 0.12) / 0.02)
    score[(aspect < 0.6) | (aspect > 2.4) | (area < 0.02) | (area > 0.5) | (borders > 2)
          | (s.min(axis=0) < 0.5)] = -1
    out: list[dict] = []
    for i in np.argsort(-score, axis=None)[:4000]:
        a, b = np.unravel_index(i, score.shape)
        if score[a, b] < 0:
            break
        r = (int(x0[a]), int(y0[b]), int(x1[a]), int(y1[b]))
        if all(_iou(r, o["_r"]) < 0.45 for o in out):
            out.append({"_r": r, "score": round(float(score[a, b]), 3)})
            if len(out) == 3:
                break
    return [_public(o["_r"], w, h) | {"score": o["score"]} for o in out]


def _iou(a, b) -> float:
    iw = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    ih = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = iw * ih
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def _public(r, w: int, h: int) -> dict:
    # пиксель внутрь: на самой границе кодек смешивает цвета игры и вебки
    x0, y0 = r[0] + (r[0] > 0), r[1] + (r[1] > 0)
    x1, y1 = r[2] - (r[2] < w), r[3] - (r[3] < h)
    return {"x": x0 / w, "y": y0 / h, "w": (x1 - x0) / w, "h": (y1 - y0) / h}


def snap(path: Path, meta: dict, start: float, end: float, rect: tuple[float, float, float, float]) -> dict:
    """Притягивает грубо обведённый прямоугольник к ближайшим настоящим границам."""
    v, hor, _ = edges(path, meta, start, end)
    h, w = v.shape
    x0, y0 = rect[0] * w, rect[1] * h
    x1, y1 = x0 + rect[2] * w, y0 + rect[3] * h

    def pull(m: np.ndarray, pos: float, a: float, b: float, limit: int, size: float) -> tuple[int, bool]:
        reach = int(max(8, min(size * 0.12, limit * 0.04)))
        pad = (b - a) * 0.12  # углы обведены неточно — смотрим середину стороны
        part = m[int(a + pad):max(int(a + pad) + 1, int(b - pad))]
        lo, hi = max(1, int(pos) - reach), min(limit - 1, int(pos) + reach)
        if pos <= reach and lo == 1:
            edge = 0
        elif pos >= limit - reach:
            edge = limit
        else:
            edge = None
        if hi <= lo:
            return (edge if edge is not None else int(pos)), edge is not None
        line = (part[:, lo:hi + 1] > 0.6).mean(axis=0)
        near = 1 - 0.25 * np.abs(np.arange(lo, hi + 1) - pos) / reach
        i = int((line * near).argmax())
        if line[i] >= 0.5:
            return lo + i, True
        if edge is not None:
            return edge, True
        return int(round(pos)), False

    nx0, a = pull(v, x0, y0, y1, w, x1 - x0)
    nx1, b = pull(v, x1, y0, y1, w, x1 - x0)
    ny0, c = pull(hor.T, y0, x0, x1, h, y1 - y0)
    ny1, d = pull(hor.T, y1, x0, x1, h, y1 - y0)
    if nx1 - nx0 < 16 or ny1 - ny0 < 16:
        return {"x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3], "snapped": 0}
    return _public((nx0, ny0, nx1, ny1), w, h) | {"snapped": a + b + c + d}
