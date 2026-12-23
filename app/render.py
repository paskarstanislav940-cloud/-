"""Сборка финального MP4: один проход FFmpeg, кадры визуализатора подаются через stdin."""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import audio, graphics
from .config import CACHE, CANVAS_H, CANVAS_W, OUTPUTS, safe_name, tool, unique_path
from .jobs import Job
from .media import progress_reader, require_meta
from .models import Crop, Export, Layout, Segment, with_override
from .visualizer import Renderer, band_count


def resolve_crop(c: Crop, sw: int, sh: int, bw: int, bh: int):
    """Кроп → (x, y, w, h) в исходнике и (x, y, w, h) в блоке. Копия есть в static/preview.js."""
    w, h = c.w * sw, c.h * sh
    cx, cy = c.x * sw + w / 2, c.y * sh + h / 2
    w, h = w / c.zoom, h / c.zoom
    dst = (0, 0, bw, bh)
    if c.fit == "cover":
        if w / h > bw / bh:
            w = h * bw / bh
        else:
            h = w * bh / bw
    else:
        k = min(bw / w, bh / h)
        dw, dh = max(2, round(w * k) & ~1), max(2, round(h * k) & ~1)
        dst = ((bw - dw) // 2 & ~1, (bh - dh) // 2 & ~1, dw, dh)
    w, h = min(w, sw), min(h, sh)
    x = min(max(cx - w / 2, 0), sw - w)
    y = min(max(cy - h / 2, 0), sh - h)
    iw, ih = max(2, int(w + 0.5) & ~1), max(2, int(h + 0.5) & ~1)
    return (min(int(x) & ~1, max(0, sw - iw)), min(int(y) & ~1, max(0, sh - ih)), iw, ih), dst


def _to_yuv(fmt: str) -> str:
    # Без явной матрицы ffmpeg переводит RGB по BT.601, и цвета плашек «уплывают»
    return f"scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format={fmt}"


class Plan:
    """Всё, что нужно для одного отрезка: слои, граф фильтров и генератор кадров."""

    def __init__(self, src: Path, meta: dict, lay: Layout, start: float, dur: float,
                 fps: int, tmp: Path, ref: tuple[float, float] | None = None, loop_at: float = 0.0):
        self.start, self.dur, self.fps = start, dur, fps
        base = graphics.base_layer(lay)
        base_file = tmp / "base.png"
        base.save(base_file, compress_level=1)
        self.inputs = ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(src), "-i", str(base_file)]
        n_inputs = 2
        bottom_y, bottom_h = lay.top + lay.mid, lay.bottom_h
        use_video = lay.bottom.mode == "video" and bottom_h > 0
        g = [f"[1:v]{_to_yuv('yuv420p')},loop=loop=-1:size=1:start=0,setpts=N/({fps}*TB),fps={fps}[base]"]
        blocks = [(lay.cam, lay.pad_top, lay.top - lay.pad_top)]
        if use_video:
            blocks.append((lay.bottom.crop, bottom_y, bottom_h))
        g.append(f"[0:v:0]fps={fps}" + (",split=2[s0][s1]" if use_video else "[s0]"))
        last = "base"
        for i, (crop, by, bh) in enumerate(blocks):
            (x, y, w, h), (dx, dy, dw, dh) = resolve_crop(crop, meta["width"], meta["height"], CANVAS_W, bh)
            g.append(f"[s{i}]crop={w}:{h}:{x}:{y},scale={dw}:{dh}:flags=lanczos:"
                     f"in_color_matrix={meta['matrix']}:out_color_matrix=bt709:out_range=tv,"
                     f"setsar=1,format=yuv420p[v{i}]")
            g.append(f"[{last}][v{i}]overlay={dx}:{by + dy}:eof_action=repeat[c{i}]")
            last = f"c{i}"

        if lay.bottom.mode == "loop" and lay.bottom.loop and bottom_h > 1:
            loop, lm = require_meta(lay.bottom.loop)
            self.inputs += ["-stream_loop", "-1", "-ss", f"{loop_at % lm['duration']:.3f}", "-i", str(loop)]
            (x, y, w, h), _ = resolve_crop(Crop(), lm["width"], lm["height"], CANVAS_W, bottom_h)
            g.append(f"[{n_inputs}:v:0]fps={fps},crop={w}:{h}:{x}:{y},scale={CANVAS_W}:{bottom_h}:flags=lanczos:"
                     f"in_color_matrix={lm['matrix']}:out_color_matrix=bt709:out_range=tv,"
                     f"setsar=1,format=yuv420p[loop]")
            g.append(f"[{last}][loop]overlay=0:{bottom_y}:eof_action=repeat[cl]")
            last = "cl"
            n_inputs += 1

        self.renderer = None
        if lay.bottom.mode == "viz" and bottom_h > 1:
            viz = lay.bottom.viz
            block = np.asarray(base)[bottom_y:]
            self.renderer = Renderer(viz, CANVAS_W, bottom_h, block)
            self.levels = audio.levels(
                src if meta["has_audio"] else None, start, dur, fps, band_count(viz),
                viz.sensitivity, viz.smoothing, ref)
            x, y, w, h = self.renderer.box
            self.inputs += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                            "-r", str(fps), "-thread_queue_size", "64", "-i", "pipe:0"]
            g.append(f"[{n_inputs}:v]{_to_yuv('yuv420p')}[viz]")
            g.append(f"[{last}][viz]overlay={x}:{bottom_y + y}:eof_action=repeat[cv]")
            last = "cv"
            n_inputs += 1

        mid = graphics.mid_layer(lay)
        box = mid.getbbox()
        if box:
            box = (box[0] & ~1, box[1] & ~1, min(CANVAS_W, box[2] + 1 & ~1), min(CANVAS_H, box[3] + 1 & ~1))
            mid_file = tmp / "mid.png"
            mid.crop(box).save(mid_file, compress_level=1)
            self.inputs += ["-i", str(mid_file)]
            g.append(f"[{n_inputs}:v]{_to_yuv('yuva420p')}[mid]")
            g.append(f"[{last}][mid]overlay={box[0]}:{box[1]}:eof_action=repeat[cm]")
            last = "cm"
            n_inputs += 1
        self.graph, self.last, self.n_inputs = g, last, n_inputs

    def feed(self):
        if self.renderer is None:
            return None
        return (self.renderer.frame(lv).tobytes() for lv in self.levels)


def still(req) -> bytes:
    """Точный кадр: тот же граф, что и в финальном рендере, но на один кадр."""
    path, meta = require_meta(req.source)
    fps = 30
    t = min(req.t, max(0.0, meta["duration"] - 0.1))
    # берём чуть раньше, чтобы сглаживание визуализатора успело «разогреться»
    warm = min(t, 1.0)
    with tempfile.TemporaryDirectory(dir=CACHE) as d:
        tmp = Path(d)
        ref = (req.start, max(req.end, req.start + 0.5))
        plan = Plan(path, meta, req.layout, t, 1 / fps + 0.05, fps, tmp,
                    loop_at=max(0.0, t - req.start))
        if plan.renderer and meta["has_audio"]:
            viz = req.layout.bottom.viz
            a = min(ref[0], t - warm)
            b = max(ref[1], t + 0.2)
            if b - a > 600:
                a, b = t - warm, t + 30
            lv = audio.levels(path, a, b - a, fps, band_count(viz), viz.sensitivity, viz.smoothing, ref)
            plan.levels = lv[min(len(lv) - 1, int((t - a) * fps))][None]
        feed = plan.feed()
        cmd = [tool("ffmpeg"), "-v", "error", "-y", *plan.inputs,
               "-filter_complex", ";".join(plan.graph + [
                   f"[{plan.last}]scale=in_color_matrix=bt709:in_range=tv,format=rgb24[png]"]), "-map", "[png]",
               "-frames:v", "1", "-update", "1", str(tmp / "out.png")]
        out = subprocess.run(cmd, input=next(iter(feed)) if feed else b"", capture_output=True)
        if out.returncode or not (tmp / "out.png").is_file():
            raise RuntimeError(out.stderr.decode("utf-8", "replace")[-800:] or "кадр не получен")
        return (tmp / "out.png").read_bytes()


ENCODERS = {
    "libx264": "x264 (процессор)",
    "h264_nvenc": "NVENC (NVIDIA)",
    "h264_qsv": "Quick Sync (Intel)",
    "h264_amf": "AMF (AMD)",
    "h264_videotoolbox": "VideoToolbox (Mac)",
}


def _encoder_args(ex: Export) -> list[str]:
    q = str(ex.quality)
    return {
        "libx264": ["-preset", ex.speed, "-crf", q],
        "h264_nvenc": ["-preset", "p5", "-rc", "vbr", "-cq", q, "-b:v", "0"],
        "h264_qsv": ["-global_quality", q],
        "h264_amf": ["-rc", "cqp", "-qp_i", q, "-qp_p", q],
        "h264_videotoolbox": ["-q:v", str(max(1, 100 - ex.quality * 2))],
    }[ex.encoder]


@lru_cache(maxsize=1)
def available_encoders() -> list[dict]:
    """Список -encoders врёт про железо, поэтому каждый кодек проверяем пробным кадром."""
    def works(name: str) -> bool:
        try:
            r = subprocess.run(
                [tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=s=640x640:d=0.1",
                 "-pix_fmt", "yuv420p", "-c:v", name, "-f", "null", "-"],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
            return r.returncode == 0
        except subprocess.TimeoutExpired:
            return False

    with ThreadPoolExecutor(len(ENCODERS)) as pool:  # разом: на старте страница ждёт этот список
        ok = list(pool.map(works, ENCODERS))
    return [{"id": n, "title": t} for (n, t), good in zip(ENCODERS.items(), ok) if good]


def _measure_loudness(job: Job, src: Path, start: float, dur: float, lufs: float) -> str | None:
    """Первый проход loudnorm. None — тишина, нормализовать нечего."""
    job.stage = "замер громкости"
    job.run([tool("ffmpeg"), "-hide_banner", "-nostats", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
             "-i", str(src), "-map", "0:a:0",
             "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
    found = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", "\n".join(list(job.lines)[-60:]))
    if not found:
        return None
    m = json.loads(found[-1])
    if any("inf" in m[k] for k in ("input_i", "input_tp", "input_thresh", "target_offset")):
        return None
    return (f"loudnorm=I={lufs}:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
            f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}"
            f":offset={m['target_offset']}:linear=true")


def render(job: Job, source: str, lay: Layout, ex: Export, seg: Segment) -> str:
    path, meta = require_meta(source)
    start = seg.start
    dur = min(seg.end, meta["duration"]) - start
    if dur < 0.5:
        raise ValueError("Отрезок выходит за конец видео")
    if ex.encoder not in ENCODERS:
        raise ValueError(f"Неизвестный кодек: {ex.encoder}")
    lay = with_override(lay, seg.override)

    norm = None
    if ex.loudnorm and meta["has_audio"]:
        norm = _measure_loudness(job, path, start, dur, ex.lufs)
    job.stage = "подготовка слоёв"
    with tempfile.TemporaryDirectory(dir=CACHE) as d:
        plan = Plan(path, meta, lay, start, dur, ex.fps, Path(d))
        graph = plan.graph + [f"[{plan.last}]format=yuv420p[vout]"]
        inputs = list(plan.inputs)
        if meta["has_audio"]:
            af = ["aresample=async=1:first_pts=0"] + ([norm] if norm else []) + ["aresample=48000", "apad"]
            graph.append(f"[0:a:0]{','.join(af)}[aout]")
            amap = "[aout]"
        else:  # без дорожки соцсети иногда отклоняют файл
            inputs += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
            amap = f"{plan.n_inputs}:a"
        part = Path(d) / "out.mp4"
        cmd = [tool("ffmpeg"), "-hide_banner", "-nostats", "-y", "-progress", "pipe:1", *inputs,
               "-filter_complex", ";".join(graph), "-map", "[vout]", "-map", amap,
               "-t", f"{dur:.3f}", "-r", str(ex.fps), "-c:v", ex.encoder, *_encoder_args(ex),
               "-pix_fmt", "yuv420p", "-g", str(ex.fps * 2),
               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
               "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
               "-map_metadata", "-1", "-movflags", "+faststart", str(part)]
        job.stage = "рендер"
        job.run(cmd, on_stdout=progress_reader(job, dur), feed=plan.feed())
        stem = safe_name(Path(source).stem)[:60]
        out = unique_path(OUTPUTS, f"{stem}_{int(start * 10):06d}_{time.strftime('%H%M%S')}.mp4")
        part.replace(out)
    job.log(f"Готово: {out.name}, {out.stat().st_size / 1e6:.1f} МБ")
    return out.name
