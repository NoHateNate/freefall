"""Deterministic model for tests, dry-run demos, and CI."""

from __future__ import annotations

import json
from typing import Callable

from PIL import Image


class MockVisionModel:
    name = "mock"
    coord_space = "pixels"

    def __init__(
        self,
        script: list[dict | str] | None = None,
        handler: Callable[[str, Image.Image, list[str]], dict | str] | None = None,
    ) -> None:
        self.script = list(script or [])
        self.handler = handler
        self.calls: list[dict] = []
        self._index = 0

    def available(self) -> tuple[bool, str]:
        return True, "mock model ready"

    def decide(
        self,
        task: str,
        screenshot: Image.Image,
        history: list[str],
        guide_mode: bool = False,
    ) -> str:
        self.calls.append(
            {
                "task": task,
                "size": screenshot.size,
                "history": list(history),
                "guide_mode": guide_mode,
            }
        )
        if self.handler:
            result = self.handler(task, screenshot, history)
        elif self._index < len(self.script):
            result = self.script[self._index]
            self._index += 1
        else:
            result = {"action": "done", "reason": "script finished"}
        if isinstance(result, str):
            return result
        return json.dumps(result)
