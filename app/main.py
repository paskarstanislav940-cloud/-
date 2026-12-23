"""HTTP API и раздача интерфейса."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import audio, graphics, media, render, webcam
from .config import (BANNERS, CACHE, FONTS, IMAGE_EXT, OUTPUTS, PRESETS, STATIC, UPLOADS,
                     VIDEO_EXT, inside, safe_name, tool, unique_path)
from .jobs import Job, queue
from .models import DownloadRequest, FrameRequest, Layout, Preset, RenderRequest, SplitRequest, WebcamRequest


def quiet_disconnects(loop, context: dict) -> None:
    """Браузер рвёт соединение при каждой перемотке видео; asyncio на Windows пишет об этом как об ошибке."""
    if not isinstance(context.get("exception"), (ConnectionResetError, ConnectionAbortedError)):
        loop.default_exception_handler(context)


@asynccontextmanager
async def lifespan(_: FastAPI):
    tool("ffmpeg"), tool("ffprobe")  # понятная ошибка сразу при запуске, а не на первом рендере
    asyncio.get_running_loop().set_exception_handler(quiet_disconnects)
    yield
    queue.stop()


app = FastAPI(title="Нарезка 9:16", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def same_origin(request: Request, call_next):
    """Чужой сайт в соседней вкладке не должен управлять локальным сервером."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin:
        if urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Запрос с другого сайта отклонён"}, 403)
    response = await call_next(request)
    if not request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.exception_handler(FileNotFoundError)
async def _not_found(_, e):
    return JSONResponse({"detail": f"Не найдено: {e}"}, 404)


@app.exception_handler(ValueError)
async def _bad_value(_, e):
    return JSONResponse({"detail": str(e)}, 400)


@app.exception_handler(RuntimeError)
async def _runtime(_, e):
    return JSONResponse({"detail": str(e)}, 500)


@app.exception_handler(RequestValidationError)
async def _invalid(_, e):
    text = "; ".join(f"{'.'.join(str(x) for x in err['loc'][1:])}: {err['msg']}" for err in e.errors()[:4])
    return JSONResponse({"detail": text}, 422)


async def _receive(request: Request, folder: Path, name: str, allowed: set[str]) -> Path:
    """Тело запроса пишется на диск потоком: многогигабайтные VOD не проходят через память."""
    name = safe_name(name)
    if Path(name).suffix.lower() not in allowed:
        raise ValueError("Неподдерживаемый формат. Можно: " + ", ".join(sorted(allowed)))
    dst = unique_path(folder, name)
    tmp = folder / f".{dst.name}.part"
    try:
        with tmp.open("wb") as f:
            async for chunk in request.stream():
                f.write(chunk)
        tmp.replace(dst)
    finally:
        tmp.unlink(missing_ok=True)
    return dst


# --- справочники
@app.get("/api/info")
def info():
    return {"fonts": graphics.font_families(), "encoders": render.available_encoders(),
            "defaults": Preset().model_dump()}


# --- исходники
@app.get("/api/sources")
def sources():
    return media.list_sources()


@app.put("/api/sources")
async def upload_source(request: Request, name: str):
    return {"name": (await _receive(request, UPLOADS, name, VIDEO_EXT)).name}


@app.post("/api/sources/download")
def download(req: DownloadRequest):
    job = Job("import", req.url)
    return queue.add("import", job, lambda j: media.download(j, req.url, req.start, req.end)).public()


@app.post("/api/sources/{name}/prepare")
def prepare(name: str):
    inside(UPLOADS, name)
    if running := queue.active(name):
        return running.public()
    job = Job("import", name)
    job.key = name
    return queue.add("import", job, lambda j: media.prepare(j, name)).public()


@app.get("/api/sources/{name}")
def source(name: str):
    return media.require_meta(name)[1] | {"name": name}


@app.delete("/api/sources/{name}")
def delete_source(name: str):
    media.delete_source(name)
    return {}


@app.get("/api/sources/{name}/media")
def source_media(name: str):
    path, meta = media.require_meta(name)
    return FileResponse(CACHE / meta["proxy"] if meta["proxy"] else path)


@app.get("/api/sources/{name}/levels")
def source_levels(
    name: str, start: float = Query(ge=0), end: float = Query(gt=0),
    ref_start: float = Query(ge=0), ref_end: float = Query(gt=0),
    bands: int = Query(ge=2, le=200), sensitivity: float = Query(1, ge=0.2, le=3),
    smoothing: float = Query(0.35, ge=0, le=1),
):
    """Уровни для живого превью: 30 кадров/с, по байту на полосу."""
    path, meta = media.require_meta(name)
    dur = min(end, meta["duration"]) - start
    if not 0 < dur <= 601:
        raise ValueError("Для превью доступно до 10 минут за раз")
    lv = audio.levels(path if meta["has_audio"] else None, start, dur, 30, bands,
                      sensitivity, smoothing, (ref_start, ref_end))
    return Response((lv * 255 + 0.5).astype("uint8").tobytes(), media_type="application/octet-stream")


@app.post("/api/webcam")
def find_webcam(req: WebcamRequest):
    path, meta = media.require_meta(req.source)
    end = min(req.end, meta["duration"])
    if end - req.start < 0.5:
        raise ValueError("Слишком короткий отрезок для поиска вебки")
    if req.rect:
        r = req.rect
        return [webcam.snap(path, meta, req.start, end, (r.x, r.y, min(r.w, 1 - r.x), min(r.h, 1 - r.y)))]
    return webcam.detect(path, meta, req.start, end)


@app.post("/api/split")
def split(req: SplitRequest):
    _, meta = media.require_meta(req.source)
    end = min(req.end, meta["duration"])
    if end <= req.start:
        raise ValueError("Пустой диапазон")
    if req.mode == "fixed":
        parts = audio.split_fixed(req.start, end, req.length)
    else:
        if not meta["env"]:
            raise ValueError("В видео нет звука — пики громкости искать не по чему")
        parts = audio.split_peaks(np.array(meta["env"]), req.start, end, req.length, req.count)
    if len(parts) > 200:
        raise ValueError(f"Получится {len(parts)} кусков, максимум 200 — увеличьте длину")
    return [{"start": a, "end": b} for a, b in parts if b - a >= 0.5]


# --- баннеры
@app.get("/api/banners")
def banners():
    files = [p for p in BANNERS.iterdir() if p.suffix.lower() in IMAGE_EXT and not p.name.startswith(".")]
    return [p.name for p in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)]


@app.put("/api/banners")
async def upload_banner(request: Request, name: str):
    path = await _receive(request, BANNERS, name, IMAGE_EXT)
    try:
        with Image.open(path) as im:
            im.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        path.unlink()
        raise ValueError("Файл не похож на изображение") from None
    return {"name": path.name}


@app.get("/api/banners/{name}")
def banner_file(name: str):
    return FileResponse(inside(BANNERS, name))


@app.delete("/api/banners/{name}")
def delete_banner(name: str):
    inside(BANNERS, name).unlink()
    return {}


# --- превью
@app.post("/api/layers/{kind}")
def layer(kind: str, layout: Layout):
    if kind not in ("base", "mid"):
        raise HTTPException(404)
    img = graphics.base_layer(layout) if kind == "base" else graphics.mid_layer(layout)
    buf = BytesIO()
    img.save(buf, "PNG", compress_level=1)
    return Response(buf.getvalue(), media_type="image/png")


@app.post("/api/frame")
def frame(req: FrameRequest):
    return Response(render.still(req), media_type="image/png")


# --- рендер и очередь
@app.post("/api/render")
def start_render(req: RenderRequest):
    media.require_meta(req.source)
    if req.layout.bottom.mode == "loop" and req.layout.bottom.loop:
        media.require_meta(req.layout.bottom.loop)
    known = set(banners())
    for seg in req.segments:
        if seg.override and seg.override.image and seg.override.image not in known:
            raise ValueError(f"Баннер «{seg.override.image}» не найден")
    out = []
    for seg in req.segments:
        title = f"{req.source} · {_tc(seg.start)}–{_tc(seg.end)}"
        out.append(queue.add("render", Job("render", title), lambda j, s=seg: render.render(
            j, req.source, req.layout, req.export, s)).public())
    return out


def _tc(t: float) -> str:
    return f"{int(t // 3600)}:{int(t // 60) % 60:02d}:{t % 60:04.1f}"


@app.get("/api/jobs")
def jobs():
    return [j.public() for j in list(queue.jobs.values())]


@app.get("/api/jobs/{job_id}/log")
def job_log(job_id: int, after: int = 0):
    if job_id not in queue.jobs:
        raise HTTPException(404, "Задача уже удалена")
    lines, pos = queue.jobs[job_id].read_log(after)
    return {"lines": lines, "pos": pos}


@app.delete("/api/jobs/{job_id}")
def remove_job(job_id: int):
    if job_id in queue.jobs:
        queue.remove(job_id)
    return {}


# --- галерея
@app.get("/api/outputs")
def outputs():
    files = sorted(OUTPUTS.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "size": p.stat().st_size, "time": p.stat().st_mtime} for p in files]


@app.get("/api/outputs/{name}")
def output_file(name: str, dl: bool = False):
    path = inside(OUTPUTS, name)
    return FileResponse(path, filename=name if dl else None)


@app.delete("/api/outputs/{name}")
def delete_output(name: str):
    inside(OUTPUTS, name).unlink()
    return {}


# --- пресеты
@app.get("/api/presets")
def presets():
    return sorted(p.stem for p in PRESETS.glob("*.json"))


@app.get("/api/presets/{name}")
def get_preset(name: str) -> Preset:
    return Preset(**json.loads(inside(PRESETS, f"{name}.json").read_text("utf-8")))


@app.put("/api/presets/{name}")
def put_preset(name: str, preset: Preset):
    stem = safe_name(f"{name}.json")[:-5]
    (PRESETS / f"{stem}.json").write_text(preset.model_dump_json(indent=2), "utf-8")
    return {"name": stem}


@app.delete("/api/presets/{name}")
def delete_preset(name: str):
    inside(PRESETS, f"{name}.json").unlink()
    return {}


app.mount("/fonts", StaticFiles(directory=FONTS), name="fonts")
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
