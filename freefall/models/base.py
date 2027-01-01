"""Vision-model interface. Add a backend by implementing VisionModel."""

from __future__ import annotations

from typing import Protocol

from PIL import Image


class ModelError(RuntimeError):
    pass


class VisionModel(Protocol):
    name: str
    coord_space: str

    def decide(
        self,
        task: str,
        screenshot: Image.Image,
        history: list[str],
        guide_mode: bool = False,
    ) -> str:
        """Return raw model text describing the next action."""
        ...

    def available(self) -> tuple[bool, str]:
        """Return (ok, human-readable status)."""
        ...


SYSTEM_PROMPT = """You are Freefall, a local desktop helper. You look at a screenshot and choose ONE next action.
Reply with a single JSON object and nothing else. No markdown.

Schema:
{"action":"click|double_click|right_click|type|key|scroll|wait|done",
 "x": <int>, "y": <int>,
 "text": "<text to type>",
 "keys": ["ctrl","s"],
 "dy": <int, negative scrolls down>,
 "seconds": <number>,
 "reason": "<short why>",
 "instruction": "<what a person should do, for guide mode>",
 "risk": "<optional: delete|send|purchase|password|system>"}

Rules:
- Coordinates are pixels of THIS screenshot, origin top-left. The user prompt states width and height.
- Click the center of the target control.
- Use done when the task is finished or cannot proceed.
- If the next step would delete, send a message, buy something, type a password, or change system settings, still propose it but set "risk".
- Never invent off-screen coordinates.
"""


def build_user_prompt(
    task: str,
    width: int,
    height: int,
    history: list[str],
    guide_mode: bool,
) -> str:
    hist = "\n".join(f"- {h}" for h in history[-8:]) or "- (none yet)"
    mode = (
        "GUIDE MODE: do not assume you will act. Name the control a person should use."
        if guide_mode
        else "ACT MODE: choose the next physical action."
    )
    return (
        f"Task: {task}\n"
        f"Screenshot size: {width}x{height} pixels.\n"
        f"{mode}\n"
        f"Previous steps:\n{hist}\n"
        "Return the next action JSON."
    )


def build_model(backend: str, **kwargs) -> VisionModel:
    backend = (backend or "ollama").lower()
    if backend == "ollama":
        from freefall.models.ollama import OllamaVisionModel

        return OllamaVisionModel(**kwargs)
    if backend == "mock":
        from freefall.models.mock import MockVisionModel

        return MockVisionModel(**kwargs)
    raise ModelError(f"unknown model backend: {backend}")
