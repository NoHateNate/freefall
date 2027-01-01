"""Screen capture. mss on a real desktop; injectable for tests."""

from __future__ import annotations

from typing import Protocol

from PIL import Image


class ScreenshotProvider(Protocol):
    def grab(self) -> Image.Image:
        ...

    def size(self) -> tuple[int, int]:
        ...


class StaticScreenshot:
    def __init__(self, image: Image.Image) -> None:
        self.image = image.convert("RGB")

    def grab(self) -> Image.Image:
        return self.image.copy()

    def size(self) -> tuple[int, int]:
        return self.image.size


class MssScreenshot:
    def __init__(self, monitor: int = 1) -> None:
        self.monitor = monitor

    def grab(self) -> Image.Image:
        try:
            import mss

            with mss.mss() as sct:
                mon = sct.monitors[self.monitor]
                raw = sct.grab(mon)
                return Image.frombytes("RGB", raw.size, raw.rgb)
        except Exception:
            return _fallback_grab()

    def size(self) -> tuple[int, int]:
        import mss

        try:
            with mss.mss() as sct:
                mon = sct.monitors[self.monitor]
                return int(mon["width"]), int(mon["height"])
        except Exception:
            img = _fallback_grab()
            return img.size


def _fallback_grab() -> Image.Image:
    """Pillow ImageGrab, then a scrot/import dump if mss cannot read the display."""
    try:
        from PIL import ImageGrab

        grabbed = ImageGrab.grab()
        if grabbed is not None:
            return grabbed.convert("RGB")
    except Exception:
        pass
    import subprocess
    import tempfile
    from pathlib import Path

    tmp = Path(tempfile.mkstemp(suffix=".png")[1])
    try:
        for cmd in (["scrot", str(tmp)], ["import", "-window", "root", str(tmp)]):
            try:
                subprocess.run(cmd, check=True, capture_output=True)
                return Image.open(tmp).convert("RGB")
            except Exception:
                continue
        raise RuntimeError("Could not capture the screen")
    finally:
        tmp.unlink(missing_ok=True)


def downscale(image: Image.Image, max_width: int) -> Image.Image:
    if image.width <= max_width:
        return image
    ratio = max_width / float(image.width)
    height = max(1, int(round(image.height * ratio)))
    return image.resize((max_width, height), Image.Resampling.LANCZOS)


def map_point_to_screen(
    x: int,
    y: int,
    shot_size: tuple[int, int],
    screen_size: tuple[int, int],
) -> tuple[int, int]:
    sw, sh = shot_size
    rw, rh = screen_size
    if sw <= 0 or sh <= 0:
        return x, y
    sx = int(round(x * (rw / sw)))
    sy = int(round(y * (rh / sh)))
    return max(0, min(sx, rw - 1)), max(0, min(sy, rh - 1))
