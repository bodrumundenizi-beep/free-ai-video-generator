"""Tutorial on the engine's side (5.7's vidgen.tutorial): the windows to choose from, the check, the recording, "Do it
for me", the steps and the video.

The app has one window. While it records it is a small bar at the edge of the screen, and only the app itself can
shrink its window, hide it from the recording and put the other app in front. So: "tut_shrink" asks it to, "tut_placed"
says where the bar is, "tut_bar" is what the bar shows, "tut_press" a button pressed on it, "tut_over" gives the window
back, always after the screen recording has ended.

The recording can show more of the screen than the tutorial does: it stays in a temporary folder and goes with the tab."""
import ctypes
import os
import queue
import shutil
import tempfile
import threading
import time
import traceback

import storyboard as sb

_tabs = {}
_runs = {}                  # tab -> the recording that is going on (one at a time: it holds the line)
_in_use, _late = set(), set()   # recordings a video is being made from; those of closed tabs, deleted after it
PREFIX = "aivs-tutorial-rec-"
BROWSERS = "Tutorials are drawn by a web browser, offline: install Google Chrome or Brave (both free), then try again."
FRESH = 120                 # seconds a check of the window counts before it is made again
COUNT = 1.0                 # seconds between 3, 2 and 1


def _new():
    return {"windows": [], "hwnd": 0, "report": None, "at": 0.0, "busy": "", "note": "", "tone": "", "near": False, "job": "",
            "folder": "", "log": None, "removed": set(), "words": {}, "times": {}, "timeline": None, "info": "", "picks": {}}


def here(msg):
    return _tabs.setdefault(msg.get("tab"), _new())


def tell(msg, e):
    if _tabs.get(msg.get("tab")) is not e:
        return   # the tab was closed meanwhile
    r = e["report"]
    sb.core.send(msg, type="tut", windows=e["windows"], hwnd=e["hwnd"], busy=e["busy"], note=e["note"], tone=e["tone"], near=e["near"],
                 lines=[list(line) for line in r.lines] if r else [], checked=bool(r and r.ok), can_move=bool(r and r.ok and r.can_move))


def say(msg, e, note, tone="", near=False, **more):
    """``near``: the note belongs to the steps' own two links, so it is shown under them, not by Record."""
    e.update(note=note, tone=tone, near=near, **more)
    tell(msg, e)


def _thread(work, *args):
    threading.Thread(target=work, args=args, daemon=True).start()


# --- the app to show ------------------------------------------------------------------------------------------------
def open_(msg):
    from vidgen import localvoice

    ok, why = localvoice.ready()
    sb.core.send(msg, type="tut_voice", ok=ok, why=why)
    if not here(msg)["busy"]:
        refresh(msg)
    _thread(_old_recordings)


def refresh(msg):
    """The windows that are open now ({pid}: the app's own, left out), each with its icon."""
    e = here(msg)

    def work():
        from gui.tutorial_window import window_label
        from vidgen.tutorial import analyze

        found = []
        for w in analyze.windows(own_pid=msg.get("pid")):
            icon = ""
            try:
                picture = analyze.icon_of(w.hwnd)
                if picture is not None:
                    icon = _icon(picture)
            except Exception:  # noqa: BLE001 - a window without a picture is still a window
                pass
            found.append([str(w.hwnd), window_label(w), w.app, icon])
        sb.post(done, found)

    def done(found):
        e["windows"] = found
        if e["hwnd"] not in [int(w[0]) for w in found]:
            e.update(hwnd=int(found[0][0]) if found else 0, report=None)
        tell(msg, e)
    _thread(work)


def _icon(picture):
    import hashlib
    import gui.base as base

    os.makedirs(base.THUMB_DIR, exist_ok=True)
    out = os.path.join(base.THUMB_DIR, f"icon_{hashlib.sha1(picture.tobytes()).hexdigest()[:16]}.png")
    if not os.path.isfile(out):
        picture.save(out)
    return out


def pick(msg):
    """Another window: it has to be checked again."""
    e = here(msg)
    if not e["busy"]:
        say(msg, e, "", hwnd=int(msg.get("hwnd") or 0), report=None)


def _name(e):
    return next((w[2] for w in e["windows"] if int(w[0]) == e["hwnd"]), "") or "the app"


def check(msg):
    _check(msg, here(msg), None)


def _check(msg, e, then):
    """Everything that could go wrong with recording this window, looked at first; ``then`` when it is fine."""
    if e["busy"]:
        return
    if not e["hwnd"]:
        say(msg, e, "Open the app you want to show, then press Refresh.", "bad")
        return
    say(msg, e, "Checking...", busy="analyze", report=None)
    hwnd = e["hwnd"]

    def work():
        from vidgen.tutorial import analyze

        try:
            report, problem = analyze.analyze(hwnd), ""
        except Exception:  # noqa: BLE001 - told on the page
            report, problem = None, "The check hit a problem: " + traceback.format_exc().strip().splitlines()[-1]
        sb.post(done, report, problem)

    def done(report, problem):
        e.update(busy="", report=report, at=time.monotonic())
        say(msg, e, problem, "bad" if problem else "")
        if then and report and report.ok and _tabs.get(msg.get("tab")) is e:
            then()
    _thread(work)


# --- the steps to follow ------------------------------------------------------------------------------------------------
def suggest(msg):
    """The Smart writer's guess at the clicks for {title}: to be checked and changed by the user."""
    from vidgen import writer
    from vidgen.tutorial import auto
    import gui.base as base

    e, task = here(msg), " ".join((msg.get("title") or "").split())
    if e["busy"]:
        return
    ok, why = writer.ready()
    problem = "Write what it shows first, for example: How to add a coloured rectangle." if not task else "" if ok else why
    if not e["hwnd"] and not problem:
        problem = "Open the app you want to show, then press Refresh."
    if problem:
        say(msg, e, problem, "bad", near=True)
        return
    stop, gpu, app, end = threading.Event(), bool(base.load_settings().get("writer_gpu")), _name(e), {}
    sb.core._stops[msg["id"]] = stop
    say(msg, e, "Waiting for its turn: something else is being made now." if sb.core._line else "The Smart writer is thinking...",
        busy="suggest", job=msg["id"], near=True)

    def work(_m):
        try:
            with writer.Session(stop.is_set, gpu=gpu) as session:
                end["text"] = auto.suggest(task, app, lambda system, user, schema: session._ask(system, [("user", user)], schema, 300, 0.2))
        except writer.Stopped:
            pass
        except Exception as exc:  # noqa: BLE001 - told on the page
            end["problem"] = f"The Smart writer couldn't suggest steps: {exc}"

    def done():
        sb.core._stops.pop(msg["id"], None)
        text = end.get("text")
        if text and _tabs.get(msg.get("tab")) is e:
            sb.core.send(msg, type="tut_suggested", text=text)
        say(msg, e, "Check these steps: the Smart writer can be wrong." if text else end.get("problem") or "", "bad" if "problem" in end else "", busy="", near=True)

    def line():
        sb.core.run_heavy(msg, work, quiet=True)
        sb.post(done)
    _thread(line)


def stop_suggest(msg):
    e = here(msg)
    if e["busy"] == "suggest":
        sb.core.cancel(e["job"])


# --- recording ----------------------------------------------------------------------------------------------------------
class Run:
    """One recording, from the shrinking of the app's window until it is back."""

    def __init__(self, msg, hwnd, app, guide, actions):
        self.msg, self.hwnd, self.app = msg, hwnd, app
        self.guide, self.done = guide, 0      # (auto.Action) the steps to follow, and how many are done
        self.actions = actions                # Do it for me: what the app clicks; [] when the user does it
        self.chains = sorted({a.chain for a in actions})
        self.pid, self.rect, self.placed = msg.get("pid"), None, threading.Event()
        self.stop, self.pressed, self.offered = threading.Event(), queue.Queue(), []
        self.session, self.keys, self.shown, self.back = None, None, None, False
        self.seen = 0

    def send(self, kind, **more):
        sb.core.send(self.msg, type=kind, **more)

    def bar(self, text, line="", head="", buttons=(("stop", "Stop", "main"),), dot=False):
        now = dict(text=text, line=line, head=head, buttons=[list(b) for b in buttons], dot=dot)
        if now != self.shown:
            self.shown = now
            self.send("tut_bar", **now)

    def give_back(self):
        if not self.back:
            self.back = True
            self.send("tut_over")

    # -- Do it for me asks before each click --
    def ask(self, kind, action, target, why):
        """In the runner's thread: the question on the bar, and the answer (as auto.Runner takes it)."""
        from vidgen.tutorial import hotkeys

        number = next((i + 1 for i, c in enumerate(self.chains) if c == action.chain), 0)
        head = f"Step {number} of {len(self.chains)}"
        keys = bool(self.keys and self.keys.ok)
        if target is not None:
            self.clear_of(target.x, target.y)
        if kind == "approve":
            line = "The cursor is on the first one." if target is not None else f"{_said(why)}: it looks again when it gets there." if why else ""
            if target is not None and target.doubt:
                line = "The app isn't sure about this one: you'll be asked to click it."
            if keys:
                line += f"  {hotkeys.YES_NAME} = Click it, {hotkeys.NO_NAME} = I'll do it. The keys keep the app's menus open."
            offered, ask = ["yes", "self", "stop"], (f"Click {action.name}?" if action.kind == "click" else f"Start with this: {action.text}?", line.strip(), [("stop", "Stop", ""), ("self", "I'll do it", "link"), ("yes", "Click it", "main")])
        elif kind == "hand":
            line = (f"{_said(why)}. " if why else "") + "Press Done after it." + (f"  {hotkeys.YES_NAME} = Done." if keys else "")
            offered, ask = ["done", "stop"], (f"Your turn: {action.text}", line, [("stop", "Stop", ""), ("done", "Done", "main")])
        else:
            line = "Keep your hands off it while it moves, then press Continue." + (f"  {hotkeys.YES_NAME} = Continue." if keys else "")
            offered, ask = ["continue", "stop"], ("You moved the mouse, so the app paused.", line, [("stop", "Stop", ""), ("continue", "Continue", "main")])
        while not self.pressed.empty():   # a second press on the question before never answers this one
            self.pressed.get_nowait()
        self.offered = offered
        self.bar(ask[0], ask[1], head, ask[2], dot=True)
        answer = "stop"
        while not self.stop.is_set():
            try:
                pressed = self.pressed.get(timeout=0.1)
            except queue.Empty:
                continue
            if pressed in offered:   # anything else is a late press on the question before
                answer = pressed
                break
        self.offered = []
        if answer == "stop" or self.stop.is_set():
            self.stop.set()
            return "stop"
        self.bar("One moment...", "Keep your hands off the mouse while it moves." if answer != "self" else "", head, [("stop", "Stop", "")], dot=True)
        return answer

    def key(self, which):
        """Ctrl + Shift + Y and N: this app gets them, so the recorded app's open menu stays open."""
        if which == "yes" and self.offered:
            self.pressed.put(self.offered[0])
        elif which == "no" and "self" in self.offered:
            self.pressed.put("self")

    def clear_of(self, x, y):
        """The bar goes to the other edge of the screen when it lies over the button to click."""
        if self.rect and self.rect[0] - 20 <= x < self.rect[0] + self.rect[2] + 20 and self.rect[1] - 20 <= y < self.rect[1] + self.rect[3] + 20:
            self.placed.clear()
            self.send("tut_move")
            self.placed.wait(3)

    # -- the user does it --
    def clock(self):
        s = int(self.session._now()) if self.session else 0
        return f"{s // 60}:{s % 60:02d}"

    def follow(self):
        """The bar while the user works: the clock, and the step to do next (it goes on when that button is clicked)."""
        from vidgen.tutorial import record

        if self.done >= len(self.guide):
            line = f"All steps done: press Stop, or {record.STOP_NAME}" if self.guide else f"Do your steps in {self.app}.  Stop: {record.STOP_NAME}"
            self.bar(f"Recording {self.clock()}", line, dot=True)
            return
        step = self.guide[self.done]
        then = f"Then {self.guide[self.done + 1].name}" if self.done + 1 < len(self.guide) else "The last one"
        self.bar(step.text if step.kind == "hand" else f"Click {step.name}", f"{then}   {self.clock()}", f"Step {self.done + 1} of {len(self.guide)}",
                 [("skip", "Skip", "link"), ("stop", "Stop", "")], dot=True)

    def tick(self):
        """The names of the new clicks (they come a moment after the click) move the guide on."""
        from vidgen.tutorial.auto import _norm

        s = self.session
        while self.guide and self.seen < len(s.clicks):
            click = s.clicks[self.seen]
            name = click.get("name") or (s._hovered[self.seen].get("name") if self.seen < len(s._hovered) else "")
            if not name and s._now() - click["t"] < 1.5:
                return   # still on its way
            self.seen += 1
            if self.done < len(self.guide):
                want, got = _norm(self.guide[self.done].name), _norm(name or "")
                if want and got and (want in got or got in want):
                    self.done += 1


def _said(why):
    """The runner's reason as a sentence: "couldn't find X" is the app; "clicking X didn't..." starts by itself."""
    return f"The app {why}" if why.startswith(("couldn't", "isn't")) else why[:1].upper() + why[1:]


def _tied(args, **kw):
    """Start ffmpeg so that Windows ends it with this program, however that ends: a screen recording never goes on alone."""
    import subprocess

    process = subprocess.Popen(args, **kw)
    k = ctypes.windll.kernel32
    k.CreateJobObjectW.restype = ctypes.c_void_p
    job = k.CreateJobObjectW(None, None)
    limits = ctypes.create_string_buffer(144)                     # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000        # KILL_ON_JOB_CLOSE; the handle closes with this program
    k.SetInformationJobObject(ctypes.c_void_p(job), 9, limits, 144)
    k.AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(int(process._handle)))
    return process


def _session(run, folder, read):
    from vidgen import screen
    from vidgen.tutorial import record

    class Session(record.Session):
        def _watch(self):   # the bar belongs to the app's own process, not to this one: it covers nothing
            super()._watch(is_covered=lambda: record.covered(self.hwnd, self.window, own_pid=run.pid))

        def _skip(self, x, y):   # a click on another screen isn't in the video, so it is no step of it
            left, top, width, height = self.area
            return super()._skip(x, y) or not (left <= x < left + width and top <= y < top + height)

    return Session(run.hwnd, folder, ignore=run.rect, read=read,
                   recorder=lambda rect, path, mouse: screen.Recorder(rect, path, popen=_tied, mouse=mouse))


def start(msg):
    """{title, steps, auto}: record the user's own clicks, or let the app do them. The window is checked first."""
    from vidgen.tutorial import auto

    e = here(msg)
    if e["busy"] or _runs:
        return
    doing, steps = bool(msg.get("auto")), msg.get("steps") or ""
    actions = auto.parse(steps)
    title = next((w[1] for w in e["windows"] if int(w[0]) == e["hwnd"]), "")
    problem = ("Something is being made right now. Recording needs the screen for itself: try again when it is done." if sb.core._line
               else "Write the clicks first, or press Suggest the steps." if doing and not actions
               else auto.refused(title) if doing else "")
    if problem:
        say(msg, e, problem, "bad", near=doing)
        return

    def go():
        if doing and not e["report"].can_move:
            say(msg, e, "Windows doesn't let the app move the mouse here. Press Record and do the steps yourself.", "bad", near=True)
            return
        if sb.core._line or _runs:
            say(msg, e, "Something else started just now. Try again when it is done.", "bad")
            return
        run = Run(msg, e["hwnd"], _name(e), [] if doing else actions, actions if doing else [])
        _runs[msg.get("tab")] = run
        say(msg, e, "", busy="record", job=msg["id"])
        _thread(_line, msg, e, run)
    if e["report"] and e["report"].ok and time.monotonic() - e["at"] < FRESH:
        go()
    else:
        _check(msg, e, go)


def _line(msg, e, run):
    end = {}

    def work(_m):
        end["ran"] = True
        try:
            _record(run, end, lambda note: sb.post(lambda: say(msg, e, note, busy="read")))
        finally:
            run.give_back()
    sb.core.run_heavy(msg, work, quiet=True)   # nothing else is made while it records and reads the names
    run.give_back()
    sb.post(_recorded, msg, e, run, end)


def _record(run, end, note):
    from vidgen import uiread
    from vidgen.tutorial import record

    end["folder"] = folder = tempfile.mkdtemp(prefix=PREFIX)
    run.placed.clear()
    run.send("tut_shrink", hwnd=str(run.hwnd), height=84 if run.actions else 60)
    if not run.placed.wait(6) or run.rect is None:
        end["problem"] = "Recording didn't start: the app's window couldn't make room."
        return
    before = []   # the window's names are read while it counts, so the recording starts right at 0
    reading = threading.Thread(target=lambda: before.append(uiread.read(run.hwnd)), daemon=True)
    reading.start()
    for n in (3, 2, 1):
        run.bar(f"Starting in {n}..." if run.actions else f"Recording starts in {n}...",
                "The app asks before each click. Keep your hands off the mouse while it moves." if run.actions else f"Then do your steps in {run.app}.")
        if run.stop.wait(COUNT):
            end["stopped"] = True
            return
    run.bar("Getting ready...")
    reading.join(20)
    try:
        run.session = session = _session(run, folder, lambda hwnd: before.pop() if before else uiread.read(hwnd))
        session.__enter__()
    except OSError as exc:
        run.session, end["problem"] = None, f"Recording didn't start: {exc}"
        return
    try:
        if run.actions:
            _do_steps(run, end, folder)
        else:
            _follow(run, end)
    finally:
        # The screen recording ends before the window is back: it once came up over the recorded app while ffmpeg
        # was still going, and got into the video (2026-11-14).
        session.stopped.set()
        session.recorder.stop()
        run.give_back()
    if sb.core._stops.get("closing"):
        return
    note("Reading your steps (the Smart writer looks at clicks Windows couldn't name)...")
    log = session.stop()
    try:   # names from pictures; without the Smart writer the lines can still be changed by hand
        record.name_crops(log, record.crops(folder, log))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
    end["log"] = log


def _alive(run, end):
    """Whether there is still something to record: the window, and ffmpeg."""
    from vidgen.tutorial import record

    if record.window_rect(run.hwnd) is None:
        end["note"] = f"The recording stopped because {run.app}'s window was closed."
        return False
    process = getattr(run.session.recorder, "process", None)
    if process is not None and process.poll() is not None:
        end["note"] = "The screen recording stopped by itself: the video has what was recorded until then."
        return False
    return True


def _follow(run, end):
    while not run.stop.is_set() and not run.session.stopped.is_set() and _alive(run, end):
        run.tick()
        run.follow()
        run.stop.wait(0.1)


def _do_steps(run, end, folder):
    """5.4's runner in its own thread, asking on the bar; here: its end, Stop and Ctrl + Shift + F9."""
    from vidgen.tutorial import auto, hotkeys
    import gui.base as base

    session, out = run.session, {}
    run.bar("Looking for the first button...", "", "Do it for me", [("stop", "Stop", "")], dot=True)
    run.keys = hotkeys.Hotkeys(run.key)
    finder = auto.PictureFinder(session.area, folder, run.stop.is_set, bool(base.load_settings().get("writer_gpu")))
    runner = auto.Runner(run.hwnd, run.actions, run.ask, auto.RealScreen(run.hwnd, session.area, finder), run.stop.is_set, on_click=session.note_click)

    def work():
        try:
            out["report"] = runner.run()
        except PermissionError as exc:
            out["problem"] = str(exc)
        except Exception:  # noqa: BLE001 - told on the page
            out["problem"] = "The app hit a problem: " + traceback.format_exc().strip().splitlines()[-1]
        finally:
            finder.close()
    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    try:
        while worker.is_alive():
            if session.stopped.is_set() or not _alive(run, end):
                run.stop.set()
            worker.join(0.1)
            if run.stop.is_set():
                worker.join(8)   # it notices within a glide; the recording doesn't wait longer for it
                break
    finally:
        run.keys.stop()
    end["summary"] = out.get("problem") or (out["report"].summary() if "report" in out and out["report"].results else "")


def _recorded(msg, e, run, end):
    """Back in the window: the clicks as steps. An empty or stopped one leaves the recording before it as it was."""
    _runs.pop(msg.get("tab"), None)
    log, folder = end.get("log"), end.get("folder", "")
    if _tabs.get(msg.get("tab")) is not e:
        drop(folder)
        return
    clicks = [c for c in (log or {}).get("clicks", []) if c.get("button", "left") == "left"]
    if not clicks:
        drop(folder)
        if end.get("note", "").startswith("The screen recording stopped"):   # there is no video to speak of
            end["note"] = "The screen recording stopped by itself before anything was clicked. Record again."
        note = end.get("problem") or ("" if end.get("stopped") else end.get("note") or end.get("summary")
                                      or ("Nothing was clicked in the recording. Record again and click through your steps." if log
                                          else "The recording hit a problem. Try it again."))
        say(msg, e, note, "bad" if note else "", busy="")
        return
    drop(e["folder"])
    e.update(folder=folder, log=log, removed=set(), words={}, busy="", timeline=None)
    hidden = sum(b - a for a, b in log.get("covered", []))
    extra = [end.get("summary"), end.get("note"),
             f"Another window covered the app for {hidden:.0f} s (a notification?): the video shows the app as it was just before." if hidden >= 0.5 else ""]
    say(msg, e, " ".join([f"Recorded {log['length']:.0f} s with {len(clicks)} click{'s' * (len(clicks) != 1)}.", *filter(None, extra)]), "good")
    sb.core.log(msg, f"Tutorial recorded: {log['length']:.0f} s, {len(clicks)} clicks")
    rebuild(msg, e, new=True)


def placed(msg):
    """Where the app put its bar, in real pixels: the recording leaves clicks there out."""
    run = _runs.get(msg.get("tab"))
    if run:
        run.rect = tuple(msg.get("rect") or ()) or None
        if run.session is not None:
            run.session.ignore = run.rect
        run.placed.set()


def press(msg):
    run, key = _runs.get(msg.get("tab")), msg.get("key")
    if run is None:
        return
    if key == "stop":
        run.stop.set()
    elif key == "skip":
        run.done += 1
    else:
        run.pressed.put(key)


# --- the steps -----------------------------------------------------------------------------------------------------------
def log_now(e):
    """The log without the clicks of deleted steps."""
    return dict(e["log"], clicks=[c for c in e["log"]["clicks"] if c["t"] not in e["removed"]])


def _build(e, picks):
    """(timeline, its steps) with the page's choices and the user's own words."""
    from gui.tutorial_window import bold_names, plain
    from vidgen.tutorial import build

    log = log_now(e)
    timeline = build.build(log, title=" ".join((picks.get("title") or "").split()), cursor="real" if picks.get("cursor") == 1 else "glide",
                           shape="9:16" if picks.get("shape") == 1 else "16:9")
    steps = build.group(build.events(log))
    for i, (shown, step) in enumerate(zip(timeline["steps"], steps)):
        words = e["words"].get(str(step[0]["t"]))   # by the step's first click: deleting another one doesn't move them
        if words:
            shown["text"] = bold_names(words, [x["name"][:1].upper() + x["name"][1:] for x in step if x["name"]] + ["Drag"])
            timeline["recap"]["rows"][i] = plain(words)
    return timeline, steps


def rebuild(msg, e, new=False):
    from gui.tutorial_window import plain
    from vidgen.tutorial import build

    if e["log"] is None:
        return
    try:
        timeline, steps = _build(e, e["picks"])
    except build.BuildError as exc:
        e.update(timeline=None, times={})
        sb.core.send(msg, type="tut_steps", rows=[], info=str(exc), ok=False, new=new)
        return
    e["timeline"], e["times"] = timeline, {str(step[0]["t"]): [x["t"] for x in step] for step in steps}
    sb.core.send(msg, type="tut_steps", ok=True, new=new, info=f"{len(steps)} step{'s' * (len(steps) != 1)}. The tutorial will be about {timeline['length']:.0f} s long.",
                 rows=[[str(step[0]["t"]), plain(shown["text"]), any(x.get("guessed") for x in step)] for shown, step in zip(timeline["steps"], steps)])
    if new:
        folder, first = e["folder"], [step[0] for step in steps]
        _thread(lambda: [_thumb(msg, folder, f) for f in first])


def _thumb(msg, folder, first):
    """The moment just before a step's first click, cut round it."""
    from PIL import Image
    from vidgen.tutorial import record

    path, out = os.path.join(folder, f"thumb_{first['t']:.3f}.png"), os.path.join(folder, f"thumb_{first['t']:.3f}.jpg")
    try:
        record.frame_at(os.path.join(folder, "recording.mp4"), first["t"] - 0.1, path)
        with Image.open(path) as im:
            x, y = min(max(first["x"] - 320, 0), max(im.width - 640, 0)), min(max(first["y"] - 180, 0), max(im.height - 360, 0))
            im.convert("RGB").crop((x, y, x + 640, y + 360)).resize((320, 180), Image.LANCZOS).save(out, quality=90)
        sb.core.send(msg, type="tut_thumb", key=str(first["t"]), path=out)
    except (OSError, RuntimeError, ValueError):
        pass   # the step's line is enough


def look(msg):
    """{title, cursor, shape}: as the page has them now."""
    e = here(msg)
    e["picks"] = {k: msg.get(k) for k in ("title", "cursor", "shape")}
    rebuild(msg, e)


def word(msg):
    e, text = here(msg), " ".join((msg.get("text") or "").split())
    if msg.get("key") in e["times"]:
        if text:
            e["words"][msg["key"]] = text
        else:
            e["words"].pop(msg["key"], None)   # emptied: the app's own line comes back
        rebuild(msg, e)


def delete(msg):
    e = here(msg)
    gone = e["times"].get(msg.get("key"))
    if gone:
        e["removed"].update(gone)
        rebuild(msg, e)


# --- the video ------------------------------------------------------------------------------------------------------------
def make(msg):
    """{title, cursor, shape, voice, music}: the steps as they are now, as a video."""
    from vidgen.promo import browser
    from vidgen.tutorial import build

    e, problem, timeline = here(msg), "", None
    if e["busy"]:
        problem = "Wait until the recording is read."
    elif e["log"] is None:
        problem = "Record your steps first."
    elif browser.find() is None:
        problem = BROWSERS
    else:
        try:
            timeline, _steps = _build(e, msg)
        except build.BuildError as exc:
            problem = str(exc)
    if problem:
        sb.core.send(msg, type="failed", title="Can't make it yet", text=problem)
        return
    timeline["title"]["title"] = " ".join((msg.get("title") or "").split()) or timeline["title"]["title"]
    folder, log = e["folder"], log_now(e)
    _in_use.add(folder)
    stop = sb.core._stops.setdefault(msg["id"], threading.Event())

    def line():
        try:
            sb.core.run_heavy(msg, lambda m: _make(m, timeline, folder, log, stop))
        finally:
            sb.core._stops.pop(msg["id"], None)
            _in_use.discard(folder)
            if folder in _late:
                drop(folder)
    _thread(line)


def _make(msg, timeline, folder, log, stop):
    from vidgen import tutorial, writer
    from vidgen.promo import browser
    from vidgen.promo.sound import pick_music
    import gui.base as base

    send, began = sb.core.send, time.monotonic()
    if msg["id"] in sb.core._cancelled:
        stop.set()
    send(msg, type="stage", text="Preparing the recording...")
    send(msg, type="spinner", on=True)

    def progress(done, total, phase):
        if phase == "sound":
            send(msg, type="stage", text="Adding the voice and music...")
            send(msg, type="progress", share=round(0.96 + done / total * 0.04, 4))
        elif done % 15 == 0 or done == total:
            send(msg, type="stage", text=f"{'Preparing the recording' if phase == 'prepare' else 'Drawing frame'}: {done} of {total}")
            send(msg, type="progress", share=round(done / total * 0.33 if phase == "prepare" else 0.33 + done / total * 0.63, 4))
    title, music_dir = timeline["title"]["title"], base.asset_path("music")
    try:
        out = sb.core.free_out(msg, f"{title[:75]} (tutorial)")
        tutorial.make(timeline, folder, out, should_stop=stop.is_set, progress=progress, recording=os.path.join(folder, "recording.mp4"),
                      log=log, voice=base.load_settings().get("voice") if msg.get("voice") else None,
                      music=pick_music("polished", music_dir) if msg.get("music", True) and music_dir else None, sfx_folder=base.asset_path("sfx"))
        words = title + "\n\n" + "\n".join(f"{i + 1}. {row}" for i, row in enumerate(timeline["recap"]["rows"]))
        sb.core.log(msg, f"🎬 Tutorial saved: {out} ({time.monotonic() - began:.0f} s)")
        send(msg, type="tut_made", words=words)
        send(msg, type="done", title="", text="", paths=[out])
    except (writer.Stopped, browser.Stopped):
        send(msg, type="cancelled")
    except (tutorial.TutorialError, tutorial.BrowserError, OSError, RuntimeError) as exc:
        send(msg, type="failed", title="The tutorial couldn't be made", text=str(exc))


# --- the end of a tab, of the app ------------------------------------------------------------------------------------------
def drop(folder, closing=False):
    if folder in _in_use:
        _late.add(folder)
    elif folder and os.path.basename(folder).startswith(PREFIX):
        _late.discard(folder)
        shutil.rmtree(folder, ignore_errors=True)
        if os.path.isdir(folder):   # a step's picture is being cut from it right now, and Windows keeps an open file
            if closing:
                _remove(folder, 3)
            else:
                _thread(_remove, folder, 60)


def _remove(folder, seconds):
    end = time.monotonic() + seconds
    while os.path.isdir(folder) and time.monotonic() < end:
        time.sleep(0.1)
        shutil.rmtree(folder, ignore_errors=True)


def _old_recordings(days=1):
    """What a crash left behind goes: a recording can show things that were on the screen."""
    try:
        with os.scandir(tempfile.gettempdir()) as every:
            old = [i.path for i in every if i.name.startswith(PREFIX) and i.is_dir() and time.time() - i.stat().st_mtime > days * 86400]
    except OSError:
        return
    for path in old:
        shutil.rmtree(path, ignore_errors=True)


def close(msg):
    e, run = _tabs.pop(msg.get("tab"), None), _runs.get(msg.get("tab"))
    if run:
        run.stop.set()   # its own end takes its folder away
    if e:
        if e["busy"] == "suggest":
            sb.core.cancel(e["job"])
        drop(e["folder"])


def finish():
    """The app is closing: no recording goes on, and none is left on the disk."""
    sb.core._stops["closing"] = threading.Event()
    folders = [e["folder"] for e in _tabs.values()]
    for run in list(_runs.values()):
        run.stop.set()
        session = run.session
        if session is not None:
            session.stopped.set()
            ender = threading.Thread(target=session.recorder.stop, daemon=True)
            ender.start()
            ender.join(4)
            process = getattr(session.recorder, "process", None)
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(2)
            folders.append(session.folder)
    for folder in folders:
        _in_use.discard(folder)
        drop(folder, closing=True)


sb.COMMANDS.update(tut_open=open_, tut_refresh=refresh, tut_pick=pick, tut_check=check, tut_suggest=suggest, tut_stop=stop_suggest, tut_start=start, tut_placed=placed,
                   tut_press=press, tut_look=look, tut_word=word, tut_delete=delete, tutorial=make)
