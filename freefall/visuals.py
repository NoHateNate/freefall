"""Reference-matched grainy glow artwork for the UI, overlay, banner, and icon."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from freefall.theme import RGB

ROOT = Path(__file__).resolve().parent.parent
# Only the original attachment is treated as source art. A generated stand-in
# must not shadow the renderer.
REF_CANDIDATES = [
    ROOT / "freefall" / "style-ref.png",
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


def _lerp_color(stops: list[tuple[float, tuple[int, int, int]]], t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    out = np.zeros(t.shape + (3,), dtype=np.float32)
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        mask = (t >= t0) & (t <= t1 if i == len(stops) - 2 else t < t1)
        local = np.zeros_like(t)
        span = max(1e-6, t1 - t0)
        local[mask] = (t[mask] - t0) / span
        for ch in range(3):
            out[..., ch] = np.where(mask, c0[ch] + (c1[ch] - c0[ch]) * local, out[..., ch])
    return out


# Distance inward from the yellow rim. 0 = rim, 1 = deep indigo field.
# Bands stay tight so the left of the frame reads as electric indigo.
FIELD_STOPS = [
    (0.00, RGB["glow_hot"]),
    (0.025, RGB["glow"]),
    (0.07, RGB["orange"]),
    (0.14, RGB["red_orange"]),
    (0.22, RGB["crimson"]),
    (0.32, RGB["magenta"]),
    (0.46, RGB["violet"]),
    (0.62, RGB["indigo"]),
    (1.00, (0x22, 0x16, 0x8C)),
]


def _smooth_curve(height: int, knots: list[tuple[float, float]]) -> np.ndarray:
    """Cosine-interpolate rim x positions. Knots are (y, x) in 0..1."""
    ys = np.array([k[0] for k in knots], dtype=np.float32)
    xs = np.array([k[1] for k in knots], dtype=np.float32)
    y = np.linspace(0.0, 1.0, height, dtype=np.float32)
    out = np.empty(height, dtype=np.float32)
    for i in range(height):
        yy = y[i]
        if yy <= ys[0]:
            out[i] = xs[0]
            continue
        if yy >= ys[-1]:
            out[i] = xs[-1]
            continue
        j = int(np.searchsorted(ys, yy) - 1)
        t = (yy - ys[j]) / max(1e-6, ys[j + 1] - ys[j])
        t = 0.5 - 0.5 * np.cos(np.pi * t)
        out[i] = xs[j] + (xs[j + 1] - xs[j]) * t
    return out


def _curve_points(height: int, width: int) -> tuple[np.ndarray, np.ndarray]:
    """Main S-curve and the lower-right crescent, traced from the reference."""
    # Rim stays on the right half: upper bulge, waist, lower sweep.
    main = _smooth_curve(
        height,
        [
            (0.00, 0.70),
            (0.10, 0.78),
            (0.22, 0.74),
            (0.36, 0.60),
            (0.48, 0.56),
            (0.60, 0.66),
            (0.72, 0.80),
            (0.84, 0.74),
            (1.00, 0.58),
        ],
    )
    # Second rim opens a black valley in the lower right.
    lobe = _smooth_curve(
        height,
        [
            (0.00, 0.96),
            (0.62, 0.96),
            (0.74, 0.90),
            (0.86, 0.84),
            (1.00, 0.78),
        ],
    )
    return main * width, lobe * width


def render_reference(width: int = 420, height: int = 980, seed: int = 7) -> Image.Image:
    """Portrait artwork matching the reference: S-curve, yellow rim, heavy grain."""
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    main_x, lobe_x = _curve_points(height, width)
    main = main_x[:, None]
    lobe = lobe_x[:, None]

    # Signed distance: negative = color field (left of rim), positive = void.
    d_main = xx - main
    d_lobe = xx - lobe
    lobe_w = np.clip((yy / height - 0.66) / 0.10, 0.0, 1.0)
    lobe_w = lobe_w * lobe_w * (3.0 - 2.0 * lobe_w)

    band = width * 0.42
    inward = np.clip(-d_main / band, 0.0, 1.0)
    field = _lerp_color(FIELD_STOPS, inward)

    # Thin bright rim on the curve, then a short orange halo into the void.
    rim = np.exp(-(d_main ** 2) / (2.0 * (width * 0.007) ** 2))
    halo = np.exp(-((d_main - width * 0.010) ** 2) / (2.0 * (width * 0.028) ** 2))

    black = np.array(RGB["near_black"], dtype=np.float32)
    indigo = np.array(RGB["indigo"], dtype=np.float32)
    glow = np.array(RGB["glow_hot"], dtype=np.float32)
    orange = np.array(RGB["orange"], dtype=np.float32)
    magenta = np.array(RGB["magenta"], dtype=np.float32)

    void_t = np.clip(d_main / (width * 0.16), 0.0, 1.0)
    void = black + (indigo - black) * (0.34 * (1.0 - void_t) ** 2)[..., None]

    color_side = d_main <= 0
    img = np.where(color_side[..., None], field, void)
    img = img + rim[..., None] * (glow - img) * 0.98
    img = img + (halo * (~color_side))[..., None] * (orange - img) * 0.55

    # Lower-right crescent: a second glowing band sitting in the void.
    lobe_in = np.clip(-d_lobe / (width * 0.22), 0.0, 1.0)
    lobe_field = _lerp_color(FIELD_STOPS, lobe_in)
    lobe_rim = np.exp(-(d_lobe ** 2) / (2.0 * (width * 0.007) ** 2))
    lobe_void_t = np.clip(d_lobe / (width * 0.14), 0.0, 1.0)
    lobe_void = black + (indigo - black) * (0.30 * (1.0 - lobe_void_t) ** 2)[..., None]
    lobe_img = np.where((d_lobe <= 0)[..., None], lobe_field, lobe_void)
    lobe_img = lobe_img + lobe_rim[..., None] * (glow - lobe_img) * 0.98
    lobe_halo = np.exp(-((d_lobe - width * 0.010) ** 2) / (2.0 * (width * 0.028) ** 2)) * (d_lobe > 0)
    lobe_img = lobe_img + lobe_halo[..., None] * (orange - lobe_img) * 0.50
    lobe_img = lobe_img + (lobe_in * (d_lobe <= 0) * 0.12)[..., None] * (magenta - lobe_img)

    # Soft edges: emerge below the waist, open a black valley, fade past the rim.
    left_fade = np.clip((xx - (main + width * 0.015)) / (width * 0.10), 0.0, 1.0)
    right_fade = np.clip((lobe + width * 0.08 - xx) / (width * 0.08), 0.0, 1.0)
    lobe_alpha = (lobe_w * left_fade * right_fade).astype(np.float32)
    img = img * (1.0 - lobe_alpha[..., None]) + lobe_img * lobe_alpha[..., None]

    # Fade the bottom into the void, as in the reference.
    fade = np.clip((yy / height - 0.90) / 0.10, 0.0, 1.0)
    img = img * (1.0 - 0.80 * fade[..., None]) + black * (0.80 * fade[..., None])

    rng = np.random.default_rng(seed)
    indigo_w = np.clip(np.maximum(inward, lobe_in * lobe_alpha), 0.0, 1.0)
    grain_amp = 20.0 + 32.0 * indigo_w + 12.0 * (~color_side)
    grain = rng.normal(0.0, 1.0, img.shape).astype(np.float32) * grain_amp[..., None]
    img = np.clip(img + grain, 0, 255).astype(np.uint8)
    return Image.fromarray(img, mode="RGB")


def load_reference() -> Image.Image:
    for path in REF_CANDIDATES:
        if path.exists():
            return Image.open(path).convert("RGB")
    return render_reference()


def _cover(image: Image.Image, width: int, height: int) -> Image.Image:
    scale = max(width / image.width, height / image.height)
    nw, nh = max(1, int(round(image.width * scale))), max(1, int(round(image.height * scale)))
    resized = image.resize((nw, nh), Image.Resampling.LANCZOS)
    left = max(0, (nw - width) // 2)
    top = max(0, (nh - height) // 2)
    return resized.crop((left, top, left + width, top + height))


def _extend_horizontal(art: Image.Image, width: int, height: int) -> Image.Image:
    """Place the reference on the right and extend the left with matching grain."""
    fitted = art.resize((max(1, int(art.width * height / art.height)), height), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (width, height), RGB["near_black"])
    x = width - fitted.width
    if x < 0:
        return _cover(art, width, height)
    canvas.paste(fitted, (x, 0))
    if x <= 0:
        return canvas

    # Sample the left edge of the artwork and stretch/grain-fill the gap.
    edge = np.asarray(fitted.crop((0, 0, min(12, fitted.width), height)), dtype=np.float32)
    col = edge.mean(axis=1)
    fill = np.repeat(col[:, None, :], x, axis=1)
    # Drift toward indigo on the far left so the banner has a readable field.
    indigo = np.array(RGB["indigo"], dtype=np.float32)
    ramp = np.linspace(0.55, 0.0, x, dtype=np.float32)[None, :, None]
    fill = fill * (1.0 - ramp) + indigo * ramp
    rng = np.random.default_rng(21)
    grain = rng.normal(0.0, 22.0, fill.shape).astype(np.float32)
    fill = np.clip(fill + grain, 0, 255).astype(np.uint8)
    canvas.paste(Image.fromarray(fill, mode="RGB"), (0, 0))
    return canvas


def make_glow(width: int, height: int, **_kwargs) -> Image.Image:
    art = load_reference()
    if width >= height:
        return _extend_horizontal(art, width, height)
    return _cover(art, width, height)


def make_panel_background(width: int, height: int) -> Image.Image:
    art = load_reference()
    # Cover the panel with the portrait artwork so the S-curve stays visible.
    bg = _cover(art, width, height)
    arr = np.asarray(bg).astype(np.float32)
    # Subtle dark scrim on the left so controls stay readable; keep the rim bright.
    xs = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :, None]
    scrim = np.clip(0.42 - xs * 0.28, 0.08, 0.42)
    black = np.array(RGB["near_black"], dtype=np.float32)
    arr = arr * (1.0 - scrim) + black * scrim
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def make_status_strip(width: int, height: int) -> Image.Image:
    art = load_reference()
    # Horizontal slice across the glowing rim, scaled to the status bar.
    y0 = int(art.height * 0.16)
    band = art.crop((0, y0, art.width, min(art.height, y0 + max(24, art.height // 8))))
    return band.resize((width, height), Image.Resampling.LANCZOS)


def make_banner(width: int = 1280, height: int = 420) -> Image.Image:
    art = load_reference()
    # Rotate the tall reference so the S-curve flows across the wide banner.
    rotated = art.transpose(Image.Transpose.ROTATE_270)
    img = _cover(rotated, width, height)
    # Soft left scrim so the wordmark stays readable without a hard box.
    arr = np.asarray(img).astype(np.float32)
    xs = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :, None]
    scrim = np.clip(0.38 - xs * 0.42, 0.0, 0.38)
    black = np.array(RGB["near_black"], dtype=np.float32)
    arr = arr * (1.0 - scrim) + black * scrim
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(img)
    title = _font(92, bold=True)
    sub = _font(28)
    draw.text((74, 132), "Freefall", font=title, fill=RGB["near_black"])
    draw.text((70, 128), "Freefall", font=title, fill=RGB["glow_hot"])
    draw.text((74, 236), "Local computer-use agent  ·  $0  ·  no accounts", font=sub, fill=RGB["text"])
    return img


def make_icon(size: int = 256) -> Image.Image:
    art = load_reference()
    # Crop the brightest curve region.
    crop = art.crop((int(art.width * 0.28), int(art.height * 0.08), int(art.width * 0.98), int(art.height * 0.42)))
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
