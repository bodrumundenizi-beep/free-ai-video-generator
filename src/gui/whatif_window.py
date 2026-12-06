"""Make a 3D what-if video (5.7): type a what-if, the app looks up the facts on Wikipedia, the
Smart writer says what would happen step by step from those facts only, and the steps are acted
out in a 3D place with a narrator and captions. Everything but the Wikipedia search runs here.

Step 1 writes the story and shows it with its sources (a step the facts don't back says so,
and stays). Step 2 draws the video.
"""
from __future__ import annotations

import os
import queue
import re
import subprocess
import threading
import time
import traceback

from gui.base import *  # noqa: F401,F403  (customtkinter, colours, Card, centre_on, writer...)
from gui.base import asset_path, centre_on, default_output_dir
from vidgen import voices
from gui.texture_picker import TexturePicker
from vidgen import explainer
from vidgen.explainer import SETS, SIZE as TALL_SIZE, WIDE as WIDE_SIZE, ExplainerError, textures, whatif
from vidgen.promo import browser, sound

AUTO = "Choose for me"
SHORT, LONG = "Short", "Long (~5 min)"
TALL, WIDE_SHAPE = "Tall 9:16", "Wide 16:9"


def default_shape(story) -> str:
    """Long videos are for normal YouTube (wide), short ones for Shorts (tall); the user can change it."""
    return WIDE_SHAPE if isinstance(story, whatif.LongStory) else TALL
EXAMPLES = ("What if you dived too deep?", "What if a driver ran a red light?",
            "What if you mixed bleach and ammonia?", "What if your heart beat twice as fast?",
            "What if an asteroid hit the Earth?", "What if you got lost in the desert?")
BROWSERS_HINT = ("3D videos are drawn by a web browser, offline: install Google Chrome or "
                 "Brave (both free), then try again. Microsoft Edge works too.")


def place_name(set_name: str) -> str:
    return set_name[:1].upper() + set_name[1:]


class WhatIfDialog(ctk.CTkToplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Make a 3D what-if video")
        self.configure(fg_color=MAIN_BG)
        self.transient(app)
        self.geometry("760x820")
        self.minsize(680, 600)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.busy = False
        self.stop = threading.Event()
        self.events: queue.Queue = queue.Queue()
        self.story: whatif.Story | None = None
        self.result = ""

        outer = ctk.CTkScrollableFrame(self, fg_color=MAIN_BG)
        outer.pack(fill="both", expand=True, padx=8, pady=8)
        ctk.CTkLabel(outer, text="Make a 3D what-if video", font=self.app.font_title, text_color=TEXT,
                     anchor="w").pack(fill="x", padx=12, pady=(6, 0))
        ctk.CTkLabel(outer, text="Type a what-if. The app looks up the facts on Wikipedia, the Smart "
                                 "writer works out what would happen from those facts only, and it "
                                 "is acted out in 3D. Only the search words leave this PC.",
                     font=self.app.font_tiny, text_color=TEXT_DIM, anchor="w", justify="left",
                     wraplength=680).pack(fill="x", padx=12, pady=(0, 10))
        self._ask_card(outer)
        self._story_card(outer)
        self._make_card(outer)
        self.after(120, self._poll)
        centre_on(self, app)
        self.question.focus_set()

    # -- layout -------------------------------------------------------------------------
    def _card(self, parent, title, line=""):
        card = Card(parent)
        card.pack(fill="x", padx=6, pady=(0, 10))
        ctk.CTkLabel(card, text=title, font=self.app.font_bold, text_color=TEXT,
                     anchor="w").pack(fill="x", padx=16, pady=(12, 0))
        if line:
            ctk.CTkLabel(card, text=line, font=self.app.font_tiny, text_color=TEXT_DIM,
                         anchor="w", justify="left", wraplength=660).pack(fill="x", padx=16)
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=16, pady=(8, 14))
        return card, body

    def _button(self, parent, text, command, accent=False, width=150):
        return ctk.CTkButton(parent, text=text, width=width, height=34, corner_radius=4,
                             font=self.app.font_bold if accent else self.app.font_body,
                             fg_color=ACCENT if accent else FIELD_BG,
                             hover_color=ACCENT_HOVER if accent else CARD_HOVER,
                             text_color=ACCENT_TEXT if accent else TEXT,
                             text_color_disabled=ACCENT_TEXT if accent else TEXT_DIM,
                             border_width=0 if accent else 1, border_color=FIELD_BORDER,
                             command=command)

    def _ask_card(self, parent):
        _card, body = self._card(parent, "1. Your what-if")
        self.question = ctk.CTkEntry(body, height=36, corner_radius=4, font=self.app.font_body,
                                     fg_color=FIELD_BG, border_color=FIELD_BORDER, text_color=TEXT,
                                     placeholder_text="What if you got stuck in an elevator?")
        self.question.pack(fill="x")
        self.question.bind("<Return>", lambda _e: self.write())
        chips = ctk.CTkFrame(body, fg_color="transparent")
        chips.pack(fill="x", pady=(8, 0))
        for i, idea in enumerate(EXAMPLES):
            ctk.CTkButton(chips, text=idea, height=26, corner_radius=13, font=self.app.font_tiny,
                          fg_color=FIELD_BG, hover_color=CARD_HOVER, text_color=TEXT_MUTED,
                          border_width=1, border_color=FIELD_BORDER,
                          command=lambda t=idea: self._example(t)).grid(row=i // 3, column=i % 3, sticky="w",
                                                                        padx=(0, 6), pady=(0, 6))
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x", pady=(4, 0))
        ctk.CTkLabel(row, text="Place", font=self.app.font_body, text_color=TEXT_MUTED).pack(side="left", padx=(0, 8))
        self.var_place = ctk.StringVar(value=AUTO)
        ctk.CTkOptionMenu(row, values=[AUTO, *map(place_name, SETS)], variable=self.var_place, width=170,
                          height=30, corner_radius=4, font=self.app.font_body, fg_color=FIELD_BG,
                          button_color=FIELD_BG, button_hover_color=CARD_HOVER, text_color=TEXT,
                          dropdown_fg_color=CARD_BG, dropdown_text_color=TEXT,
                          dropdown_hover_color=CARD_HOVER, dropdown_font=self.app.font_body,
                          dynamic_resizing=False).pack(side="left")
        self.var_length = ctk.StringVar(value=SHORT)
        ctk.CTkSegmentedButton(row, values=[SHORT, LONG], variable=self.var_length, font=self.app.font_body,
                               selected_color=ACCENT, selected_hover_color=ACCENT_HOVER).pack(side="left", padx=(12, 0))
        self.write_button = self._button(row, "Write the story", self.write, accent=True, width=170)
        self.write_button.pack(side="right")
        self.write_status = ctk.CTkLabel(body, text="", font=self.app.font_tiny, text_color=TEXT_DIM,
                                         anchor="w", justify="left", wraplength=660)
        self.write_status.pack(fill="x", pady=(8, 0))

    def _story_card(self, parent):
        self.story_frame, body = self._card(parent, "2. What happens",
                                            "Each step comes from the facts under it. When the facts "
                                            "don't cover something, the step says so honestly.")
        self.story_frame.pack_forget()
        self.steps_box = ctk.CTkFrame(body, fg_color="transparent")
        self.steps_box.pack(fill="x")
        self.sources = ctk.CTkLabel(body, text="", font=self.app.font_tiny, text_color=TEXT_DIM,
                                    anchor="w", justify="left", wraplength=660)
        self.sources.pack(fill="x", pady=(8, 0))

    def _make_card(self, parent):
        self.make_frame, body = self._card(parent, "3. Make the video")
        self.make_frame.pack_forget()
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x")
        self.var_music = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(row, text="Music", variable=self.var_music, font=self.app.font_body,
                        text_color=TEXT_MUTED, checkbox_width=18, checkbox_height=18,
                        border_width=1).pack(side="left")
        self.var_shape = ctk.StringVar(value=TALL)
        ctk.CTkSegmentedButton(row, values=[TALL, WIDE_SHAPE], variable=self.var_shape, font=self.app.font_body,
                               selected_color=ACCENT, selected_hover_color=ACCENT_HOVER).pack(side="left", padx=(12, 0))
        self.stop_button = self._button(row, "Stop", self.stop_making, width=90)
        self.stop_button.pack(side="right", padx=(6, 0))
        self.stop_button.configure(state="disabled")
        self.make_button = self._button(row, f"{self.app.icon('play')}   Make video", self.make,
                                        accent=True, width=170)
        self.make_button.pack(side="right")
        look_row = ctk.CTkFrame(body, fg_color="transparent")
        look_row.pack(fill="x", pady=(8, 0))
        self.look_label = ctk.CTkLabel(look_row, text="Textures: Auto", font=self.app.font_body,
                                       text_color=TEXT_MUTED, anchor="w")
        self.look_label.pack(side="left")
        self._button(look_row, "Change textures...", self.pick_textures, width=160).pack(side="right")
        self.looks: dict = {}
        self.var_short_honest = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(body, text="Say \"the facts don't say\" lines short (they can come up a lot)",
                        variable=self.var_short_honest, font=self.app.font_body, text_color=TEXT_MUTED,
                        checkbox_width=18, checkbox_height=18, border_width=1).pack(anchor="w", pady=(8, 0))
        self.progress = ctk.CTkProgressBar(body, height=6, corner_radius=3, progress_color=ACCENT)
        self.progress.set(0)
        self.progress.pack(fill="x", pady=(10, 0))
        self.status = ctk.CTkLabel(body, text="", font=self.app.font_tiny, text_color=TEXT_DIM,
                                   anchor="w", justify="left", wraplength=660)
        self.status.pack(fill="x", pady=(6, 0))
        self.done_row = ctk.CTkFrame(body, fg_color="transparent")
        self._button(self.done_row, "Show in folder", self.open_folder, width=140).pack(side="left")

    def pick_textures(self):
        if self.story is None:
            return
        parts = self.story.parts if isinstance(self.story, whatif.LongStory) else [self.story]
        places = list(dict.fromkeys(p.set for p in parts))

        def done(picks):
            self.looks = {p: v for p, v in picks.items() if v}
            changed = sum(len(v) for v in self.looks.values())
            self.look_label.configure(text=f"Textures: Auto, {changed} changed" if changed else "Textures: Auto")

        TexturePicker(self, self.app, places, self.looks, done)

    def _example(self, text):
        self.question.delete(0, "end")
        self.question.insert(0, text)

    # -- step 1: the story --------------------------------------------------------------
    def write(self):
        if self.busy:
            return
        question = self.question.get().strip()
        if not question:
            self.write_status.configure(text="Type a what-if first.", text_color=ERR_COLOR)
            return
        ok, why = writer.ready()
        if not ok:
            self.write_status.configure(text=why, text_color=ERR_COLOR)
            return
        place = self.var_place.get()
        chosen = place.lower() if place != AUTO else None
        gpu, stop, long = bool(self.app.var_writer_gpu.get()), self.stop, self.var_length.get() == LONG
        stop.clear()
        self._set_busy(True)
        self.write_status.configure(text="Looking up the facts and working out what would happen"
                                         + (" (a long video takes a few minutes)..." if long else "..."),
                                    text_color=TEXT_DIM)

        def say(text):
            self.events.put(("write_status", text))

        def worker():
            try:
                with writer.Session(stop.is_set, gpu=gpu) as session:
                    story = (whatif.write_long(question, session, chosen, status=say) if long
                             else whatif.write(question, session, chosen))
                whatif.check(story, stop.is_set, say)
                self.events.put(("written", story))
            except writer.Stopped:
                self.events.put(("write_failed", "Stopped."))
            except (writer.WriterError, ExplainerError) as exc:
                self.events.put(("write_failed", str(exc)))
            except Exception:  # noqa: BLE001 - a thread must not die silently
                self.events.put(("write_failed", "The Smart writer hit a problem: "
                                 + traceback.format_exc().strip().splitlines()[-1]))

        threading.Thread(target=worker, daemon=True).start()

    def _written(self, story: whatif.Story | whatif.LongStory):
        self.story = story
        long = isinstance(story, whatif.LongStory)
        parts = story.parts if long else [story]
        places = ", ".join(dict.fromkeys(place_name(p.set) for p in parts))
        # a long story keeps each part's place unless the user picks one for the whole video
        self.var_place.set(AUTO if long else place_name(story.set))
        self.var_shape.set(default_shape(story))
        self.looks = {}
        self.look_label.configure(text="Textures: Auto (" + textures.CREDIT.split(": ", 1)[1] + ")")
        unsure, honest = sum(sum(p.doubts) for p in parts), whatif.honest_steps(story)
        self.write_status.configure(text=(f"{len(parts)} parts. Places: {places}. Pick one place above for the "
                                          "whole video, or press Make video." if long else
                                          f"Place: {places}. Change it above and press Make video, or write it again.")
                                         + (f" {unsure} step{'s' * (unsure > 1)} in yellow may go beyond "
                                            "the facts: check before making the video." if unsure else "")
                                         + (f" {honest} steps say the facts don't cover something, so the video "
                                            "may say that a lot: you can have it said short under 3."
                                            if honest >= 3 else ""),
                                    text_color=OK_COLOR)
        for child in self.steps_box.winfo_children():
            child.destroy()
        for part in parts:
            if long:
                ctk.CTkLabel(self.steps_box, text=part.title, font=self.app.font_bold, text_color=TEXT,
                             anchor="w").pack(fill="x", pady=(10, 2))
            self._steps(part)
        self.sources.configure(text="Facts from Wikipedia (CC BY-SA 4.0): " + ", ".join(story.pages) if story.pages else "")
        self.story_frame.pack(fill="x", padx=6, pady=(0, 10))
        self.make_frame.pack(fill="x", padx=6, pady=(0, 10))

    def _steps(self, story: whatif.Story):
        for n, step in enumerate(story.chain, 1):
            backed = bool(step.get("because"))
            doubt = backed and n <= len(story.doubts) and story.doubts[n - 1]
            line = ctk.CTkFrame(self.steps_box, fg_color="transparent")
            line.pack(fill="x", pady=2)
            ctk.CTkLabel(line, text=f"{n}.", width=22, font=self.app.font_body, text_color=TEXT_MUTED,
                         anchor="nw").pack(side="left", anchor="n")
            honest = "facts" in step["text"].lower()   # it says so itself: "The facts don't say..."
            note = "" if (backed and not doubt) or (not backed and honest) else (
                "   (check this: not clearly in the facts below)" if doubt else "   (the facts don't say)")
            ctk.CTkLabel(line, text=step["text"] + note, font=self.app.font_body,
                         text_color=WARN_COLOR if doubt else TEXT if backed else TEXT_DIM,
                         anchor="w", justify="left", wraplength=600).pack(side="left", fill="x")
            if backed:   # the facts behind it, on hover-free text: the user can check them
                facts = "  ".join(f"[{i}] {story.facts[i - 1]}" for i in step["because"] if i <= len(story.facts))
                ctk.CTkLabel(self.steps_box, text=facts, font=self.app.font_tiny, text_color=TEXT_DIM,
                             anchor="w", justify="left", wraplength=620).pack(fill="x", padx=(24, 0))

    # -- step 2: the video --------------------------------------------------------------
    def make(self):
        if self.busy or self.story is None:
            return
        if browser.find() is None:
            self.status.configure(text=BROWSERS_HINT, text_color=ERR_COLOR)
            return
        place = self.var_place.get()
        if place != AUTO and place.lower() in SETS:
            self.story.set = place.lower()
        story, stop = self.story, self.stop
        out = self._out_path(story.question.rstrip("?") + (" (long)" if isinstance(story, whatif.LongStory) else ""))
        music_dir = asset_path("music")
        # "cinematic" picks the dramatic tracks
        music = sound.pick_music("cinematic", music_dir) if self.var_music.get() and music_dir else None
        effects = asset_path("sfx")
        size = WIDE_SIZE if self.var_shape.get() == WIDE_SHAPE else TALL_SIZE
        short_honest, looks = bool(self.var_short_honest.get()), self.looks
        drawing = DRAWING_3D.get(self.app.var_drawing_3d.get(), "auto")
        voice = voices.persona(self.app.var_voice.get()).id
        stop.clear()
        self._set_busy(True)
        self.done_row.pack_forget()
        self.progress.set(0)
        self.status.configure(text="Reading the lines out...", text_color=TEXT_DIM)
        began = time.monotonic()

        def progress(done, total):
            if done % 15 == 0 or done == total:
                self.events.put(("progress", (done, total, time.monotonic() - began)))

        def worker():
            try:
                whatif.make_video(story, out, voice_choice=voice, music=music, sfx_folder=effects,
                                  should_stop=stop.is_set, progress=progress, size=size, short_honest=short_honest,
                                  looks=looks, drawing=drawing)
                self.events.put(("made", out))
            except (writer.Stopped, browser.Stopped):
                self.events.put(("failed", "Stopped."))
            except (ExplainerError, browser.BrowserError, OSError, RuntimeError) as exc:
                self.events.put(("failed", str(exc)))
            except Exception:  # noqa: BLE001
                self.events.put(("failed", "Something went wrong: "
                                 + traceback.format_exc().strip().splitlines()[-1]))

        threading.Thread(target=worker, daemon=True).start()

    def _out_path(self, question) -> str:
        folder = os.path.dirname(self.app.var_output.get().strip()) or default_output_dir()
        os.makedirs(folder, exist_ok=True)
        safe = re.sub(r'[<>:"/\\|?*]+', "", question).strip(" ?.")[:80] or "What if"
        base = os.path.join(folder, safe)
        path, n = base + ".mp4", 2
        while os.path.exists(path):
            path, n = f"{base} {n}.mp4", n + 1
        return path

    def stop_making(self):
        self.stop.set()
        self.status.configure(text="Stopping...", text_color=TEXT_DIM)

    def _set_busy(self, busy):
        self.busy = busy
        self.write_button.configure(state="disabled" if busy else "normal")
        self.make_button.configure(state="disabled" if busy else "normal")
        self.stop_button.configure(state="normal" if busy else "disabled")

    def _poll(self):
        try:
            while True:
                kind, payload = self.events.get_nowait()
                if kind == "progress":
                    done, total, took = payload
                    self.progress.set(done / total)
                    left = took / done * (total - done) if done else 0
                    self.status.configure(text=f"Drawing frame {done} of {total} "
                                               f"(about {left:.0f} s left)...", text_color=TEXT_DIM)
                elif kind == "write_status":
                    self.write_status.configure(text=payload, text_color=TEXT_DIM)
                elif kind == "written":
                    self._set_busy(False)
                    self._written(payload)
                elif kind == "write_failed":
                    self._set_busy(False)
                    self.write_status.configure(text=payload, text_color=ERR_COLOR)
                elif kind == "made":
                    self._set_busy(False)
                    self.result = payload
                    self.progress.set(1)
                    drawn = f"  Drawn on: {explainer.last_drawn}" if explainer.last_drawn else ""
                    self.status.configure(text=f"Saved: {payload}{drawn}", text_color=OK_COLOR)
                    self.done_row.pack(fill="x", pady=(8, 0))
                    self.app.append_log(f"🎬 3D what-if video saved: {payload}{drawn}")
                elif kind == "failed":
                    self._set_busy(False)
                    self.progress.set(0)
                    self.status.configure(text=payload, text_color=ERR_COLOR)
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(120, self._poll)

    def open_folder(self):
        if self.result:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.result)])  # noqa: S603,S607

    def close(self):
        self.stop.set()
        self.destroy()
