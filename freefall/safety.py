"""Safety gate: stop hotkey, mouse takeover, risky-action confirmation, step cap."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Protocol

from freefall.actions import Action, ActionType


class RiskKind(str, Enum):
    DELETE = "delete"
    SEND = "send"
    PURCHASE = "purchase"
    PASSWORD = "password"
    SYSTEM = "system"


class GateDecision(str, Enum):
    ALLOW = "allow"
    NEED_CONFIRM = "need_confirm"
    PAUSED = "paused"
    HALTED = "halted"
    STEP_LIMIT = "step_limit"


RISK_PATTERNS: list[tuple[RiskKind, re.Pattern[str]]] = [
    (
        RiskKind.DELETE,
        re.compile(
            r"\b(delete|deleting|remove|erase|wipe|uninstall|empty (the )?recycle|trash|format disk|destroy)\b",
            re.IGNORECASE,
        ),
    ),
    (
        RiskKind.SEND,
        re.compile(
            r"\b(send|submit|post|tweet|publish|reply all|share)\b.*\b(email|mail|message|sms|dm|comment)?|\b(send email|send message|send mail)\b",
            re.IGNORECASE,
        ),
    ),
    (
        RiskKind.PURCHASE,
        re.compile(
            r"\b(buy|purchase|pay|payment|checkout|place order|subscribe|billing|credit card|donate)\b",
            re.IGNORECASE,
        ),
    ),
    (
        RiskKind.PASSWORD,
        re.compile(
            r"\b(password|passwd|passcode|pin code|2fa|otp|one[- ]time|secret key|api key)\b",
            re.IGNORECASE,
        ),
    ),
    (
        RiskKind.SYSTEM,
        re.compile(
            r"\b(system settings|control panel|registry|firewall|antivirus|uac|admin|administrator|group policy|windows update|network settings)\b",
            re.IGNORECASE,
        ),
    ),
]

DELETE_KEYS = {"delete", "backspace"}
SEND_KEYS = set()  # enter alone is not always send; judged from context text


class Confirmer(Protocol):
    def confirm(self, action: Action, risk: RiskKind, prompt: str) -> bool:
        ...


class AutoConfirm:
    """Test helper: always approve."""

    def confirm(self, action: Action, risk: RiskKind, prompt: str) -> bool:
        return True


class AutoDeny:
    """Test helper: always refuse."""

    def confirm(self, action: Action, risk: RiskKind, prompt: str) -> bool:
        return False


class RecordingConfirmer:
    def __init__(self, answer: bool = True) -> None:
        self.answer = answer
        self.calls: list[tuple[Action, RiskKind, str]] = []

    def confirm(self, action: Action, risk: RiskKind, prompt: str) -> bool:
        self.calls.append((action, risk, prompt))
        return self.answer


def classify_risk(action: Action) -> RiskKind | None:
    if action.risk:
        label = action.risk.strip().lower()
        for kind in RiskKind:
            if kind.value in label:
                return kind
        if label in {"true", "yes", "risky", "high"}:
            # Fall through to text classification; still treat as risky if nothing else matches.
            guessed = _classify_text(_action_text(action))
            return guessed or RiskKind.SYSTEM

    if action.type == ActionType.KEY and any(k in DELETE_KEYS for k in action.keys):
        blob = _action_text(action)
        if "delete" in blob or "remove" in blob or action.keys == ["delete"] or "shift" in action.keys:
            return RiskKind.DELETE

    if action.type == ActionType.TYPE and action.text:
        typed = action.text
        if _looks_like_password_field(action) or classify_risk_text(typed) == RiskKind.PASSWORD:
            # Typing a password itself is risky.
            if classify_risk_text(_action_text(action)) == RiskKind.PASSWORD or _looks_like_password_field(action):
                return RiskKind.PASSWORD

    return classify_risk_text(_action_text(action))


def classify_risk_text(text: str) -> RiskKind | None:
    if not text:
        return None
    for kind, pattern in RISK_PATTERNS:
        if pattern.search(text):
            return kind
    return None


def _classify_text(text: str) -> RiskKind | None:
    return classify_risk_text(text)


def _action_text(action: Action) -> str:
    parts = [
        action.reason or "",
        action.instruction or "",
        action.text or "",
        " ".join(action.keys),
        action.type.value,
        str(action.risk or ""),
    ]
    return " ".join(parts)


def _looks_like_password_field(action: Action) -> bool:
    blob = _action_text(action).lower()
    return "password" in blob or "passcode" in blob


def confirmation_prompt(action: Action, risk: RiskKind) -> str:
    labels = {
        RiskKind.DELETE: "This looks like a delete or destructive action.",
        RiskKind.SEND: "This looks like it will send a message or email.",
        RiskKind.PURCHASE: "This looks like a purchase or payment.",
        RiskKind.PASSWORD: "This looks like it will enter a password or secret.",
        RiskKind.SYSTEM: "This looks like a system-settings change.",
    }
    detail = action.guide_text()
    return f"{labels[risk]}\n\nNext step: {detail}\n\nAllow Freefall to do this?"


@dataclass
class MouseSample:
    x: int
    y: int
    t: float


class SafetyGate:
    """Central stop / pause / confirm logic. Input backends stay separate."""

    def __init__(
        self,
        confirmer: Confirmer | None = None,
        step_limit: int = 25,
        confirm_risky: bool = True,
        mouse_threshold_px: int = 12,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.confirmer = confirmer or AutoDeny()
        self.step_limit = max(1, int(step_limit))
        self.confirm_risky = confirm_risky
        self.mouse_threshold_px = mouse_threshold_px
        self.clock = clock or time.monotonic
        self.halted = False
        self.paused = False
        self.pause_reason = ""
        self.steps_taken = 0
        self._agent_owns_mouse = False
        self._expected_pos: tuple[int, int] | None = None
        self._ignore_mouse_until = 0.0
        self.last_risk: RiskKind | None = None

    def reset_run(self) -> None:
        self.halted = False
        self.paused = False
        self.pause_reason = ""
        self.steps_taken = 0
        self._agent_owns_mouse = False
        self.last_risk = None

    def request_stop(self, reason: str = "stop hotkey") -> None:
        self.halted = True
        self.paused = False
        self.pause_reason = reason

    def request_pause(self, reason: str = "paused") -> None:
        if not self.halted:
            self.paused = True
            self.pause_reason = reason

    def resume(self) -> None:
        if not self.halted:
            self.paused = False
            self.pause_reason = ""

    def mark_agent_mouse(self, x: int, y: int, settle_s: float = 0.18) -> None:
        """Call before/after the agent moves the mouse so takeover ignores that motion."""
        self._agent_owns_mouse = True
        self._expected_pos = (int(x), int(y))
        self._ignore_mouse_until = self.clock() + settle_s

    def observe_mouse(self, x: int, y: int) -> bool:
        """Return True if this sample is a user takeover."""
        now = self.clock()
        pos = (int(x), int(y))
        if self._expected_pos is None:
            self._expected_pos = pos
            return False
        if now < self._ignore_mouse_until:
            self._expected_pos = pos
            return False
        dx = abs(pos[0] - self._expected_pos[0])
        dy = abs(pos[1] - self._expected_pos[1])
        self._expected_pos = pos
        if dx + dy >= self.mouse_threshold_px:
            self.request_pause("mouse takeover")
            return True
        return False

    def check_step_limit(self) -> GateDecision:
        if self.steps_taken >= self.step_limit:
            return GateDecision.STEP_LIMIT
        return GateDecision.ALLOW

    def evaluate(self, action: Action) -> GateDecision:
        if self.halted:
            return GateDecision.HALTED
        if self.paused:
            return GateDecision.PAUSED
        if self.steps_taken >= self.step_limit:
            return GateDecision.STEP_LIMIT
        if action.type == ActionType.DONE:
            return GateDecision.ALLOW
        risk = classify_risk(action)
        self.last_risk = risk
        if risk and self.confirm_risky:
            return GateDecision.NEED_CONFIRM
        return GateDecision.ALLOW

    def confirm_if_needed(self, action: Action) -> GateDecision:
        decision = self.evaluate(action)
        if decision != GateDecision.NEED_CONFIRM:
            return decision
        risk = self.last_risk or RiskKind.SYSTEM
        prompt = confirmation_prompt(action, risk)
        allowed = bool(self.confirmer.confirm(action, risk, prompt))
        if allowed:
            return GateDecision.ALLOW
        self.request_stop("confirmation declined")
        return GateDecision.HALTED

    def note_step(self) -> None:
        self.steps_taken += 1
