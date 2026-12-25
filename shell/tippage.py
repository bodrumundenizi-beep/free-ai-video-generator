"""Show it on my PC behind the app (5.8). Finding the page, recording it, clicking, and putting every setting back is
5.7's own code (gui/tips.py); here are only the stand-ins for its windows: the page's note, the bar and the card.

One recording at a time, on a thread of its own that is what the window's thread was in 5.7. It holds the line of
heavy work from planning to cutting, so nothing else is made while the screen is recorded."""
import heapq
import itertools
import threading
import time
import traceback

import storyboard as sb
import tutorials

_now = None          # the one recording that runs
_ready = False       # 5.7's module has its stand-ins
BACK_WAIT = 25       # s the window waits for the setting to be put back before it comes back anyway


def _tips():
    """5.7's module, with its windows replaced by the page, the bar and the card."""
    global _ready
    import gui.tips as gt
    from vidgen import drive, screen

    if _ready:
        return gt
    gt.GuideBox, gt.FlipDialog, gt.TipSession = Box, _flip, _session_class(gt)
    gt.report_tip_failure = lambda app, text: app.failed(text)
    recorder = screen.Recorder

    class Tied(recorder):   # Windows ends ffmpeg with this program, however that ends
        def __init__(self, *args, popen=tutorials._tied, **kw):
            super().__init__(*args, popen=popen, **kw)
    screen.Recorder = Tied
    glide = drive.Driver.glide

    def clear(self, x, y):   # the bar is never between the mouse and what it clicks
        if _now is not None:
            _now.clear_of(x, y)
        glide(self, x, y)
    drive.Driver.glide = clear
    _ready = True
    return gt


class _Is:
    """A setting as 5.7's code reads it: .get()."""
    def __init__(self, value):
        self.value = value

    def get(self, *_a):
        return self.value


class _Nothing:
    def __getattr__(self, _name):
        return lambda *a, **k: None


class Run:
    """5.7's app, as far as a recording asks for it."""

    def __init__(self, msg):
        import gui.base as base

        st = base.load_settings()
        self.msg, self.text = msg, " ".join((msg.get("text") or "").split())
        self.wide = bool(msg.get("wide"))
        self.var_aspect, self.var_resolution = _Is("16:9" if self.wide else "9:16"), _Is(st.get("resolution") or "Full HD")
        self.var_hook = _Is(bool(msg.get("hook", True)))
        self._cond, self._todo, self._count = threading.Condition(), [], itertools.count()
        self.over, self.small, self.rect, self.placed = False, False, None, threading.Event()
        self.page = self.answer = self.box = None
        self.stopping, self.plan = False, []

    # -- the window's thread --
    def after(self, ms, fn):
        with self._cond:
            heapq.heappush(self._todo, (time.monotonic() + ms / 1000, next(self._count), fn))
            self._cond.notify()

    def call_soon(self, fn, ms=0):
        self.after(ms, fn)

    def loop(self):
        while not self.over:
            with self._cond:
                if not self._todo:
                    self._cond.wait(0.5)
                    continue
                wait = self._todo[0][0] - time.monotonic()
                if wait > 0:
                    self._cond.wait(min(wait, 0.5))
                    continue
                fn = heapq.heappop(self._todo)[2]
            try:
                fn()
            except Exception:  # noqa: BLE001 - told on the page, and everything is put back
                traceback.print_exc()
                self.broke("The app hit a problem: " + traceback.format_exc().strip().splitlines()[-1])

    def broke(self, text):
        s = self.page.session if self.page else None
        if s is not None and s.phase != "done":
            try:
                s.fail(text)
                return
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        self.failed(text)
        self.end(text, "bad")

    # -- the page --
    def say(self, text, tone="", busy=True, plan=None):
        if plan is not None:
            self.plan = plan
        sb.core.send(self.msg, type="tip", note=text, tone=tone, busy=busy, plan=self.plan)

    def append_log(self, text):
        sb.core.log(self.msg, text)

    def failed(self, text):
        """A tip that couldn't be recorded: a card, with ffmpeg's own words in the report."""
        from vidgen import screen

        detail = f"{text}\n\nScreen recording: {screen.LAST_FAILURE}" if screen.LAST_FAILURE else text
        sb.core.send(self.msg, type="problem", title="Show it on my PC couldn't record", text=text, detail=detail)

    def end(self, text="", tone=""):
        """Nothing is recorded any more: what the user changed is back, and so is the window."""
        if self.over:
            return
        self.over = True
        if self.page and self.page.session is None and self.page.page_hwnd:   # opened to read its buttons
            from vidgen import drive
            drive.close(self.page.page_hwnd)
        self.deiconify(wait=False)
        self.say(text, tone, busy=False)
        with self._cond:
            self._cond.notify()

    # -- the window becomes the bar, and comes back --
    def iconify(self):
        self.placed.clear()
        self.small = True
        sb.core.send(self.msg, type="tut_shrink", hwnd="0", height=84)
        self.placed.wait(6)
        self.bar("One moment...", "Keep your hands off the mouse while the app finds the page.")

    def deiconify(self, wait=True):
        """Back to the full window, but not before the app has put its switch back: it needs the page in front."""
        if not self.small:
            return
        self.small = False
        s = self.page.session if self.page else None

        def back():
            if wait and s is not None:
                s.back.wait(BACK_WAIT)
            sb.core.send(self.msg, type="tut_over")
        if wait:
            threading.Thread(target=back, daemon=True).start()
        else:
            back()

    def bar(self, text, line="", buttons=(), head=""):
        sb.core.send(self.msg, type="tut_bar", head=head, text=text, line=line, buttons=[list(b) for b in buttons], dot=True)

    def clear_of(self, x, y):
        r = self.rect
        if self.small and r and r[0] - 20 <= x < r[0] + r[2] + 20 and r[1] - 20 <= y < r[1] + r[3] + 20:
            self.placed.clear()
            sb.core.send(self.msg, type="tut_move")
            self.placed.wait(3)


class Box:
    """5.7's guide box, on the bar: what to do now, Next and Cancel."""

    def __init__(self, app, rect, on_next, on_cancel):
        self.app, self.next, self.cancel = app, on_next, on_cancel
        app.box = self
        s = app.page.session
        if s is not None and s.hwnd:   # on the screen the page is on, whichever that is
            from vidgen import drive, igpu
            if igpu.ON:
                igpu.note("tip window", f"{s.hwnd} {drive.window_class(s.hwnd)} {drive.exe(s.hwnd)}")
            app.placed.clear()
            sb.core.send(app.msg, type="tut_on", hwnd=str(s.hwnd))
            app.placed.wait(3)

    def show(self, text, button="Next", waiting=False):
        s, lines = self.app.page.session, text.split("\n")
        first, rest = lines[0], "   ".join(lines[1:])
        if not rest and first.endswith(".)") and " (" in first:   # one line in bold, the rest under it
            first, rest = first[:-1].split(" (", 1)
        elif not rest and ". " in first and len(first) > 60:
            first, rest = first.split(". ", 1)
            first += "."
        nav = len(s.nav) if s else 0
        steps = len(s.tip.steps) if s and s.phase == "record" else 0
        head = f"Step {s.step - nav + 1} of {steps - nav}" if steps and s.step >= nav else ""
        self.app.bar(first, rest, [("cancel", "Cancel", ""), ("next", button, "main")], head)

    def destroy(self):
        self.app.box = None
        self.app.bar("One moment...")


def _flip(app, tip, answer):
    """5.7's FlipDialog as a card. No: the user clicks it, as before."""
    was, to = tip.auto.state.lower(), tip.auto_to.lower()
    app.answer = answer
    app.say("Waiting for your answer...")
    sb.core.send(app.msg, type="tip_front")   # Windows' own page is in front of the app since it was read
    sb.core.send(app.msg, type="ask", title="OK to change this?", yes="Yes", no="No", danger=False, cmd="tip_answer", args={"yes": True},
                 no_args={"yes": False},
                 text=f"For the video the app will turn {tip.auto.name} {to} itself, then back {was} right after, and check it. "
                      "Nothing else is changed.\n\nNo: you click it yourself.")


def _page_class(gt):
    dialog = gt.TipDialog

    class Page:
        """5.7's "Show it on my PC" window without the window: its own functions, this page's answers."""
        plan, preflight, after_check, page_buttons = dialog.plan, dialog.preflight, dialog.after_check, dialog.page_buttons
        _show, _record = dialog.show_plan, dialog.record

        def __init__(self, run):
            self.app = run
            self.ask, self.var_hook, self.record_button, self.preview = _Is(run.text), run.var_hook, _Nothing(), _Nothing()
            self.planned, self.session, self.checked = None, None, False
            self.page_hwnd, self.opened_more, self.page_states = 0, None, {}
            self.last = False
            self.grab_release = self.withdraw = self.deiconify = self.lift = self.focus_force = self.destroy = lambda: None

        def attributes(self, *_a):
            pass

        def winfo_exists(self):
            return not self.app.over

        def say(self, text, colour=gt.TEXT_DIM):
            if self.app.over:
                return
            tone = "bad" if colour == gt.ERR_COLOR else "warn" if colour == gt.WARN_COLOR else ""
            if tone == "bad" or self.last:   # nothing is recorded after this
                self.app.end(text, tone)
            else:
                self.app.say(text, tone)

        def stopped(self):
            """Stop was pressed while it planned: it ends at the next step, when nothing runs any more."""
            if self.app.stopping:
                self.app.end("Stopped. Nothing was recorded.")
            return self.app.stopping

        def record(self):
            if not self.stopped():
                self._record()

        def show_plan(self, tip, note, then=None):
            if self.stopped():
                return
            if tip is not None:
                place = gt.winmap.BY_ID.get(tip.key)
                where = "Windows search" if tip.key == "search" else place.name if place else tip.title
                self.app.plan = [f"Opens {where}", *(s.guide for s in tip.steps)]
            self._show(tip, note, then)

    return Page


def _session_class(gt):
    session = gt.TipSession

    class Session(session):
        def __init__(self, *args, **kw):
            super().__init__(*args, **kw)
            self.back = threading.Event()   # what the app changed is back as it was
            self.going_back = False         # 5.7's "flipped" is off again before the switch is back

        def put_back_switch(self):
            if not self.flipped:
                if not self.going_back:   # nothing was changed
                    self.back.set()
                return
            self.going_back = True
            try:
                super().put_back_switch()
            finally:
                self.back.set()

        def track_clicks(self):
            """The bar lies over the recorded window: a click on it is no click on the page."""
            before, r = len(self.clicks), self.app.rect
            super().track_clicks()
            if len(self.clicks) > before and r:
                _t, x, y = self.clicks[-1]
                if r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]:
                    self.clicks.pop()

        def bring_back(self):
            self.dialog.last = True   # cancelled or failed: the next words are the last ones

        def cut(self):
            self.app.say("Cutting the recording into scenes...")
            super().cut()

        def use(self, text):
            """The recording as a video of its own, opened in the Storyboard, as 5.7 did."""
            from vidgen import projects

            pid, title = projects.new_id(), self.text[:1].upper() + self.text[1:]
            projects.save(pid, {"script": text, "title": title[:80],
                                "settings": {"aspect": self.app.var_aspect.get()}})
            self.app.append_log("🎬 The recording is in the Storyboard: check it, then Make video.")
            sb.core.send(self.app.msg, type="tip_made", project=pid)
            self.app.end("Recorded. It is in the Storyboard: check it, then press Make video.", "good")

    return Session


# --- the page's commands ------------------------------------------------------------------------------------------
def open_(msg):
    from vidgen import tiplist

    sb.core.send(msg, type="tip_list", groups=[[name, list(texts)] for name, texts in tiplist.groups()])


def record(msg):
    """{text, hook, wide}: plan, ask, record, put back, cut."""
    global _now

    def no(text):
        sb.core.send(msg, type="tip", note=text, tone="bad", busy=False, plan=[])
    if _now is not None and not _now.over and _now.msg.get("tab") == msg.get("tab"):   # pressed twice
        return
    if not " ".join((msg.get("text") or "").split()):
        no("Type a tip first, or pick a ready-made one.")
        return
    if _now is not None or tutorials._runs or sb.core._line:
        no("Something is being made right now. Recording needs the screen for itself: try again when it is done.")
        return
    run = _now = Run(msg)
    run.say("Checking that this PC can record the screen...", plan=[])
    threading.Thread(target=_line, args=(run,), daemon=True).start()


def _line(run):
    global _now

    def work(_m):
        run.page = _page_class(_tips())(run)
        run.after(0, run.page.record)
        run.loop()
        s = run.page.session
        if s is not None and (s.flipped or s.going_back):   # still being switched back
            s.back.wait(BACK_WAIT)
    try:
        sb.core.run_heavy(run.msg, work, quiet=True)
    finally:
        run.end()
        _now = None


def answer(msg):
    run = _now
    if run is not None and run.answer:
        go, run.answer = run.answer, None
        run.after(0, lambda: go(bool(msg.get("yes"))))


def stop(msg):
    """Stop on the page (while it plans), or the tab was closed."""
    run = _now
    if run is None or run.msg.get("tab") != msg.get("tab"):
        return

    def now():
        s = run.page.session if run.page else None
        if s is None:
            run.stopping = True
            if run.answer is not None:   # it waits for the user, nothing runs
                run.end("Stopped. Nothing was recorded.")
            elif not run.over:
                run.say("Stopping...")
        elif s.phase in ("record", "auto"):
            s.cancel()
    run.after(0, now)


def placed(msg):
    run = _now
    if run is not None and run.msg.get("tab") == msg.get("tab"):
        run.rect = tuple(msg.get("rect") or ()) or None
        run.placed.set()
    else:
        tutorials.placed(msg)


def press(msg):
    run = _now
    if run is None or run.msg.get("tab") != msg.get("tab"):
        tutorials.press(msg)
        return
    box = run.box
    if box is not None:
        run.after(0, box.next if msg.get("key") == "next" else box.cancel)


def close(msg):
    stop(msg)


def finish():
    """The app closes in the middle of a recording: it ends, and what was changed in Windows is put back now. What
    can't be put back in time is written down (putback): the next start does it."""
    run = _now
    s = run.page.session if run is not None and run.page else None
    if s is None:
        return
    s.phase, run.over = "done", True
    for recorder in (s.recorder, s.intro_recorder):
        if recorder is not None:
            try:
                recorder.process.kill()
            except OSError:
                pass
    s.restore()
    s.put_back_switch()
    s.back.wait(5)   # it was already on its way back


sb.COMMANDS.update(tip_open=open_, tip_record=record, tip_stop=stop, tip_answer=answer, tut_placed=placed, tut_press=press)
