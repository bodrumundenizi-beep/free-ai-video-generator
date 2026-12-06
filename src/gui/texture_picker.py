"""The what-if window's texture picker (5.7): per place and per surface, Auto, code-drawn, or any
Poly Haven texture, chosen from previews. Picks are {place: {surface: texture id, or "" for
code-drawn}}; a picked texture is downloaded when the video is made, not when it's clicked."""
from __future__ import annotations

import io
import queue
import threading

from PIL import Image

from gui.base import *  # noqa: F401,F403  (customtkinter, colours)
from vidgen.explainer import textures

COLS, SHOWN, THUMB = 5, 40, 112


def place_name(name: str) -> str:
    return name[:1].upper() + name[1:]


def describe(place: str, surface: str, picks: dict) -> str:
    """What a surface will show: the user's pick, else Auto, else code-drawn."""
    tid = picks.get(place, {}).get(surface)
    if tid is None:
        tid = textures.AUTO.get(place, {}).get(surface)
        prefix = "Auto: "
    else:
        prefix = ""
    if not tid:
        return prefix + "drawn by the app"
    entry = textures.library().get(tid, {})
    size = f" ({entry['bytes'] / 1e6:.1f} MB to download)" if entry and not textures.have(tid) else ""
    return f"{prefix}{entry.get('name', tid)}{size}"


class TexturePicker(ctk.CTkToplevel):
    def __init__(self, owner, app, places: list[str], picks: dict, on_done):
        super().__init__(owner)
        self.app, self.places, self.picks, self.on_done = app, places, {p: dict(v) for p, v in picks.items()}, on_done
        self.title("Textures")
        self.configure(fg_color=MAIN_BG)
        self.transient(owner)
        self.geometry("820x760")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.surface: str | None = None
        self.images: dict[str, ctk.CTkImage] = {}
        self.loaded: queue.Queue = queue.Queue()

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 4))
        ctk.CTkLabel(top, text="Place", font=app.font_body, text_color=TEXT_MUTED).pack(side="left", padx=(0, 8))
        self.var_place = ctk.StringVar(value=place_name(places[0]))
        ctk.CTkOptionMenu(top, values=[place_name(p) for p in places], variable=self.var_place, width=170,
                          command=lambda _v: self._show_surfaces(), font=app.font_body,
                          fg_color=FIELD_BG, button_color=FIELD_BG, text_color=TEXT).pack(side="left")
        ctk.CTkButton(top, text="Back to Auto", width=120, fg_color=FIELD_BG, text_color=TEXT,
                      command=self._auto).pack(side="right")
        self.rows = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=6)
        self.rows.pack(fill="x", padx=14, pady=6)

        find = ctk.CTkFrame(self, fg_color="transparent")
        find.pack(fill="x", padx=14, pady=(6, 0))
        self.hint = ctk.CTkLabel(find, text="Press Choose next to a surface.", font=app.font_body,
                                 text_color=TEXT_MUTED, anchor="w")
        self.hint.pack(side="left")
        self.search = ctk.CTkEntry(find, placeholder_text="Search: wood, tiles, plaster...", width=260)
        self.search.pack(side="right")
        self.search.bind("<KeyRelease>", lambda _e: self._show_grid())
        self.grid_box = ctk.CTkScrollableFrame(self, fg_color=CARD_BG)
        self.grid_box.pack(fill="both", expand=True, padx=14, pady=6)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=14, pady=(0, 12))
        ctk.CTkLabel(bottom, text=textures.CREDIT + ". Previews come from polyhaven.com; a texture is "
                                   "downloaded when the video is made.",
                     font=app.font_tiny, text_color=TEXT_DIM).pack(side="left")
        ctk.CTkButton(bottom, text="Done", width=110, fg_color=ACCENT, text_color=ACCENT_TEXT,
                      command=self.close).pack(side="right")
        self._show_surfaces()
        self.after(100, self._poll)

    @property
    def place(self) -> str:
        return self.var_place.get().lower()

    def _show_surfaces(self):
        for child in self.rows.winfo_children():
            child.destroy()
        names = textures.surfaces(self.place)
        if not names:
            ctk.CTkLabel(self.rows, text="This place has no surfaces that can take a texture.",
                         font=self.app.font_body, text_color=TEXT_MUTED).pack(anchor="w", padx=10, pady=8)
        for s in names:
            row = ctk.CTkFrame(self.rows, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=3)
            ctk.CTkLabel(row, text=place_name(s), width=130, anchor="w", font=self.app.font_bold,
                         text_color=TEXT).pack(side="left")
            ctk.CTkLabel(row, text=describe(self.place, s, self.picks), anchor="w", font=self.app.font_body,
                         text_color=TEXT_MUTED).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(row, text="Drawn", width=70, fg_color=FIELD_BG, text_color=TEXT,
                          command=lambda s=s: self._pick(s, "")).pack(side="right", padx=(6, 0))
            ctk.CTkButton(row, text="Choose", width=80, fg_color=FIELD_BG, text_color=TEXT,
                          command=lambda s=s: self._choose(s)).pack(side="right")

    def _choose(self, surface):
        self.surface = surface
        self.hint.configure(text=f"Pick a texture for: {surface}")
        self._show_grid()

    def _show_grid(self):
        for child in self.grid_box.winfo_children():
            child.destroy()
        if not self.surface:
            return
        hits = textures.find(self.search.get(), textures.KIND.get(self.surface, ""), SHOWN)
        if not hits:
            ctk.CTkLabel(self.grid_box, text="No textures match.", text_color=TEXT_MUTED).grid(row=0, column=0, pady=10)
        for i, t in enumerate(hits):
            b = ctk.CTkButton(self.grid_box, text=t["name"], image=self.images.get(t["id"]), compound="top",
                              width=THUMB + 24, height=THUMB + 40, fg_color=FIELD_BG, text_color=TEXT,
                              font=self.app.font_tiny, command=lambda tid=t["id"]: self._pick(self.surface, tid))
            b.grid(row=i // COLS, column=i % COLS, padx=4, pady=4)
            b._tid = t["id"]
        missing = [t["id"] for t in hits if t["id"] not in self.images]
        if missing:
            threading.Thread(target=self._load, args=(missing,), daemon=True).start()

    def _load(self, ids):
        for tid in ids:
            data = textures.thumb(tid)
            if data:
                try:
                    img = Image.open(io.BytesIO(data)).convert("RGBA")
                    bg = Image.new("RGBA", img.size, (51, 51, 51, 255))   # the preview's see-through corners
                    self.loaded.put((tid, Image.alpha_composite(bg, img).convert("RGB")))
                except OSError:
                    pass

    def _poll(self):
        if not self.winfo_exists():
            return
        changed = False
        while not self.loaded.empty():
            tid, img = self.loaded.get()
            self.images[tid] = ctk.CTkImage(img, size=(THUMB, THUMB))
            changed = True
        if changed:
            for b in self.grid_box.winfo_children():
                if getattr(b, "_tid", None) in self.images:
                    b.configure(image=self.images[b._tid])
        self.after(150, self._poll)

    def _pick(self, surface, tid):
        self.picks.setdefault(self.place, {})[surface] = tid
        self._show_surfaces()

    def _auto(self):
        self.picks.pop(self.place, None)
        self._show_surfaces()

    def close(self):
        self.on_done(self.picks)
        self.destroy()
