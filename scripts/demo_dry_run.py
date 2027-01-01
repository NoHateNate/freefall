"""Record a dry-run overlay demo against a real screenshot."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from freefall.capture import MssScreenshot, StaticScreenshot
from freefall.executor import ExecMode, Executor
from freefall.input_backend import NullInput
from freefall.loop import AgentLoop
from freefall.models.mock import MockVisionModel
from freefall.overlay_render import render_overlay
from freefall.safety import AutoConfirm, SafetyGate


def _font(size: int):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def paint_demo_desktop(base: Image.Image) -> tuple[Image.Image, dict[str, tuple[int, int]]]:
    """Draw a small notes window onto a real desktop capture so targets are obvious."""
    img = base.convert("RGB").copy()
    draw = ImageDraw.Draw(img)
    w, h = img.size
    win_w, win_h = 520, 340
    x0 = max(40, (w - win_w) // 2)
    y0 = max(80, (h - win_h) // 2)
    draw.rounded_rectangle((x0, y0, x0 + win_w, y0 + win_h), radius=12, fill=(248, 249, 252), outline=(40, 50, 70), width=2)
    draw.rectangle((x0, y0, x0 + win_w, y0 + 40), fill=(32, 44, 68))
    draw.text((x0 + 16, y0 + 10), "Notes", font=_font(18), fill=(240, 244, 250))

    field = (x0 + 24, y0 + 70, x0 + win_w - 24, y0 + 120)
    draw.rounded_rectangle(field, radius=6, fill=(255, 255, 255), outline=(120, 140, 170), width=2)
    draw.text((field[0] + 10, field[1] + 14), "Title", font=_font(16), fill=(140, 150, 165))

    save = (x0 + win_w - 140, y0 + win_h - 64, x0 + win_w - 28, y0 + win_h - 24)
    draw.rounded_rectangle(save, radius=6, fill=(36, 160, 210))
    draw.text((save[0] + 28, save[1] + 10), "Save", font=_font(16), fill=(255, 255, 255))

    targets = {
        "title": ((field[0] + field[2]) // 2, (field[1] + field[3]) // 2),
        "save": ((save[0] + save[2]) // 2, (save[1] + save[3]) // 2),
    }
    return img, targets


def _shrink(image: Image.Image, max_width: int) -> Image.Image:
    if image.width <= max_width:
        return image
    ratio = max_width / float(image.width)
    height = max(1, int(round(image.height * ratio)))
    return image.resize((max_width, height), Image.Resampling.LANCZOS)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshot", default="", help="Optional PNG to use instead of capturing")
    parser.add_argument("--outdir", default="assets")
    args = parser.parse_args()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    if args.screenshot:
        desktop = Image.open(args.screenshot).convert("RGB")
    else:
        desktop = MssScreenshot().grab()
    scene, targets = paint_demo_desktop(desktop)

    tx, ty = targets["title"]
    sx, sy = targets["save"]
    script = [
        {"action": "click", "x": tx, "y": ty, "reason": "Click the Title field", "instruction": "Click the Title field"},
        {"action": "type", "text": "Buy milk", "reason": "Type the note title", "instruction": "Type Buy milk"},
        {"action": "click", "x": sx, "y": sy, "reason": "Click Save", "instruction": "Click Save"},
        {"action": "done", "reason": "Note is ready to save"},
    ]

    frames: list[Image.Image] = []

    def on_overlay(overlay, action, status):
        frames.append(overlay.copy())

    safety = SafetyGate(confirmer=AutoConfirm(), step_limit=8)
    loop = AgentLoop(
        model=MockVisionModel(script=script),
        screenshots=StaticScreenshot(scene),
        executor=Executor(NullInput(), safety=safety),
        safety=safety,
        mode=ExecMode.DRY_RUN,
        screenshot_max_width=scene.width,
        on_overlay=on_overlay,
    )
    result = loop.run("Write a note titled Buy milk and save it")
    print(f"status={result.status.value} steps={len(result.steps)}")
    if not frames:
        raise SystemExit("no overlay frames produced")

    gif_path = outdir / "dry-run-overlay.gif"
    png_path = outdir / "dry-run-overlay.jpg"
    preview = [_shrink(f, 1280) for f in frames]
    preview[0].save(png_path, quality=86, optimize=True)
    preview[0].save(
        gif_path,
        save_all=True,
        append_images=preview[1:] + [preview[-1]],
        duration=900,
        loop=0,
        optimize=True,
    )
    # Also keep a guide-mode still.
    guide = render_overlay(
        scene,
        result.steps[0].action,
        status=result.steps[0].action.guide_text() if result.steps[0].action else "Guide",
        mode="guide",
        step=1,
        step_limit=8,
    )
    _shrink(guide, 1280).save(outdir / "guide-overlay.jpg", quality=86, optimize=True)
    print(f"wrote {png_path}")
    print(f"wrote {gif_path}")
    return 0 if result.status.value == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())
