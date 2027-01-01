"""Agent loop: capture, ask the model, gate, show overlay, execute, repeat."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from PIL import Image

from freefall.actions import Action, ActionType
from freefall.capture import ScreenshotProvider, downscale, map_point_to_screen
from freefall.executor import ExecMode, ExecuteResult, Executor
from freefall.models.base import VisionModel
from freefall.overlay_render import render_overlay
from freefall.parser import ParseError, parse_action
from freefall.safety import GateDecision, SafetyGate


class LoopStatus(str, Enum):
    DONE = "done"
    HALTED = "halted"
    PAUSED = "paused"
    STEP_LIMIT = "step_limit"
    ERROR = "error"


@dataclass
class StepRecord:
    index: int
    action: Action | None
    raw: str
    status: str
    overlay: Image.Image | None = None
    screenshot: Image.Image | None = None


@dataclass
class LoopResult:
    status: LoopStatus
    steps: list[StepRecord] = field(default_factory=list)
    message: str = ""

    @property
    def last_overlay(self) -> Image.Image | None:
        for step in reversed(self.steps):
            if step.overlay is not None:
                return step.overlay
        return None


class AgentLoop:
    def __init__(
        self,
        model: VisionModel,
        screenshots: ScreenshotProvider,
        executor: Executor,
        safety: SafetyGate,
        mode: ExecMode = ExecMode.LIVE,
        screenshot_max_width: int = 1280,
        on_status: Callable[[str], None] | None = None,
        on_overlay: Callable[[Image.Image, Action | None, str], None] | None = None,
        wait_for_guide: Callable[[Action], bool] | None = None,
        parse_retries: int = 2,
    ) -> None:
        self.model = model
        self.screenshots = screenshots
        self.executor = executor
        self.safety = safety
        self.mode = mode
        self.screenshot_max_width = screenshot_max_width
        self.on_status = on_status or (lambda _s: None)
        self.on_overlay = on_overlay
        self.wait_for_guide = wait_for_guide
        self.parse_retries = parse_retries

    def run(self, task: str) -> LoopResult:
        self.safety.reset_run()
        try:
            px, py = self.executor.backend.position()
            self.safety.observe_mouse(px, py)
        except Exception:
            pass
        history: list[str] = []
        records: list[StepRecord] = []
        coord_space = getattr(self.model, "coord_space", "auto")

        while True:
            if self.safety.halted:
                return LoopResult(LoopStatus.HALTED, records, self.safety.pause_reason or "stopped")
            if self.safety.paused:
                return LoopResult(LoopStatus.PAUSED, records, self.safety.pause_reason or "paused")
            if self.safety.check_step_limit() == GateDecision.STEP_LIMIT:
                return LoopResult(LoopStatus.STEP_LIMIT, records, "step limit reached")

            step_no = self.safety.steps_taken + 1
            self.on_status(f"Looking at the screen (step {step_no})")
            full = self.screenshots.grab()
            screen_size = full.size
            shot = downscale(full, self.screenshot_max_width)

            if self.safety.halted:
                return LoopResult(LoopStatus.HALTED, records, self.safety.pause_reason or "stopped")
            if self.safety.paused:
                return LoopResult(LoopStatus.PAUSED, records, self.safety.pause_reason or "paused")

            raw = ""
            action: Action | None = None
            last_error = ""
            for attempt in range(self.parse_retries + 1):
                try:
                    raw = self.model.decide(task, shot, history, guide_mode=self.mode == ExecMode.GUIDE)
                    action = parse_action(raw, shot.width, shot.height, coord_space=coord_space)
                    break
                except (ParseError, Exception) as exc:  # model/backends can fail in many ways
                    last_error = str(exc)
                    history.append(f"parse error: {last_error}")
                    action = None
            if action is None:
                rec = StepRecord(step_no, None, raw, "error")
                records.append(rec)
                return LoopResult(LoopStatus.ERROR, records, last_error or "could not parse model output")

            # Map model coordinates (on the possibly downscaled shot) back to the real screen.
            if action.x is not None and action.y is not None:
                sx, sy = map_point_to_screen(action.x, action.y, shot.size, screen_size)
                action.x, action.y = sx, sy

            status = action.guide_text()
            overlay = render_overlay(
                full,
                action,
                status=status,
                mode=self.mode.value,
                step=step_no,
                step_limit=self.safety.step_limit,
            )
            if self.on_overlay:
                self.on_overlay(overlay, action, status)
            self.on_status(status)

            if self.safety.halted:
                records.append(StepRecord(step_no, action, raw, "halted", overlay, full))
                return LoopResult(LoopStatus.HALTED, records, self.safety.pause_reason or "stopped")
            if self.safety.paused:
                records.append(StepRecord(step_no, action, raw, "paused", overlay, full))
                return LoopResult(LoopStatus.PAUSED, records, self.safety.pause_reason or "paused")

            decision = self.safety.confirm_if_needed(action)
            if decision == GateDecision.HALTED:
                records.append(StepRecord(step_no, action, raw, "halted", overlay, full))
                return LoopResult(LoopStatus.HALTED, records, self.safety.pause_reason or "stopped")
            if decision == GateDecision.PAUSED:
                records.append(StepRecord(step_no, action, raw, "paused", overlay, full))
                return LoopResult(LoopStatus.PAUSED, records, self.safety.pause_reason or "paused")
            if decision == GateDecision.STEP_LIMIT:
                records.append(StepRecord(step_no, action, raw, "step_limit", overlay, full))
                return LoopResult(LoopStatus.STEP_LIMIT, records, "step limit reached")

            if action.type == ActionType.DONE:
                self.safety.note_step()
                records.append(StepRecord(step_no, action, raw, "done", overlay, full))
                return LoopResult(LoopStatus.DONE, records, action.reason or "done")

            if self.mode == ExecMode.GUIDE:
                self.executor.execute(action, mode=ExecMode.GUIDE)
                records.append(StepRecord(step_no, action, raw, "guide", overlay, full))
                history.append(f"guide: {action.summary()} — {action.guide_text()}")
                self.safety.note_step()
                if self.wait_for_guide:
                    continued = self.wait_for_guide(action)
                    if not continued:
                        return LoopResult(LoopStatus.HALTED, records, "guide stopped")
                continue

            result = self.executor.execute(action, mode=self.mode)
            self.safety.note_step()
            history.append(action.summary())
            records.append(StepRecord(step_no, action, raw, result.value, overlay, full))

            if result == ExecuteResult.HALTED or self.safety.halted:
                return LoopResult(LoopStatus.HALTED, records, self.safety.pause_reason or "stopped")
            if result == ExecuteResult.PAUSED or self.safety.paused:
                return LoopResult(LoopStatus.PAUSED, records, self.safety.pause_reason or "paused")
            if result == ExecuteResult.DONE:
                return LoopResult(LoopStatus.DONE, records, action.reason or "done")
