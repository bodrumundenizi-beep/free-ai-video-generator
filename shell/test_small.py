"""The small pages on the engine's side (5.8): the questions, the script, the result, a copy, Translate, My voice,
the first start, a report and the Windows tip. Offline, in a throw-away APPDATA; the writer, the render, the
microphone, the mouse and Windows' settings are stand-ins."""
import os
import subprocess
import sys
import tempfile
import threading
import time
import types
import wave
import webbrowser

home = tempfile.mkdtemp(prefix="avs-small-test-")
os.environ.update(APPDATA=home, LOCALAPPDATA=os.path.join(home, "local"), AVS_OFFLINE="1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import asks  # noqa: E402
import draftpage  # noqa: E402
import firstrun  # noqa: E402
import myvoicepage  # noqa: E402
import prefs  # noqa: E402
import results  # noqa: E402
import storyboard as sb  # noqa: E402
import tippage  # noqa: E402
import gui.base as base  # noqa: E402
from vidgen import (draft, drive, footage, imagegen, keyvault, localvoice, mastering, myvoice, paths, projects, putback,  # noqa: E402
                    render, screen, uiread, voicepack, voices, writer)
from vidgen.script import parse_script  # noqa: E402

assert base.SETTINGS_DIR.startswith(home) and myvoice.MY_FOLDER.startswith(home), "never the real settings"
keyvault.PREFIX = "AIVideoStudioTest_small/"
base.THUMB_DIR = os.path.join(home, "thumbs")
out_dir = os.path.join(home, "Videos")
os.makedirs(out_dir)
paths.safe_folders = lambda *_a: [out_dir]
prefs.output_folder = lambda _st: out_dir
opened, played = [], []
webbrowser.open = lambda url: opened.append(url)
os.startfile = lambda path: opened.append(path)
sb.play = lambda path: played.append(path)
dog = threading.Timer(110, lambda: (print("WATCHDOG", flush=True), os._exit(3)))
dog.daemon = True
dog.start()
said, number, checks = [], 0, 0
engine.send = lambda msg, **more: said.append(dict({"n": msg["_n"]} if "_n" in msg else {}, **more, id=msg.get("id"), tab=msg.get("tab")))


def ok(test, what=""):
    global checks
    checks += 1
    assert test, what


def wait(test, what, seconds=15):
    end = time.time() + seconds
    while not test():
        assert time.time() < end, ("too slow:", what, said[-4:])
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


def have(kind, **has):
    return any(m["type"] == kind and all(m.get(k) == v for k, v in has.items()) for m in said)


def idle():
    wait(lambda: not engine._line, "the line is free")
    sb._work.join()


# --- stand-ins ------------------------------------------------------------------------------------------------
imagegen.installed = lambda: False
localvoice.installed = lambda: True
gate = threading.Event()
gate.set()
answers = {"content": "Fun facts"}


class Session:
    gpu_failed = False

    def __init__(self, should_stop=None, gpu=False, **_k):
        self.should_stop = should_stop or (lambda: False)

    def __enter__(self): return self
    def __exit__(self, *_a): pass

    def _hold(self):
        while not gate.is_set():
            if self.should_stop():
                raise writer.Stopped()
            time.sleep(0.005)

    def suggest(self, text, last=None, padding=0.3):
        self._hold()
        found = draft.suggest(text, last, padding)
        kind = [k for k in draft.CONTENT if k != found.audience.content][0]
        answers["content"] = kind
        return types.SimpleNamespace(audience=draft.Audience(kind, found.audience.age, found.audience.platform), length=found.length)

    def write(self, text, audience, length, padding, cards, ai, web, progress=None, photos=(), **_k):
        self._hold()
        if "BAD" in text:
            raise writer.WriterError("The Smart writer gave an empty answer.")
        scenes = [draft.DraftScene(sentence=i, visual=f"street {i}", voice=f"Line {i} about the city here.") for i in range(3)]
        return draft.Draft(draft.to_script(scenes, False, draft.AI_NONE), scenes, 20, length, "en-US-ChristopherNeural",
                           audience._platform().aspect, source="Smart writer")

    def upload_text(self, script):
        self._hold()
        return {"title": "A title", "description": "Words", "tags": ["one", "two"]}

    def translate(self, lines, language):
        self._hold()
        return [f"{language}: {line}" for line in lines]


writer.Session = Session
writer.ready = lambda *_a: (True, "")
writer.installed = lambda *_a: True
writer.runtime_path = lambda: "llama"
cfgs = []


def fake_render(cfg, ui):
    cfgs.append(cfg)
    if cfg.get("cancel") is not None and cfg["cancel"].is_set():
        ui._post("cancelled")
        return
    picked = cfg["ask_clips"]([{"index": 1, "visual": "a dog", "voice": "Line 1", "still": ""}]) if cfg.get("ask_clips") and clip_asks else {}
    if picked is None:
        ui._post("cancelled")
        return
    cfgs[-1]["picked"] = picked
    with open(cfg["output_path"], "wb") as fh:
        fh.write(b"video")
    ui._post("finished", ok=True, title="Render complete", message="Saved", paths=[cfg["output_path"]])


clip_asks = False
render.render_worker = fake_render
engine.project_thumb = lambda _p, _v: 20.0
prefs.changed({"pixabay_key": "k1" * 10, "voice_online": True})


def job(cmd_, tab=1, ends=("done", "failed", "cancelled"), **more):
    global number
    number += 1
    jid = f"t{number}"
    msg = {"id": jid, "tab": tab, "cmd": cmd_, **more}
    threading.Thread(target=engine.run_heavy, args=(msg, engine.classic if cmd_ == "classic" else engine.board_make), daemon=True).start()
    if ends:
        wait(lambda: any(m["id"] == jid and m["type"] in ends for m in said), f"{cmd_} {jid}")
        idle()
    return jid


TEXT = "Cats sleep a lot. They dream too. A cat can sleep for sixteen hours a day. Nobody knows why."

# --- A few questions --------------------------------------------------------------------------------------------
cmd("draft_open", text="  ")
ok("Paste or type" in last("draft_refused")["text"])
gate.clear()
cmd("draft_open", text=TEXT)
first = last("draft")
ok(first["view"] == "questions" and first["script"] is None and "picked from your text" in first["reason"] and first["busy"], first)
ok(first["count"].startswith("19 words") and set(first["kinds"]) == set(draft.CONTENT) and first["button"] == "Write the script", first)
cmd("draft_set", key="age", value=first["ages"][-1])
gate.set()
wait(lambda: last("draft")["busy"] == "", "suggested")
now = last("draft")
ok(now["content"] == answers["content"] and now["age"] == first["ages"][-1], "the writer's answers, but never over the user's")
cmd("draft_set", key="platform", value="YouTube long-form")
ok(last("draft")["aspect"] == "16:9" and last("draft")["length"] != "", last("draft"))
cmd("draft_set", key="nonsense", value="x")
cmd("draft_write")
wait(lambda: last("draft")["view"] == "script", "written")
page = last("draft")
ok(page["script"]["smart"] and len(page["script"]["scenes"]) == 3 and page["script"]["scenes"][0] == ["Line 0 about the city here.", "Clip: street 0"], page["script"])
ok(not os.path.isdir(projects.ROOT) or not os.listdir(projects.ROOT), "nothing is kept before it is opened")
idle()
cmd("draft_view", view="questions")
cmd("draft_use")
pid = last("draft_saved")["project"]
kept = projects.load(pid)
ok(kept["source"] == TEXT and kept["settings"]["aspect"] == "16:9" and "Line 0" in kept["script"], kept)
cmd("draft_use")
ok(last("draft_saved")["project"] == pid and len(os.listdir(projects.ROOT)) == 1, "pressed twice, still one video")
# the writer fails, or isn't there: the user's own words
cmd("draft_open", text=TEXT + " BAD.")
idle()
cmd("draft_write")
wait(lambda: last("draft")["view"] == "script", "written")
page = last("draft")
ok(not page["script"]["smart"] and "empty answer" in page["script"]["note"] and "Quick split instead" in page["script"]["note"], page["script"])
idle()
# Quick split at the shortest length leaves sentences out; they can come back
long = " ".join(f"Fact number {i} is about a very big and old city by the sea." for i in range(40))
cmd("draft_open", text=long)
idle()
cmd("draft_set", key="mode", value="Quick split")
ok("exactly as written" in last("draft")["hint"])
cmd("draft_set", key="length", value=last("draft")["lengths"][0])
cmd("draft_write")
page = last("draft")["script"]
ok(page["dropped"] and page["left"].startswith("Left out to fit") and page["longer"], page["left"])
index = page["dropped"][0][0]
cmd("draft_back", index=index)
ok(index not in [d[0] for d in last("draft")["script"]["dropped"]], "it is back")
cmd("draft_longer")
ok(len(last("draft")["script"]["dropped"]) < len(page["dropped"]))
# stopped while it writes; closed while it writes
cmd("draft_set", key="mode", value="Smart writer")
gate.clear()
cmd("draft_write")
wait(lambda: last("draft")["doing"] == "write", "writing")
cmd("draft_stop")
wait(lambda: last("draft")["doing"] == "", "stopped")
ok(last("draft")["error"] == "" and not engine._line)
cmd("draft_write")
count = len(said)
draftpage.close({"tab": 1})
gate.set()
idle()
ok(not any(m["type"] == "draft" and m["view"] == "script" and m["doing"] == "" for m in said[count + 1:]), "a closed tab is told nothing")
# with a template the questions are answered by it, and still shown
name = next(n for n, t in draft.TEMPLATES.items() if not t.story)
cmd("draft_open", text=TEXT, template=name)
ok(name in last("draft")["reason"] and last("draft")["content"] == draft.TEMPLATES[name].audience.content and not last("draft")["busy"])
# no key at all: the key page
prefs.changed({"pixabay_key": ""})
cmd("draft_open", text=TEXT, tab=4)
ok(last("open_page", tab=4)["page"] == "welcome" and "footage key" in last("draft_refused", tab=4)["text"])
jid = job("classic", text=TEXT)
ok(have("open_page", id=jid) and said[-1]["type"] == "failed")
prefs.changed({"pixabay_key": "k1" * 10})

# --- a question in the middle of a job ------------------------------------------------------------------------------
clip_asks = True
jid = job("classic", ends=("need",), text=TEXT, straight=True) if False else None
number += 1
jid = f"t{number}"
threading.Thread(target=engine.run_heavy, args=({"id": jid, "tab": 1, "cmd": "classic", "text": TEXT, "straight": True}, engine.classic), daemon=True).start()
wait(lambda: have("need", id=jid), "asked about a clip")
need = last("need", id=jid)
ok(need["kind"] == "clips" and need["rows"] == [{"scene": 2, "visual": "a dog", "voice": "Line 1", "still": ""}], need)
cmd("answer", job="another", value=[True])
ok(not have("needed", id=jid), "an answer to another job is not this one's")
cmd("answer", job=jid, value=[True])
wait(lambda: have("post_text", id=jid), "made")
idle()
ok(cfgs[-1]["picked"] == {1: "next"} and have("needed", id=jid) and have("done", id=jid))
post = last("post_text", id=jid)
ok(post["post"] == ["A title", "Words", "one, two"] and projects.load(post["project"])["upload"]["title"] == "A title", post)
ok(os.path.isfile(os.path.splitext(cfgs[-1]["output_path"])[0] + ".upload.txt") and post["project"] not in results._writing)
order = [m["type"] for m in said if m["id"] == jid]
ok(order.index("done") < order.index("post_text"), "the video first, its text after")
# stopped while the question is open; and "Cancel the video"
for how in ("stop", "none"):
    number += 1
    jid = f"t{number}"
    threading.Thread(target=engine.run_heavy, args=({"id": jid, "tab": 1, "cmd": "classic", "text": TEXT, "straight": True}, engine.classic), daemon=True).start()
    wait(lambda: have("need", id=jid), "asked")
    engine.cancel(jid) if how == "stop" else cmd("answer", job=jid, value=None)
    wait(lambda: have("cancelled", id=jid) or have("done", id=jid), how)
    idle()
    ok(have("needed", id=jid) and not asks._waiting and not results._writing, how)
clip_asks = False
# a slow PC
sb.ai_slow = lambda _st: True
imagegen.installed = lambda: True
SLOW = {"api_key": "x", "ai_images_speed": next(s for s in imagegen.SPEEDS if s != imagegen.FAST)}
few = [types.SimpleNamespace(visual=f"v{i}", voice="", is_ai=True, is_local=False) for i in range(10)]
for value, want in (("reuse", {"ai_reuse": base.SLOW_AI_SCENES}), ("fast", {"ai_images_speed": imagegen.FAST}), ("all", {}), ("", None)):
    got, m = [], {"id": f"s{value}", "tab": 1}
    for s in few:
        s.voice = value or "none"
    t = threading.Thread(target=lambda m=m, got=got: got.append(asks.slow(m, threading.Event(), SLOW, few)), daemon=True)
    t.start()
    wait(lambda m=m: have("need", id=m["id"]), "slow")
    need = last("need", id=m["id"])
    ok(need["kind"] == "slow" and need["title"].startswith("10 AI pictures: about ") and [o[0] for o in need["options"]] == ["all", "reuse", "fast"], need)
    asks.answer({"job": m["id"], "value": value or None})
    t.join(5)
    ok(got == [want], (value, got))
few[0].voice = "all"
for s in few:
    s.voice = "all"
ok(asks.slow({"id": "again", "tab": 1}, threading.Event(), SLOW, few) == {} and not have("need", id="again"), "agreed once")
sb.ai_slow = lambda _st: False
imagegen.installed = lambda: False

# --- Your video is ready ------------------------------------------------------------------------------------------------
ffmpeg = mastering.ffmpeg_exe()


def film(name, size, sound=True):
    path = os.path.join(out_dir, name)
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc=s={size}:d=1.5:r=30",
                    *(["-f", "lavfi", "-i", "sine=d=1.5"] if sound else []), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", path], check=True)
    return path


tall, wide, mute = film("a tall one.mp4", "270x480"), film("a wide one.mp4", "480x270"), film("mute.mp4", "270x480", False)
open(os.path.splitext(tall)[0] + ".thumbnail.jpg", "wb").close()
script = "Visual: cat\nVoice: Cats sleep.\n\nVisual: dog\nVoice: Dogs run."


def project(**data):
    new = projects.new_id()
    projects.save(new, {"script": script, "settings": {"aspect": "9:16", "voice": "en-US-ChristopherNeural"}, "title": "Cats", **data})
    return new


both = project(videos=[tall, wide], upload={"title": "T", "description": "D", "tags": ["a"]})
cmd("made_open", project=both)
wait(lambda: have("made", project=both), "the page")
made = last("made", project=both)
ok(made["names"] == ["Tall", "Wide"] and made["both"] and made["videos"][0]["thumb"] and not made["videos"][1]["thumb"], made)
ok(made["videos"][0]["length"] in ("0:01", "0:02") and os.path.isfile(made["videos"][0]["poster"]) and made["post"] == ["T", "D", "a"] and not made["writing"])
two = project(videos=[tall, mute, os.path.join(out_dir, "gone.mp4")])
results.expect(two)
cmd("made_open", project=two)
wait(lambda: have("made", project=two), "the page")
ok(last("made", project=two)["names"] == ["Version 1", "Version 2"] and last("made", project=two)["writing"], last("made", project=two))
results.expect(two, False)
for gone in ("nothing", project(videos=[os.path.join(out_dir, "gone.mp4")])):
    cmd("made_open", project=gone)
    wait(lambda gone=gone: have("made_gone", project=gone), "gone")
for path, has in ((tall, True), (mute, False)):
    cmd("made_sound", path=path)
    wait(lambda path=path: have("made_play", path=path), "play")
    play = last("made_play", path=path)
    ok(bool(play["sound"]) is has and (play["w"], play["h"]) == (270, 480) and play["fps"] > 0 and os.path.isfile(play["ffmpeg"]), play)
    raw = subprocess.run([play["ffmpeg"], "-hide_banner", "-nostdin", "-loglevel", "error", "-i", path, "-an", "-vf",
                          f"fps={play['fps']},scale={play['w']}:{play['h']}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    ok(len(raw) % (270 * 480 * 3) == 0 and len(raw) // (270 * 480 * 3) >= 1.4 * play["fps"], "whole frames")
cmd("made_sound", path=os.path.join(out_dir, "gone.mp4"))
wait(lambda: have("made_play", path=os.path.join(out_dir, "gone.mp4")), "gone")
ok("can't be found" in last("made_play")["error"])
broken = os.path.join(out_dir, "broken.mp4")
with open(broken, "wb") as fh:
    fh.write(b"video")
cmd("made_sound", path=broken)
wait(lambda: have("made_play", path=broken), "a broken file is said, not waited for")
ok("can't be played" in last("made_play", path=broken)["error"])
cmd("made_thumb", path=tall)
ok(opened.pop().endswith("a tall one.thumbnail.jpg"))
cmd("made_no_tip")
ok(base.load_settings()["key_tip"] is False)

# --- Make a copy -----------------------------------------------------------------------------------------------------------
cmd("copy_page", project=both)
page = last("copy_page", project=both)
ok(not page["gone"] and page["wide"] is False and page["voice"] == "en-US-ChristopherNeural" and len(page["voices"]) > 10 and "AI pictures" not in page["same"], page)
drawn = project(script="Visual: ai: a cat\nVoice: Cats sleep.")
cmd("copy_page", project=drawn)
ok("used again" in last("copy_page")["same"] and "1 to make, about" in last("copy_page")["other"], last("copy_page"))
before = len(os.listdir(projects.ROOT))
cmd("copy_make", project=both, wide=True, voice="en-US-JennyNeural", make=False)
new = last("copy_made")["project"]
copy = projects.load(new)
ok(new != both and copy["settings"]["aspect"] == "16:9" and copy["settings"]["voice"] == "en-US-JennyNeural" and copy["script"] == script, copy)
ok(projects.load(both)["settings"]["aspect"] == "9:16" and len(os.listdir(projects.ROOT)) == before + 1)
cmd("copy_make", project="nothing", wide=True, voice="x", make=True)
ok(last("copy_page", project="nothing")["gone"])
# an open Storyboard's last words are in the copy
cmd("board_open", project=both, tab=2)
sb.boards_[2]["board"].scenes[0].voice = "Changed a moment ago."
sb.boards_[2]["dirty"] = True
cmd("copy_make", project=both, wide=False, voice="en-US-JennyNeural", make=False)
ok("Changed a moment ago." in projects.load(last("copy_made")["project"])["script"])

# --- Translate -----------------------------------------------------------------------------------------------------------------
cmd("translate_page", project=both)
page = last("translate_page", project=both)
ok(len(page["languages"]) == len(voices.LANGUAGES) and all(len(row[2]) for row in page["languages"]) and page["note"] == "", page)
language = page["languages"][0][0]
cmd("translate", project=both, language="Klingon", voice="")
ok(last("translate_say")["tone"] == "bad")
cmd("translate", project=both, language=language, voice="")
wait(lambda: have("translated"), "translated")
idle()
new = projects.load(last("translated")["project"])
ok(new["title"] == f"Cats ({language})" and new["language"] == language and "upload" not in new, new)
ok([s.voice for s in parse_script(new["script"])][1] == f"{language}: Dogs run." and voices.persona(new["settings"]["voice"]).language == language)
ok("upload" in projects.load(both) and projects.load(both)["title"] == "Cats", "the original is as it was")
cmd("board_open", project=last("translated")["project"], tab=3)
cmd("translated_note", tab=3)
ok("Read the lines" in last("board_say")["text"])
gate.clear()
cmd("translate", project=both, language=language, voice="")
wait(lambda: "is translating" in last("translate_say")["text"], "translating")
import shutil  # noqa: E402
count = len(os.listdir(projects.ROOT))
sb.boards_.pop(2)
shutil.rmtree(projects.folder(both))
gate.set()
wait(lambda: not last("translate_say")["busy"], "gone")
ok("can't be found" in last("translate_say")["text"] and len(os.listdir(projects.ROOT)) == count - 1, last("translate_say"))
gate.clear()
cmd("translate", project=two, language=language, voice="")
wait(lambda: "is translating" in last("translate_say")["text"], "translating")
cmd("translate_stop")
wait(lambda: not last("translate_say")["busy"], "stopped")
ok("Stopped" in last("translate_say")["text"] and not results._busy)
gate.set()
idle()
writer.ready = lambda *_a: (False, "It isn't downloaded.")
cmd("translate_page", project=two)
ok(last("translate_page")["note"] == "Translating needs the Smart writer. It isn't downloaded.")
writer.ready = lambda *_a: (True, "")

# --- My voice --------------------------------------------------------------------------------------------------------------------
rec, broken = [], []


def fake_mci(command):
    rec.append((threading.current_thread().name, command))
    if broken and command.startswith("record"):
        raise OSError("There is no microphone.")
    if command.startswith("save"):
        with wave.open(command.split('"')[1], "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\0\0" * 22050 * 30)
    return ""


base.mci, myvoicepage.microphones = fake_mci, lambda: ["Headset", "Webcam"]
myvoice.available = lambda: ""
pack = {"on": False}
myvoice.installed = lambda: pack["on"]
cmd("voice_page")
wait(lambda: have("voice_page"), "the page")
v = last("voice_page")
ok(len(v["sentences"]) == 6 and v["mics"] == ["Headset", "Webcam"] and v["mic"] == -1 and not v["has"] and "about 7 GB" in v["pack"], v)
cmd("voice_mic", at=1)
cmd("voice_record")
ok(last("voice_page")["recording"] and ("set myvoice input 1" in [c for _t, c in rec]))
cmd("voice_hear", what="mine")
ok(not played, "not while it records")
cmd("voice_record")
v = last("voice_page")
ok(not v["recording"] and v["has"] and v["seconds"] == 30 and "Recorded" in v["said"], v)
ok(len({t for t, _c in rec}) == 1, "one thread has the microphone")
cmd("voice_hear", what="mine")
ok(played.pop().endswith(myvoice.RECORDING))
broken.append(1)
cmd("voice_record")
ok(last("voice_page")["tone"] == "bad" and "no microphone" in last("voice_page")["said"] and last("voice_page")["has"], "the old recording is kept")
broken.clear()
cmd("voice_record")
cmd("voice_left")
ok(not myvoicepage._rec["on"], "never on where nobody sees it")
cmd("voice_record")
myvoicepage.close({"tab": 1})
ok(not myvoicepage._rec["on"] and rec[-1][1] == "close myvoice")


def install(progress, should_stop):
    progress("Downloading PyTorch", 0.5)
    while not gate.is_set():
        if should_stop():
            raise voicepack.PackError("Stopped.")
        time.sleep(0.005)
    pack["on"] = True


def make(path):
    with open(os.path.join(myvoice.MY_FOLDER, myvoice.SAMPLE), "wb") as fh:
        fh.write(b"wav")


myvoice.download, myvoice.make = install, make
myvoice.ready = lambda: pack["on"]
gate.clear()
cmd("voice_make")
wait(lambda: last("voice_page")["share"] == 0.5, "downloading")
cmd("voice_record")
ok(not last("voice_page")["recording"], "no recording while it is made")
cmd("voice_stop")
wait(lambda: not last("voice_page")["busy"], "stopped")
ok("carries on" in last("voice_page")["said"], last("voice_page")["said"])
gate.set()
idle()
cmd("voice_make")
wait(lambda: last("voice_page")["tone"] == "good", "made")
idle()
ok(myvoicepage._raw_voice() == voices.MY_VOICE and played.pop().endswith(myvoice.SAMPLE) and last("voice_page")["made"])
gone = []
voicepack.remove, myvoice.close_speaker = lambda: (gone.append(1), pack.update(on=False)), lambda: None
cmd("voice_remove")
ok(last("ask")["danger"] and not gone)
cmd("voice_remove", sure=True)
ok(gone and myvoicepage._raw_voice() == voices.DEFAULT_ID and last("voice_page")["has"], myvoicepage._raw_voice())

# --- the first start ---------------------------------------------------------------------------------------------------------------
firstrun.put_back = lambda entry: said.append({"type": "put back", "entry": entry})


def start(**settings):
    prefs.changed(dict(dict(tour_seen=True, whats_new_off=False, whats_new_seen=firstrun.NEWS, welcome_seen=True, old_writer_asked=True), **settings))
    said.clear()
    cmd("first")
    return next((m["show"] for m in said if m["type"] == "first"), "")


prefs._old_writer = lambda: []
ok(start(tour_seen=False, whats_new_seen="") == "tour" and base.load_settings()["whats_new_seen"] == firstrun.NEWS)
cmd("seen", what="tour", lead=True)
ok(not have("open_page"), "there is a key")
prefs.changed({"pixabay_key": "", "welcome_seen": False})
cmd("seen", what="tour", lead=True)
ok(last("open_page")["page"] == "welcome" and base.load_settings()["tour_seen"])
ok(start(whats_new_seen="5.7.0") == "news" and start(whats_new_seen="5.7.0", whats_new_off=True) == "" and start() == "")
cmd("seen", what="news", off=True)
ok(base.load_settings()["whats_new_off"])
ok(start(welcome_seen=False) == "welcome")
prefs._old_writer = lambda: [type("Old", (), {"size": 5_000_000_000, "name": "old"})()]
ok(start(old_writer_asked=False) == "" and last("ask")["no"] == "Keep it" and last("ask")["cmd"] == "prefs_do" and "5.0 GB" in last("ask")["text"], last("ask"))
cmd("prefs_do", **last("ask")["no_args"])
ok(base.load_settings()["old_writer_asked"] is True, "Keep it: not asked again")
prefs._old_writer = lambda: []
putback.write(base.SETTINGS_DIR, "nightlight", "Night light", "Off")
ok(start() == "")
wait(lambda: have("put back"), "a switch left from a video")
putback.clear(base.SETTINGS_DIR)
cmd("keys")
ok([r[0] for r in last("keys")["rows"]] == list(base.KEY_PROVIDERS))
cmd("key_page", at=1)
ok(opened.pop() == base.KEY_PROVIDERS["Pexels" if list(base.KEY_PROVIDERS)[1] == "Pexels" else "Pixabay"]["page"])
cmd("key_test", at=0, value=" ")
ok(not last("key_told")["good"])
footage.check_key = lambda name, key: (key == "good", "Key works." if key == "good" else "That key was refused.")
for value, good in (("good", True), ("bad", False)):
    cmd("key_test", at=0, value=value)
    wait(lambda: not last("key_told")["busy"], "tested")
    ok(last("key_told")["good"] is good, last("key_told"))
cmd("key_save", values=["", " "])
ok("Paste a key first" in last("key_told")["text"] and not have("keys_saved"))
cmd("key_save", values=["abcdefabcdefabcdef12", ""])
st = base.load_settings()
ok(have("keys_saved") and st["welcome_seen"] and "abcdefabcdefabcdef12" in (st["api_key"], st["pixabay_key"]))

# --- Report a problem ---------------------------------------------------------------------------------------------------------------
engine.log({"id": "x", "tab": 1}, "Using key abcdefabcdefabcdef12 in " + os.path.expanduser("~") + "\\Videos")
cmd("report", error="It broke with abcdefabcdefabcdef12")
page = last("report")
who = os.environ.get("USERNAME", "nobody")
ok("abcdefabcdefabcdef12" not in page["text"] and who not in page["text"] and "Using key" in page["text"] and "What happened" not in page["text"], page["text"][:400])
cmd("report_copy", what=f"I pressed Make, {who}", text=page["text"])
clip = last("clip")["text"]
ok(clip.startswith("### What happened\nI pressed Make") and who not in clip.split("\n")[1])
cmd("report_open", what="", text=page["text"])
ok(opened[-1].startswith("https://github.com/") and "abcdefabcdefabcdef12" not in opened[-1] and "Render+failed" in opened[-1].replace("%20", "+"), opened[-1][:200])
ok(os.path.isfile(base.LOG_FILE))

# --- the Windows tip -------------------------------------------------------------------------------------------------------------------
Control = uiread.Control
switch, flips, closed, pages_ = {"Night light": "Off"}, [], [], []


def read(_hwnd=0, **_k):
    return [Control("Night light", "Button", switch["Night light"], 300, 400, 80, 30), Control("System", "Text", None, 120, 110, 60, 20)]


class Recorder:
    made = []

    def __init__(self, rect, path, popen=None, **_k):
        self.rect, self.path, self.marks, self.began, self.clock = rect, path, [], time.monotonic(), time.monotonic
        self.process = types.SimpleNamespace(kill=lambda: Recorder.made.append("killed"), poll=lambda: None)
        Recorder.made.append(path)

    def mark(self): self.marks.append(time.monotonic() - self.began)
    def stop(self): return time.monotonic() - self.began


slow = threading.Event()   # cleared: the switch takes its time to go back
slow.set()


def flip(hwnd, name, to, stop=lambda: False, clicking=lambda: None, **_k):
    if to == "Off":
        slow.wait(10)
    clicking()
    ok(putback.read(base.SETTINGS_DIR) is not None, "written down before the click")
    flips.append((name, to))
    if to == "On" and broken:
        return False
    switch[name] = to
    return True


front = {"hwnd": 0}
screen.open_window = lambda command, **_k: (pages_.append(command), front.update(hwnd=4242), 4242)[-1]
screen.foreground = lambda: front["hwnd"]
screen.foreground_rect = lambda: (100, 100, 1000, 800)
screen.monitors = lambda: [(0, 0, 1920, 1080)]
screen.can_record = lambda _rect, run=None: ""
screen.Recorder = Recorder
screen.mouse_down = lambda: False
screen.cut = lambda path, span, size, dest, *a, **k: (open(dest, "wb").close(), sizes.append(size), dest)[-1]
sizes = []
uiread.read, uiread.states = read, lambda controls: {c.name: c.state for c in controls if c.state in ("On", "Off")}
drive.settled = lambda _hwnd: read()
drive.close = lambda hwnd: closed.append(hwnd)
drive.route = lambda _place: "direct"
drive.flip = flip
drive.Driver.glide = lambda self, x, y: None
mastering.run_ffmpeg = lambda args, **_k: open(args[-1], "wb").close()
writer.installed = lambda *_a: False
import gui.tips as gt  # noqa: E402
gt.CLOSING_WAIT, gt.HOLD_WAIT = 150, 0.1
gt.RECORDINGS_DIR = os.path.join(home, "Recordings")
paths.recordings_dir = lambda _d: (os.makedirs(gt.RECORDINGS_DIR, exist_ok=True), (gt.RECORDINGS_DIR, False))[-1]
gt.mastering.run_ffmpeg = mastering.run_ffmpeg
bar_at = [580, 8, 760, 84]
real_send = engine.send


def app(msg, **more):
    """The app's side: it says where the bar is."""
    real_send(msg, **more)
    if more["type"] in ("tut_shrink", "tut_on", "tut_move"):
        if more["type"] == "tut_move":
            bar_at[1] = 980 if bar_at[1] == 8 else 8
        sb.post(sb.COMMANDS["tut_placed"], {"tab": msg.get("tab"), "rect": list(bar_at)})


engine.send = app
cmd("tip_open")
ok(sum(len(texts) for _n, texts in last("tip_list")["groups"]) > 60)
cmd("tip_record", text=" ")
ok(last("tip")["tone"] == "bad" and not last("tip")["busy"])
TIP = "how to turn on night light"
cmd("tip_record", text=TIP, hook=True, wide=False)
wait(lambda: have("ask"), "planned")
ok(last("ask")["no"] == "No" and "turn Night light on itself, then back off" in last("ask")["text"] and have("tip_front") and last("tip")["plan"][0].startswith("Opens "), last("ask"))
jid = f"t{number}"
ok(engine._line == [jid], "nothing else is made meanwhile")
cmd("tip_record", text=TIP, tab=2)
ok("being made right now" in last("tip", tab=2)["note"])
cmd("tip_record", text=TIP)
ok(last("tip", tab=1)["busy"], "pressed twice: the page still says it is busy")
cmd("tip_answer", yes=True)
wait(lambda: have("tut_shrink"), "the bar")
wait(lambda: have("tip_made"), "recorded and cut", 30)
idle()
ok(flips == [("Night light", "On"), ("Night light", "Off")] and switch["Night light"] == "Off" and putback.read(base.SETTINGS_DIR) is None, flips)
kinds = [m["type"] for m in said if m.get("id") == jid]
ok(kinds.count("tut_over") == 1 and kinds.index("tut_shrink") < kinds.index("tut_over") < kinds.index("tip_made"), kinds)
made = projects.load(last("tip_made")["project"])
ok(made["title"] == "How to turn on night light" and made["settings"]["aspect"] == "9:16" and len(parse_script(made["script"])) >= 4, made)
ok(sizes[-1][0] < sizes[-1][1] and last("tip")["tone"] == "good" and not last("tip")["busy"], (sizes[-1:], last("tip")))
ok(not closed, "a good recording leaves Windows' page open, as 5.7 does")
bars = [m for m in said if m["type"] == "tut_bar" and m["buttons"]]
ok(bars and all([b[0] for b in m["buttons"]] == ["cancel", "next"] for m in bars) and any("app turns Night light on" in m["text"] for m in bars), bars[:3])
ok(have("tut_on", hwnd="4242"))


def tip(yes=True, **more):
    said.clear()
    flips.clear()
    cmd("tip_record", text=TIP, hook=False, wide=True, **more)
    wait(lambda: have("ask"), "planned")
    if yes is not None:
        cmd("tip_answer", yes=yes)


# Cancel once the switch is flipped: put back first, the window after it
gt.CLOSING_WAIT = 60000
tip()
wait(lambda: switch["Night light"] == "On" and any(m["type"] == "tut_bar" and "That's it" in m["text"] for m in said), "flipped")
slow.clear()
cmd("tut_press", key="cancel")
wait(lambda: not last("tip")["busy"], "cancelled")
ok("Cancelled" in last("tip")["note"] and switch["Night light"] == "On", last("tip"))
cmd("tip_record", text=TIP)   # pressed again while the switch still goes back: it says why nothing happens
ok("being made right now" in last("tip")["note"], last("tip"))
slow.set()
idle()
ok(switch["Night light"] == "Off" and not have("tip_made") and have("tut_over"))
# No: the user clicks it; the app sees it and goes on; what the user changed has to go back
tip(yes=False)
wait(lambda: have("tut_on"), "recording")
wait(lambda: any(m["type"] == "tut_bar" and m["text"].startswith("Click Night light") for m in said), "their step")
ok(last("tut_bar")["line"] == "The mouse shows where; click it yourself.", last("tut_bar"))
time.sleep(0.8)   # the app has seen how it was
ok(not flips, "the app clicks nothing")
switch["Night light"] = "On"
wait(lambda: any(m["type"] == "tut_bar" and "That's it" in m["text"] for m in said), "seen")
cmd("tut_press", key="next")
wait(lambda: any(m["type"] == "tut_bar" and "Switch Night light back to Off" in m["line"] for m in said), "put it back")
ok(not have("tut_over"))
switch["Night light"] = "Off"
wait(lambda: have("tip_made"), "cut")
idle()
ok(projects.load(last("tip_made")["project"])["settings"]["aspect"] == "16:9" and not flips)
# Stop while the question is open, and the tab closed there
for how in ("tip_stop", "board_close"):
    tip(yes=None)
    cmd(how)
    wait(lambda: not last("tip")["busy"], how)
    idle()
    ok(tippage._now is None and not have("tut_shrink") and 4242 in closed, how)
# the screen can't be recorded: a card with the reason, for a report
screen.can_record = lambda _rect, run=None: "This PC doesn't let the app record the screen."
screen.LAST_FAILURE = "gdigrab: access denied"
cmd("tip_record", text=TIP)
wait(lambda: have("problem"), "told")
idle()
ok("access denied" in last("problem")["detail"] and last("tip")["tone"] == "bad" and not have("tut_shrink"), last("problem"))
screen.can_record, screen.LAST_FAILURE = lambda _rect, run=None: "", ""
# the bar is never over what the mouse clicks
run = tippage._now = tippage.Run({"id": "z", "tab": 1})
run.small, run.rect = True, (580, 8, 760, 84)
drive.Driver(1).glide(600, 40)
ok(have("tut_move") and run.rect[1] == 980)
tippage._now = None
# the app closes in the middle of it: the switch goes back, the recording ends
tip()
wait(lambda: switch["Night light"] == "On" and any(m["type"] == "tut_bar" and "That's it" in m["text"] for m in said), "flipped")
tippage.finish()
ok(switch["Night light"] == "Off" and Recorder.made[-1] == "killed" and putback.read(base.SETTINGS_DIR) is None)
idle()

results.finish()
for key in ("api_key", "pixabay_key"):
    prefs.changed({key: ""})
print(f"small pages ok: {checks} checks, {number} commands", flush=True)
os._exit(0)
