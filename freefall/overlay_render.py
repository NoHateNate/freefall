"""Draw the Freefall overlay onto a screenshot. Used by the live UI, tests, and demos."""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from freefall.actions import Action, ActionType, POINTER_ACTIONS


CYAN = (56, 220, 255, 255)
AMBER = (255, 184, 72, 255)
WHITE = (245, 248, 252, 255)
BAR = (10, 16, 28, 220)
RING = (56, 220, 255, 90)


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
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    w, h = base.size

    bar_h = max(64, h // 16)
    draw.rectangle((0, 0, w, bar_h), fill=BAR)
    title_font = _font(max(18, bar_h // 3))
    small = _font(max(15, bar_h // 4))
    mode_label = {"dry_run": "DRY RUN", "guide": "GUIDE", "live": "LIVE"}.get(mode, mode.upper())
    header = f"Freefall  ·  {mode_label}  ·  step {step}/{step_limit}"
    draw.text((18, 8), header, font=title_font, fill=CYAN)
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
    draw.ellipse((x - r - 10, y - r - 10, x + r + 10, y + r + 10), outline=RING, width=8)
    draw.ellipse((x - r, y - r, x + r, y + r), outline=CYAN, width=4)
    draw.line((x - r - 16, y, x + r + 16, y), fill=CYAN, width=2)
    draw.line((x, y - r - 16, x, y + r + 16), fill=CYAN, width=2)
    text = label[:80] if label else f"({x}, {y})"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = min(w - 24, max(120, bbox[2] - bbox[0] + 20))
    th = max(28, bbox[3] - bbox[1] + 12)
    # Keep the label off the target so the circle stays readable.
    tx = x + r + 18
    ty = y + r + 12
    if tx + tw > w - 12:
        tx = max(12, x - r - 18 - tw)
    if ty + th > h - 12:
        ty = max(72, y - r - 12 - th)
    draw.rounded_rectangle((tx, ty, tx + tw, ty + th), radius=8, fill=(10, 16, 28, 230), outline=CYAN)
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
    draw.rounded_rectangle((x0, y0, x0 + box_w, y0 + 40), radius=10, fill=(10, 16, 28, 230), outline=AMBER)
    draw.text((x0 + 12, y0 + 10), msg, font=font, fill=WHITE)
