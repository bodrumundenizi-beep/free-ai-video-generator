"""Picture story, Several at once and Promo on the engine's side: offline, in a throw-away APPDATA. The Smart
writer, the render, the browser and GitHub are stand-ins: no model, no graphics card, no network."""
import os
import sys
import tempfile
import threading
import time

home = tempfile.mkdtemp(prefix="avs-make-test-")
os.environ.update(APPDATA=home, LOCALAPPDATA=os.path.join(home, "local"), AVS_OFFLINE="1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import prefs  # noqa: E402
import promos  # noqa: E402
import storyboard as sb  # noqa: E402
import gui.base as base  # noqa: E402
from PIL import Image  # noqa: E402
from vidgen import board, draft, imagegen, keyvault, localvoice, paths, projects, promo, render, writer  # noqa: E402
from vidgen.promo import browser, pictures  # noqa: E402
from vidgen.script import parse_script  # noqa: E402

assert base.SETTINGS_DIR.startswith(home), "never the real settings"
keyvault.PREFIX = "AIVideoStudioTest_make/"
dog = threading.Timer(100, lambda: (print("WATCHDOG", flush=True), os._exit(3)))
dog.daemon = True
dog.start()
base.THUMB_DIR = os.path.join(home, "thumbs")
out_dir = os.path.join(home, "Videos")
os.makedirs(out_dir)
paths.safe_folders = lambda *_a: [out_dir]
prefs.output_folder = lambda _st: out_dir
said, number, checks = [], 0, 0
real_send = engine.send


def fake_send(msg, **more):
    which = {"n": msg["_n"]} if "_n" in msg else {}
    said.append(dict(which, **more, id=msg.get("id"), tab=msg.get("tab")))


engine.send = fake_send


def ok(test, what=""):
    global checks
    checks += 1
    assert test, what


def wait(test, what, seconds=20):
    end = time.time() + seconds
    while not test():
        assert time.time() < end, ("too slow:", what, said[-5:])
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


def kinds(jid):
    return [m["type"] for m in said if m["id"] == jid]


# --- stand-ins ---------------------------------------------------------------------------------------------
imagegen.installed = lambda: True
localvoice.installed = lambda: True
writer.ready = lambda *_a: (True, "")
calls, hold, stories = [], threading.Event(), 7
hold.set()


class Session:
    gpu_failed = False

    def __init__(self, should_stop=None, gpu=False, **_k):
        self.should_stop = should_stop or (lambda: False)

    def __enter__(self): return self
    def __exit__(self, *_a): pass

    def write(self, text, audience, length, padding, cards, ai, web, progress=None, photos=(), story=False, must="",
              ending="", slower=False):
        calls.append(dict(text=text, length=length, ai=ai, story=story, must=must, ending=ending, slower=slower, content=audience.content))
        while not hold.is_set():
            if self.should_stop():
                raise writer.Stopped()
            time.sleep(0.005)
        if "BAD" in text:
            raise writer.WriterError("The Smart writer gave an empty answer.")
        n = stories if story else 3
        scenes = [draft.DraftScene(sentence=i, visual=f"street {i}", voice=f"Line {i} about the {'old dog' if i == 3 else 'city'} here.",
                                   picture=f"{{hero}} in street {i}" if story else "") for i in range(n)]
        script = draft.to_script(scenes, False, draft.AI_ALL if ai and story else draft.AI_NONE)
        return draft.Draft(script, scenes, 20, length, "en-US-ChristopherNeural", audience._platform().aspect, source="Smart writer",
                           hero="a man in a red coat" if story else "", look="Dark comic" if story else "")

    def upload_text(self, script):
        return {"title": "A title", "description": "Words", "tags": ["one"]}

    def readings(self, idea, kind, line):
        return [f"{kind}: {line} one", f"{kind}: {line} two"]


writer.Session = Session
cfgs, slow_render = [], threading.Event()
just_one = []   # filled: the gate closes itself behind the next render, however busy the PC is
slow_render.set()


def fake_render(cfg, ui):
    cfgs.append(cfg)
    ui.progress(0.5)
    while not slow_render.is_set():
        if cfg["cancel"].is_set():
            break
        time.sleep(0.005)
    if just_one:
        just_one.clear()
        slow_render.clear()
    if cfg["cancel"].is_set():
        ui._post("cancelled")
        return
    with open(cfg["output_path"], "wb") as fh:
        fh.write(b"video")
    ui._post("finished", ok=True, title="Render complete", message="Saved", paths=[cfg["output_path"]])


render.render_worker = fake_render
if not hasattr(render.UiBridge, "progress"):
    render.UiBridge.progress = lambda self, v: self._post("progress", value=v)
engine.project_thumb = lambda _p, _v: 20.0


def job(cmd_, tab=1, wait_for=("done", "failed", "cancelled", "written"), **more):
    """As the engine's main loop starts it."""
    global number
    number += 1
    jid = f"t{number}"
    msg = {"id": jid, "tab": tab, "cmd": cmd_, **more}
    if cmd_ == "several":
        engine._stops[jid] = threading.Event()
        threading.Thread(target=engine.several, args=(msg,), daemon=True).start()
    else:
        threading.Thread(target=engine.run_heavy, args=(msg, engine.classic), daemon=True).start()
    if wait_for:
        wait(lambda: any(m["id"] == jid and "n" not in m and m["type"] in wait_for for m in said), f"{cmd_} {jid}")
        wait(lambda: jid not in engine._line and jid not in engine._stops, "the line is free")
        sb._work.join()
    return jid


STORY = dict(template="Picture story", text="A man finds a dog in the rain.", straight=False)

# --- Picture story: the page ------------------------------------------------------------------------------------
cmd("story_page")
page = last("story_page")
ok(page["real"] and not page["own"] and page["must"] == "" and page["notes"] == [] and page["fewer"] is False, page)
ok(len(page["looks"]) == 7 and all(os.path.isfile(p) for _n, p in page["looks"]))
imagegen.installed = lambda: False
cmd("story_page")
ok("aren't downloaded" in last("story_page")["notes"][0][0])
imagegen.installed = lambda: True
writer.ready = lambda *_a: (False, "The Smart writer has not been downloaded yet.")
cmd("story_page")
ok(last("story_page")["notes"] == [["The Smart writer has not been downloaded yet. Your text is used line by line, as you wrote it.", "writer"]])
jid = job("story", **STORY, must="The police car chases the strange car at high speed through the whole city.")
ok(last("failed")["id"] == jid and "needs the Smart writer" in last("failed")["text"], "own lines are never dropped silently")
jid = job("story", **STORY)   # without the writer its own words are used, and each scene is drawn
ok(kinds(jid)[-1] == "written" and "Visual: ai:" in projects.load(last("written")["project"])["script"])
writer.ready = lambda *_a: (True, "")
cmd("story_set", key="story_own", value=True)
cmd("story_set", key="story_must", value="  The   dog barks ")
cmd("story_set", key="api_key", value="nope")   # only the page's own choices
cmd("story_page")
ok(last("story_page")["own"] and last("story_page")["must"] == "The dog barks" and base.load_settings()["api_key"] == "")

# --- Picture story: writing ----------------------------------------------------------------------------------------
jid = job("story", **STORY, real=True, fewer=False, picks={"ai_images_look": "Anime film", "style": "Drawing"})
ok(kinds(jid)[-1] == "written", said[-3:])
ok(not cfgs, "with straight off nothing is rendered")
pid = last("written")["project"]
data = projects.load(pid)
st = data["settings"]
ok(st["ai_images_look"] == "Anime film" and st["style"] == "Drawing" and st["ai_hero"] == "a man in a red coat" and st["ai_seed"], st)
ok(st["caption_position"] == "Center" and st["caption_style"] == "One word" and st["target_length"] == "60 s", st)
ok(calls[-1]["story"] == writer.REAL_LIFE and calls[-1]["slower"] is False and len(parse_script(data["script"])) == 7)
cmd("board_open", project=pid, tab=5)   # and the Storyboard makes it with exactly these
entry = sb.boards_[5]
cfg = engine.render_cfg({"script": data["script"], "project": pid, "settings": entry["own"]}, None)
ok(cfg["ai_images_look"] == "Anime film" and cfg["style"] == "Drawing" and cfg["caption_position"] == "Center" and cfg["ai_hero"], "the picks reach the Storyboard's render")
cmd("board_close", tab=5)
job("story", **STORY, real=False)
ok(calls[-1]["story"] == writer.ANYTHING_GOES and projects.load(last("written")["project"])["settings"]["ai_images_look"] == "Dark comic", "Auto: the writer's look")

photo_a, photo_b = os.path.join(home, "dog.png"), os.path.join(home, "secret.png")
for p in (photo_a, photo_b):
    Image.new("RGB", (400, 300), "red").save(p)
shots = [{"path": photo_a, "about": "an old dog", "show": True}, {"path": photo_b, "about": "a plan", "show": False}]
job("story", **STORY, fewer=True, photos=shots)
data = projects.load(last("written")["project"])
scenes = parse_script(data["script"])
ok(sum(s.is_local for s in scenes) == 1 and next(s for s in scenes if s.is_local).voice.count("Line") == 1, data["script"])
ok("old dog" in next(s for s in scenes if s.is_local).voice and calls[-1]["slower"], "the photo is where the dog is")
ok(len(scenes) == 5 and data["settings"]["voice_speed"] == writer.SLOWER, len(scenes))   # 0+1, 2, dog, 4+5, 6
ok("an old dog" in calls[-1]["text"] and "a plan" not in calls[-1]["text"])
kept = os.path.normpath(next(s for s in scenes if s.is_local).visual.split("local:", 1)[1].strip(' "'))
ok(kept.startswith(os.path.realpath(projects.folder(data["id"]))) and os.path.isfile(kept), (kept, projects.folder(data["id"]), os.path.isfile(kept)))

# straight away: made; never with My own story
jid = job("story", **dict(STORY, straight=True), save_to=out_dir, save_name="My story", picks={"aspect": "16:9"})
ok(last("done")["id"] == jid and cfgs[-1]["output_path"].endswith("My story.mp4") and cfgs[-1]["aspect"] == "16:9")
ok(projects.load(last("project")["project"])["videos"] == last("done")["paths"])
long_line = "The police car chases the strange car at high speed through the whole city at night."
before = len(cfgs)
jid = job("story", **dict(STORY, straight=True), ending=long_line)
ok(kinds(jid)[-1] == "written" and len(cfgs) == before and calls[-1]["ending"] == long_line)

# a short line is asked about once
jid = job("story", **STORY, must="Police come", ending=long_line)
ok(kinds(jid)[-1] == "cancelled" and last("story_meaning")["lines"] == [["must", "Police come", ["Must happen: Police come one", "Must happen: Police come two"]]])
jid = job("story", **STORY, must="Police come", ok=["Police come"])
ok(kinds(jid)[-1] == "written" and calls[-1]["must"] == "Police come")
base_mode = base.load_settings
base.load_settings = lambda *a: dict(base_mode(*a), writer_mode="Quick split")
asked_before = sum(m["type"] == "story_meaning" for m in said)
jid = job("story", **STORY, must="Police come")
ok("needs the Smart writer" in last("failed", id=jid)["text"] and sum(m["type"] == "story_meaning" for m in said) == asked_before, "refused before anything is asked")
base.load_settings = base_mode


def no_readings(self, *_a):
    raise writer.WriterError("The Smart writer gave an empty answer.")


good, Session.readings = Session.readings, no_readings
jid = job("story", **STORY, must="Police come")
ok(last("story_meaning")["lines"][0][2] == [], "the writer has no idea: the boxes alone")
Session.readings = good
job("story", **STORY, must="The police " + "very " * 200)
ok(len(calls[-1]["must"]) <= 400)
cmd("story_merge", key="ending", who="the police car", whom="", how="chases it.")
ok(last("story_line")["line"] == "Who: the police car. How and why: chases it." and last("story_line")["key"] == "ending")

# stopped while it is written; nothing is kept
hold.clear()
n = len(os.listdir(projects.ROOT))
jid = job("story", wait_for=(), **STORY)
wait(lambda: "stage" in kinds(jid), "writing")
engine.cancel(jid)
wait(lambda: kinds(jid)[-1] == "cancelled", "stopped")
hold.set()
ok(len(os.listdir(projects.ROOT)) == n)
wait(lambda: not engine._line, "free")

# --- Several at once ----------------------------------------------------------------------------------------------
TEXTS = "First one.\n\nBAD second one.\n \nThird one\nin two lines."
jid = job("several", text=TEXTS, template="Motivation", picks={"aspect": "16:9"})
mine = [m for m in said if m["id"] == jid]
ends = [(m["n"], m["type"]) for m in mine if "n" in m and m["type"] in ("done", "failed", "cancelled")]
ok(ends == [(0, "done"), (1, "failed"), (2, "done")], ends)
ok([m["type"] for m in mine if "n" not in m] == ["done"], "only the end is the tab's own")
ok(calls[-1]["text"] == "Third one in two lines." and calls[-1]["content"] == "Motivation")
ok(cfgs[-1]["aspect"] == "16:9" and cfgs[-1]["audience_content"] == "Motivation" and cfgs[-1]["caption_style"] == "One word")
made = [m for m in mine if m["type"] == "done" and "n" in m][-1]["paths"][0]
ok("A title" in open(os.path.splitext(made)[0] + ".upload.txt", encoding="utf-8").read())
data = projects.load([m for m in mine if m["type"] == "project"][-1]["project"])
ok(data["upload"]["title"] == "A title" and data["videos"] == [made])
real_fake = render.render_worker


def with_marks(cfg, ui):
    with open(os.path.splitext(cfg["output_path"])[0] + ".chapters.txt", "w", encoding="utf-8") as fh:
        fh.write("0:00 Start\n1:10 The end\n")
    real_fake(cfg, ui)


render.render_worker = with_marks
job("several", text="A long one.")
ok("Words\n\n0:00 Start\n1:10 The end" in open(os.path.splitext(last("done", n=0)["paths"][0])[0] + ".upload.txt", encoding="utf-8").read(), "chapters under the description")
render.render_worker = real_fake
jid = job("several", text="\n\n  \n")
ok(last("failed")["id"] == jid and "Paste some text" in last("failed")["text"])
localvoice.installed = lambda: False
before = len(calls)
jid = job("several", text=TEXTS, settings={"voice_online": False})
ok(last("failed")["id"] == jid and "n" not in last("failed") and len(calls) == before, "asked once, before anything is written")
localvoice.installed = lambda: True
jid = job("several", text="\n\n".join(f"Text {i}." for i in range(23)))
ok(sum(1 for m in said if m["id"] == jid and m["type"] == "done" and "n" in m) == base.MAX_BATCH == 20)
jid = job("several", text="A tale.\n\nAnother.", template="Picture story")
ok(calls[-1]["story"] and cfgs[-1]["ai_hero"] and "ai_reuse" not in cfgs[-1])
job("several", text="Slow PC.", settings={"ai_device": "", "ai_gpu": "none", "ai_images_backend": ""})
ok(cfgs[-1]["ai_reuse"] == base.SLOW_AI_SCENES, "a slow PC uses a few pictures again")

# a job from another tab gets its turn between two videos
slow_render.clear()
jid = job("several", wait_for=(), text="One.\n\nTwo.\n\nThree.")
wait(lambda: any(m["id"] == jid and m["type"] == "progress" for m in said), "the first is made")
other = job("classic", tab=2, wait_for=(), text="From another tab.")
wait(lambda: "waiting" in kinds(other), "it waits")
slow_render.set()
wait(lambda: any(m["id"] == jid and m["type"] == "done" and "n" not in m for m in said), "all made")
order = [(m["id"], m.get("n")) for m in said if m["type"] == "done" and m["id"] in (jid, other)]
ok(order == [(jid, 0), (other, None), (jid, 1), (jid, 2), (jid, None)], order)
ok(any(m["id"] == jid and m.get("n") == 1 and m["type"] == "waiting" for m in said))

# Stop in the second video: while it is made, while it waits; the third never starts
for moment in ("render", "waiting"):
    wait(lambda: not engine._line, "free")
    before = len(cfgs)
    slow_render.clear()
    jid = job("several", wait_for=(), text="One.\n\nTwo.\n\nThree.")
    wait(lambda: any(m["id"] == jid and m["type"] == "progress" for m in said), "the first is made")
    other = job("classic", tab=2, wait_for=(), text="In between.") if moment == "waiting" else ""
    if other:
        wait(lambda: "waiting" in kinds(other), "in line")
    just_one.append(1)
    slow_render.set()
    wait(lambda: any(m["id"] == jid and m["type"] == "done" and m.get("n") == 0 for m in said), "the first is done")
    wait(lambda: any(m["id"] == jid and m.get("n") == 1 and m["type"] in ("progress", "waiting") for m in said) or last("done", id=jid).get("n") is None, "the second")
    engine.cancel(jid)
    slow_render.set()
    wait(lambda: any(m["id"] == jid and m["type"] == "done" and "n" not in m for m in said), "ended")
    ok(last("done", id=jid)["stopped"] is True and {m["n"] for m in said if m["id"] == jid and "n" in m} == {0, 1}, moment)
    ok([m["n"] for m in said if m["id"] == jid and m["type"] == "done" and "n" in m] == [0], moment + ": only the first was made")
    wait(lambda: not engine._line and jid not in engine._stops and jid not in engine._cancelled, "nothing is left behind")

# Stop: while one is made, while it waits in line, while it is written, and before the first
for moment in ("render", "waiting", "writing", "at once"):
    wait(lambda: not engine._line, "free")
    (slow_render if moment in ("render", "waiting") else hold).clear()
    other = job("classic", tab=2, wait_for=(), text="Blocks the line.") if moment == "waiting" else ""
    if other:
        wait(lambda: "progress" in kinds(other), "blocking")
    before = len(cfgs)
    jid = job("several", wait_for=(), text="One.\n\nTwo.\n\nThree.")
    want = {"render": "progress", "waiting": "waiting", "writing": "stage"}.get(moment)
    if want:
        wait(lambda: want in kinds(jid), moment)
    engine.cancel(jid)
    wait(lambda: any(m["id"] == jid and m["type"] == "done" and "n" not in m for m in said), "ended " + moment)
    ok(last("done", id=jid)["stopped"] is True and not any(m["id"] == jid and m["type"] == "done" and "n" in m for m in said), moment)
    ok({m["n"] for m in said if m["id"] == jid and "n" in m} <= {0}, "the others never start")
    ok(len(cfgs) - before == (1 if moment == "render" else 0), moment)
    slow_render.set()
    hold.set()
    if other:
        wait(lambda: "done" in kinds(other), "the other tab's video goes on")
    wait(lambda: jid not in engine._stops and jid not in engine._cancelled, "nothing is left behind")

# --- Promo --------------------------------------------------------------------------------------------------------------
app = os.path.join(home, "my app")
os.makedirs(os.path.join(app, "docs"))
with open(os.path.join(app, "README.md"), "w", encoding="utf-8") as fh:
    fh.write("# Tidy\n\nTidy sorts your files by itself.\n\n![one](docs/a.png)\n\napi_key = 12345678901234567890\n\n## Sorts by date\n## Finds copies\n## Undo\n")
for i, name in enumerate(("a", "b", "c")):
    Image.new("RGB", (800, 500), (40 * i, 90, 120)).save(os.path.join(app, "docs", name + ".png"))
Image.new("RGBA", (256, 256), (255, 0, 0, 90)).save(os.path.join(app, "logo.png"))
with open(os.path.join(app, "style.css"), "w") as fh:
    fh.write("body{background:#101820;color:#ffffff} a{color:#ff8800} .b{background:#ff8800}")


def settled():
    wait(lambda: not promos._tabs[1]["busy"], "promo")
    sb._work.join()
    return last("promo")


cmd("promo_open")
ok(last("promo")["items"] == [] and last("promo")["count"] == "")
cmd("promo_fill")
ok("Add screenshots or a README" in last("promo")["told"] and last("promo")["told_bad"])
cmd("promo_source", path=app)
now = settled()
ok(len(now["items"]) == 3 and now["count"] == "3 of 3 used" and now["logo"] and now["source"] == app and not now["note"], now)
ok(all(os.path.isfile(i[1]) for i in now["items"]) and Image.open(now["logo"]).mode == "RGBA")
cmd("promo_tick", path=now["items"][1][0], on=False)
ok(last("promo")["count"] == "2 of 3 used")
cmd("promo_add", paths=[now["items"][0][0], os.path.join(app, "README.md")])
ok(len(last("promo")["items"]) == 3, "neither twice nor something that isn't a picture")
many = []
for i in range(12):
    many.append(os.path.join(home, f"shot{i}.png"))
    Image.new("RGB", (640, 400), (i * 20, 10, 10)).save(many[-1])
cmd("promo_add", paths=many)
now = last("promo")
ok(len(now["items"]) == 12 and sum(i[3] for i in now["items"]) == 6 and "3 left out" in now["note"] and now["bad"], now["note"])
cmd("promo_tick", path=now["items"][1][0], on=True)
ok(last("promo")["count"] == "6 of 12 used (at most 6)" and len(promos.used(promos._tabs[1])) == 6)

asked = []


def fake_fill(readme, ask, tries=3):
    asked.append(readme)
    return promo.Promo(name="Tidy", hook="Your files, sorted.", what="Sorts files", result="A tidy folder",
                       features=[promo.Feature("Sorts by date", "on its own"), promo.Feature("Undo")]), ["Check them."]


promos_form = sys.modules["vidgen.promo.form"]
real_fill, promos_form.fill = promos_form.fill, fake_fill
cmd("promo_fill")
now = settled()
got = last("promo_filled")
ok("Tidy sorts" in asked[-1] and "123456789" not in asked[-1], "a key in the README never reaches the writer")
ok(got["hook"] == "Your files, sorted." and got["features"] == [["Sorts by date", "on its own"], ["Undo", ""], ["", ""]] and "Check them" in now["told"])

LINES = dict(name="Tidy", hook="Your files, sorted.", what="Sorts files", link="tidy.app", result="", claim="",
             features=[["Sorts by date", ""], ["  ", "x"], ["", ""]], tone="cinematic", aspect="1:1", seconds=15, music=False, volume=0.5, effects=0.0)
browser.find = lambda *_a: None
cmd("promo", **LINES)
ok("web browser" in last("failed")["text"])
browser.find = lambda *_a: ("Chrome", "x")
cmd("promo", **dict(LINES, hook=" "))
ok("name and the first line" in last("failed")["text"])
made_with, go = [], threading.Event()
go.set()


def fake_make(p, out, palette=None, logo="", music=None, sfx_folder=None, effects_volume=1.0, volume=1.0, should_stop=None, progress=None):
    made_with.append(dict(p=p, out=out, palette=palette, logo=logo, music=music, volume=volume, effects=effects_volume))
    progress(15, 60)
    while not go.is_set():
        if should_stop():
            raise writer.Stopped()
        time.sleep(0.005)
    if "TOO LONG" in p.hook:
        raise promo.PromoError("The video can't be made as it is:\n- a line is too long")
    open(out, "wb").write(b"promo")
    return [promo.Scene("outro", 0, 3, {})]


promo.make = fake_make
from vidgen import mastering  # noqa: E402
mastering.run_ffmpeg = lambda args: open(args[-1], "wb").write(b"jpg")
jid = cmd("promo", **LINES)
wait(lambda: kinds(jid)[-1] == "done", "promo made")
m = made_with[-1]
ok(m["p"].tone == "cinematic" and m["p"].aspect == "1:1" and m["p"].seconds == 15 and [f.title for f in m["p"].features] == ["Sorts by date"] and len(m["p"].shots) == 6)
ok(m["music"] is None and m["volume"] == 0.5 and m["effects"] == 0.0 and m["logo"] and m["palette"] is not None, m)
ok(last("done")["paths"] == [os.path.join(out_dir, "Tidy promo (Cinematic).mp4")] and os.path.isfile(last("promo_made")["poster"]))
ok(last("promo_made")["words"] == "Your files, sorted.\n\nTidy: Sorts files\ntidy.app")
jid = cmd("promo", **LINES)
wait(lambda: kinds(jid)[-1] == "done", "again")
ok(last("done")["paths"][0].endswith("(2).mp4"), "never over the first one")
jid = cmd("promo", **LINES, save_to=home, save_name="a:b?")
wait(lambda: kinds(jid)[-1] == "done", "named")
ok(os.path.basename(last("done")["paths"][0]) == "ab.mp4", last("done"))
jid = cmd("promo", **dict(LINES, hook="TOO LONG"))
wait(lambda: kinds(jid)[-1] == "failed", "too long")
ok("a line is too long" in last("failed")["text"])
go.clear()
jid = cmd("promo", **LINES)
wait(lambda: "progress" in kinds(jid), "drawing")
engine.cancel(jid)
wait(lambda: kinds(jid)[-1] == "cancelled", "promo stopped")
go.set()

cmd("promo_github", link="example.com/x")
ok("Paste a link" in last("promo")["note"] and last("promo")["bad"] and not last("promo")["busy"])
fetched = []


def from_github(link, work=None, cache=None):
    fetched.append((link, cache))
    return pictures.Found([many[0]], "", "# Other\nWords", [])


pictures.from_github = from_github
cmd("promo_clear")
ok(last("promo")["items"] == [] and last("promo")["logo"] == "")
cmd("promo_github", link="github.com/a/b")
now = settled()
ok(len(now["items"]) == 1 and now["source"] == "The README from GitHub" and fetched[-1][1].startswith(home))
cmd("promo_fill")
settled()
ok(asked[-1].startswith("# Other"), "the link's README, not the folder's from before")
cmd("promo_logo", path=many[1])
ok(last("promo")["logo"])
cmd("promo_logo", path="")
ok(not last("promo")["logo"])
hold_fill = threading.Event()


def slow_fill(readme, ask, tries=3):
    while not sb.core._stops[promos._tabs[1]["job"]].is_set():
        time.sleep(0.005)
    raise writer.Stopped()


promos_form.fill = slow_fill
cmd("promo_fill")
wait(lambda: "reading" in last("promo")["told"], "reading")
ok(last("promo")["busy"] == "fill")
cmd("promo", **LINES)
ok("Wait until" in last("failed")["text"])
cmd("promo_stop")
ok(settled()["told"] == "Stopped.")
cmd("promo_fill")
wait(lambda: promos._tabs[1]["busy"] == "fill", "again")
cmd("board_close")   # closing the tab ends it
ok(1 not in promos._tabs)
wait(lambda: not engine._line, "the line is free")
cmd("files", kind="readme", path=app)
ok([f[0] for f in last("files")["files"]] == ["README.md"])

assert not [m for m in said if m["type"] == "board_say"], [m for m in said if m["type"] == "board_say"]
print(f"story, several and promo ok: {checks} checks, {number} commands", flush=True)
os._exit(0)
