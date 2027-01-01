"""Parse model output into a single Action.

Local vision models are messy: they wrap JSON in markdown, add prose, or emit
click(x, y) lines. This parser accepts those shapes and normalizes coordinates.
"""

from __future__ import annotations

import json
import re
from typing import Any

from freefall.actions import Action, ActionType


class ParseError(ValueError):
    pass


ACTION_ALIASES = {
    "click": ActionType.CLICK,
    "left_click": ActionType.CLICK,
    "left-click": ActionType.CLICK,
    "tap": ActionType.CLICK,
    "double_click": ActionType.DOUBLE_CLICK,
    "double-click": ActionType.DOUBLE_CLICK,
    "doubleclick": ActionType.DOUBLE_CLICK,
    "right_click": ActionType.RIGHT_CLICK,
    "right-click": ActionType.RIGHT_CLICK,
    "rightclick": ActionType.RIGHT_CLICK,
    "type": ActionType.TYPE,
    "write": ActionType.TYPE,
    "input": ActionType.TYPE,
    "key": ActionType.KEY,
    "press": ActionType.KEY,
    "hotkey": ActionType.KEY,
    "keys": ActionType.KEY,
    "scroll": ActionType.SCROLL,
    "wait": ActionType.WAIT,
    "sleep": ActionType.WAIT,
    "done": ActionType.DONE,
    "finish": ActionType.DONE,
    "stop": ActionType.DONE,
    "complete": ActionType.DONE,
    "move": ActionType.MOVE,
    "hover": ActionType.MOVE,
}

KEY_ALIASES = {
    "control": "ctrl",
    "ctl": "ctrl",
    "cmd": "win",
    "command": "win",
    "meta": "win",
    "windows": "win",
    "option": "alt",
    "return": "enter",
    "esc": "escape",
    "del": "delete",
    " ": "space",
}

_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)
_JSON_OBJECT = re.compile(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", re.DOTALL)
_LINE_CLICK = re.compile(
    r"\b(click|double[_-]?click|right[_-]?click|move|hover)\b[^0-9\-]*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_LINE_TYPE = re.compile(r"""\b(?:type|write)\b\s*[:\-]?\s*["'](.+?)["']""", re.IGNORECASE)
_LINE_KEY = re.compile(r"\b(?:press|hotkey|key)\b\s*[:\-]?\s*([a-z0-9_+\- ]+)", re.IGNORECASE)
_LINE_SCROLL = re.compile(r"\bscroll\b(?:\s+(up|down))?(?:\s+(-?\d+))?", re.IGNORECASE)
_LINE_DONE = re.compile(r"\b(done|finished|complete|task complete)\b", re.IGNORECASE)


def parse_action(
    text: str,
    screen_width: int,
    screen_height: int,
    coord_space: str = "auto",
) -> Action:
    if text is None:
        raise ParseError("empty model output")
    raw_text = str(text).strip()
    if not raw_text:
        raise ParseError("empty model output")

    payload = _extract_json(raw_text)
    if payload is not None:
        return action_from_dict(payload, screen_width, screen_height, coord_space)

    line_action = _parse_line_command(raw_text, screen_width, screen_height, coord_space)
    if line_action is not None:
        return line_action

    raise ParseError(f"could not parse action from model output: {raw_text[:240]}")


def action_from_dict(
    data: dict[str, Any],
    screen_width: int,
    screen_height: int,
    coord_space: str = "auto",
) -> Action:
    if not isinstance(data, dict):
        raise ParseError("action payload must be an object")

    # Some models wrap the action: {"action": {"type": "click", ...}}
    if isinstance(data.get("action"), dict):
        nested = dict(data["action"])
        nested.setdefault("reason", data.get("reason", ""))
        data = nested

    name = data.get("action") or data.get("type") or data.get("name") or data.get("command")
    if isinstance(name, dict):
        name = name.get("type") or name.get("action")
    if not name:
        raise ParseError("action is missing a type")
    action_type = ACTION_ALIASES.get(str(name).strip().lower())
    if action_type is None:
        raise ParseError(f"unknown action type: {name}")

    x, y = _extract_xy(data)
    if x is not None and y is not None:
        x, y = normalize_coords(x, y, screen_width, screen_height, coord_space)

    keys = _extract_keys(data)
    text = data.get("text") or data.get("value") or data.get("content")
    if text is not None:
        text = str(text)

    dy = data.get("dy", data.get("scroll", data.get("amount", 0))) or 0
    dx = data.get("dx", 0) or 0
    direction = str(data.get("direction") or "").lower()
    if action_type == ActionType.SCROLL and not dy:
        if direction == "up":
            dy = 3
        elif direction == "down":
            dy = -3
        else:
            dy = -3

    seconds = data.get("seconds", data.get("duration", data.get("wait", 0.4)))
    try:
        seconds = float(seconds)
    except (TypeError, ValueError):
        seconds = 0.4
    seconds = max(0.0, min(seconds, 15.0))

    reason = str(data.get("reason") or data.get("thought") or data.get("why") or "")
    instruction = str(data.get("instruction") or data.get("guide") or "")
    risk = data.get("risk")
    if risk is not None:
        risk = str(risk)

    if action_type in {ActionType.CLICK, ActionType.DOUBLE_CLICK, ActionType.RIGHT_CLICK, ActionType.MOVE}:
        if x is None or y is None:
            raise ParseError(f"{action_type.value} requires x and y")

    if action_type == ActionType.TYPE and not text:
        raise ParseError("type requires text")

    if action_type == ActionType.KEY and not keys:
        raise ParseError("key requires keys")

    return Action(
        type=action_type,
        x=x,
        y=y,
        text=text,
        keys=keys,
        dx=int(dx),
        dy=int(dy),
        seconds=seconds,
        reason=reason,
        instruction=instruction,
        risk=risk,
        raw=data,
    )


def normalize_coords(
    x: float,
    y: float,
    width: int,
    height: int,
    coord_space: str = "auto",
) -> tuple[int, int]:
    space = (coord_space or "auto").lower()
    fx, fy = float(x), float(y)

    if space == "norm1":
        return _clamp(int(round(fx * (width - 1))), int(round(fy * (height - 1))), width, height)
    if space == "norm1000":
        return _clamp(
            int(round(fx / 1000.0 * (width - 1))),
            int(round(fy / 1000.0 * (height - 1))),
            width,
            height,
        )
    if space == "pixels":
        return _clamp(int(round(fx)), int(round(fy)), width, height)

    # auto: fractional 0-1, then 0-1000 if outside the image, else pixels.
    if 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0 and (fx != int(fx) or fy != int(fy)):
        return _clamp(int(round(fx * (width - 1))), int(round(fy * (height - 1))), width, height)
    if (fx > width or fy > height) and 0.0 <= fx <= 1000.0 and 0.0 <= fy <= 1000.0:
        return _clamp(
            int(round(fx / 1000.0 * (width - 1))),
            int(round(fy / 1000.0 * (height - 1))),
            width,
            height,
        )
    return _clamp(int(round(fx)), int(round(fy)), width, height)


def _clamp(x: int, y: int, width: int, height: int) -> tuple[int, int]:
    max_x = max(0, width - 1)
    max_y = max(0, height - 1)
    return max(0, min(x, max_x)), max(0, min(y, max_y))


def _extract_json(text: str) -> dict[str, Any] | None:
    fence = _JSON_FENCE.search(text)
    candidates: list[str] = []
    if fence:
        candidates.append(fence.group(1))
    candidates.extend(m.group(0) for m in _JSON_OBJECT.finditer(text))
    # Also try the whole string.
    candidates.append(text)
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            # Trailing commas are common.
            cleaned = re.sub(r",\s*([}\]])", r"\1", candidate)
            try:
                data = json.loads(cleaned)
            except json.JSONDecodeError:
                continue
        if isinstance(data, dict):
            return data
        if isinstance(data, list) and data and isinstance(data[0], dict):
            return data[0]
    return None


def _extract_xy(data: dict[str, Any]) -> tuple[float | None, float | None]:
    if "x" in data and "y" in data:
        return _as_float(data["x"]), _as_float(data["y"])
    for key in ("coordinate", "coordinates", "point", "position", "xy"):
        value = data.get(key)
        if isinstance(value, (list, tuple)) and len(value) >= 2:
            return _as_float(value[0]), _as_float(value[1])
        if isinstance(value, dict) and "x" in value and "y" in value:
            return _as_float(value["x"]), _as_float(value["y"])
    box = data.get("bbox") or data.get("bbox_2d") or data.get("box")
    if isinstance(box, (list, tuple)) and len(box) >= 4:
        x1, y1, x2, y2 = (_as_float(v) for v in box[:4])
        if None not in (x1, y1, x2, y2):
            return (x1 + x2) / 2.0, (y1 + y2) / 2.0
    args = data.get("arguments")
    if isinstance(args, dict):
        return _extract_xy(args)
    return None, None


def _extract_keys(data: dict[str, Any]) -> list[str]:
    raw = data.get("keys") or data.get("key") or data.get("hotkey") or data.get("shortcut")
    if raw is None:
        return []
    if isinstance(raw, str):
        parts = re.split(r"[+\s]+", raw.strip())
    elif isinstance(raw, (list, tuple)):
        parts = [str(p) for p in raw]
    else:
        parts = [str(raw)]
    keys = []
    for part in parts:
        token = part.strip().lower()
        if not token:
            continue
        keys.append(KEY_ALIASES.get(token, token))
    return keys


def _as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_line_command(
    text: str,
    width: int,
    height: int,
    coord_space: str,
) -> Action | None:
    click = _LINE_CLICK.search(text)
    if click:
        kind = ACTION_ALIASES[click.group(1).lower().replace("-", "_")]
        x, y = normalize_coords(float(click.group(2)), float(click.group(3)), width, height, coord_space)
        return Action(type=kind, x=x, y=y, reason=text.strip()[:160])

    typed = _LINE_TYPE.search(text)
    if typed:
        return Action(type=ActionType.TYPE, text=typed.group(1), reason=text.strip()[:160])

    if _LINE_DONE.search(text) and "click" not in text.lower():
        return Action(type=ActionType.DONE, reason=text.strip()[:160])

    scroll = _LINE_SCROLL.search(text)
    if scroll:
        direction = (scroll.group(1) or "down").lower()
        amount = int(scroll.group(2) or 3)
        dy = amount if direction == "up" else -abs(amount)
        return Action(type=ActionType.SCROLL, dy=dy, reason=text.strip()[:160])

    key = _LINE_KEY.search(text)
    if key:
        keys = _extract_keys({"keys": key.group(1)})
        if keys:
            return Action(type=ActionType.KEY, keys=keys, reason=text.strip()[:160])
    return None
