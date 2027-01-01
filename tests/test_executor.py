from freefall.actions import Action, ActionType
from freefall.executor import ExecMode, ExecuteResult, Executor
from freefall.input_backend import RecordingInput
from freefall.safety import AutoConfirm, SafetyGate


def test_click_double_right_type_key_scroll():
    backend = RecordingInput()
    ex = Executor(backend)
    assert ex.execute(Action(ActionType.CLICK, x=10, y=20)) == ExecuteResult.OK
    assert ex.execute(Action(ActionType.DOUBLE_CLICK, x=11, y=21)) == ExecuteResult.OK
    assert ex.execute(Action(ActionType.RIGHT_CLICK, x=12, y=22)) == ExecuteResult.OK
    assert ex.execute(Action(ActionType.TYPE, text="hi")) == ExecuteResult.OK
    assert ex.execute(Action(ActionType.KEY, keys=["ctrl", "s"])) == ExecuteResult.OK
    assert ex.execute(Action(ActionType.SCROLL, x=1, y=2, dy=-3)) == ExecuteResult.OK
    kinds = backend.kinds()
    assert kinds.count("click") == 3
    assert "type" in kinds and "key" in kinds and "scroll" in kinds
    clicks = [e for e in backend.events if e.kind == "click"]
    assert clicks[0].payload["clicks"] == 1
    assert clicks[1].payload["clicks"] == 2
    assert clicks[2].payload["button"] == "right"


def test_dry_run_does_not_touch_input():
    backend = RecordingInput()
    ex = Executor(backend)
    result = ex.execute(Action(ActionType.CLICK, x=3, y=4), mode=ExecMode.DRY_RUN)
    assert result == ExecuteResult.SKIPPED
    assert backend.events == []


def test_guide_mode_does_not_touch_input():
    backend = RecordingInput()
    ex = Executor(backend)
    result = ex.execute(Action(ActionType.TYPE, text="secret"), mode=ExecMode.GUIDE)
    assert result == ExecuteResult.SKIPPED
    assert backend.events == []


def test_done_does_not_click():
    backend = RecordingInput()
    ex = Executor(backend)
    assert ex.execute(Action(ActionType.DONE, reason="ok")) == ExecuteResult.DONE
    assert backend.events == []


def test_halted_safety_blocks_execute():
    backend = RecordingInput()
    safety = SafetyGate(confirmer=AutoConfirm())
    safety.request_stop("stop hotkey")
    ex = Executor(backend, safety=safety)
    assert ex.execute(Action(ActionType.CLICK, x=1, y=1)) == ExecuteResult.HALTED
    assert backend.events == []
