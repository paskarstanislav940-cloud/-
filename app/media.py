"""Исходники: ffprobe, прокси для браузера, загрузка через yt-dlp."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from .audio import ENV_STEP, envelope
from .config import CACHE, UPLOADS, VIDEO_EXT, inside, safe_name, tool, unique_path
from .jobs import Job

META_VERSION = 1


def probe(path: Path) -> dict:
    out = subprocess.run(
        [tool("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        stdin=subprocess.DEVNULL, capture_output=True)
    if out.returncode:
        raise ValueError("Файл не читается как видео: "
                         + out.stderr.decode("utf-8", "replace").strip()[-300:])
    info = json.loads(out.stdout)
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    if v is None:
        raise ValueError("В файле нет видеодорожки")
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    w, h = int(v["width"]), int(v["height"])
    rot = next((d.get("rotation", 0) for d in v.get("side_data_list", []) if "rotation" in d), 0)
    if abs(int(rot)) % 180 == 90:  # ffmpeg повернёт кадр сам, размеры надо поменять местами
        w, h = h, w
    try:
        n, d = v.get("avg_frame_rate", "0/1").split("/")
        fps = float(n) / float(d)
    except (ValueError, ZeroDivisionError):
        fps = 0.0
    duration = float(info["format"].get("duration") or v.get("duration") or 0)
    if duration <= 0:
        raise ValueError("Не удалось определить длительность")
    return {
        "width": w, "height": h, "fps": round(fps, 3), "duration": round(duration, 3),
        "vcodec": v.get("codec_name"), "acodec": a.get("codec_name") if a else None,
        "has_audio": a is not None, "pix_fmt": v.get("pix_fmt"),
        "matrix": "bt601" if v.get("color_space") in ("smpte170m", "bt470bg")
        else "bt709" if v.get("color_space") == "bt709" or h >= 720 else "bt601",
    }


def _key(path: Path) -> str:
    st = path.stat()
    return hashlib.sha1(f"{META_VERSION}|{path.name}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:16]


def load_meta(path: Path) -> dict | None:
    f = CACHE / f"{_key(path)}.json"
    if not f.is_file():
        return None
    meta = json.loads(f.read_text("utf-8"))
    if meta["proxy"] and not (CACHE / meta["proxy"]).is_file():
        return None
    return meta


def require_meta(name: str) -> tuple[Path, dict]:
    path = inside(UPLOADS, name)
    meta = load_meta(path)
    if meta is None:
        raise ValueError("Файл ещё не подготовлен — дождитесь анализа")
    return path, meta


def list_sources() -> list[dict]:
    files = [p for p in UPLOADS.iterdir()
             if p.is_file() and p.suffix.lower() in VIDEO_EXT and not p.name.startswith(".")]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for p in files:
        meta = load_meta(p)
        out.append({"name": p.name, "size": p.stat().st_size, "ready": meta is not None,
                    "duration": meta["duration"] if meta else None})
    return out


def _plays_in_browser(path: Path, info: dict) -> bool:
    return (path.suffix.lower() in (".mp4", ".m4v", ".webm", ".mov")
            and info["vcodec"] in ("h264", "vp8", "vp9", "av1")
            and info["pix_fmt"] in ("yuv420p", "yuvj420p")
            and info["acodec"] in (None, "aac", "mp3", "opus", "vorbis"))


def progress_reader(job: Job, duration: float, start: float = 0.0, span: float = 1.0):
    """Разбирает вывод `ffmpeg -progress pipe:1`."""
    def on_line(line: str) -> None:
        k, _, val = line.strip().partition("=")
        if k == "out_time_us" and val.lstrip("-").isdigit():
            done = min(1.0, max(0.0, int(val) / 1e6 / duration))
            job.progress = start + span * done
        elif k == "speed" and val.strip() not in ("", "N/A"):
            job.stage = f"{job.stage.split(' · ')[0]} · {val.strip()}"
    return on_line


def prepare(job: Job, name: str) -> str:
    path = inside(UPLOADS, name)
    if load_meta(path):
        return name
    job.stage = "анализ"
    info = probe(path)
    info["proxy"] = None
    env = envelope(path) if info["has_audio"] else np.zeros(0)
    job.check()
    job.progress = 0.3
    if not _plays_in_browser(path, info):
        job.stage = "прокси для предпросмотра"
        proxy = f"{_key(path)}.mp4"
        tmp = CACHE / f"{_key(path)}.part.mp4"
        try:
            job.run([tool("ffmpeg"), "-hide_banner", "-nostats", "-y", "-progress", "pipe:1",
                     "-i", str(path), "-map", "0:v:0", "-map", "0:a:0?",
                     "-vf", "scale=-2:'min(720,ih)',format=yuv420p", "-c:v", "libx264",
                     "-preset", "ultrafast", "-crf", "24", "-g", "30", "-c:a", "aac", "-ac", "2",
                     "-movflags", "+faststart", str(tmp)],
                    on_stdout=progress_reader(job, info["duration"], 0.3, 0.7))
            tmp.replace(CACHE / proxy)
        finally:
            tmp.unlink(missing_ok=True)
        info["proxy"] = proxy
    info["env"] = [round(float(x), 1) for x in env]
    info["env_step"] = ENV_STEP
    (CACHE / f"{_key(path)}.json").write_text(json.dumps(info), "utf-8")
    return name


def delete_source(name: str) -> None:
    path = inside(UPLOADS, name)
    key = _key(path)
    path.unlink()
    for ext in (".json", ".mp4"):
        (CACHE / (key + ext)).unlink(missing_ok=True)


def download(job: Job, url: str, start: float | None, end: float | None) -> str:
    job.stage = "загрузка"
    folder = CACHE / f"dl_{job.id}_{int(job.created)}"
    folder.mkdir()
    cmd = [sys.executable, "-m", "yt_dlp", "--newline", "--no-playlist", "--no-colors",
           "--ffmpeg-location", tool("ffmpeg"),
           "-f", "bv*[vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b", "--merge-output-format", "mp4",
           "--progress-template", "download:PROGRESS %(progress._percent_str)s",
           "-P", str(folder), "-o", "%(title).80s [%(id).40s].%(ext)s"]
    if end:
        cmd += ["--download-sections", f"*{start or 0}-{end}", "--force-keyframes-at-cuts"]
    cmd += ["--", url]

    def on_line(line: str) -> None:
        if line.startswith("PROGRESS"):
            try:
                job.progress = float(line.split()[1].rstrip("%")) / 100 * 0.9
            except (IndexError, ValueError):
                pass
        else:
            job.log(line)

    try:
        job.run(cmd, on_stdout=on_line)
        files = [p for p in folder.iterdir() if p.suffix.lower() in VIDEO_EXT]
        if not files:
            raise RuntimeError("yt-dlp не вернул видеофайл — подробности в логе")
        src = max(files, key=lambda p: p.stat().st_size)
        dst = unique_path(UPLOADS, safe_name(src.name, "clip.mp4"))
        src.replace(dst)
    finally:
        for p in folder.iterdir():
            p.unlink()
        folder.rmdir()
    return prepare(job, dst.name)
