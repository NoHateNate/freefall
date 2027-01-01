from freefall.actions import Action, ActionType
from freefall.hotkeys import HotkeyService
from freefall.safety import (
    AutoConfirm,
    GateDecision,
    RecordingConfirmer,
    RiskKind,
    SafetyGate,
    classify_risk,
)


def test_risky_delete_requires_confirmation():
    action = Action(ActionType.CLICK, x=10, y=10, reason="Click Delete to remove the file")
    assert classify_risk(action) == RiskKind.DELETE
    confirmer = RecordingConfirmer(answer=True)
    gate = SafetyGate(confirmer=confirmer, confirm_risky=True)
    assert gate.evaluate(action) == GateDecision.NEED_CONFIRM
    assert gate.confirm_if_needed(action) == GateDecision.ALLOW
    assert len(confirmer.calls) == 1


def test_risky_send_purchase_password_system():
    cases = [
        (Action(ActionType.CLICK, x=1, y=1, reason="Click Send email"), RiskKind.SEND),
        (Action(ActionType.CLICK, x=1, y=1, reason="Click Buy now checkout"), RiskKind.PURCHASE),
        (Action(ActionType.TYPE, text="hunter2", reason="Type the password"), RiskKind.PASSWORD),
        (Action(ActionType.CLICK, x=1, y=1, reason="Open system settings"), RiskKind.SYSTEM),
    ]
    for action, kind in cases:
        assert classify_risk(action) == kind
        gate = SafetyGate(confirmer=RecordingConfirmer(False), confirm_risky=True)
        assert gate.evaluate(action) == GateDecision.NEED_CONFIRM


def test_declined_confirmation_halts():
    action = Action(ActionType.KEY, keys=["delete"], reason="Delete the selected mail")
    gate = SafetyGate(confirmer=RecordingConfirmer(False))
    assert gate.confirm_if_needed(action) == GateDecision.HALTED
    assert gate.halted


def test_safe_click_does_not_ask():
    action = Action(ActionType.CLICK, x=4, y=5, reason="Click the Search box")
    confirmer = RecordingConfirmer(True)
    gate = SafetyGate(confirmer=confirmer)
    assert classify_risk(action) is None
    assert gate.confirm_if_needed(action) == GateDecision.ALLOW
    assert confirmer.calls == []


def test_mouse_move_takeover_pauses():
    gate = SafetyGate(confirmer=AutoConfirm(), mouse_threshold_px=10)
    gate.observe_mouse(100, 100)
    # Agent moves the pointer; that motion must not count as takeover.
    gate.mark_agent_mouse(200, 200, settle_s=10)
    assert gate.observe_mouse(200, 200) is False
    assert gate.paused is False
    # After the settle window, a physical move pauses.
    gate._ignore_mouse_until = 0
    assert gate.observe_mouse(240, 200) is True
    assert gate.paused is True
    assert gate.pause_reason == "mouse takeover"
    assert gate.evaluate(Action(ActionType.CLICK, x=1, y=1, reason="Search")) == GateDecision.PAUSED


def test_stop_hotkey_halts():
    gate = SafetyGate(confirmer=AutoConfirm())
    service = HotkeyService(gate)
    service.fire_stop()
    assert gate.halted is True
    assert gate.evaluate(Action(ActionType.TYPE, text="hello")) == GateDecision.HALTED


def test_step_limit():
    gate = SafetyGate(confirmer=AutoConfirm(), step_limit=2)
    gate.note_step()
    gate.note_step()
    assert gate.check_step_limit() == GateDecision.STEP_LIMIT
    assert gate.evaluate(Action(ActionType.WAIT)) == GateDecision.STEP_LIMIT
