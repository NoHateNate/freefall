"""Grainy thermal-glow images for the UI, overlay, banner, and icon."""

from __future__ import annotations

import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from freefall.theme import RGB


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _mix(c0: tuple[int, int, int], c1: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(_lerp(c0[0], c1[0], t)),
        int(_lerp(c0[1], c1[1], t)),
        int(_lerp(c0[2], c1[2], t)),
    )


STOPS = [
    (0.00, RGB["indigo"]),
    (0.22, RGB["violet"]),
    (0.40, RGB["maroon"]),
    (0.52, RGB["crimson"]),
    (0.64, RGB["red_orange"]),
    (0.74, RGB["red_orange_hot"]),
    (0.84, RGB["orange"]),
    (0.93, RGB["glow"]),
    (1.00, RGB["glow_hot"]),
]


def heat_color(t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    for i in range(len(STOPS) - 1):
        t0, c0 = STOPS[i]
        t1, c1 = STOPS[i + 1]
        if t <= t1:
            local = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return _mix(c0, c1, local)
    return STOPS[-1][1]


def _curve_x(y: float, height: int, width: int, phase: float = 0.0) -> float:
    """Soft S-curve, like the reference glow band."""
    yn = y / max(1, height - 1)
    wave = 0.18 * math.sin((yn * 2.2 + phase) * math.pi)
    wave += 0.07 * math.sin((yn * 5.1 + phase * 1.7) * math.pi)
    return width * (0.42 + wave)


def make_glow(
    width: int,
    height: int,
    *,
    seed: int = 11,
    band: float = 0.34,
    curve_shift: float = 0.0,
    dark_floor: float = 0.08,
) -> Image.Image:
    """Near-black field with a grainy indigo-to-gold flowing glow."""
    rng = random.Random(seed)
    px = bytearray(width * height * 3)
    black = RGB["near_black"]
    band_px = max(24.0, width * band)

    for y in range(height):
        cx = _curve_x(y, height, width, phase=curve_shift)
        for x in range(width):
            # Signed distance: negative = cool/left, positive = hot/right.
            signed = (x - cx) / band_px
            dist = abs(signed)
            falloff = math.exp(-dist * dist * 1.55)
            # Keep a little heat in the far field so the grain never goes flat gray.
            heat = max(dark_floor * 0.15, falloff)
            across = 0.5 + 0.5 * math.tanh(signed * 1.35)
            color = heat_color(across)
            # Hottest rim: push the right lip of the band toward yellow-gold.
            if across > 0.82 and falloff > 0.35:
                color = _mix(color, RGB["glow_hot"], (across - 0.82) / 0.18)
            # Fade the glow into near-black away from the band.
            mix = min(1.0, heat)
            r = int(_lerp(black[0], color[0], mix))
            g = int(_lerp(black[1], color[1], mix))
            b = int(_lerp(black[2], color[2], mix))
            grain = rng.randint(-28, 28)
            i = (y * width + x) * 3
            px[i] = max(0, min(255, r + grain))
            px[i + 1] = max(0, min(255, g + grain // 2))
            px[i + 2] = max(0, min(255, b + grain // 3))

    img = Image.frombytes("RGB", (width, height), bytes(px))
    # Soften hard pixel steps without killing the grain.
    soft = img.filter(ImageFilter.GaussianBlur(radius=0.45))
    return Image.blend(img, soft, 0.22)


def make_panel_background(width: int, height: int) -> Image.Image:
    glow = make_glow(width, height, seed=19, band=0.46, curve_shift=0.15, dark_floor=0.16)
    # Keep a readable near-black well, but leave the grainy glow visible at the edges.
    overlay = Image.new("RGB", (width, height), RGB["near_black"])
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    inset_x, inset_y = 28, 22
    draw.rounded_rectangle(
        (inset_x, inset_y, width - inset_x, height - inset_y),
        radius=20,
        fill=118,
    )
    mask = mask.filter(ImageFilter.GaussianBlur(radius=16))
    return Image.composite(overlay, glow, mask)


def make_status_strip(width: int, height: int) -> Image.Image:
    strip = make_glow(width, height, seed=5, band=0.55, curve_shift=0.4, dark_floor=0.2)
    shade = Image.new("RGB", (width, height), RGB["near_black"])
    return Image.blend(strip, shade, 0.28)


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


def make_banner(width: int = 1280, height: int = 420) -> Image.Image:
    img = make_glow(width, height, seed=3, band=0.38, curve_shift=0.05, dark_floor=0.1)
    draw = ImageDraw.Draw(img)
    title = _font(92, bold=True)
    sub = _font(28)
    # Soft shadow so the wordmark reads on the bright edge.
    draw.text((74, 148), "Freefall", font=title, fill=(11, 6, 29))
    draw.text((70, 144), "Freefall", font=title, fill=RGB["glow_hot"])
    draw.text((74, 258), "Local computer-use agent  ·  $0  ·  no accounts", font=sub, fill=RGB["text"])
    return img


def make_icon(size: int = 256) -> Image.Image:
    img = make_glow(size, size, seed=8, band=0.48, curve_shift=0.2, dark_floor=0.18)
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


@lru_cache(maxsize=8)
def cached_glow(width: int, height: int, seed: int = 11) -> Image.Image:
    return make_glow(width, height, seed=seed)
