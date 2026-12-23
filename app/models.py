"""Схема макета. Она же — формат пресета в JSON."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


class Model(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)


class Crop(Model):
    """Прямоугольник в долях исходного кадра — не зависит от разрешения стрима."""
    x: float = Field(0.0, ge=0, le=1)
    y: float = Field(0.0, ge=0, le=1)
    w: float = Field(1.0, gt=0, le=1)
    h: float = Field(1.0, gt=0, le=1)
    zoom: float = Field(1.0, ge=1, le=4)
    fit: Literal["cover", "contain"] = "cover"


class Question(Model):
    style: Literal["card", "chat", "title"] = "card"
    caption: str = Field("", max_length=80)
    nick: str = Field("viewer_nick", max_length=60)
    text: str = Field("Текст вопроса из чата", max_length=600)
    font: str = Field("Golos", max_length=60)
    size: int = Field(52, ge=20, le=140)
    auto_fit: bool = True
    align: Literal["left", "center"] = "left"
    nick_color: Color = "#f2b84b"
    text_color: Color = "#ffffff"
    card_color: Color = "#18191b"
    card_opacity: float = Field(1.0, ge=0, le=1)
    radius: int = Field(28, ge=0, le=120)
    width: int = Field(960, ge=300, le=1080)
    padding: int = Field(44, ge=0, le=140)


class Middle(Model):
    enabled: bool = True
    mode: Literal["image", "question"] = "question"
    bg: Color = "#000000"
    image: str | None = None
    image_fit: Literal["contain", "cover"] = "contain"
    scale: float = Field(1.0, ge=0.2, le=2)
    offset_y: int = Field(0, ge=-900, le=900)
    question: Question = Question()


class Visualizer(Model):
    shape: Literal["circle", "bars", "wave"] = "circle"
    bars: int = Field(96, ge=12, le=200)
    color1: Color = "#ffffff"
    color2: Color = "#ff5a36"
    thickness: float = Field(0.55, ge=0.05, le=1)
    sensitivity: float = Field(1.0, ge=0.2, le=3)
    smoothing: float = Field(0.35, ge=0, le=1)
    cx: float = Field(0.5, ge=0, le=1)
    cy: float = Field(0.5, ge=0, le=1)
    size: float = Field(0.88, ge=0.1, le=1)
    height: float = Field(0.6, ge=0.05, le=1)
    inner: float = Field(0.5, ge=0.1, le=0.85)
    mirror: bool = True


class Bottom(Model):
    mode: Literal["viz", "video", "image", "loop"] = "viz"
    loop: str | None = None  # файл из uploads/, крутится по кругу без звука
    bg: Literal["solid", "gradient", "image"] = "solid"
    bg1: Color = "#000000"
    bg2: Color = "#20242a"
    image: str | None = None
    viz: Visualizer = Visualizer()
    crop: Crop = Crop(x=0.2, y=0, w=0.6, h=1)


class Layout(Model):
    top: int = Field(760, ge=100, le=1920)
    pad_top: int = Field(0, ge=0, le=600)  # чёрная полоса над вебкой
    mid: int = Field(360, ge=0, le=1400)
    cam: Crop = Crop()
    middle: Middle = Middle()
    bottom: Bottom = Bottom()

    @model_validator(mode="after")
    def _even(self) -> "Layout":
        # yuv420p требует чётных границ
        self.top -= self.top % 2
        self.pad_top = min(self.pad_top, self.top - 64)
        self.pad_top -= self.pad_top % 2
        self.mid -= self.mid % 2
        if self.top + self.mid > 1920:
            self.mid = 1920 - self.top
        return self

    @property
    def bottom_h(self) -> int:
        return 1920 - self.top - self.mid


class Export(Model):
    fps: Literal[30, 60] = 30
    encoder: str = Field("libx264", pattern=r"^[a-z0-9_]+$")
    quality: int = Field(19, ge=10, le=35)
    speed: Literal["veryfast", "fast", "medium", "slow"] = "veryfast"
    loudnorm: bool = True
    lufs: float = Field(-14, ge=-30, le=-8)


class Override(Model):
    """Своя середина для одного отрезка: другой баннер или другой вопрос."""
    image: str | None = None
    nick: str | None = Field(None, max_length=60)
    text: str | None = Field(None, max_length=600)


class Segment(Model):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    override: Override | None = None

    @model_validator(mode="after")
    def _order(self) -> "Segment":
        if self.end - self.start < 0.5:
            raise ValueError("отрезок короче 0.5 секунды")
        return self


class Preset(Model):
    layout: Layout = Layout()
    export: Export = Export()


class RenderRequest(Preset):
    source: str
    segments: list[Segment] = Field(min_length=1, max_length=200)


class FrameRequest(Model):
    source: str
    layout: Layout
    t: float = Field(ge=0)
    start: float = Field(ge=0)
    end: float = Field(gt=0)


class WebcamRequest(Model):
    source: str
    start: float = Field(0, ge=0)
    end: float = Field(gt=0)
    rect: Crop | None = None  # грубая рамка: притянуть к границам вместо поиска с нуля


class SplitRequest(Model):
    source: str
    mode: Literal["fixed", "peaks"]
    start: float = Field(0, ge=0)
    end: float = Field(gt=0)
    length: float = Field(30, ge=3, le=600)
    count: int = Field(5, ge=1, le=50)


class DownloadRequest(Model):
    url: str = Field(pattern=r"^https?://\S+$", max_length=500)
    start: float | None = Field(None, ge=0)
    end: float | None = Field(None, gt=0)

    @model_validator(mode="after")
    def _range(self) -> "DownloadRequest":
        if (self.start or self.end) and (self.end or 0) <= (self.start or 0):
            raise ValueError("конец отрезка должен быть позже начала")
        return self


def with_override(layout: Layout, ov: Override | None) -> Layout:
    if ov is None:
        return layout
    out = layout.model_copy(deep=True)
    out.middle.enabled = True
    if ov.image:
        out.middle.mode = "image"
        out.middle.image = ov.image
    else:
        out.middle.mode = "question"
        if ov.nick is not None:
            out.middle.question.nick = ov.nick
        if ov.text is not None:
            out.middle.question.text = ov.text
    return out
