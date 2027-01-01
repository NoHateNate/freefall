"""Execute parsed actions against an input backend, or skip devices in dry-run/guide."""

from __future__ import annotations

import time
from enum import Enum

from freefall.actions import Action, ActionType
from freefall.input_backend import InputBackend
from freefall.safety import SafetyGate


class ExecMode(str, Enum):
    LIVE = "live"
    DRY_RUN = "dry_run"
    GUIDE = "guide"


class ExecuteResult(str, Enum):
    OK = "ok"
    SKIPPED = "skipped"
    HALTED = "halted"
    PAUSED = "paused"
    DONE = "done"


class Executor:
    def __init__(
        self,
        backend: InputBackend,
        safety: SafetyGate | None = None,
        sleeper=time.sleep,
    ) -> None:
        self.backend = backend
        self.safety = safety
        self.sleeper = sleeper

    def execute(self, action: Action, mode: ExecMode = ExecMode.LIVE) -> ExecuteResult:
        if self.safety:
            if self.safety.halted:
                return ExecuteResult.HALTED
            if self.safety.paused:
                return ExecuteResult.PAUSED

        if action.type == ActionType.DONE:
            return ExecuteResult.DONE

        if mode in {ExecMode.DRY_RUN, ExecMode.GUIDE}:
            return ExecuteResult.SKIPPED

        if action.type == ActionType.WAIT:
            self._wait(action.seconds)
            return self._status_after()

        if action.type in {ActionType.CLICK, ActionType.DOUBLE_CLICK, ActionType.RIGHT_CLICK, ActionType.MOVE}:
            if action.x is None or action.y is None:
                raise ValueError(f"{action.type.value} missing coordinates")
            self._prepare_mouse(action.x, action.y)
            if action.type == ActionType.MOVE:
                self.backend.move(action.x, action.y)
            elif action.type == ActionType.CLICK:
                self.backend.click(action.x, action.y, button="left", clicks=1)
            elif action.type == ActionType.DOUBLE_CLICK:
                self.backend.click(action.x, action.y, button="left", clicks=2)
            elif action.type == ActionType.RIGHT_CLICK:
                self.backend.click(action.x, action.y, button="right", clicks=1)
            self._prepare_mouse(action.x, action.y)
            return self._status_after()

        if action.type == ActionType.TYPE:
            self.backend.type_text(action.text or "")
            return self._status_after()

        if action.type == ActionType.KEY:
            self.backend.press_keys(action.keys)
            return self._status_after()

        if action.type == ActionType.SCROLL:
            self._prepare_mouse(action.x or 0, action.y or 0)
            self.backend.scroll(action.x, action.y, action.dx, action.dy)
            return self._status_after()

        raise ValueError(f"unsupported action: {action.type}")

    def _prepare_mouse(self, x: int, y: int) -> None:
        if self.safety:
            self.safety.mark_agent_mouse(x, y)

    def _wait(self, seconds: float) -> None:
        deadline = time.monotonic() + max(0.0, seconds)
        while time.monotonic() < deadline:
            if self.safety and (self.safety.halted or self.safety.paused):
                return
            self.sleeper(min(0.05, max(0.0, deadline - time.monotonic())))

    def _status_after(self) -> ExecuteResult:
        if self.safety and self.safety.halted:
            return ExecuteResult.HALTED
        if self.safety and self.safety.paused:
            return ExecuteResult.PAUSED
        return ExecuteResult.OK
