"""Запуск: pytest -q. Нужен установленный FFmpeg."""
import io
import subprocess
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import audio, config, graphics, main, media, render, visualizer
from app.models import Crop, Layout, Question, Visualizer


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    """Приложение на временных папках: файлы пользователя тесты не трогают."""
    root = tmp_path_factory.mktemp("data")
    mp = pytest.MonkeyPatch()
    for name in ("UPLOADS", "BANNERS", "OUTPUTS", "PRESETS", "CACHE"):
        d = root / name.lower()
        d.mkdir()
        for mod in (config, graphics, main, media, render):
            if hasattr(mod, name):
                mp.setattr(mod, name, d)
    with TestClient(main.app, base_url="http://localhost") as c:
        c.root = root
        yield c
    mp.undo()


def make_video(path, *extra, audio_on=True):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=4"]
    if audio_on:
        cmd += ["-f", "lavfi", "-i", "sine=f=440:d=4"]
    subprocess.run([*cmd, "-pix_fmt", "yuv420p", *extra, str(path)], check=True)


def wait(client, job_id):
    for _ in range(300):
        job = next(j for j in client.get("/api/jobs").json() if j["id"] == job_id)
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.1)
    raise AssertionError("задача зависла")


def ready(client, name):
    job = wait(client, client.post(f"/api/sources/{name}/prepare").json()["id"])
    assert job["status"] == "done", job


# --- чистые функции
def test_split_fixed_drops_short_tail():
    assert audio.split_fixed(0, 65, 30) == [(0, 30), (30, 60)]
    assert audio.split_fixed(10, 60, 30) == [(10, 40), (40, 60)]
    assert audio.split_fixed(0, 5, 30) == [(0, 5)]


def test_split_peaks_finds_bursts_without_overlap():
    env = np.full(3000, -40.0)
    env[1000:1020] = env[2000:2020] = -5
    parts = audio.split_peaks(env, 0, 300, 20, 2)
    assert len(parts) == 2
    assert parts[0][0] < 100 < parts[0][1] and parts[1][0] < 200 < parts[1][1]
    many = audio.split_peaks(env, 0, 300, 20, 50)
    assert all(a[1] <= b[0] + 0.02 for a, b in zip(many, many[1:]))


@pytest.mark.parametrize("fit", ["cover", "contain"])
@pytest.mark.parametrize("crop", [
    dict(), dict(x=0.7, y=0, w=0.3, h=0.4), dict(x=0.99, y=0.99, w=0.01, h=0.01, zoom=4), dict(x=0.9, w=0.5)])
def test_crop_stays_inside_and_even(crop, fit):
    (x, y, w, h), (dx, dy, dw, dh) = render.resolve_crop(Crop(fit=fit, **crop), 1919, 1079, 1080, 760)
    assert 0 <= x and 0 <= y and x + w <= 1919 and y + h <= 1079 and w > 0 and h > 0
    assert 0 <= dx and 0 <= dy and dx + dw <= 1080 and dy + dh <= 760
    assert not any(v % 2 for v in (x, y, w, h, dx, dy, dw, dh))


@pytest.mark.parametrize("shape", ["circle", "bars", "wave"])
def test_visualizer_reacts_and_is_antialiased(shape):
    v = Visualizer(shape=shape)
    bg = np.zeros((800, 1080, 3), np.uint8)
    r = visualizer.Renderer(v, 1080, 800, bg)
    n = visualizer.band_count(v)
    quiet, loud = r.frame(np.zeros(n)), r.frame(np.ones(n))
    assert loud.astype(int).sum() > quiet.astype(int).sum() * 1.5
    assert len(np.unique(loud[..., 0])) > 20
    if shape == "circle":  # лево и право зеркальны
        x, y, w, h = r.box
        full = np.zeros((800, 1080, 3), int)
        full[y:y + h, x:x + w] = loud
        assert np.abs(full - full[:, ::-1]).max() <= 2


@pytest.mark.parametrize("shape", ["circle", "bars", "wave"])
@pytest.mark.parametrize("extreme", [dict(cx=0, cy=0, size=1), dict(cx=1, cy=1, size=0.1, height=0.05, bars=200)])
def test_visualizer_extremes(shape, extreme):
    v = Visualizer(shape=shape, **extreme)
    r = visualizer.Renderer(v, 1080, 40, np.zeros((40, 1080, 3), np.uint8))
    f = r.frame(np.ones(visualizer.band_count(v)))
    assert f.shape == (r.box[3], r.box[2], 3) and not r.box[2] % 2 and not r.box[3] % 2


def test_wrap_and_autofit():
    font = graphics._font("Golos-Medium.ttf", 40)
    lines = graphics.wrap("слово " * 30 + "ы" * 200, font, 500)
    assert all(graphics._width(ln, font) <= 500 for ln in lines)
    q = Question(text="длинный текст " * 40)
    assert graphics.question_card(q, 500).height <= 500
    assert graphics.question_card(Question(caption="", nick="", text=""), 300).height > 0


@pytest.mark.parametrize("style", ["chat", "title"])
def test_text_styles(style):
    q = Question(style=style, nick="ник", text="длинный текст 😂 " * 12)
    img = graphics.question_card(q, 400)
    assert img.width == q.width and img.height <= 400
    box = img.getbbox()
    assert box and box[2] <= q.width
    for nick, text in (("", ""), ("н" * 60, "т" * 200), ("ник", ""), ("", "текст")):
        graphics.question_card(Question(style=style, nick=nick, text=text), None)


def test_layout_heights_never_overflow():
    lay = Layout(top=1501, mid=901)
    assert lay.top == 1500 and lay.mid == 420 and lay.bottom_h == 0


# --- сквозные сценарии
@pytest.mark.parametrize("case", ["viz", "video", "silent", "no_audio", "mkv", "no_bottom", "loop"])
def test_render_end_to_end(client, case):
    name = f"{case} клип.{'mkv' if case == 'mkv' else 'mp4'}"
    path = client.root / "uploads" / name
    if case == "silent":
        make_video(path, "-af", "volume=0")
    else:
        make_video(path, audio_on=case != "no_audio")
    ready(client, name)
    assert client.get(f"/api/sources/{name}/media", headers={"Range": "bytes=0-9"}).status_code == 206
    lay = Layout().model_dump()
    if case == "video":
        lay |= {"mid": 0, "bottom": {"mode": "video"}}
    if case == "loop":  # ролик короче отрезка — должен пойти по кругу
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=400x400:r=25:d=0.7",
                        "-pix_fmt", "yuv420p", str(client.root / "uploads" / "ball.mp4")], check=True)
        ready(client, "ball.mp4")
        lay |= {"pad_top": 116, "bottom": {"mode": "loop", "loop": "ball.mp4"}}
    if case == "no_bottom":
        lay |= {"top": 1920}
    r = client.post("/api/render", json={"source": name, "layout": lay, "export": {"fps": 30},
                                         "segments": [{"start": 1, "end": 3}]})
    assert r.status_code == 200, r.text
    job = wait(client, r.json()[0]["id"])
    assert job["status"] == "done", client.get(f"/api/jobs/{job['id']}/log").json()["lines"][-8:]
    out = media.probe(client.root / "outputs" / job["result"])
    assert (out["width"], out["height"], out["fps"], out["pix_fmt"]) == (1080, 1920, 30, "yuv420p")
    assert out["has_audio"] and abs(out["duration"] - 2) < 0.08
    png = client.post("/api/frame", json={"source": name, "layout": lay, "t": 2, "start": 1, "end": 3})
    img = Image.open(io.BytesIO(png.content)).convert("RGB")
    assert img.size == (1080, 1920)
    if case == "loop":
        assert img.getpixel((540, 1600))[0] > 240 and max(img.getpixel((540, 50))) < 4


def test_banner_override_is_burned_in(client):
    buf = io.BytesIO()
    Image.new("RGB", (1080, 360), (0, 200, 0)).save(buf, "PNG")
    name = client.put("/api/banners?name=зелёный.png", content=buf.getvalue()).json()["name"]
    src = client.root / "uploads" / "ov.mp4"
    make_video(src)
    ready(client, "ov.mp4")
    r = client.post("/api/render", json={"source": "ov.mp4", "segments": [
        {"start": 0, "end": 1, "override": {"image": name}}]})
    job = wait(client, r.json()[0]["id"])
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(client.root / "outputs" / job["result"]),
                          "-frames:v", "1", "-vf", "scale=in_color_matrix=bt709,format=rgb24", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    px = np.frombuffer(raw, np.uint8).reshape(1920, 1080, 3)[940, 540].astype(int)
    assert np.abs(px - (0, 200, 0)).max() <= 4  # цвет баннера не уплыл


def test_download_via_ytdlp(client):
    """Локальный HTTP-сервер вместо Twitch: проверяет вызов yt-dlp и перенос файла."""
    import functools
    import http.server
    import threading
    web = client.root / "web"
    web.mkdir()
    make_video(web / "clip.mp4")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(web))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r = client.post("/api/sources/download", json={"url": f"http://127.0.0.1:{srv.server_port}/clip.mp4"})
        job = wait(client, r.json()["id"])
    finally:
        srv.shutdown()
    assert job["status"] == "done", client.get(f"/api/jobs/{job['id']}/log").json()["lines"][-8:]
    assert client.get(f"/api/sources/{job['result']}").json()["width"] == 640


def test_cancel_and_errors(client):
    make_video(client.root / "uploads" / "c.mp4")
    ready(client, "c.mp4")
    ids = [j["id"] for j in client.post("/api/render", json={
        "source": "c.mp4", "export": {"fps": 60, "speed": "slow"},
        "segments": [{"start": 0, "end": 4}, {"start": 0, "end": 4}]}).json()]
    for i in ids:
        client.delete(f"/api/jobs/{i}")
    assert [wait(client, i)["status"] for i in ids] == ["cancelled"] * 2
    (client.root / "uploads" / "bad.mp4").write_bytes(b"not a video")
    assert wait(client, client.post("/api/sources/bad.mp4/prepare").json()["id"])["status"] == "error"
    assert client.put("/api/banners?name=x.png", content=b"nope").status_code == 400
    assert "x.png" not in client.get("/api/banners").json()


def test_requests_from_other_sites_and_paths_are_rejected(client):
    assert client.post("/api/render", json={}, headers={"Origin": "http://evil.test"}).status_code == 403
    assert client.get("/api/sources", headers={"Host": "evil.test"}).status_code == 400
    assert client.get("/api/outputs/..%2f..%2frun.py").status_code == 404
    assert client.put("/api/sources?name=x.exe", content=b"1").status_code == 400
    assert client.post("/api/sources/download", json={"url": "--exec=calc"}).status_code == 422


def test_presets_roundtrip(client):
    p = main.Preset().model_dump()
    p["layout"]["top"] = 900
    assert client.put("/api/presets/Мой стрим", json=p).json()["name"] == "Мой стрим"
    assert client.get("/api/presets/Мой стрим").json()["layout"]["top"] == 900
    assert "Мой стрим" in client.get("/api/presets").json()
    client.delete("/api/presets/Мой стрим")
    assert client.get("/api/presets/Мой стрим").status_code == 404


def test_only_browser_disconnects_are_silenced(client, caplog):
    import asyncio

    async def run():
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(main.quiet_disconnects)

        def fail(error):
            raise error
        loop.call_soon(fail, ConnectionResetError(10054, "reset"))
        loop.call_soon(fail, KeyError("настоящая ошибка"))
        await asyncio.sleep(0.05)

    asyncio.run(run())
    assert "настоящая ошибка" in caplog.text and "10054" not in caplog.text


def test_webcam_is_found_and_snapped(client):
    """«Игра» — меняющийся шум, вебка — почти неподвижная картинка в известном месте."""
    src = client.root / "uploads" / "stream.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "mandelbrot=s=1280x720:r=10:start_scale=2:end_scale=0.2:end_pts=60",
                    "-f", "lavfi", "-i", "gradients=s=320x240:r=10:c0=0x806040:c1=0xc0a080:speed=0.00001",
                    "-filter_complex", "[0]trim=duration=6[g];[1]trim=duration=6[c];[g][c]overlay=930:20",
                    "-pix_fmt", "yuv420p", str(src)], check=True)
    ready(client, "stream.mp4")

    def px(r):
        return np.array([r["x"] * 1280, r["y"] * 720, r["w"] * 1280, r["h"] * 720])
    true = np.array([930, 20, 320, 240])
    rough = {"x": 915 / 1280, "y": 30 / 720, "w": 345 / 1280, "h": 218 / 720}
    snapped = client.post("/api/webcam", json={"source": "stream.mp4", "end": 6, "rect": rough}).json()[0]
    assert snapped["snapped"] == 4 and np.abs(px(snapped) - true).max() <= 3
    found = client.post("/api/webcam", json={"source": "stream.mp4", "end": 6}).json()
    assert found and np.abs(px(found[0]) - true).max() <= 3
    far = {"x": 0.95, "y": 0.95, "w": 0.2, "h": 0.2}  # рамка вылезла за кадр
    assert client.post("/api/webcam", json={"source": "stream.mp4", "end": 6, "rect": far}).status_code == 200
