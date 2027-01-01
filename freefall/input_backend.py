"""Mouse and keyboard backends. Tests use RecordingInput; dry-run never touches devices."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Protocol


class InputBackend(Protocol):
    def position(self) -> tuple[int, int]:
        ...

    def move(self, x: int, y: int) -> None:
        ...

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> None:
        ...

    def type_text(self, text: str) -> None:
        ...

    def press_keys(self, keys: list[str]) -> None:
        ...

    def scroll(self, x: int | None, y: int | None, dx: int, dy: int) -> None:
        ...


@dataclass
class InputEvent:
    kind: str
    payload: dict = field(default_factory=dict)


class RecordingInput:
    """In-memory backend for tests and dry-run accounting."""

    def __init__(self, start: tuple[int, int] = (0, 0)) -> None:
        self._pos = start
        self.events: list[InputEvent] = []

    def position(self) -> tuple[int, int]:
        return self._pos

    def move(self, x: int, y: int) -> None:
        self._pos = (int(x), int(y))
        self.events.append(InputEvent("move", {"x": int(x), "y": int(y)}))

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> None:
        self.move(x, y)
        self.events.append(
            InputEvent("click", {"x": int(x), "y": int(y), "button": button, "clicks": clicks})
        )

    def type_text(self, text: str) -> None:
        self.events.append(InputEvent("type", {"text": text}))

    def press_keys(self, keys: list[str]) -> None:
        self.events.append(InputEvent("key", {"keys": list(keys)}))

    def scroll(self, x: int | None, y: int | None, dx: int, dy: int) -> None:
        if x is not None and y is not None:
            self.move(x, y)
        self.events.append(InputEvent("scroll", {"x": x, "y": y, "dx": dx, "dy": dy}))

    def kinds(self) -> list[str]:
        return [e.kind for e in self.events]


class NullInput(RecordingInput):
    """Dry-run backend: records intent, never talks to the OS."""

    pass


class PynputInput:
    """Real mouse/keyboard control via pynput."""

    def __init__(self) -> None:
        from pynput.keyboard import Controller as KeyController
        from pynput.keyboard import Key
        from pynput.mouse import Button
        from pynput.mouse import Controller as MouseController

        self._mouse = MouseController()
        self._keyboard = KeyController()
        self._Button = Button
        self._Key = Key
        self._special = {
            "ctrl": Key.ctrl,
            "alt": Key.alt,
            "shift": Key.shift,
            "win": Key.cmd,
            "enter": Key.enter,
            "escape": Key.esc,
            "tab": Key.tab,
            "space": Key.space,
            "backspace": Key.backspace,
            "delete": Key.delete,
            "up": Key.up,
            "down": Key.down,
            "left": Key.left,
            "right": Key.right,
            "home": Key.home,
            "end": Key.end,
            "pageup": Key.page_up,
            "pagedown": Key.page_down,
            "f1": Key.f1,
            "f2": Key.f2,
            "f3": Key.f3,
            "f4": Key.f4,
            "f5": Key.f5,
            "f6": Key.f6,
            "f7": Key.f7,
            "f8": Key.f8,
            "f9": Key.f9,
            "f10": Key.f10,
            "f11": Key.f11,
            "f12": Key.f12,
        }

    def position(self) -> tuple[int, int]:
        x, y = self._mouse.position
        return int(x), int(y)

    def move(self, x: int, y: int) -> None:
        self._mouse.position = (int(x), int(y))

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> None:
        self.move(x, y)
        time.sleep(0.03)
        btn = {
            "left": self._Button.left,
            "right": self._Button.right,
            "middle": self._Button.middle,
        }.get(button, self._Button.left)
        self._mouse.click(btn, clicks)

    def type_text(self, text: str) -> None:
        self._keyboard.type(text)

    def press_keys(self, keys: list[str]) -> None:
        resolved = [self._resolve(k) for k in keys]
        if not resolved:
            return
        if len(resolved) == 1:
            self._keyboard.press(resolved[0])
            self._keyboard.release(resolved[0])
            return
        for key in resolved:
            self._keyboard.press(key)
        for key in reversed(resolved):
            self._keyboard.release(key)

    def scroll(self, x: int | None, y: int | None, dx: int, dy: int) -> None:
        if x is not None and y is not None:
            self.move(x, y)
        self._mouse.scroll(int(dx), int(dy))

    def _resolve(self, name: str):
        key = name.lower()
        if key in self._special:
            return self._special[key]
        if len(name) == 1:
            return name
        return name
