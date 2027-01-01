"""Live always-on-top overlay: highlight ring plus status line."""

from __future__ import annotations

import tkinter as tk

from PIL import ImageTk

from freefall.actions import Action, POINTER_ACTIONS
from freefall.platform_win import make_click_through
from freefall.theme import GLOW, GLOW_HOT, NEAR_BLACK, ORANGE, TEXT
from freefall.visuals import make_status_strip


class LiveOverlay:
    def __init__(self, master: tk.Tk | None = None) -> None:
        self.master = master
        self.win: tk.Toplevel | None = None
        self.canvas: tk.Canvas | None = None
        self.status_var = tk.StringVar(value="Freefall idle")
        self._visible = False
        self._strip_photo = None

    def ensure(self) -> None:
        if self.win is not None:
            return
        self.win = tk.Toplevel(self.master) if self.master else tk.Toplevel()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        try:
            self.win.attributes("-transparentcolor", "magenta")
            bg = "magenta"
        except tk.TclError:
            bg = NEAR_BLACK
            try:
                self.win.attributes("-alpha", 0.85)
            except tk.TclError:
                pass
        self.win.configure(bg=bg)
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        self.win.geometry(f"{sw}x{sh}+0+0")
        self.canvas = tk.Canvas(self.win, width=sw, height=sh, bg=bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.win.update_idletasks()
        make_click_through(self.win)
        self.hide()

    def show_action(self, action: Action | None, status: str, mode: str = "live") -> None:
        self.ensure()
        assert self.win is not None and self.canvas is not None
        self.canvas.delete("all")
        sw = self.win.winfo_screenwidth()
        strip = make_status_strip(sw, 56)
        self._strip_photo = ImageTk.PhotoImage(strip)
        self.canvas.create_image(0, 0, image=self._strip_photo, anchor="nw")
        mode_label = {"dry_run": "DRY RUN", "guide": "GUIDE", "live": "LIVE"}.get(mode, mode.upper())
        self.canvas.create_text(
            16, 18, anchor="w", fill=GLOW_HOT, font=("Segoe UI", 13, "bold"),
            text=f"Freefall  ·  {mode_label}",
        )
        self.canvas.create_text(
            16, 40, anchor="w", fill=TEXT, font=("Segoe UI", 11),
            text=status[:140],
        )
        if action and action.x is not None and action.y is not None and action.type in POINTER_ACTIONS:
            x, y, r = action.x, action.y, 30
            self.canvas.create_oval(x - r - 10, y - r - 10, x + r + 10, y + r + 10, outline=ORANGE, width=8)
            self.canvas.create_oval(x - r, y - r, x + r, y + r, outline=GLOW, width=3)
            self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4, fill=GLOW_HOT, outline="")
            self.canvas.create_line(x - r - 14, y, x + r + 14, y, fill=ORANGE, width=2)
            self.canvas.create_line(x, y - r - 14, x, y + r + 14, fill=ORANGE, width=2)
            label = action.guide_text()[:80]
            self.canvas.create_rectangle(
                x + 38, y - 16, x + 38 + 8 * len(label) + 16, y + 14,
                fill=NEAR_BLACK, outline=GLOW,
            )
            self.canvas.create_text(x + 46, y, anchor="w", fill=TEXT, font=("Segoe UI", 11), text=label)
        self.win.deiconify()
        self.win.lift()
        self._visible = True
        self.win.update_idletasks()

    def hide(self) -> None:
        if self.win is not None:
            self.win.withdraw()
        self._visible = False

    def destroy(self) -> None:
        if self.win is not None:
            self.win.destroy()
            self.win = None
            self.canvas = None
            self._strip_photo = None
