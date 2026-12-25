"""3D what-if, Explain and Tutorial on the engine's side: offline, in a throw-away APPDATA. The Smart writer, the 3D
render, the screen, the mouse and ffmpeg are stand-ins: nothing is recorded, moved, downloaded or drawn."""
import os
import sys
import tempfile
import threading
import time
import types

home = tempfile.mkdtemp(prefix="avs-3d-test-")
os.environ.update(APPDATA=home, LOCALAPPDATA=os.path.join(home, "local"), AVS_OFFLINE="1", TEMP=home, TMP=home)
tempfile.tempdir = home
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import prefs  # noqa: E402
import storyboard as sb  # noqa: E402
import tutorials  # noqa: E402
import whatifs  # noqa: E402
import gui.base as base  # noqa: E402
import gui.place_picker, gui.texture_picker, gui.tutorial_window, gui.whatif_window  # noqa: E401,E402,F401
from PIL import Image  # noqa: E402
from vidgen import explainer, localvoice, paths, tutorial, uiread, writer  # noqa: E402
from vidgen.explainer import textures, whatif  # noqa: E402
from vidgen.promo import browser  # noqa: E402
from vidgen.tutorial import analyze, auto, hotkeys, record  # noqa: E402

assert base.SETTINGS_DIR.startswith(home), "never the real settings"
dog = threading.Timer(100, lambda: (print("WATCHDOG", flush=True), os._exit(3)))
dog.daemon = True
dog.start()
base.THUMB_DIR = os.path.join(home, "thumbs")
out_dir = os.path.join(home, "Videos")
os.makedirs(out_dir)
paths.safe_folders = lambda *_a: [out_dir]
prefs.output_folder = lambda _st: out_dir
said, number, checks = [], 0, 0


def fake_send(msg, **more):
    said.append(dict(more, id=msg.get("id"), tab=msg.get("tab")))
    if more["type"] == "tut_move":   # the app answers where the bar is now
        sb.post(sb.COMMANDS["tut_placed"], {"id": "p", "tab": msg.get("tab"), "rect": [20, 540, 760, 60]})


engine.send = fake_send


def ok(test, what=""):
    global checks
    checks += 1
    assert test, what


def wait(test, what, seconds=20):
    end = time.time() + seconds
    while not test():
        assert time.time() < end, ("too slow:", what, said[-6:])
        time.sleep(0.01)


def cmd(name, /, **more):
    global number
    number += 1
    jid = f"t{number}"
    sb.post(sb.COMMANDS[name], {"id": jid, "tab": more.pop("tab", 1), "cmd": name, **more})
    sb._work.join()
    return jid


def last(kind, **has):
    return next(m for m in reversed(said) if m["type"] == kind and all(m.get(k) == v for k, v in has.items()))


def end_of(jid, *kinds):
    wait(lambda: any(m["id"] == jid and m["type"] in (kinds or ("done", "failed", "cancelled")) for m in said), jid)
    return next(m for m in reversed(said) if m["id"] == jid and m["type"] in (kinds or ("done", "failed", "cancelled")))


# --- what-if and Explain ------------------------------------------------------------------------------------------
writer.ready = lambda *_a: (True, "")
hold, asked, made = threading.Event(), [], []
hold.set()


class Session:
    def __init__(self, should_stop=None, gpu=False, **_k): self.should_stop = should_stop or (lambda: False)
    def __enter__(self): return self
    def __exit__(self, *_a): pass
    def _ask(self, *_a, **_k): return '{"steps": ["Insert", "Shapes", "drag it out"]}'


writer.Session = Session


def story(q, place, title=""):
    s = whatif.Story(q, place or "underwater", [{"text": "The pressure rises.", "because": [1], "board": "2 + 2 = 4"},
        {"text": "The facts don't say how it feels.", "because": []}, {"text": "You float.", "because": [], "board": "2 + 2 = 5"},
        {"text": "The lungs shrink.", "because": [2]}], ["Water is heavy.", "Air is squeezed."], ["Diving", "Wiktionary"], [False, False, False, True], title)
    s.writer = {"model": "Qwen", "addon": True}
    return s


def fake_write(q, session, place=None, **_k):
    asked.append((q, place))
    while not hold.is_set():
        if session.should_stop():
            raise writer.Stopped()
        time.sleep(0.005)
    if "BAD" in q:
        raise writer.WriterError("The Smart writer gave an empty answer.")
    return story(q, place)


whatif.write = whatif.explain = fake_write
whatif.write_long = lambda q, session, place, status: whatif.LongStory(q, [story(q, place or "underwater", "First"), story(q, place or "beach", "Then")])
whatif.check = lambda s, stop, say=None: s


def fake_video(s, out, voice_choice="", music=None, sfx_folder=None, should_stop=None, progress=None, size=None, short_honest=False,
               looks=None, drawing="auto", presenter=""):
    made.append(dict(q=s.question, sets=[p.set for p in whatifs.parts(s)], size=size, music=music, short=short_honest, looks=looks, who=presenter, voice=voice_choice))
    progress(0, 30)
    while not hold.is_set():
        if should_stop():
            raise browser.Stopped()
        time.sleep(0.005)
    progress(30, 30)
    with open(out, "wb") as fh:
        fh.write(b"v")
    if "credit" in s.question:
        with open(os.path.splitext(out)[0] + ".credits.txt", "w", encoding="utf-8") as fh:
            fh.write("Paste these\n\nTree by Someone (CC BY 4.0)\n")
    explainer.last_drawn = "NVIDIA"


whatif.make_video = fake_video
browser.find = lambda *_a: ("Brave", "brave.exe")
cmd("whatif_open")
ok(len(last("whatif_people")["people"]) == 15 and last("whatif_people")["people"][0][1] == "")
ok(end_of(cmd("whatif_write", text="  "))["text"] == "Type a what-if first.")
ok(end_of(cmd("whatif_write", page="explain", text=""))["text"] == "Type a topic first.")
ok(end_of(cmd("whatif_make"))["text"] == "Write it first.")
j = cmd("whatif_write", text="What if you  dived credit deep?")
s = end_of(j, "whatif_story")
ok(s["question"] == "What if you dived credit deep?" and s["page"] == "whatif" and not s["long"] and s["places"] == ["underwater"])
ok([r["tone"] for r in s["rows"]] == ["", "dim", "dim", "warn"], s["rows"])
ok(s["rows"][0]["facts"] == "[1] Water is heavy." and s["rows"][0]["board"].startswith("Board: 2 + 2"))
ok(s["rows"][1]["note"] == "" and "facts don't say" in s["rows"][2]["note"] and "Check this" in s["rows"][3]["note"])
ok(s["rows"][2]["wrong"] and "calculator" in s["rows"][2]["board"] and not s["rows"][0]["wrong"])
ok("1 step in yellow" in s["warn"] and "Wiktionary" in s["sources"] and "add-on" in s["writer"] and "Underwater" in s["status"])
wait(lambda: not engine._line, "free")
ok(not [m for m in said if m["id"] == j and m["type"] == "done"], "writing isn't a finished video")
# made: the place, the person, wide; credits; the page's story stays as written
j = cmd("whatif_make", place="Beach", person="chef_female_01", shape=1, music=False, short=True, looks={"beach": {}, "home": {"floor": "x"}})
ok(end_of(j)["paths"][0] == os.path.join(out_dir, "What if you dived credit deep.mp4"))
m = made[-1]
ok(m["sets"] == ["beach"] and m["size"] == explainer.WIDE and m["music"] is None and m["short"] and m["who"] == "chef_female_01" and m["looks"] == {"home": {"floor": "x"}})
ok(last("whatif_made")["credits"] == "Tree by Someone (CC BY 4.0)" and last("whatif_made")["drawn"] == "NVIDIA")
ok(whatifs._tabs[(1, "whatif")]["story"].set == "underwater")
j = cmd("whatif_make", place="", shape=0)   # back to Auto: the story's own place; a second file, not over the first
ok(end_of(j)["paths"][0].endswith("(2).mp4") and made[-1]["sets"] == ["underwater"] and made[-1]["size"] == explainer.SIZE and made[-1]["music"], (last("done"), made[-1]))
j = cmd("whatif_make", save_to=out_dir, save_name="mine.mp4")
ok(end_of(j)["paths"][0] == os.path.join(out_dir, "mine.mp4"))
# a long one: parts with their own places, or one for all
j = cmd("whatif_write", text="What if long?", long=True)
s = end_of(j, "whatif_story")
ok(s["long"] and s["places"] == ["underwater", "beach"] and [r["head"] for r in s["rows"] if "head" in r] == ["First", "Then"] and s["status"].startswith("2 parts"))
ok("say that a lot" in s["status"], s["status"])
end_of(cmd("whatif_make", place=""))
ok(made[-1]["sets"] == ["underwater", "beach"])
ok(last("done")["paths"][0].endswith("What if long (long).mp4"))
end_of(cmd("whatif_make", place="home"))
ok(made[-1]["sets"] == ["home", "home"])
end_of(cmd("whatif_make", place=""))
ok(made[-1]["sets"] == ["underwater", "beach"], "Auto again")
# Explain is another page with a story of its own
end_of(cmd("whatif_write", page="explain", text="Why is the sky blue?", long=True, place="Classroom"), "whatif_story")
ok(asked[-1] == ("Why is the sky blue?", "classroom") and whatifs._tabs[(1, "whatif")]["story"].question == "What if long?")
# failures and Stop
ok("empty answer" in end_of(cmd("whatif_write", text="BAD"))["text"])
hold.clear()
j = cmd("whatif_write", text="What if stopped?")
wait(lambda: asked[-1][0] == "What if stopped?", "writing")
k = cmd("whatif_make", place="home")   # waits in line; what is written meanwhile doesn't change it
engine.cancel(j)
ok(end_of(j)["type"] == "cancelled")
wait(lambda: made[-1]["sets"] == ["home", "home"], "drawing")
engine.cancel(k)
ok(end_of(k)["type"] == "cancelled")
ok(whatifs._tabs[(1, "whatif")]["story"].question == "What if long?", "a stopped one leaves the story")
j = cmd("whatif_write", tab=7, text="What if closed?")
wait(lambda: asked[-1][0] == "What if closed?", "writing")
cmd("board_close", tab=7)
hold.set()
wait(lambda: not engine._line, "free")
ok((7, "whatif") not in whatifs._tabs and not [m for m in said if m["id"] == j and m["type"] == "whatif_story"])
# places and textures
cmd("whatif_places")
wait(lambda: any(m["type"] == "whatif_places" for m in said), "places")
p = last("whatif_places")
ok(len(p["photo"]) == 85 and len(p["drawn"]) == 14 and all(os.path.isfile(x[2]) for x in p["photo"]))
ok(Image.open(p["photo"][0][2]).size == (150, 112) and "beach" in [x[0] for x in p["photo"]])
got = []


def fake_thumb(tid, session=None):
    got.append(tid)
    import io
    b = io.BytesIO()
    Image.new("RGBA", (64, 64), (200, 100, 50, 0)).save(b, "PNG")
    return b.getvalue()


textures.thumb = fake_thumb
cmd("whatif_textures", place="beach", looks={})
ok(last("whatif_textures")["surfaces"] == [] and last("whatif_textures")["hits"] == [])
cmd("whatif_textures", place="home", looks={})
t = last("whatif_textures")
ok(t["surface"] == t["surfaces"][0][0] and t["surfaces"][0][2].startswith("Auto") and len(t["hits"]) == whatifs.SHOWN)
wait(lambda: len({m["tid"] for m in said if m["type"] == "whatif_thumb"}) >= 40, "pictures")
first, tid = t["surface"], t["hits"][3][0]
cmd("whatif_textures", place="home", looks={"home": {first: tid}}, surface=t["surfaces"][1][0], text="wood")
t2 = last("whatif_textures")
ok(t2["surface"] == t["surfaces"][1][0] and t2["surfaces"][0][3] == tid and not t2["surfaces"][0][2].startswith("Auto"))
cmd("whatif_textures", place="home", looks={"home": {first: ""}}, text="zzzz")
ok(last("whatif_textures")["surfaces"][0][2:] == ["drawn by the app", ""] and last("whatif_textures")["hits"] == [])

# --- Tutorial -----------------------------------------------------------------------------------------------------------
tutorials.COUNT = 0.02
pids, checked, can = [], [], {"ok": True, "move": True}
wins = [types.SimpleNamespace(hwnd=11, title="Untitled - Paint", app="Paint", rect=(0, 0, 800, 600)), types.SimpleNamespace(hwnd=22, title="Notes", app="Notepad", rect=(0, 0, 800, 600))]
analyze.windows = lambda own_pid=None: pids.append(own_pid) or list(wins)
analyze.icon_of = lambda hwnd, size=32: Image.new("RGBA", (32, 32), (hwnd, 0, 0, 255))


def fake_analyze(hwnd):
    checked.append(hwnd)
    r = analyze.Report(hwnd, can_move=can["move"])
    r.add("ok" if can["ok"] else "problem", "It can be recorded.")
    return r


analyze.analyze = fake_analyze
localvoice.ready = lambda: (True, "")
cmd("tut_open", pid=4242)
wait(lambda: any(m["type"] == "tut" and m["windows"] for m in said), "windows")
t = last("tut")
ok(pids == [4242] and t["hwnd"] == 11 and [w[1] for w in t["windows"]] == ["Paint: Untitled - Paint", "Notepad: Notes"] and os.path.isfile(t["windows"][0][3]))
ok(end_of(cmd("tutorial"))["text"] == "Record your steps first.")
cmd("tut_suggest", title="")
ok("Write what it shows first" in last("tut")["note"] and last("tut")["near"] is True, "shown by the steps")
cmd("tut_suggest", title="How to add a shape")
wait(lambda: last("tut")["busy"] == "", "suggested")
ok(last("tut_suggested")["text"] == "Insert → Shapes → drag it out" and "can be wrong" in last("tut")["note"])
cmd("tut_check")
wait(lambda: last("tut")["checked"], "checked")
ok(last("tut")["lines"] == [["ok", "It can be recorded."]] and last("tut")["can_move"])
cmd("tut_pick", hwnd="22")
ok(last("tut")["hwnd"] == 22 and not last("tut")["checked"] and last("tut")["lines"] == [])

# the recording: ffmpeg, the watcher, the names and the screen are stand-ins; the real Session's rules stay
events = []


class Process:
    ended = None
    def poll(self): return self.ended


class Recorder:
    def __init__(self, rect, path, popen=None, mouse=True):
        ok(popen is tutorials._tied and mouse is False)
        self.began, self.process, self.stopped = time.monotonic(), Process(), False
        open(path, "wb").write(b"video")
        events.append("recording")
    def stop(self):
        if not self.stopped:
            events.append("recorder stopped")
            self.process.ended = 0
        self.stopped = True
        return time.monotonic() - self.began


from vidgen import screen  # noqa: E402
screen.Recorder = Recorder
record.window_rect = lambda hwnd: None if hwnd == 99 else (0, 0, 800, 600)
record.area_for = lambda rect, margin=0, screens=None: (0, 0, 800, 600)
record.window_title = lambda hwnd: "Notes - Notepad"
record.Namer = lambda: types.SimpleNamespace(accounts=[], close=lambda: None)
uiread.read = lambda hwnd: []
record.crops = lambda folder, log: []
record.name_crops = lambda log, crops: None
covers = []
record.covered = lambda hwnd, rect, own_pid=None: covers.append(own_pid) or False


def fake_watch(self, is_covered=None, **_k):
    is_covered()
    self.stopped.wait()


record.Session._watch = fake_watch


def frame_at(video, t, out):
    Image.new("RGB", (800, 600), (30, 30, 200)).save(out)


record.frame_at = frame_at


def click(run, x, y, name, **more):
    run.session.clicks.append(dict({"t": run.session._now(), "x": x, "y": y, "button": "left", "name": name, "up": 0, "up_x": x, "up_y": y, "drag": False}, **more))
    run.session._hovered.append({})


def placed(tab=1, rect=(20, 0, 760, 60)):
    cmd("tut_placed", tab=tab, rect=list(rect))


def begin(tab=1, **more):
    n = len(said)
    cmd("tut_start", tab=tab, pid=4242, **more)
    wait(lambda: any(m["type"] == "tut_shrink" for m in said[n:]), "shrink")
    wait(lambda: tab in tutorials._runs, "run")
    placed(tab)
    run = tutorials._runs[tab]
    wait(lambda: run.session is not None and events[-1] == "recording", "recording")
    return run


run = begin(steps="Shapes → Oval, drag it", title="How to add a shape")
ok(checked[-1] == 22, "checked first by itself")
ok([m["text"] for m in said if m["type"] == "tut_bar"][:4] == ["Recording starts in 3...", "Recording starts in 2...", "Recording starts in 1...", "Getting ready..."])
ok(run.session.ignore == (20, 0, 760, 60) and last("tut_shrink")["height"] == 60 and last("tut_shrink")["hwnd"] == "22")
wait(lambda: covers, "watching")
ok(covers[-1] == 4242, "the bar's own process covers nothing")
ok(run.session._skip(100, 20) and run.session._skip(900, 100) and run.session._skip(-5, 100) and not run.session._skip(5, 100), "only clicks in the recorded area")
wait(lambda: last("tut_bar")["text"] == "Click Shapes", "guide")
ok(last("tut_bar")["head"] == "Step 1 of 3" and [b[0] for b in last("tut_bar")["buttons"]] == ["skip", "stop"])
click(run, 100, 100, "Shapes")
wait(lambda: last("tut_bar")["text"] == "Click Oval", "ticked by the click")
cmd("tut_press", key="skip")
wait(lambda: last("tut_bar")["text"] == "drag it", "skipped")
placed(rect=(20, 540, 760, 60))   # moved to the other edge
ok(run.session.ignore == (20, 540, 760, 60))
j = cmd("whatif_make", tab=3)   # nothing written there: refused, whatever records
click(run, 300, 200, "Oval")
click(run, 500, 300, "Guess", named_by="picture")
cmd("tut_press", key="skip")
wait(lambda: "All steps done" in last("tut_bar")["line"], "done")
cmd("tut_start", tab=2)   # a second one meanwhile: nothing happens
ok(list(tutorials._runs) == [1])
time.sleep(0.1)
cmd("tut_press", key="stop")
wait(lambda: any(m["type"] == "tut_steps" for m in said), "steps")
kinds = [m["type"] for m in said]
ok(events[-1] == "recorder stopped" and kinds.index("tut_over") < kinds.index("tut_steps") and kinds.count("tut_over") == 1)
s = last("tut_steps")
ok(s["ok"] and s["new"] and [r[1] for r in s["rows"]] == ["Open Shapes, then Oval"], s)
ok("with 3 clicks" in last("tut")["note"] and last("tut")["busy"] == "" and not tutorials._runs and not engine._line)
wait(lambda: any(m["type"] == "tut_thumb" for m in said), "thumbs")
ok(Image.open(last("tut_thumb")["path"]).size == (320, 180) and last("tut_thumb")["key"] == s["rows"][0][0])
folder = tutorials._tabs[1]["folder"]
ok(os.path.basename(folder).startswith(tutorials.PREFIX) and s["rows"][0][2], "a guessed name is marked")

# another recording with separate steps (a tab starts a step); changed words and deleted steps
run = begin(steps="")
wait(lambda: last("tut_bar")["text"].startswith("Recording 0:0"), "clock")
ok("Do your steps in Notepad" in last("tut_bar")["line"] and "F9" in last("tut_bar")["line"])
for n, name in enumerate(["Home", "Insert", "View"]):
    click(run, 100 + n, 50, name, kind="TabItem")
    time.sleep(0.06)
run.session.stopped.set()   # Ctrl + Shift + F9
wait(lambda: last("tut_steps")["new"] and len(last("tut_steps")["rows"]) == 3, "three steps")
ok(not os.path.isdir(folder), "the recording before is deleted")
keys = [r[0] for r in last("tut_steps")["rows"]]
cmd("tut_word", key=keys[2], text="Now open View")
ok([r[1] for r in last("tut_steps")["rows"]] == ["Click Home", "Click Insert", "Now open View"] and not last("tut_steps")["new"])
cmd("tut_delete", key=keys[0])
ok([r[1] for r in last("tut_steps")["rows"]] == ["Click Insert", "Now open View"], "the words stay with their step")
cmd("tut_word", key=keys[2], text=" ")
ok(last("tut_steps")["rows"][1][1] == "Click View")
cmd("tut_word", key=keys[2], text="Now open View")
cmd("tut_look", title="My title", cursor=1, shape=1)
ok(last("tut_steps")["ok"] and tutorials._tabs[1]["timeline"]["title"]["title"] == "My title")

# the video
movies = []


def fake_make(timeline, folder, out, should_stop=None, progress=None, recording="", log=None, voice=None, music=None, sfx_folder=None, **_k):
    ok(os.path.isfile(recording) and len(log["clicks"]) == 2)
    movies.append(dict(timeline=timeline, voice=voice, music=music, folder=folder))
    progress(15, 30, "prepare")
    while not hold.is_set():
        if should_stop():
            raise browser.Stopped()
        time.sleep(0.005)
    progress(30, 30, "draw")
    progress(1, 1, "sound")
    open(out, "wb").write(b"v")


tutorial.make = fake_make
j = cmd("tutorial", title="My title", cursor=0, shape=0, voice=False, music=True)
ok(end_of(j)["paths"][0] == os.path.join(out_dir, "My title (tutorial).mp4"))
ok(movies[-1]["voice"] is None and movies[-1]["music"] and last("tut_made")["words"] == "My title\n\n1. Insert\n2. Now open View", last("tut_made"))
ok([m["share"] for m in said if m["id"] == j and m["type"] == "progress"] == [0.165, 0.96, 1.0])
hold.clear()
j = cmd("tutorial", title="My title", voice=True)
wait(lambda: len(movies) == 2, "drawing")
ok(movies[-1]["voice"])
folder = tutorials._tabs[1]["folder"]
cmd("tut_start", steps="")
ok("being made right now" in last("tut")["note"] and not tutorials._runs, "a recording never waits in line")
cmd("board_close")
ok(os.path.isdir(folder), "kept while the video needs it")
engine.cancel(j)
ok(end_of(j)["type"] == "cancelled")
wait(lambda: not os.path.isdir(folder), "then deleted")
hold.set()

# nothing clicked; stopped while it counts; the app's window can't make room; the window closed
cmd("tut_open", tab=2, pid=4242)
wait(lambda: 2 in tutorials._tabs and tutorials._tabs[2]["windows"], "windows")


def after(run, note):
    wait(lambda: not tutorials._runs and tutorials._tabs[2]["busy"] == "", "ended")
    ok(note in last("tut", tab=2)["note"], last("tut", tab=2)["note"])
    ok(not [f for f in os.listdir(home) if f.startswith(tutorials.PREFIX)], "no recording left")


run = begin(tab=2)
cmd("tut_press", tab=2, key="stop")
after(run, "Nothing was clicked")
tutorials.COUNT = 5
n = len(said)
cmd("tut_start", tab=2, pid=4242)
wait(lambda: any(m["type"] == "tut_shrink" for m in said[n:]), "shrink")
placed(2)
wait(lambda: "starts in 3" in last("tut_bar")["text"], "counting")
cmd("tut_press", tab=2, key="stop")
after(run, "")
ok(last("tut", tab=2)["note"] == "" and events[-1] == "recorder stopped")
tutorials.COUNT = 0.02
run = begin(tab=2)
run.session.recorder.process.ended = 1
after(run, "stopped by itself")
can["ok"] = False
cmd("tut_pick", tab=2, hwnd="11")
cmd("tut_start", tab=2)
wait(lambda: last("tut", tab=2)["lines"] and not last("tut", tab=2)["busy"], "checked")
ok(not tutorials._runs and last("tut", tab=2)["lines"][0][0] == "problem", "a window that can't be recorded isn't")
can.update(ok=True, move=False)
cmd("tut_start", tab=2, auto=True, steps="Shapes")
wait(lambda: "doesn't let the app move the mouse" in last("tut", tab=2)["note"], "no mouse")
cmd("tut_start", tab=2, auto=True, steps=" ")
held = os.path.join(os.path.dirname(folder), tutorials.PREFIX + "held")   # a file in it is still open: deleted once it isn't
os.makedirs(held)
with open(os.path.join(held, "recording.mp4"), "wb") as fh:
    tutorials.drop(held)
    time.sleep(0.3)
    ok(os.path.isdir(held), "Windows keeps an open file")
wait(lambda: not os.path.isdir(held), "deleted after all")
ok("Write the clicks first" in last("tut", tab=2)["note"] and last("tut", tab=2)["near"] is True, "shown by the steps")
wins.append(types.SimpleNamespace(hwnd=33, title="Windows Security", app="Windows Security", rect=(0, 0, 800, 600)))
cmd("tut_refresh", tab=2, pid=1)
wait(lambda: len(tutorials._tabs[2]["windows"]) == 3, "three")
cmd("tut_pick", tab=2, hwnd="33")
cmd("tut_start", tab=2, auto=True, steps="Shapes")
ok("security" in last("tut", tab=2)["note"].lower())
cmd("tut_pick", tab=2, hwnd="11")

# Do it for me: the real Runner on a made-up screen
can["move"] = True
moves = []


class Screen:
    area = (0, 0, 800, 600)
    def __init__(self, *_a): self.n = 0
    def sleep(self, _s): time.sleep(0.001)
    def title(self, _h): return "Untitled - Paint"
    def controls(self, _h): return [uiread.Control("Shapes", "Button", None, 100, 20, 40, 30), uiread.Control("Oval", "Button", None, 200, 300, 40, 30)], []
    def popups(self, _h): return []
    def by_picture(self, _n): return None
    def to_front(self, _h): return True
    def glide(self, x, y, _s): moves.append(("glide", x, y)); return True
    def signature(self): self.n += 1; return self.n
    def difference(self, *_a): return 100.0
    def click(self, x, y): moves.append(("click", x, y))


auto.RealScreen, auto.FIND_WAIT = Screen, 0.02
keys = []


class Keys:
    ok = True
    def __init__(self, on_key): keys.append(on_key)
    def stop(self): keys.append("stopped")


hotkeys.Hotkeys = Keys
n = len(said)
run = begin(tab=2, auto=True, steps="Shapes, Oval, drag it, Nowhere")
ok(last("tut_shrink")["height"] == 84)
wait(lambda: last("tut_bar")["text"] == "Click Shapes?", "asks")
b = last("tut_bar")
ok(b["head"] == "Step 1 of 4" and [x[0] for x in b["buttons"]] == ["stop", "self", "yes"] and "cursor is on the first" in b["line"] and "Ctrl" in b["line"])
ok(any(m["type"] == "tut_move" for m in said[n:]), "the bar lay over the button")
ok(not [m for m in moves if m[0] == "click"], "never a click before the yes")
cmd("tut_press", tab=2, key="done")    # not one of its buttons (a late press): it goes on asking
time.sleep(0.3)
ok(tutorials._runs[2].offered == ["yes", "self", "stop"] and not [m for m in moves if m[0] == "click"])
cmd("tut_press", tab=2, key="stop")
wait(lambda: tutorials._tabs[2]["busy"] == "", "stopped")
ok(not [m for m in moves if m[0] == "click"] and keys[-1] == "stopped")
run = begin(tab=2, auto=True, steps="Shapes, Oval, drag it, Nowhere")
wait(lambda: last("tut_bar")["text"] == "Click Shapes?", "asks")
cmd("tut_press", tab=2, key="yes")
wait(lambda: last("tut_bar")["text"] == "Click Oval?", "next")
ok([m for m in moves if m[0] == "click"] == [("click", 120, 35)] and run.session.clicks[-1]["name"] == "Shapes")
keys[-1]("no")   # Ctrl + Shift + N: I'll do it
wait(lambda: last("tut_bar")["text"] == "Your turn: Oval", "handed over")
ok([x[0] for x in last("tut_bar")["buttons"]] == ["stop", "done"])
keys[-1]("yes")
wait(lambda: last("tut_bar")["text"] == "Your turn: drag it", "a drag is the user's")
cmd("tut_press", tab=2, key="done")
wait(lambda: last("tut_bar")["text"] == "Click Nowhere?", "not found")
ok("couldn't find" in last("tut_bar")["line"])
cmd("tut_press", tab=2, key="yes")
wait(lambda: last("tut_bar")["text"] == "Your turn: Nowhere", "still not: the user's")
cmd("tut_press", tab=2, key="done")
wait(lambda: any(m["type"] == "tut_steps" and m["tab"] == 2 for m in said), "steps")
ok("The app did 1 of 4 steps" in last("tut", tab=2)["note"], last("tut", tab=2)["note"])
folder2 = tutorials._tabs[2]["folder"]

# closing the app in the middle of a recording: it ends, nothing is left
run = begin(tab=2)
f = run.session.folder
tutorials.finish()
ok(events[-1] == "recorder stopped" and not os.path.isdir(f) and not os.path.isdir(folder2))
engine._stops.pop("closing")
wait(lambda: not tutorials._runs, "over")

# a process started with _tied ends with this program: Windows has it in a job that says so
real = tutorials._tied([sys.executable, "-c", "import time; time.sleep(30)"])
import ctypes  # noqa: E402
inside = ctypes.c_int()
ctypes.windll.kernel32.IsProcessInJob(ctypes.c_void_p(int(real._handle)), None, ctypes.byref(inside))
ok(inside.value == 1)
real.kill()
assert not [m for m in said if m["type"] == "board_say"], [m for m in said if m["type"] == "board_say"]
print(f"what-if, explain and tutorial ok: {checks} checks, {number} commands", flush=True)
os._exit(0)
