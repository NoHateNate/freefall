"""Draw the Freefall overlay onto a screenshot. Used by the live UI, tests, and demos."""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from freefall.actions import Action, ActionType, POINTER_ACTIONS
from freefall.theme import RGB
from freefall.visuals import make_status_strip


GLOW = RGB["glow"] + (255,)
GLOW_HOT = RGB["glow_hot"] + (255,)
ORANGE = RGB["orange"] + (255,)
WHITE = RGB["text"] + (255,)
RING = RGB["orange"] + (110,)
LABEL_BG = RGB["near_black"] + (230,)


def _font(size: int) -> ImageFont.ImageFont:
    for path in (
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_overlay(
    screenshot: Image.Image,
    action: Action | None,
    status: str,
    mode: str = "live",
    step: int = 0,
    step_limit: int = 25,
) -> Image.Image:
    base = screenshot.convert("RGBA")
    w, h = base.size
    bar_h = max(64, h // 16)
    strip = make_status_strip(w, bar_h).convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    layer.paste(strip, (0, 0))
    draw = ImageDraw.Draw(layer)
    title_font = _font(max(18, bar_h // 3))
    small = _font(max(15, bar_h // 4))
    mode_label = {"dry_run": "DRY RUN", "guide": "GUIDE", "live": "LIVE"}.get(mode, mode.upper())
    header = f"Freefall  ·  {mode_label}  ·  step {step}/{step_limit}"
    draw.text((18, 8), header, font=title_font, fill=GLOW_HOT)
    draw.text((18, bar_h // 2 + 4), status[:140], font=small, fill=WHITE)

    if action and action.x is not None and action.y is not None and (
        action.type in POINTER_ACTIONS or action.type == ActionType.CLICK
    ):
        _draw_target(draw, action.x, action.y, action.guide_text(), w, h, small)
    elif action and action.type in {ActionType.TYPE, ActionType.KEY, ActionType.WAIT, ActionType.DONE}:
        _draw_banner(draw, action.guide_text(), w, h, small)

    return Image.alpha_composite(base, layer).convert("RGB")


def _draw_target(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    label: str,
    w: int,
    h: int,
    font: ImageFont.ImageFont,
) -> None:
    r = 28
    draw.ellipse((x - r - 12, y - r - 12, x + r + 12, y + r + 12), outline=RING, width=10)
    draw.ellipse((x - r, y - r, x + r, y + r), outline=GLOW, width=4)
    draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=GLOW_HOT)
    draw.line((x - r - 16, y, x + r + 16, y), fill=ORANGE, width=2)
    draw.line((x, y - r - 16, x, y + r + 16), fill=ORANGE, width=2)
    text = label[:80] if label else f"({x}, {y})"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = min(w - 24, max(120, bbox[2] - bbox[0] + 20))
    th = max(28, bbox[3] - bbox[1] + 12)
    tx = x + r + 18
    ty = y + r + 12
    if tx + tw > w - 12:
        tx = max(12, x - r - 18 - tw)
    if ty + th > h - 12:
        ty = max(72, y - r - 12 - th)
    draw.rounded_rectangle((tx, ty, tx + tw, ty + th), radius=8, fill=LABEL_BG, outline=GLOW)
    draw.text((tx + 10, ty + 6), text, font=font, fill=WHITE)


def _draw_banner(
    draw: ImageDraw.ImageDraw,
    text: str,
    w: int,
    h: int,
    font: ImageFont.ImageFont,
) -> None:
    msg = text[:100]
    box_w = min(w - 40, max(240, 9 * len(msg)))
    x0 = (w - box_w) // 2
    y0 = h // 2 - 20
    draw.rounded_rectangle((x0, y0, x0 + box_w, y0 + 40), radius=10, fill=LABEL_BG, outline=GLOW)
    draw.text((x0 + 12, y0 + 10), msg, font=font, fill=WHITE)
