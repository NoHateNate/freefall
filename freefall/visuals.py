"""Artwork from the reference picture: crop, rotate, and scale only."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from freefall.theme import RGB

ROOT = Path(__file__).resolve().parent.parent
REF_CANDIDATES = [
    ROOT / "freefall" / "style-ref.png",
    ROOT / "assets" / "style-ref.png",
]


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = []
    if bold:
        candidates.extend(
            [
                "C:/Windows/Fonts/segoeuib.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ]
        )
    candidates.extend(
        [
            "C:/Windows/Fonts/segoeui.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def load_reference() -> Image.Image:
    for path in REF_CANDIDATES:
        if path.exists():
            return Image.open(path).convert("RGB")
    raise FileNotFoundError("freefall/style-ref.png is missing")


def _cover(
    image: Image.Image,
    width: int,
    height: int,
    anchor_x: float = 0.5,
    anchor_y: float = 0.5,
) -> Image.Image:
    """Scale to cover, then crop. Anchors are 0..1 within the overflow."""
    scale = max(width / image.width, height / image.height)
    nw = max(1, int(round(image.width * scale)))
    nh = max(1, int(round(image.height * scale)))
    resized = image.resize((nw, nh), Image.Resampling.LANCZOS)
    left = int(round(max(0, nw - width) * min(1.0, max(0.0, anchor_x))))
    top = int(round(max(0, nh - height) * min(1.0, max(0.0, anchor_y))))
    return resized.crop((left, top, left + width, top + height))


def make_glow(width: int, height: int, **_kwargs) -> Image.Image:
    art = load_reference()
    if width >= height:
        art = art.transpose(Image.Transpose.ROTATE_270)
    return _cover(art, width, height)


def make_panel_background(width: int, height: int) -> Image.Image:
    art = load_reference()
    # Cover the tall panel and keep the rim, second glow, and lower void in frame.
    bg = _cover(art, width, height, anchor_x=0.5, anchor_y=0.60)
    arr = np.asarray(bg).astype(np.float32)
    # Subtle scrim behind the left-side controls. Colors and grain stay otherwise.
    xs = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :, None]
    scrim = np.clip(0.34 - xs * 0.40, 0.0, 0.34)
    black = np.array(RGB["near_black"], dtype=np.float32)
    arr = arr * (1.0 - scrim) + black * scrim
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def make_status_strip(width: int, height: int) -> Image.Image:
    art = load_reference().transpose(Image.Transpose.ROTATE_270)
    return _cover(art, width, height, anchor_x=0.55, anchor_y=0.45)


def make_banner(width: int = 1280, height: int = 420) -> Image.Image:
    art = load_reference().transpose(Image.Transpose.ROTATE_270)
    img = _cover(art, width, height, anchor_x=0.5, anchor_y=0.5)
    draw = ImageDraw.Draw(img)
    title = _font(92, bold=True)
    sub = _font(28)
    # The rotated crop leaves the left side in the picture's black void.
    draw.text((58, 148), "Freefall", font=title, fill=RGB["near_black"])
    draw.text((54, 144), "Freefall", font=title, fill=RGB["glow_hot"])
    draw.text((58, 252), "Local computer-use agent  ·  $0  ·  no accounts", font=sub, fill=RGB["text"])
    return img


def make_icon(size: int = 256) -> Image.Image:
    art = load_reference()
    # Hottest yellow rim where it meets the orange field.
    crop = art.crop(
        (
            int(art.width * 0.30),
            int(art.height * 0.40),
            int(art.width * 0.96),
            int(art.height * 0.62),
        )
    )
    img = _cover(crop, size, size)
    draw = ImageDraw.Draw(img)
    font = _font(max(28, size // 2), bold=True)
    text = "F"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (size - tw) // 2 - bbox[0]
    y = (size - th) // 2 - bbox[1] - size // 28
    draw.text((x + 2, y + 2), text, font=font, fill=RGB["near_black"])
    draw.text((x, y), text, font=font, fill=RGB["glow_hot"])
    return img


@lru_cache(maxsize=4)
def cached_reference() -> Image.Image:
    return load_reference()
