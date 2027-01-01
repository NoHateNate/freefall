"""python -m freefall"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from freefall.config import Config
from freefall.models.base import build_model


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="freefall", description="Freefall local computer-use agent")
    parser.add_argument("command", nargs="?", default="ui", choices=["ui", "doctor", "dry-run"])
    parser.add_argument("--task", default="", help="Task text for dry-run")
    parser.add_argument("--screenshot", default="", help="PNG path for dry-run (default: capture screen)")
    parser.add_argument("--out", default="", help="Write overlay PNG here")
    parser.add_argument("--mock-script", default="", help="JSON list of mock actions")
    parser.add_argument("--model", default="", help="Override Ollama model name")
    args = parser.parse_args(argv)

    if args.command == "ui":
        from freefall.app import launch

        launch()
        return 0

    if args.command == "doctor":
        return _doctor(args.model)

    if args.command == "dry-run":
        return _dry_run(args)

    return 1


def _doctor(model_override: str) -> int:
    cfg = Config.load()
    if model_override:
        cfg.model = model_override
    print("Freefall doctor")
    print(f"  model: {cfg.model}")
    print(f"  ollama: {cfg.ollama_host}")
    model = build_model(
        "ollama",
        model=cfg.model,
        host=cfg.ollama_host,
        think=cfg.think,
        num_predict=cfg.num_predict,
    )
    ok, msg = model.available()
    print(f"  vision: {'OK' if ok else 'NOT READY'} — {msg}")
    try:
        from freefall.stt import LocalWhisper

        sok, smsg = LocalWhisper(cfg.whisper_model).available()
        print(f"  speech: {'OK' if sok else 'OPTIONAL'} — {smsg}")
    except Exception as exc:
        print(f"  speech: OPTIONAL — {exc}")
    try:
        import mss  # noqa: F401
        import pynput  # noqa: F401

        print("  capture/input: OK")
    except Exception as exc:
        print(f"  capture/input: FAIL — {exc}")
        return 1
    return 0 if ok else 2


def _dry_run(args: argparse.Namespace) -> int:
    from PIL import Image

    from freefall.capture import MssScreenshot, StaticScreenshot
    from freefall.executor import ExecMode, Executor
    from freefall.input_backend import NullInput
    from freefall.loop import AgentLoop
    from freefall.models.mock import MockVisionModel
    from freefall.safety import AutoConfirm, SafetyGate

    if args.screenshot:
        image = Image.open(args.screenshot).convert("RGB")
        shots = StaticScreenshot(image)
    else:
        shots = MssScreenshot()

    cfg = Config.load()
    model_name = args.model or cfg.model
    if args.mock_script:
        script = json.loads(Path(args.mock_script).read_text(encoding="utf-8"))
        model = MockVisionModel(script=script)
    elif model_name == "mock":
        model = MockVisionModel(
            script=[
                {"action": "click", "x": 80, "y": 80, "reason": "Demo highlight"},
                {"action": "done", "reason": "demo complete"},
            ]
        )
    else:
        model = build_model(
            "ollama",
            model=model_name,
            host=cfg.ollama_host,
            think=cfg.think,
            num_predict=cfg.num_predict,
        )

    safety = SafetyGate(confirmer=AutoConfirm(), step_limit=8, confirm_risky=True)
    loop = AgentLoop(
        model=model,
        screenshots=shots,
        executor=Executor(NullInput(), safety=safety),
        safety=safety,
        mode=ExecMode.DRY_RUN,
    )
    task = args.task or "Show what you would do on this screen"
    result = loop.run(task)
    print(f"status={result.status.value} steps={len(result.steps)} message={result.message}")
    for step in result.steps:
        summary = step.action.summary() if step.action else step.status
        print(f"  {step.index}: {summary}")
    if args.out and result.last_overlay is not None:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        result.last_overlay.save(args.out)
        print(f"wrote {args.out}")
    return 0 if result.status.value in {"done", "step_limit"} else 1


if __name__ == "__main__":
    sys.exit(main())
