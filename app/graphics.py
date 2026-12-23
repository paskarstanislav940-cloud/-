"""Статичные слои кадра: фон, баннер, плашка «вопрос из чата»."""
from __future__ import annotations

import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps

from .config import BANNERS, CANVAS_H, CANVAS_W, FONTS, inside
from .models import Layout, Question

EMOJI = re.compile(
    "(?:[\U0001F1E6-\U0001F1FF]{2}"
    "|[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]"
    "[\uFE0F\U0001F3FB-\U0001F3FF]*"
    "(?:\u200D[\U0001F000-\U0001FAFF\u2600-\u27BF][\uFE0F\U0001F3FB-\U0001F3FF]*)*)"
)
EMOJI_FONTS = {
    "win32": ["C:/Windows/Fonts/seguiemj.ttf"],
    "darwin": ["/System/Library/Fonts/Apple Color Emoji.ttc"],
}.get(sys.platform, [
    "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
    "/usr/share/fonts/noto/NotoColorEmoji.ttf",
    "/usr/share/fonts/google-noto-emoji/NotoColorEmoji.ttf",
])


def font_families() -> list[dict]:
    """Семейства из fonts/: файлы вида Имя-Bold.ttf + Имя-Medium.ttf (или один Имя.ttf)."""
    found: dict[str, dict[str, str]] = {}
    for p in sorted(FONTS.iterdir()):
        if p.suffix.lower() in (".ttf", ".otf"):
            family, _, style = p.stem.partition("-")
            found.setdefault(family, {})[style.lower()] = p.name
    out = []
    for family, st in found.items():
        anyone = next(iter(st.values()))
        text = st.get("medium") or st.get("regular") or anyone
        out.append({"name": family, "text": text, "bold": st.get("bold") or text})
    return out


@lru_cache(maxsize=128)
def _font(file: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / file), size)


def fonts_for(family: str) -> dict:
    fams = font_families()
    if not fams:
        raise RuntimeError("В папке fonts/ нет ни одного шрифта .ttf/.otf")
    return next((f for f in fams if f["name"] == family), fams[0])


@lru_cache(maxsize=1)
def _emoji_font() -> ImageFont.FreeTypeFont | None:
    for path in EMOJI_FONTS:
        for size in (109, 160, 96):  # растровые emoji-шрифты открываются только в своём размере
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return None


@lru_cache(maxsize=256)
def _emoji(cluster: str, size: int) -> Image.Image | None:
    font = _emoji_font()
    if font is None:
        return None
    # Без libraqm составные эмодзи не собираются — рисуем первый символ
    img = Image.new("RGBA", (font.size * 2, font.size * 2))
    ImageDraw.Draw(img).text((font.size // 2, font.size // 4), cluster[0], font=font, embedded_color=True)
    box = img.getbbox()
    if not box:
        return None
    img = img.crop(box)
    img.thumbnail((size, size), Image.LANCZOS)
    return img


def _pieces(text: str) -> list[str]:
    """Текст → отдельные символы и цельные эмодзи."""
    out, pos = [], 0
    has_font = _emoji_font() is not None
    for m in EMOJI.finditer(text):
        out += list(text[pos:m.start()])
        if has_font:
            out.append(m.group())
        pos = m.end()
    out += list(text[pos:])
    return [c for c in out if c not in ("\uFE0F", "\u200D")]


def _runs(pieces: list[str]):
    buf = ""
    for p in pieces:
        if EMOJI.fullmatch(p):
            if buf:
                yield buf, False
                buf = ""
            yield p, True
        else:
            buf += p
    if buf:
        yield buf, False


def _width(pieces: list[str], font: ImageFont.FreeTypeFont) -> float:
    return sum(font.size * 1.12 if emo else font.getlength(s) for s, emo in _runs(pieces))


def wrap(text: str, font: ImageFont.FreeTypeFont, max_w: float, first: float = 0) -> list[list[str]]:
    """Перенос по словам; длинное слово режется по символам. first — отступ первой строки."""
    lines: list[list[str]] = []
    for para in text.replace("\r", "").split("\n"):
        line: list[str] = []
        for word in para.split():
            w = _pieces(word)
            if not w:
                continue
            trial = line + [" "] + w if line else w
            room = max_w if lines else max_w - first
            if _width(trial, font) <= room:
                line = trial
                continue
            if line or (first and not lines):
                lines.append(line)
            line = []
            for ch in w:
                if line and _width(line + [ch], font) > max_w:
                    lines.append(line)
                    line = []
                line.append(ch)
        lines.append(line)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _draw_line(img: Image.Image, x: float, y: float, pieces: list[str], font, color: str, stroke: int = 0) -> None:
    draw = ImageDraw.Draw(img)
    ascent, _ = font.getmetrics()
    for s, emo in _runs(pieces):
        if emo:
            pic = _emoji(s, int(font.size * 1.02))
            if pic:
                img.alpha_composite(pic, (int(x + font.size * 0.05), int(y + ascent - font.size * 0.88)))
            x += font.size * 1.12
        else:
            draw.text((x, y), s, font=font, fill=color, stroke_width=stroke, stroke_fill="#000000")
            x += font.getlength(s)


def _shrink(q: Question, max_h: int | None, draw) -> Image.Image:
    """Уменьшает кегль, пока draw(кегль) не влезет в max_h."""
    size = q.size
    while True:
        img = draw(size)
        if not (q.auto_fit and max_h and img.height > max_h and size > 20):
            return img
        size -= 2


def chat_line(q: Question, size: int) -> Image.Image:
    """Строка как в чате Twitch: «ник: текст», ник жирный и цветной."""
    fam = fonts_for(q.font)
    font, bold = _font(fam["text"], size), _font(fam["bold"], size)
    pad = min(q.padding, q.width // 4)
    inner, step = q.width - 2 * pad, round(size * 1.4)
    nick = wrap(q.nick, bold, inner)
    colon = [":"] if nick else []
    indent = _width((nick[-1] if nick else []) + colon + [" "], bold) if nick else 0
    lines = wrap(q.text, font, inner, indent)
    rows = max(1, len(nick) + len(lines) - (1 if nick and lines else 0))
    img = Image.new("RGBA", (q.width, rows * step + 2 * pad), (0, 0, 0, 0))
    img.paste(ImageColor.getrgb(q.card_color) + (255,), (0, 0), _card_mask(q, img.height))
    y = pad + (step - sum(font.getmetrics())) / 2
    for i, ln in enumerate(nick):
        _draw_line(img, pad, y + i * step, ln, bold, q.nick_color)
    y += max(0, len(nick) - 1) * step
    if nick:
        _draw_line(img, pad + _width(nick[-1], bold), y, colon, font, q.text_color)
    for i, ln in enumerate(lines):
        _draw_line(img, pad + (indent if i == 0 else 0), y + i * step, ln, font, q.text_color)
    return img


def title(q: Question, size: int) -> Image.Image:
    """Заголовок без плашки: первая часть цветом ника, вторая — цветом текста, чёрная обводка."""
    font = _font(fonts_for(q.font)["bold"], size)
    stroke, step = max(2, round(size * 0.1)), round(size * 1.08)
    inner = q.width - 2 * stroke
    rows = [(ln, c) for s, c in ((q.nick, q.nick_color), (q.text, q.text_color)) for ln in wrap(s, font, inner)]
    img = Image.new("RGBA", (q.width, max(1, len(rows)) * step + 2 * stroke + round(size * 0.2)))
    for i, (ln, color) in enumerate(rows):
        x = stroke if q.align == "left" else stroke + (inner - _width(ln, font)) / 2
        _draw_line(img, x, stroke + i * step, ln, font, color, stroke)
    return img


def _card_mask(q: Question, height: int) -> Image.Image:
    # Скругление рисуем вчетверо крупнее: у ImageDraw нет сглаживания
    k = 4
    mask = Image.new("L", (q.width * k, height * k))
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, q.width * k - 1, height * k - 1), q.radius * k, fill=round(q.card_opacity * 255))
    return mask.resize((q.width, height), Image.LANCZOS)


def question_card(q: Question, max_h: int | None) -> Image.Image:
    """Плашка; при auto_fit кегль уменьшается, пока она не влезет в max_h."""
    if q.style != "card":
        return _shrink(q, max_h, lambda s: (chat_line if q.style == "chat" else title)(q, s))
    fam = fonts_for(q.font)
    size = q.size
    while True:
        text_f = _font(fam["text"], size)
        nick_f = _font(fam["bold"], max(14, round(size * 0.8)))
        cap_f = _font(fam["bold"], max(12, round(size * 0.5)))
        pad = min(q.padding, q.width // 4)
        inner = q.width - 2 * pad
        blocks = []  # (строки, шрифт, цвет, межстрочный шаг, отступ после)
        for value, font, color, lead, gap in (
            (q.caption, cap_f, "#8d9298", 1.3, 0.25),
            (q.nick, nick_f, q.nick_color, 1.2, 0.18),
            (q.text, text_f, q.text_color, 1.24, 0),
        ):
            lines = wrap(value, font, inner)
            if lines:
                blocks.append((lines, font, color, round(font.size * lead), round(size * gap)))
        body = sum(len(ls) * step + gap for ls, _, _, step, gap in blocks)
        if blocks:
            body -= blocks[-1][4]
        height = body + 2 * pad
        if not (q.auto_fit and max_h and height > max_h and size > 20):
            break
        size -= 2
    height = max(height, 4)
    mask = _card_mask(q, height)
    img = Image.new("RGBA", (q.width, height), ImageColor.getrgb(q.card_color) + (0,))
    img.putalpha(mask)
    y = pad
    for lines, font, color, step, gap in blocks:
        for ln in lines:
            x = pad if q.align == "left" else pad + (inner - _width(ln, font)) / 2
            _draw_line(img, x, y + (step - sum(font.getmetrics())) / 2, ln, font, color)
            y += step
        y += gap
    return img


@lru_cache(maxsize=16)
def _open(path: str, _mtime: float) -> Image.Image:
    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert("RGBA")


def banner(name: str | None) -> Image.Image | None:
    if not name:
        return None
    try:
        path = inside(BANNERS, name)
    except FileNotFoundError:
        raise FileNotFoundError(f"Баннер «{name}» не найден в папке banners/") from None
    return _open(str(path), path.stat().st_mtime)


def _fit(img: Image.Image, w: int, h: int, mode: str) -> Image.Image:
    pick = max if mode == "cover" else min
    k = pick(w / img.width, h / img.height)
    size = (max(1, round(img.width * k)), max(1, round(img.height * k)))
    img = img.resize(size, Image.LANCZOS)
    if mode == "cover":
        x, y = (size[0] - w) // 2, (size[1] - h) // 2
        img = img.crop((x, y, x + w, y + h))
    return img


def base_layer(lay: Layout) -> Image.Image:
    """Нижний слой: чёрный верх, подложка середины и фон нижнего блока."""
    img = Image.new("RGB", (CANVAS_W, CANVAS_H))
    draw = ImageDraw.Draw(img)
    if lay.mid and lay.middle.enabled:
        draw.rectangle((0, lay.top, CANVAS_W, lay.top + lay.mid - 1), fill=lay.middle.bg)
    y, h, b = lay.top + lay.mid, lay.bottom_h, lay.bottom
    if h <= 0:
        return img
    if b.bg == "gradient":
        a = np.array(ImageColor.getrgb(b.bg1), float)
        z = np.array(ImageColor.getrgb(b.bg2), float)
        t = np.linspace(0, 1, h)[:, None, None]
        # шум в ±0.5 уровня убирает полосы на тёмных градиентах
        noise = np.random.default_rng(1).uniform(-0.5, 0.5, (h, CANVAS_W, 1))
        rows = np.clip(np.rint(a + (z - a) * t + noise), 0, 255)
        img.paste(Image.fromarray(np.broadcast_to(rows, (h, CANVAS_W, 3)).astype(np.uint8)), (0, y))
    else:
        draw.rectangle((0, y, CANVAS_W, CANVAS_H), fill=b.bg1)
    pic = banner(b.image) if b.bg == "image" or b.mode == "image" else None
    if pic:
        pic = _fit(pic, CANVAS_W, h, "cover")
        img.paste(pic, (0, y), pic)
    return img


def mid_layer(lay: Layout) -> Image.Image:
    """Прозрачный слой 1080x1920 с баннером. Может заходить на соседние блоки."""
    out = Image.new("RGBA", (CANVAS_W, CANVAS_H))
    m = lay.middle
    if not m.enabled:
        return out
    if m.mode == "image":
        pic = banner(m.image)
        if pic is None:
            return out
        if lay.mid:
            pic = _fit(pic, CANVAS_W, lay.mid, m.image_fit)
        else:  # блока нет — баннер лежит поверх стыка, во всю ширину
            pic = _fit(pic, CANVAS_W, CANVAS_H, "contain")
    else:
        pic = question_card(m.question, lay.mid - 24 if lay.mid > 60 else None)
    if m.scale != 1:
        pic = pic.resize((max(1, round(pic.width * m.scale)), max(1, round(pic.height * m.scale))), Image.LANCZOS)
    x = (CANVAS_W - pic.width) // 2
    y = lay.top + lay.mid // 2 - pic.height // 2 + m.offset_y
    out.paste(pic, (x, y))
    return out
