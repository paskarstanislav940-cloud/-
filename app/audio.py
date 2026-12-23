"""Аудиоанализ: огибающая громкости, FFT-уровни для визуализатора, автонарезка."""
from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np

from .config import SAMPLE_RATE, tool

ENV_STEP = 0.1        # шаг огибающей, с
FFT_SIZE = 4096
F_MIN, F_MAX = 45.0, 12000.0
RANGE_DB = 42.0       # сколько дБ помещается между «тишиной» и полным столбиком
FLOOR_DB = -58.0      # тише этого уровня опорная громкость не опускается


@lru_cache(maxsize=6)
def _pcm(path: str, _mtime: float, start: float, dur: float) -> np.ndarray:
    cmd = [tool("ffmpeg"), "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", path,
           "-map", "0:a:0", "-af", "aresample=async=1:first_pts=0",
           "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1"]
    out = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True)
    if out.returncode:
        raise RuntimeError(out.stderr.decode("utf-8", "replace")[-600:])
    return np.frombuffer(out.stdout, np.float32)


def pcm(path: Path, start: float, dur: float) -> np.ndarray:
    return _pcm(str(path), path.stat().st_mtime, round(start, 3), round(dur, 3))


def _band_db(x: np.ndarray, frames: int, fps: int, bands: int) -> np.ndarray:
    """Мощность в логарифмических полосах, дБ. Форма (frames, bands)."""
    half = FFT_SIZE // 2
    x = np.concatenate([np.zeros(half, np.float32), x, np.zeros(FFT_SIZE, np.float32)])
    window = np.hanning(FFT_SIZE).astype(np.float32)
    edges = np.geomspace(F_MIN, F_MAX, bands + 1) / (SAMPLE_RATE / FFT_SIZE)
    grid = np.arange(half + 2)
    # Интеграл спектра с дробными границами: узкие низкие полосы не «слипаются» в ступеньки
    lo = np.floor(edges).astype(int)
    frac = edges - lo
    width = np.diff(edges)
    centers = np.sqrt(edges[1:] * edges[:-1]) * (SAMPLE_RATE / FFT_SIZE)
    tilt = 3.0 * np.log2(centers / 1000.0)  # компенсируем естественный спад высоких частот
    out = np.empty((frames, bands), np.float32)
    for a in range(0, frames, 256):  # блоками, чтобы часовой кусок не съел память
        idx = np.arange(a, min(a + 256, frames))
        pos = np.minimum(((idx + 0.5) * SAMPLE_RATE / fps).astype(int), len(x) - FFT_SIZE)
        chunk = x[pos[:, None] + np.arange(FFT_SIZE)[None, :]] * window
        power = np.abs(np.fft.rfft(chunk, axis=1)) ** 2 / (FFT_SIZE * 0.25) ** 2
        cum = np.zeros((len(idx), len(grid)))
        np.cumsum(power, axis=1, out=cum[:, 1:])
        at = cum[:, lo] * (1 - frac) + cum[:, lo + 1] * frac
        out[idx] = 10 * np.log10(np.diff(at, axis=1) / width + 1e-12) + tilt
    return out


def levels(
    path: Path | None, start: float, dur: float, fps: int, bands: int,
    sensitivity: float, smoothing: float, ref: tuple[float, float] | None = None,
) -> np.ndarray:
    """Уровни 0..1 на каждый кадр. ref — границы отрезка, по которому берётся автоусиление."""
    frames = max(1, round(dur * fps))
    if path is None:
        return np.zeros((frames, bands), np.float32)
    db = _band_db(pcm(path, start, dur), frames, fps, bands)
    part = db
    if ref:
        a = int(np.clip((ref[0] - start) * fps, 0, frames - 1))
        b = int(np.clip((ref[1] - start) * fps, a + 1, frames))
        if b - a >= fps / 2:  # отрезок вне окна превью — усиливаем по самому окну
            part = db[a:b]
    top = max(float(np.percentile(part, 98.5)), FLOOR_DB)
    lv = np.clip((db - top) / RANGE_DB + 1, 0, 1.15) ** 1.7 * sensitivity
    lv = np.clip(lv, 0, 1).astype(np.float32)
    padded = np.pad(lv, ((0, 0), (1, 1)), mode="edge")
    lv = padded[:, :-2] * 0.2 + padded[:, 1:-1] * 0.6 + padded[:, 2:] * 0.2
    # Быстрая атака, медленный спад; постоянные заданы во времени, а не в кадрах
    attack = 1 - np.exp(-1 / (fps * (0.008 + 0.05 * smoothing)))
    release = 1 - np.exp(-1 / (fps * (0.03 + 0.4 * smoothing)))
    cur = lv[0].copy()
    for i in range(frames):
        d = lv[i] - cur
        cur = cur + d * np.where(d > 0, attack, release)
        lv[i] = cur
    return lv


def envelope(path: Path) -> np.ndarray:
    """RMS в дБ с шагом ENV_STEP по всему файлу, потоком — длина записи не важна."""
    rate = 8000
    step = int(rate * ENV_STEP)
    proc = subprocess.Popen(
        [tool("ffmpeg"), "-v", "error", "-i", str(path), "-map", "0:a:0", "-vn",
         "-af", "aresample=async=1:first_pts=0",
         "-ac", "1", "-ar", str(rate), "-f", "s16le", "pipe:1"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    parts = []
    while True:
        raw = proc.stdout.read(step * 2 * 600)
        n = len(raw) // 2 // step
        if n:
            x = np.frombuffer(raw[: n * step * 2], np.int16).reshape(n, step) / 32768.0
            parts.append(np.sqrt((x ** 2).mean(axis=1)))
        if len(raw) < step * 2 * 600:
            break
    proc.stdout.close()
    if proc.wait() != 0 or not parts:
        return np.zeros(0, np.float32)
    return (20 * np.log10(np.concatenate(parts) + 1e-4)).astype(np.float32)


def split_fixed(start: float, end: float, length: float) -> list[tuple[float, float]]:
    out = []
    t = start
    while end - t > 0.05:
        out.append((round(t, 2), round(min(t + length, end), 2)))
        t += length
    # огрызок короче половины куска отдельным роликом не нужен
    if len(out) > 1 and out[-1][1] - out[-1][0] < length / 2:
        out.pop()
    return out


def split_peaks(
    env: np.ndarray, start: float, end: float, length: float, count: int,
) -> list[tuple[float, float]]:
    """Самые «взрывные» места: громкость относительно фона вокруг, а не абсолютная."""
    a, b = int(start / ENV_STEP), min(int(end / ENV_STEP), len(env))
    x = env[a:b]
    if end - start <= length or len(x) < 10:
        return [(round(start, 2), round(end, 2))]

    def mean(v: np.ndarray, sec: float) -> np.ndarray:
        n = min(max(1, int(sec / ENV_STEP)), len(v)) | 1
        c = np.concatenate([[0.0], np.cumsum(np.pad(v.astype(float), n // 2, mode="edge"))])
        return (c[n:] - c[:-n]) / n

    score = mean(x, 1.5) - mean(x, 60)
    out: list[tuple[float, float]] = []
    for i in np.argsort(-score, kind="stable"):
        t = start + int(i) * ENV_STEP
        # 60% ролика до пика: зрителю нужен контекст перед реакцией
        s = min(max(start, t - length * 0.6), end - length)
        if all(s >= e - 0.01 or s + length <= p + 0.01 for p, e in out):
            out.append((round(s, 2), round(s + length, 2)))
            if len(out) >= count:
                break
    return sorted(out)
