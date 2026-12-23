"""Пути, константы и поиск внешних программ."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
FONTS = ROOT / "fonts"
UPLOADS = ROOT / "uploads"
BANNERS = ROOT / "banners"
OUTPUTS = ROOT / "outputs"
PRESETS = ROOT / "presets"
CACHE = ROOT / "cache"

for _d in (UPLOADS, BANNERS, OUTPUTS, PRESETS, CACHE):
    _d.mkdir(exist_ok=True)

CANVAS_W, CANVAS_H = 1080, 1920
SAMPLE_RATE = 44100

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".ts", ".flv"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def tool(name: str) -> str:
    """ffmpeg/ffprobe из папки bin/ рядом с проектом, иначе из PATH."""
    local = shutil.which(name, path=str(ROOT / "bin"))
    found = local or shutil.which(name)
    if not found:
        raise RuntimeError(
            f"{name} не найден. Установите FFmpeg и добавьте его в PATH "
            f"или положите {name} в папку bin/ проекта."
        )
    return found


def safe_name(name: str, fallback: str = "file") -> str:
    """Имя файла без путей и символов, запрещённых в Windows. Кириллица остаётся."""
    name = re.sub(r"[\\/]+", "/", name).split("/")[-1]
    name = re.sub(r'[<>:"|?*%#\x00-\x1f]+', "_", name).strip(" .")
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    stem = stem[:100].strip(" .") or fallback
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", stem):
        stem += "_"
    return f"{stem}.{ext}" if ext else stem


def unique_path(folder: Path, name: str) -> Path:
    path = folder / name
    n = 2
    while path.exists():
        path = folder / f"{Path(name).stem}_{n}{Path(name).suffix}"
        n += 1
    return path


def inside(folder: Path, name: str) -> Path:
    """Путь к существующему файлу строго внутри folder, иначе FileNotFoundError."""
    path = folder / name
    if not name or path.name != name or name.startswith(".") or not path.is_file():
        raise FileNotFoundError(name)
    return path
