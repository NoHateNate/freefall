from PIL import Image

from freefall.capture import StaticScreenshot
from freefall.executor import ExecMode, Executor
from freefall.input_backend import RecordingInput
from freefall.loop import AgentLoop, LoopStatus
from freefall.models.mock import MockVisionModel
from freefall.safety import AutoConfirm, RecordingConfirmer, SafetyGate


def _shot():
    return StaticScreenshot(Image.new("RGB", (320, 200), (30, 40, 50)))


def test_loop_runs_mocked_script_until_done():
    model = MockVisionModel(
        script=[
            {"action": "click", "x": 40, "y": 50, "reason": "Click Search"},
            {"action": "type", "text": "freefall", "reason": "Type the query"},
            {"action": "done", "reason": "search submitted visually"},
        ]
    )
    backend = RecordingInput()
    safety = SafetyGate(confirmer=AutoConfirm(), step_limit=10)
    loop = AgentLoop(
        model=model,
        screenshots=_shot(),
        executor=Executor(backend, safety=safety),
        safety=safety,
        mode=ExecMode.LIVE,
        screenshot_max_width=320,
    )
    result = loop.run("search for freefall")
    assert result.status == LoopStatus.DONE
    assert [s.action.type.value for s in result.steps] == ["click", "type", "done"]
    assert backend.kinds().count("click") == 1
    assert any(e.kind == "type" and e.payload["text"] == "freefall" for e in backend.events)
    assert result.last_overlay is not None
    assert result.last_overlay.size == (320, 200)


def test_dry_run_plans_without_input():
    model = MockVisionModel(
        script=[
            {"action": "click", "x": 10, "y": 10, "reason": "Open menu"},
            {"action": "done", "reason": "planned"},
        ]
    )
    backend = RecordingInput()
    safety = SafetyGate(confirmer=AutoConfirm(), step_limit=5)
    loop = AgentLoop(
        model=model,
        screenshots=_shot(),
        executor=Executor(backend, safety=safety),
        safety=safety,
        mode=ExecMode.DRY_RUN,
        screenshot_max_width=320,
    )
    result = loop.run("open the menu")
    assert result.status == LoopStatus.DONE
    assert backend.events == []
    assert result.steps[0].overlay is not None


def test_loop_asks_before_risky_and_stops_if_denied():
    model = MockVisionModel(
        script=[{"action": "click", "x": 8, "y": 8, "reason": "Click Delete forever"}]
    )
    backend = RecordingInput()
    confirmer = RecordingConfirmer(answer=False)
    safety = SafetyGate(confirmer=confirmer, step_limit=5)
    loop = AgentLoop(
        model=model,
        screenshots=_shot(),
        executor=Executor(backend, safety=safety),
        safety=safety,
        mode=ExecMode.LIVE,
        screenshot_max_width=320,
    )
    result = loop.run("delete the file")
    assert result.status == LoopStatus.HALTED
    assert confirmer.calls
    assert backend.events == []


def test_loop_honors_stop_and_step_limit():
    model = MockVisionModel(
        script=[{"action": "wait", "seconds": 0.01, "reason": "wait"}] * 10
    )
    backend = RecordingInput()
    safety = SafetyGate(confirmer=AutoConfirm(), step_limit=3)
    loop = AgentLoop(
        model=model,
        screenshots=_shot(),
        executor=Executor(backend, safety=safety, sleeper=lambda _s: None),
        safety=safety,
        mode=ExecMode.LIVE,
        screenshot_max_width=320,
    )
    result = loop.run("keep waiting")
    assert result.status == LoopStatus.STEP_LIMIT
    assert len(result.steps) == 3

    safety2 = SafetyGate(confirmer=AutoConfirm(), step_limit=10)

    class StopDuringDecide(MockVisionModel):
        def decide(self, task, screenshot, history, guide_mode=False):
            safety2.request_stop("stop hotkey")
            return super().decide(task, screenshot, history, guide_mode)

    loop2 = AgentLoop(
        model=StopDuringDecide(script=[{"action": "click", "x": 1, "y": 1, "reason": "Search"}]),
        screenshots=_shot(),
        executor=Executor(RecordingInput(), safety=safety2),
        safety=safety2,
        mode=ExecMode.LIVE,
        screenshot_max_width=320,
    )
    halted = loop2.run("click")
    assert halted.status == LoopStatus.HALTED


def test_mouse_takeover_pauses_loop():
    model = MockVisionModel(
        script=[
            {"action": "click", "x": 12, "y": 12, "reason": "Click Search"},
            {"action": "done", "reason": "nope"},
        ]
    )
    backend = RecordingInput()
    safety = SafetyGate(confirmer=AutoConfirm(), step_limit=5, mouse_threshold_px=8)
    class GrabThenMove:
        def __init__(self):
            self.inner = _shot()
            self.n = 0

        def grab(self):
            self.n += 1
            if self.n == 1:
                safety._ignore_mouse_until = 0
                safety.observe_mouse(80, 80)
            return self.inner.grab()

        def size(self):
            return self.inner.size()

    loop = AgentLoop(
        model=model,
        screenshots=GrabThenMove(),
        executor=Executor(backend, safety=safety),
        safety=safety,
        mode=ExecMode.LIVE,
        screenshot_max_width=320,
    )
    result = loop.run("click search")
    assert result.status == LoopStatus.PAUSED
    assert backend.events == []
