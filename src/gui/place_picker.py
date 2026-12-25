"""The what-if window's place picker (5.8): every place with a small picture, found by typing. The photo
places are downloaded when the video is made, not when they are clicked."""
from __future__ import annotations

from PIL import Image

from gui.base import *  # noqa: F401,F403  (customtkinter, colours)
from vidgen.explainer import SETS, places

COLS, WIDE, TALL = 6, 105, 163


def find(text: str) -> list[str]:
    """The places whose name or words match every typed word; the hand-made ones first."""
    typed, library = text.lower().split(), places.library()
    return [n for n in [*SETS, *library]
            if all(any(t in s for s in [n, *library.get(n, {}).get("words", [])]) for t in typed)]


class PlacePicker(ctk.CTkToplevel):
    def __init__(self, owner, app, on_pick):
        super().__init__(owner)
        self.app, self.on_pick = app, on_pick
        self.title("Choose a place")
        self.configure(fg_color=MAIN_BG)
        self.transient(owner)
        self.geometry("860x720")
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 4))
        self.search = ctk.CTkEntry(top, placeholder_text="Search: beach, night, school...", width=300)
        self.search.pack(side="left")
        self.search.bind("<KeyRelease>", lambda _e: self._show())
        ctk.CTkButton(top, text="Choose for me", width=130, fg_color=ACCENT, text_color=ACCENT_TEXT,
                      command=lambda: self._pick("")).pack(side="right")
        self.box = ctk.CTkScrollableFrame(self, fg_color=CARD_BG)
        self.box.pack(fill="both", expand=True, padx=14, pady=6)
        ctk.CTkLabel(self, text=places.CREDIT + ". A place is a few MB, downloaded once, when a video needs it.",
                     font=app.font_tiny, text_color=TEXT_DIM).pack(anchor="w", padx=14, pady=(0, 10))
        self.images, self.buttons = {}, {}
        for n in find(""):
            try:
                self.images[n] = ctk.CTkImage(Image.open(places.thumb(n)), size=(WIDE, TALL)) if n not in SETS else None
            except OSError:
                self.images[n] = None
            self.buttons[n] = ctk.CTkButton(self.box, text=n[:1].upper() + n[1:], image=self.images[n], compound="top", width=WIDE + 18,
                                            height=TALL + 34 if self.images[n] else 34, fg_color=FIELD_BG, hover_color=CARD_HOVER,
                                            text_color=TEXT, font=app.font_tiny, command=lambda n=n: self._pick(n))
        self._show()
        self.search.focus_set()

    def _show(self):
        shown = find(self.search.get())
        for b in self.buttons.values():
            b.grid_forget()
        plain = [n for n in shown if n in SETS]   # the hand-made places have no picture: small buttons on top
        start = -(-len(plain) // COLS)
        for i, n in enumerate(plain):
            self.buttons[n].grid(row=i // COLS, column=i % COLS, padx=3, pady=3)
        for i, n in enumerate(n for n in shown if n not in SETS):
            self.buttons[n].grid(row=start + i // COLS, column=i % COLS, padx=3, pady=3)

    def _pick(self, name):
        self.on_pick(name)
        self.destroy()
