"""Action types the agent can take on the desktop."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ActionType(str, Enum):
    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    RIGHT_CLICK = "right_click"
    TYPE = "type"
    KEY = "key"
    SCROLL = "scroll"
    WAIT = "wait"
    DONE = "done"
    MOVE = "move"


POINTER_ACTIONS = {
    ActionType.CLICK,
    ActionType.DOUBLE_CLICK,
    ActionType.RIGHT_CLICK,
    ActionType.MOVE,
    ActionType.SCROLL,
}


@dataclass
class Action:
    type: ActionType
    x: int | None = None
    y: int | None = None
    text: str | None = None
    keys: list[str] = field(default_factory=list)
    dx: int = 0
    dy: int = 0
    seconds: float = 0.4
    reason: str = ""
    instruction: str = ""
    risk: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def summary(self) -> str:
        if self.type in POINTER_ACTIONS and self.x is not None and self.y is not None:
            extra = ""
            if self.type == ActionType.SCROLL:
                extra = f" dy={self.dy}"
            return f"{self.type.value} ({self.x}, {self.y}){extra}"
        if self.type == ActionType.TYPE:
            preview = (self.text or "")[:40]
            return f'type "{preview}"'
        if self.type == ActionType.KEY:
            return "key " + "+".join(self.keys)
        if self.type == ActionType.WAIT:
            return f"wait {self.seconds:.1f}s"
        if self.type == ActionType.DONE:
            return "done" + (f": {self.reason}" if self.reason else "")
        return self.type.value

    def guide_text(self) -> str:
        if self.instruction:
            return self.instruction
        if self.reason:
            return self.reason
        if self.type == ActionType.CLICK:
            return f"Click at ({self.x}, {self.y})."
        if self.type == ActionType.DOUBLE_CLICK:
            return f"Double-click at ({self.x}, {self.y})."
        if self.type == ActionType.RIGHT_CLICK:
            return f"Right-click at ({self.x}, {self.y})."
        if self.type == ActionType.TYPE:
            return f'Type: {self.text}'
        if self.type == ActionType.KEY:
            return "Press " + "+".join(self.keys)
        if self.type == ActionType.SCROLL:
            direction = "up" if self.dy > 0 else "down"
            return f"Scroll {direction}."
        if self.type == ActionType.WAIT:
            return "Wait a moment."
        if self.type == ActionType.DONE:
            return self.reason or "The task looks finished."
        return self.summary()
