"""Freefall desktop control panel."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from PIL import ImageTk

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
from freefall.theme import (
    CRIMSON,
    GLOW,
    GLOW_HOT,
    INPUT_BG,
    MUTED,
    NEAR_BLACK,
    ORANGE,
    PANEL,
    STOP_BG,
    STOP_FG,
    TEXT,
)
from freefall.visuals import make_icon, make_panel_background


BG = NEAR_BLACK
FG = TEXT
ACCENT = GLOW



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
        self.root.geometry("560x500")
        self.root.minsize(500, 440)
        self._bg_photo = None
        self._icon_photo = None
        self._apply_icon()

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

    def _apply_icon(self) -> None:
        try:
            icon_path = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
            if icon_path.exists():
                from PIL import Image

                icon = Image.open(icon_path)
            else:
                icon = make_icon(64)
            self._icon_photo = ImageTk.PhotoImage(icon)
            self.root.iconphoto(True, self._icon_photo)
        except Exception:
            pass

    def _build(self) -> None:
        self.canvas = tk.Canvas(self.root, highlightthickness=0, bd=0, bg=BG)
        self.canvas.pack(fill="both", expand=True)
        w, h = 560, 500
        self._bg_photo = ImageTk.PhotoImage(make_panel_background(w, h))
        self.canvas.create_image(0, 0, image=self._bg_photo, anchor="nw")

        self.canvas.create_text(28, 36, anchor="w", text="Freefall", fill=GLOW_HOT, font=("Segoe UI", 22, "bold"))
        self.canvas.create_text(
            28, 64, anchor="w",
            text="Local computer-use agent  ·  $0  ·  no accounts",
            fill=MUTED, font=("Segoe UI", 10),
        )
        self.canvas.create_text(28, 98, anchor="w", text="What should I do?", fill=FG, font=("Segoe UI", 11))

        entry = tk.Entry(
            self.canvas, textvariable=self.command, font=("Segoe UI", 12),
            bg=INPUT_BG, fg=FG, insertbackground=GLOW, relief="flat",
            highlightthickness=1, highlightbackground=CRIMSON, highlightcolor=GLOW,
        )
        self.canvas.create_window(28, 118, anchor="nw", window=entry, width=504, height=36)
        entry.bind("<Return>", lambda _e: self.run_typed())
        entry.focus_set()

        run_btn = tk.Button(
            self.canvas, text="Run", command=self.run_typed, bg=ORANGE, fg=NEAR_BLACK,
            activebackground=GLOW, activeforeground=NEAR_BLACK, relief="flat", padx=16, pady=6,
        )
        talk_btn = tk.Button(
            self.canvas, text="Hold to talk (F9)", command=self._ptt_click, bg=PANEL, fg=FG,
            activebackground=CRIMSON, activeforeground=FG, relief="flat", padx=12, pady=6,
        )
        stop_btn = tk.Button(
            self.canvas, text="Stop (F8)", command=self.stop, bg=STOP_BG, fg=STOP_FG,
            activebackground=CRIMSON, activeforeground=GLOW_HOT, relief="flat", padx=12, pady=6,
        )
        self.canvas.create_window(28, 168, anchor="nw", window=run_btn)
        self.canvas.create_window(108, 168, anchor="nw", window=talk_btn)
        self.canvas.create_window(268, 168, anchor="nw", window=stop_btn)

        dry = tk.Checkbutton(
            self.canvas, text="Dry-run (plan only)", variable=self.dry_run, bg=NEAR_BLACK, fg=FG,
            selectcolor=PANEL, activebackground=NEAR_BLACK, activeforeground=GLOW,
        )
        guide = tk.Checkbutton(
            self.canvas, text="Guide mode", variable=self.guide, bg=NEAR_BLACK, fg=FG,
            selectcolor=PANEL, activebackground=NEAR_BLACK, activeforeground=GLOW,
        )
        self.canvas.create_window(28, 214, anchor="nw", window=dry)
        self.canvas.create_window(190, 214, anchor="nw", window=guide)

        self.canvas.create_text(28, 258, anchor="w", text="Ollama model", fill=MUTED, font=("Segoe UI", 10))
        model_entry = tk.Entry(
            self.canvas, textvariable=self.model_name, bg=INPUT_BG, fg=FG,
            insertbackground=GLOW, relief="flat",
            highlightthickness=1, highlightbackground=CRIMSON, highlightcolor=GLOW,
        )
        self.canvas.create_window(130, 246, anchor="nw", window=model_entry, width=180, height=28)

        self.next_btn = tk.Button(
            self.canvas, text="Next guide step", command=self._guide_next,
            bg=PANEL, fg=GLOW, activebackground=CRIMSON, activeforeground=GLOW_HOT, relief="flat",
        )
        self.canvas.create_window(28, 290, anchor="nw", window=self.next_btn)

        self._status_item = self.canvas.create_text(
            28, 340, anchor="nw", text=self.status.get(), fill=FG,
            font=("Segoe UI", 10), width=500,
        )
        self.status.trace_add("write", self._sync_status)
        self.canvas.create_text(
            28, 400, anchor="nw",
            text="Move the mouse to take over. F8 stops. Risky steps ask first.",
            fill=MUTED, font=("Segoe UI", 9), width=500,
        )

    def _sync_status(self, *_args) -> None:
        if hasattr(self, "canvas") and hasattr(self, "_status_item"):
            self.canvas.itemconfigure(self._status_item, text=self.status.get())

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
                think=self.config.think,
                num_predict=self.config.num_predict,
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
