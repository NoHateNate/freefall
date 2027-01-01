"""Freefall desktop control panel."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox

from freefall.capture import MssScreenshot
from freefall.config import Config
from freefall.executor import ExecMode, Executor
from freefall.hotkeys import HotkeyService
from freefall.input_backend import NullInput, PynputInput
from freefall.loop import AgentLoop, LoopStatus
from freefall.models.base import ModelError, build_model
from freefall.overlay import LiveOverlay
from freefall.platform_win import enable_dpi_awareness
from freefall.safety import RiskKind, SafetyGate
from freefall.stt import LocalWhisper, PushToTalkRecorder, SpeechError


BG = "#0b1220"
FG = "#f5f8fc"
ACCENT = "#38dcff"
MUTED = "#93a4bb"
PANEL = "#121a2b"


class TkConfirmer:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root

    def confirm(self, action, risk: RiskKind, prompt: str) -> bool:
        result = {"ok": False}
        done = threading.Event()

        def ask() -> None:
            result["ok"] = bool(messagebox.askyesno("Freefall confirmation", prompt, parent=self.root))
            done.set()

        self.root.after(0, ask)
        done.wait()
        return result["ok"]


class FreefallApp:
    def __init__(self, config: Config | None = None) -> None:
        enable_dpi_awareness()
        self.config = config or Config.load()
        self.root = tk.Tk()
        self.root.title("Freefall")
        self.root.configure(bg=BG)
        self.root.geometry("520x420")
        self.root.minsize(480, 380)

        self.status = tk.StringVar(value="Ready. Type a request or hold F9 to talk.")
        self.command = tk.StringVar()
        self.dry_run = tk.BooleanVar(value=self.config.dry_run)
        self.guide = tk.BooleanVar(value=self.config.guide_mode)
        self.model_name = tk.StringVar(value=self.config.model)

        self.overlay = LiveOverlay(self.root)
        self.whisper = LocalWhisper(self.config.whisper_model)
        self.recorder = PushToTalkRecorder()
        self._busy = False
        self._guide_continue = threading.Event()
        self._guide_continue.set()
        self._ptt_active = False

        self.safety = SafetyGate(
            confirmer=TkConfirmer(self.root),
            step_limit=self.config.step_limit,
            confirm_risky=self.config.confirm_risky,
            mouse_threshold_px=self.config.mouse_takeover_px,
        )
        self.hotkeys: HotkeyService | None = None
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(200, self._start_hotkeys)

    def _build(self) -> None:
        pad = {"padx": 16, "pady": 6}
        title = tk.Label(self.root, text="Freefall", bg=BG, fg=ACCENT, font=("Segoe UI", 22, "bold"))
        title.pack(anchor="w", padx=16, pady=(16, 0))
        sub = tk.Label(
            self.root,
            text="Local computer-use agent  ·  $0  ·  no accounts",
            bg=BG, fg=MUTED, font=("Segoe UI", 10),
        )
        sub.pack(anchor="w", padx=16)

        tk.Label(self.root, text="What should I do?", bg=BG, fg=FG, font=("Segoe UI", 11)).pack(anchor="w", **pad)
        entry = tk.Entry(self.root, textvariable=self.command, font=("Segoe UI", 12), bg=PANEL, fg=FG, insertbackground=FG, relief="flat")
        entry.pack(fill="x", padx=16, ipady=8)
        entry.bind("<Return>", lambda _e: self.run_typed())
        entry.focus_set()

        row = tk.Frame(self.root, bg=BG)
        row.pack(fill="x", padx=16, pady=10)
        tk.Button(row, text="Run", command=self.run_typed, bg=ACCENT, fg="#041018", relief="flat", padx=16, pady=6).pack(side="left")
        tk.Button(row, text="Hold to talk (F9)", command=self._ptt_click, bg=PANEL, fg=FG, relief="flat", padx=12, pady=6).pack(side="left", padx=8)
        tk.Button(row, text="Stop (F8)", command=self.stop, bg="#3a1d24", fg="#ffb4b4", relief="flat", padx=12, pady=6).pack(side="left")

        opts = tk.Frame(self.root, bg=BG)
        opts.pack(fill="x", padx=16)
        tk.Checkbutton(opts, text="Dry-run (plan only)", variable=self.dry_run, bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG, activeforeground=FG).pack(side="left")
        tk.Checkbutton(opts, text="Guide mode", variable=self.guide, bg=BG, fg=FG, selectcolor=PANEL, activebackground=BG, activeforeground=FG).pack(side="left", padx=12)

        model_row = tk.Frame(self.root, bg=BG)
        model_row.pack(fill="x", padx=16, pady=8)
        tk.Label(model_row, text="Ollama model", bg=BG, fg=MUTED).pack(side="left")
        tk.Entry(model_row, textvariable=self.model_name, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", width=24).pack(side="left", padx=8)

        self.next_btn = tk.Button(self.root, text="Next guide step", command=self._guide_next, bg=PANEL, fg=FG, relief="flat")
        self.next_btn.pack(anchor="w", padx=16, pady=4)

        tk.Label(self.root, textvariable=self.status, bg=BG, fg=FG, wraplength=480, justify="left", font=("Segoe UI", 10)).pack(anchor="w", padx=16, pady=12)
        hint = tk.Label(
            self.root,
            text="Move the mouse to take over. F8 stops. Risky steps ask first.",
            bg=BG, fg=MUTED, font=("Segoe UI", 9),
        )
        hint.pack(anchor="w", padx=16, pady=(0, 12))

    def _start_hotkeys(self) -> None:
        try:
            self.hotkeys = HotkeyService(
                self.safety,
                on_ptt_start=lambda: self.root.after(0, self._ptt_start),
                on_ptt_stop=lambda: self.root.after(0, self._ptt_stop),
                on_stop=lambda: self.root.after(0, self._stopped_from_hotkey),
            )
            self.hotkeys.start()
        except Exception as exc:
            self.status.set(f"Hotkeys unavailable ({exc}). Use the buttons.")

    def run_typed(self) -> None:
        task = self.command.get().strip()
        if not task:
            self.status.set("Type a request first.")
            return
        self._start_task(task)

    def _ptt_click(self) -> None:
        # Button fallback: record a short clip.
        if self._busy:
            return
        self.status.set("Listening…")
        def work() -> None:
            try:
                text = self.whisper.listen(5.0)
            except SpeechError as exc:
                self.root.after(0, lambda: self.status.set(str(exc)))
                return
            def apply() -> None:
                if text:
                    self.command.set(text)
                    self._start_task(text)
                else:
                    self.status.set("Didn't catch that. Try again or type.")
            self.root.after(0, apply)
        threading.Thread(target=work, daemon=True).start()

    def _ptt_start(self) -> None:
        if self._busy or self._ptt_active:
            return
        try:
            self.recorder.start()
            self._ptt_active = True
            self.status.set("Listening… release F9 when done.")
        except Exception as exc:
            self.status.set(f"Microphone unavailable ({exc}). Type instead.")

    def _ptt_stop(self) -> None:
        if not self._ptt_active:
            return
        self._ptt_active = False
        try:
            wav = self.recorder.stop_and_save()
            text = self.whisper.transcribe_wav(wav)
            wav.unlink(missing_ok=True)
        except Exception as exc:
            self.status.set(f"Speech failed ({exc}). Type instead.")
            return
        if text:
            self.command.set(text)
            self._start_task(text)
        else:
            self.status.set("Didn't catch that. Try again or type.")

    def _start_task(self, task: str) -> None:
        if self._busy:
            self.status.set("Already running. Press F8 to stop.")
            return
        self._busy = True
        self.config.model = self.model_name.get().strip() or self.config.model
        self.config.dry_run = bool(self.dry_run.get())
        self.config.guide_mode = bool(self.guide.get())
        self.config.save()
        threading.Thread(target=self._run_loop, args=(task,), daemon=True).start()

    def _run_loop(self, task: str) -> None:
        try:
            dry = self.config.dry_run
            guide = self.config.guide_mode
            mode = ExecMode.GUIDE if guide else (ExecMode.DRY_RUN if dry else ExecMode.LIVE)
            backend = NullInput() if mode != ExecMode.LIVE else PynputInput()
            model = build_model(
                "ollama",
                model=self.config.model,
                host=self.config.ollama_host,
                coord_space=self.config.coord_space,
            )
            ok, msg = model.available()
            if not ok:
                self.root.after(0, lambda: self.status.set(msg))
                return
            executor = Executor(backend, safety=self.safety)
            loop = AgentLoop(
                model=model,
                screenshots=MssScreenshot(),
                executor=executor,
                safety=self.safety,
                mode=mode,
                screenshot_max_width=self.config.screenshot_max_width,
                on_status=lambda s: self.root.after(0, lambda: self.status.set(s)),
                on_overlay=lambda img, action, status: self.root.after(
                    0, lambda: self.overlay.show_action(action, status, mode.value)
                ),
                wait_for_guide=self._wait_guide if mode == ExecMode.GUIDE else None,
            )
            result = loop.run(task)
            summary = {
                LoopStatus.DONE: "Done.",
                LoopStatus.HALTED: f"Stopped ({result.message}).",
                LoopStatus.PAUSED: "Paused — you moved the mouse. Control is yours.",
                LoopStatus.STEP_LIMIT: "Stopped at the step limit.",
                LoopStatus.ERROR: f"Error: {result.message}",
            }.get(result.status, result.message)
            self.root.after(0, lambda: self.status.set(summary))
        except ModelError as exc:
            self.root.after(0, lambda: self.status.set(str(exc)))
        except Exception as exc:
            self.root.after(0, lambda: self.status.set(f"Error: {exc}"))
        finally:
            self._busy = False
            self.root.after(1500, self.overlay.hide)

    def _wait_guide(self, action) -> bool:
        self._guide_continue.clear()
        self.root.after(0, lambda: self.status.set("Guide: " + action.guide_text() + "  — click Next when ready."))
        while not self._guide_continue.wait(0.1):
            if self.safety.halted or self.safety.paused:
                return False
        return not self.safety.halted

    def _guide_next(self) -> None:
        self._guide_continue.set()

    def stop(self) -> None:
        self.safety.request_stop("stop button")
        self._guide_continue.set()
        self.status.set("Stopped.")
        self.overlay.hide()

    def _stopped_from_hotkey(self) -> None:
        self._guide_continue.set()
        self.status.set("Stopped by F8.")
        self.overlay.hide()

    def _on_close(self) -> None:
        self.stop()
        if self.hotkeys:
            self.hotkeys.stop()
        self.overlay.destroy()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def launch(config: Config | None = None) -> None:
    FreefallApp(config).run()
