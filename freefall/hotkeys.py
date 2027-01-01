"""Global hotkeys and mouse-takeover monitor."""

from __future__ import annotations

import threading
from typing import Callable

from freefall.safety import SafetyGate


class HotkeyService:
    def __init__(
        self,
        safety: SafetyGate,
        on_ptt_start: Callable[[], None] | None = None,
        on_ptt_stop: Callable[[], None] | None = None,
        on_stop: Callable[[], None] | None = None,
        mouse_backend=None,
    ) -> None:
        self.safety = safety
        self.on_ptt_start = on_ptt_start
        self.on_ptt_stop = on_ptt_stop
        self.on_stop = on_stop
        self.mouse_backend = mouse_backend
        self._keyboard = None
        self._mouse = None
        self._ptt_down = False
        self._poll_thread: threading.Thread | None = None
        self._poll_stop = threading.Event()

    def start(self) -> None:
        from pynput import keyboard, mouse

        def on_press(key):
            if key == keyboard.Key.f8:
                self.fire_stop()
            if key == keyboard.Key.f9 and not self._ptt_down:
                self._ptt_down = True
                if self.on_ptt_start:
                    self.on_ptt_start()

        def on_release(key):
            if key == keyboard.Key.f9 and self._ptt_down:
                self._ptt_down = False
                if self.on_ptt_stop:
                    self.on_ptt_stop()

        def on_move(x, y):
            self.safety.observe_mouse(int(x), int(y))

        self._keyboard = keyboard.Listener(on_press=on_press, on_release=on_release)
        self._mouse = mouse.Listener(on_move=on_move)
        self._keyboard.start()
        self._mouse.start()

        if self.mouse_backend is not None:
            self._poll_stop.clear()
            self._poll_thread = threading.Thread(target=self._poll_mouse, daemon=True)
            self._poll_thread.start()

    def stop(self) -> None:
        self._poll_stop.set()
        if self._keyboard:
            self._keyboard.stop()
        if self._mouse:
            self._mouse.stop()

    def fire_stop(self) -> None:
        """Same path the F8 hotkey uses. Tests call this directly."""
        self.safety.request_stop("stop hotkey")
        if self.on_stop:
            self.on_stop()

    def fire_mouse_move(self, x: int, y: int) -> bool:
        return self.safety.observe_mouse(x, y)

    def _poll_mouse(self) -> None:
        while not self._poll_stop.wait(0.05):
            try:
                x, y = self.mouse_backend.position()
            except Exception:
                continue
            self.safety.observe_mouse(x, y)
