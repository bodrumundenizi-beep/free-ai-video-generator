"""The Storyboard's engine side, offline, in a throw-away APPDATA (real projects are never touched):
opening, typing, undo, order, sources, lengths, settings, saving, pictures, Change it, Make video."""
import os
import sys
import tempfile
import threading
import time

home = tempfile.mkdtemp(prefix="avs-board-test-")
os.environ["APPDATA"] = home          # before gui.base works out its folders
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import storyboard as sb  # noqa: E402
import gui.base as base  # noqa: E402
from PIL import Image  # noqa: E402
from vidgen import footage, imagegen, projects, writer  # noqa: E402

real_load = base.load_settings
base.load_settings = lambda: dict(real_load(), api_key="", pixabay_key="")   # offline: no stock search
said = []
engine.send = lambda msg, **more: said.append(dict(more, id=msg.get("id")))
played = []
sb.play = played.append               # nothing is ever played out loud here
real_ready = imagegen.installed
imagegen.installed = lambda: True

script = """Visual: ai: a girl running down a city street at night
Voice: The girl sprints down the street.

Visual: ai: a car speeding away, streetlights
Voice: The stranger drives fast.
Card: 5th and Maple

Visual: ai: a phone screen showing 911
Voice: He calls for help.

Visual: city traffic at night
Voice: The city keeps moving.
"""
settings = {"aspect": "9:16", "ai_images_look": "Dark comic", "ai_hero": "a young woman, red jacket", "ai_seed": 77}
pid = projects.new_id()
projects.save(pid, {"script": script, "settings": settings})
folder = projects.folder(pid)


def kept(prompt, colour="#334"):
    path = projects.picture_file(folder, imagegen.picture_key(prompt, "Dark comic", "9:16", settings["ai_hero"], 77))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", (480, 848), colour).save(path)
    return path


girl, car = kept("a girl running down a city street at night"), kept("a car speeding away, streetlights")
number = 0


def cmd(name, **more):
    """As the app sends it; back when the engine's worker has done it."""
    global number
    number += 1
    msg = {"id": f"t{number}", "tab": 3, "cmd": name, **more}
    sb.post(sb.COMMANDS[name], msg)
    sb._work.join()
    return msg["id"]


def last(kind):
    return next(m for m in reversed(said) if m["type"] == kind)


def wait(test, what, seconds=30):
    end = time.time() + seconds
    while not test():
        assert time.time() < end, f"waited for {what}"
        time.sleep(0.05)


def entry():
    return sb.boards_[3]


def lines():
    return [r["voice"] for r in last("board")["scenes"]]


# --- opening ---
cmd("board_open", project=pid)
board = last("board")
assert board["gen"] == 1 and len(board["scenes"]) == 4 and board["select"] == 0 and board["tall"], board
first, second, stock = board["scenes"][0], board["scenes"][1], board["scenes"][3]
assert first["kind"] == "ai" and first["shown"] == "a girl running down a city street at night", first
assert second["card"] == "5th and Maple" and stock["kind"] == "stock"
wait(lambda: len(entry()["stills"]) == 4, "the stills")
sb._work.join()
cmd("board_commit")
rows = last("board")["scenes"]
assert rows[0]["path"] and rows[0]["note"] == "AI picture" and max(Image.open(rows[0]["path"]).size) <= 540, rows[0]
assert not rows[2]["path"] and "Make picture" in rows[2]["note"], rows[2]
assert not rows[3]["path"] and "free key" in rows[3]["note"], rows[3]

# --- typing: one undo step per box, saved, the empty line can't stay ---
for text in ("The girl r", "The girl ru", "The girl runs."):
    cmd("board_edit", index=0, field="voice", value=text)
assert last("board")["why"] == "type" and not last("board")["fill"] and len(entry()["past"]) == 1, entry()["past"]
cmd("board_edit", index=0, field="voice", value="   ")
cmd("board_commit")
assert last("board")["fill"] and lines()[0] == "The girl runs.", lines()
cmd("board_edit", index=1, field="card", value="Elm Street")
assert len(entry()["past"]) == 2
wait(lambda: "Elm Street" in projects.load(pid)["script"], "the autosave", 5)
cmd("board_undo")
assert last("board")["scenes"][1]["card"] == "5th and Maple" and last("board")["redo"] and last("board")["select"] == 1
cmd("board_undo")
assert lines()[0] == "The girl sprints down the street." and not last("board")["undo"]
cmd("board_undo", redo=True)
cmd("board_undo", redo=True)
assert last("board")["scenes"][1]["card"] == "Elm Street" and not last("board")["redo"]
cmd("board_undo")
cmd("board_undo")
cmd("board_edit", index=9, field="voice", value="x")   # out of range: nothing
cmd("board_edit", index=0, field="nope", value="x")
assert not entry()["past"]

# --- words under Shows: the old picture stays while typing, then the new one is looked for ---
cmd("board_edit", index=0, field="visual", value="a cat")
row = last("board")["scenes"][0]
assert row["path"] and row["shown"] == "a cat", row
cmd("board_commit")
wait(lambda: sb.still_key(entry(), entry()["board"].scenes[0]) in entry()["stills"], "the new still")
cmd("board_undo")
assert last("board")["scenes"][0]["note"] == "AI picture" and last("board")["scenes"][0]["path"]

# --- order, add, delete, length, source ---
cmd("board_do", what="down", index=0)
assert last("board")["select"] == 1 and lines()[1].startswith("The girl"), lines()
assert last("board")["scenes"][1]["path"], "a moved scene keeps its picture"
cmd("board_undo")
cmd("board_do", what="add", index=1)
assert len(lines()) == 5 and last("board")["select"] == 2
cmd("board_undo")
cmd("board_do", what="delete", index=3)
assert len(lines()) == 3 and last("board")["select"] == 2
cmd("board_undo")
assert len(lines()) == 4
cmd("board_do", what="length", index=0, seconds=1.2)
row = last("board")["scenes"][0]
assert row["fixed"] and row["length"] == 1.0 and row["cut"], row
cmd("board_do", what="length", index=0, seconds=None)
row = last("board")["scenes"][0]
assert not row["fixed"] and not row["cut"], row
cmd("board_undo")
cmd("board_undo")
cmd("board_do", what="stock", index=0)
assert last("board")["scenes"][0]["kind"] == "stock"
cmd("board_undo")
assert last("board")["scenes"][0]["kind"] == "ai"

# --- a voice said faster makes shorter scenes ---
slow = last("board")["scenes"][0]["length"]
cmd("board_set", key="voice_speed", value="Faster")
assert last("board")["scenes"][0]["length"] < slow and last("board_settings")["speed"] == "Faster"
cmd("board_set", key="voice_speed", value="Warp")   # not a choice: nothing
assert entry()["st"]["voice_speed"] == "Faster"
cmd("board_set", key="voice_speed", value="Normal")
shown = last("board_settings")
assert shown["estimate"].startswith("About ") and "1 AI picture to make" in shown["estimate"], shown["estimate"]
assert len(shown["looks"]) == 7 and all(os.path.isfile(p) for _n, p in shown["looks"]) and len(shown["voices"]) > 20
wait(lambda: any(m["type"] == "board_sample" for m in said), "the sample picture")
assert Image.open(last("board_sample")["path"]).size == (540, 960)
cmd("board_set", key="ai_images_look", value="Anime film")
wait(lambda: sb.still_key(entry(), entry()["board"].scenes[0]) in entry()["stills"], "the stills of the other look")
cmd("board_commit")
assert not last("board")["scenes"][0]["path"]           # no picture in that look yet
cmd("board_set", key="ai_images_look", value="Dark comic")
assert last("board")["scenes"][0]["path"]               # the kept one is back at once
sb.flush(entry())
data = projects.load(pid)
assert data["settings"]["voice_speed"] == "Normal" and data["settings"]["ai_seed"] == 77
assert not os.path.exists(base.SETTINGS_FILE), "the app's own settings are never written"

# --- making one picture; the scene moves while it is made ---
gate, asked = threading.Event(), {}


class Made:
    seconds, backend = 9.0, imagegen.GPU


def make(prompt, size, path, look, **more):
    asked.update(prompt=prompt, look=look, **more)
    gate.wait(20)
    if more["should_stop"]():
        raise imagegen.Stopped()
    Image.new("RGB", size, "#a33").save(path)
    return Made


real_make, imagegen.make = imagegen.make, make
cmd("board_picture", index=2)
assert "picture" in last("board")["scenes"][2]["busy"] or "turn" in last("board")["scenes"][2]["busy"]
cmd("board_do", what="up", index=2)
gate.set()
wait(lambda: not entry()["busy"], "the picture")
wait(lambda: len([1 for v in entry()["stills"].values() if v[0]]) >= 3, "its still")
cmd("board_commit")
row = last("board")["scenes"][1]
assert row["voice"] == "He calls for help." and row["path"] and row["note"] == "AI picture" and not row["busy"], row
assert asked["prompt"] == "a phone screen showing 911" and asked["hero"] == settings["ai_hero"] and asked["seed"] == 77
cmd("board_undo")
gate.clear()   # again, then stopped by pressing it once more: the old picture stays
before = last("board")["scenes"][2]["path"]
cmd("board_picture", index=2)
wait(lambda: asked.get("seed") != 77, "the second drawing")
cmd("board_picture", index=2)
gate.set()
wait(lambda: not entry()["busy"], "the stop")
cmd("board_commit")
assert last("board")["scenes"][2]["path"] == before
imagegen.make = real_make

# --- "Change it": the Smart writer's answer, marked, one undo; dropped when the script changed ---
answer = []


class Session:
    def __init__(self, stop, gpu=False):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def revise(self, scenes, comment, source):
        gate.wait(20)
        return answer


real_session, real_writer_ready, real_apply = writer.Session, writer.ready, None
writer.Session, writer.ready = Session, lambda: (False, "Download it in Settings.")
cmd("board_revise", text="shorter")
assert "Smart writer" in last("board_say")["text"] and last("board_say")["tone"] == "bad"
writer.ready = lambda: (True, "")
cmd("board_revise", text=" ")
assert "Say what to change" in last("board_say")["text"]
from vidgen import board as boards  # noqa: E402

real_apply = boards.apply_revision
boards.apply_revision = lambda before, _answer, _cards: [before[0]] + [before[1]._replace(voice="He is gone.")
                                                                       if hasattr(before[1], "_replace") else
                                                                       __import__("dataclasses").replace(before[1], voice="He is gone.")]
cmd("board_revise", text="shorter")
wait(lambda: not entry().get("revising"), "the rewrite")
sb._work.join()
assert lines() == ["The girl sprints down the street.", "He is gone."], lines()
assert [r["changed"] for r in last("board")["scenes"]] == [False, True] and "1 scene changed, 2 removed" in last("board_say")["text"]
cmd("board_undo")
assert len(lines()) == 4
gate.clear()
cmd("board_revise", text="shorter")
cmd("board_edit", index=0, field="voice", value="Typed meanwhile.")
gate.set()
wait(lambda: not entry().get("revising"), "the second rewrite")
sb._work.join()
assert "not used" in last("board_say")["text"] and lines()[0] == "Typed meanwhile.", last("board_say")
cmd("board_undo")
boards.apply_revision, writer.Session, writer.ready = real_apply, real_session, real_writer_ready

# --- another clip, and what Make video is given ---


class Clip:
    def __init__(self, n):
        self.about = f"clip {n}"


found = [Clip(0), Clip(1), Clip(2)]
entry()["clips"]["city traffic at night"] = found
cmd("board_do", what="another", index=3)
assert entry()["pos"] == {"city traffic at night": 1}
got = {}
real_render = engine.render_project
engine.render_project = lambda msg, stop, pid_, data, script_, settings_: got.update(
    pid=pid_, script=script_, settings=settings_, cfg=engine.render_cfg(dict(msg, script=script_, project=pid_, settings=settings_), stop))
cmd("board_edit", index=3, field="voice", value="Typed, then Make video at once.")
cmd("board_make")
wait(lambda: "cfg" in got, "Make video")
cfg = got["cfg"]
assert "Typed, then Make video at once." in got["script"] and got["pid"] == pid
assert cfg["ai_pictures"][0] == girl and cfg["ai_pictures"][1] == car and 2 in cfg["ai_pictures"], cfg["ai_pictures"]
assert [c.about for c in cfg["clip_choices"][3]] == ["clip 1", "clip 2", "clip 0"], cfg["clip_choices"]
assert cfg["ai_seed"] == 77 and cfg["ai_hero"] == settings["ai_hero"] and cfg["thumbnail_scene"] == 0
assert cfg["target_length"] is None or isinstance(cfg["target_length"], (int, float)), cfg["target_length"]
assert cfg["ai_images_speed"] in imagegen.SPEEDS and isinstance(cfg["ai_threads"], tuple)
got.clear()   # nothing open: said in plain words
sb.post(sb.COMMANDS["board_make"], {"id": "none", "tab": 99, "cmd": "board_make"})
wait(lambda: any(m["id"] == "none" and m["type"] == "failed" for m in said), "the refusal")
assert "Storyboard" in last("failed")["text"]

# --- both shapes; edits made while it renders and the finished videos are both kept ---
from vidgen import render  # noqa: E402

shapes = []


def worker(cfg, ui):
    shapes.append((cfg["aspect"], os.path.basename(cfg["output_path"])))
    path = os.path.join(home, os.path.basename(cfg["output_path"]))
    Image.new("RGB", (8, 8)).save(path + ".png")
    os.replace(path + ".png", path)
    cmd("board_edit", index=0, field="card", value=f"while rendering {len(shapes)}")
    ui.finished(True, "Render complete", "ok", path=path, paths=[path])


real_worker, render.render_worker = render.render_worker, worker
engine.render_project = real_render
base_default = base.default_output_dir
base.default_output_dir = lambda: home
cmd("board_set", key="both_shapes", value=True)
job = cmd("board_make")
wait(lambda: any(m["id"] == job and m["type"] == "done" for m in said), "both shapes")
done = [m for m in said if m["id"] == job and m["type"] == "done"]
assert len(done) == 1 and len(done[0]["paths"]) == 2 and [s[0] for s in shapes] == ["9:16", "16:9"], (done, shapes)
assert shapes[1][1].endswith("(16x9).mp4"), shapes
sb.flush(entry())
data = projects.load(pid)
assert len(data["videos"]) == 2 and "while rendering 2" in data["script"], data
render.render_worker = real_worker

# --- the shape: clip picks belong to the other search ---
cmd("board_set", key="aspect", value="16:9")
assert not last("board")["tall"] and entry()["pos"] == {}
cmd("board_set", key="aspect", value="9:16")

# --- a script with a mistake, plain text, a script pasted in ---
bad = projects.new_id()
projects.save(bad, {"script": "Voice: no picture here", "settings": {}})
cmd("board_open", project=bad)
assert last("board_failed")["mistake"] and last("board_failed")["script"] and not last("board_failed")["plain"]
assert entry()["project"] == pid, "the open video stays until the other one opens"
cmd("board_script_in", project=bad, text="Just an article about bees.")
assert last("board_mistake")["plain"]
cmd("board_script_in", project=bad, text="Visual: bees\nVoice: Bees dance.")
assert last("board")["project"] == bad and projects.load(bad)["script"].startswith("Visual: bees")
cmd("board_script_in", project="", text="Visual: a lake\nVoice: Quiet water.")
new = last("board")["project"]
assert new not in (pid, bad) and projects.load(new)
cmd("board_open", project="nope")
assert "can't be found" in last("board_failed")["text"]

# --- old projects: no seed means 0 and no hero ---
old = projects.new_id()
projects.save(old, {"script": script, "settings": {"aspect": "9:16"}})
cmd("board_open", project=old)
assert entry()["st"]["ai_seed"] == 0 and entry()["st"]["ai_hero"] == ""

# --- hearing a line (the voice itself is stubbed) ---
import vidgen.voice as voice_module  # noqa: E402
from vidgen import localvoice, mastering  # noqa: E402

localvoice.installed = lambda: True
voice_module.generate_voiceover = lambda text, path, *_a: path
mastering.run_ffmpeg = lambda args: open(args[-1], "wb").close()
cmd("board_hear", index=0)
wait(lambda: played, "the voice")
cmd("board_hear")
wait(lambda: len(played) == 2, "the sample")

# --- choosing a file: inside the app ---
os.makedirs(os.path.join(home, "pics", "more"))
Image.new("RGB", (50, 50)).save(os.path.join(home, "pics", "a.png"))
open(os.path.join(home, "pics", "note.txt"), "w").close()
cmd("files", kind="pictures", path=os.path.join(home, "pics"))
got_files = last("files")
assert [n for n, _p in got_files["files"]] == ["a.png"] and [n for n, _p in got_files["folders"]] == ["more"], got_files
wait(lambda: any(m["type"] == "file_thumb" for m in said), "the file's picture")
cmd("files", kind="scripts", path=os.path.join(home, "nope"))
assert "can't be opened" in last("files")["note"]

# --- the thumbnail ---
from vidgen import thumbedit  # noqa: E402

edit_file = os.path.join(folder, thumbedit.EDIT_FILE)
cmd("board_open", project=pid)
cmd("thumb_open")
wait(lambda: any(m["type"] == "thumb_pic" for m in said), "the thumbnail's picture")
t = last("thumb")
assert [x["label"] for x in t["layers"]][-1] == "Background" and not t["edited"] and t["box"], t
assert len(t["backgrounds"]) >= 1 and sum(b[2] for b in t["backgrounds"]) == 1, t["backgrounds"]
assert len(t["stickers"]) == len(thumbedit.STICKERS)


def thumb(what, **more):
    cmd("thumb_do", what=what, **more)
    return last("thumb")


thumb("select", at=0)
time.sleep(1.3)
sb._work.join()
assert not os.path.exists(edit_file), "only looking must keep the automatic thumbnail"
start = len(t["layers"])
t = thumb("text")
assert t["focus"] and t["selected"] == start and t["edited"] and not t["saved"]
for word in ("B", "BI", "BIG"):
    t = thumb("set", key="text", value=word)
assert t["layer"]["text"] == "BIG" and t["layers"][0]["label"] == "BIG"
assert thumb("undo")["layer"]["text"] == "Your words", "typing is one step"
assert thumb("redo")["layer"]["text"] == "BIG"
assert thumb("set", key="size", value=9999)["layer"]["size"] == 480
assert thumb("set", key="color", value="#zzz")["layer"]["color"] == "#ffffff"
assert thumb("set", key="color", value="#FF2A2A")["layer"]["color"] == "#ff2a2a"
thumb("set", key="size", value=80)
t = last("thumb")
cx, cy = (t["box"][0] + t["box"][2]) / 2, (t["box"][1] + t["box"][3]) / 2
cmd("thumb_press", x=cx, y=cy, unit=2)
cmd("thumb_drag", x=cx + 0.001, y=cy + 0.2, drag=1)
cmd("thumb_drag", x=cx + 0.002, y=cy + 0.25, drag=1, end=True)
t = last("thumb")
assert t["layer"]["x"] == 0.5 and abs(t["layer"]["y"] - 0.55) < 0.01, t["layer"]
b = t["box"]
cmd("thumb_press", x=b[2], y=b[3], unit=2)
cmd("thumb_drag", x=0.5 + (b[2] - 0.5) * 1.5, y=(b[1] + b[3]) / 2 + (b[3] - b[1]) * 0.75, drag=1, end=True)
assert 115 <= last("thumb")["layer"]["size"] <= 125, last("thumb")["layer"]
b = last("thumb")["box"]
cmd("thumb_press", x=(b[0] + b[2]) / 2, y=b[1] - 28 * 2 / 1280, unit=2)
cmd("thumb_drag", x=b[2] + 0.2, y=(b[1] + b[3]) / 2, drag=1, end=True)
assert last("thumb")["layer"]["tilt"] == -90, last("thumb")["layer"]
assert thumb("undo")["layer"]["tilt"] == 0
cmd("thumb_press", x=0.02, y=0.02, unit=2)
assert last("thumb")["layer"]["kind"] == "background"
assert thumb("delete")["layer"]["kind"] == "background", "the background stays"
for tool in ("arrow", "circle", "box"):
    assert thumb("shape", tool=tool, x1=0.5, y1=0.5, x2=0.5, y2=0.5)["layer"]["shape"] == tool
assert thumb("brush", points=[[0.1, 0.1], [0.3, 0.2], [0.4, 0.1]])["layer"]["shape"] == "brush"
assert thumb("sticker", n=0)["layer"]["kind"] == "sticker"
above = last("thumb")["selected"]
assert thumb("down")["selected"] == above - 1 and thumb("up")["selected"] == above
thumb("picture", path=os.path.join(home, "pics", "a.png"))
t = thumb("to_background")
assert t["layer"]["kind"] == "background" and not any(b[2] for b in t["backgrounds"])
assert thumb("background", path=car)["backgrounds"][1][2]
thumb("nudge", dx=4, dy=0)
thumb("hide", at=1)
assert next(x for x in last("thumb")["layers"] if x["at"] == 1)["hidden"]
wait(lambda: any(m["type"] == "thumb_saved" for m in said) and os.path.exists(edit_file), "the save")
wait(lambda: not sb.boards_[3]["thumb"]["dirty"], "the last save") if hasattr(sb, "boards_") else time.sleep(1.5)
assert thumbedit.edited(folder, True)
cmd("board_open", project=pid)
cmd("thumb_open")
wait(lambda: len(last("thumb")["backgrounds"]) > 1 and last("thumb")["backgrounds"][1][0] == car, "the strip")
t = last("thumb")
assert t["edited"] and t["backgrounds"][1][2], "a saved edit still knows its scene's picture"
cmd("thumb_photos", query="")
assert "Type what" in last("thumb_photos")["note"]
cmd("thumb_photos", query="city")
assert "key" in last("thumb_photos")["note"]
real_redraw = imagegen.redraw
imagegen.redraw = lambda photo, change, out, *a, **k: Image.new("RGB", (480, 848), "#123").save(out)
thumb("select", at=0)
cmd("thumb_change", text="make it night")
wait(lambda: any(m["type"] == "thumb_change" and m["tone"] == "good" for m in said), "the changed picture")
assert "changed-" in last("thumb")["layer"]["path"]
assert "changed-" not in thumb("undo")["layer"]["path"]
imagegen.redraw = real_redraw
t = thumb("reset")
assert not t["edited"] and not os.path.exists(edit_file)


# on an untouched thumbnail: the tab is left and opened again while the picture is being changed
def slow(photo, change, out, *a, **k):
    time.sleep(1)
    Image.new("RGB", (480, 848), "#321").save(out)


imagegen.redraw = slow
thumb("select", at=0)
seen = len(said)
cmd("thumb_change", text="make it day")
cmd("thumb_open")
wait(lambda: any(m["type"] == "thumb_change" and m["tone"] == "good" for m in said[seen:]), "the picture after leaving the tab")
assert "changed-" in last("thumb")["layer"]["path"]
thumb("reset")
imagegen.redraw = real_redraw
found = object()
sb.boards_[3]["thumb"].update(photos=[found], query="city")
cmd("thumb_open")
assert sb.boards_[3]["thumb"]["photos"] == [found], "the found photos can still be added"
sb.boards_[3]["thumb"]["photos"] = []
# another shape: the tall edit is kept on disk, the wide video starts from its own automatic one
thumb("text")
cmd("board_set", key="aspect", value="16:9")
cmd("thumb_open")
assert last("thumb")["tall"] is False, "the thumbnail follows the video's shape"
cmd("board_set", key="aspect", value="9:16")
cmd("thumb_open")
assert last("thumb")["tall"] and last("thumb")["edited"]
thumb("reset")

# --- a 5.7 story: its hero and seed were never saved, but its pictures know them ---
from PIL.PngImagePlugin import PngInfo  # noqa: E402

old_id, who, look = projects.new_id(), "Teen girl, short hair, red (torn) jacket.", "Dark comic"
shots = ["{hero} runs down a street.", "a car, seen by {hero}, and {hero} waves", "an empty road at night"]
alone = ["{hero}."]
old_script = "\n\n".join(f"Visual: ai: {p}\nVoice: Line {i}." for i, p in enumerate(shots))
old_settings = {"aspect": "9:16", "ai_images_look": look}
projects.save(old_id, {"script": old_script, "settings": old_settings})
os.makedirs(os.path.join(projects.folder(old_id), "pictures"))


def draw_old(prompt, hero, seed, name=None):
    info = PngInfo()
    info.add_text("parameters", imagegen.full_prompt(prompt, look, hero) + f"\nSteps: 6, Seed: {seed}, Size: 480x848")
    path = projects.picture_file(projects.folder(old_id), imagegen.picture_key(prompt, look, "9:16", hero, seed))
    path = os.path.join(os.path.dirname(path), name) if name else path
    Image.new("RGB", (48, 84)).save(path, pnginfo=info)
    return path


draw_old(shots[0], "A stranger", 5, "0123456789abcdef.png")   # not provable: must not be believed
cmd("board_open", project=old_id)
assert not sb.boards_[3]["st"]["ai_seed"] and not sb.boards_[3]["st"]["ai_hero"]
old_pictures = [draw_old(p, who, 910979048) for p in shots]
cmd("board_open", project=old_id)
assert (sb.boards_[3]["st"]["ai_hero"], sb.boards_[3]["st"]["ai_seed"]) == (who, 910979048), sb.boards_[3]["st"]["ai_hero"]
wait(lambda: len(sb.pictures(sb.boards_[3])) == 3, "the old story's pictures")
assert [p for _i, p in sb.pictures(sb.boards_[3])] == old_pictures
assert sb.remembered(projects.folder(old_id), sb.boards_[3]["board"].scenes[2:], {"ai_images_look": look}) is None
draw_old(alone[0], who, 77)
from vidgen import board as boards  # noqa: E402
assert sb.remembered(projects.folder(old_id), boards.Board.from_text(f"Visual: ai: {alone[0]}\nVoice: Her.").scenes, {"ai_images_look": look}) == (who, 77)
assert "ai_seed" not in projects.load(old_id)["settings"], "only opening changes nothing on disk"
cmd("board_edit", index=0, field="voice", value="Changed.")
cmd("board_open", project=pid)
assert projects.load(old_id)["settings"]["ai_seed"] == 910979048

# --- typed, then the app is closed ---
cmd("board_open", project=pid)
cmd("thumb_open")
thumb("text")   # both changes are still waiting to be saved
assert not thumbedit.edited(folder, True)
sb.post(sb.COMMANDS["board_edit"], {"id": "x", "tab": 3, "index": 0, "field": "voice", "value": "Last words."})
sb.finish()
assert "Last words." in projects.load(pid)["script"]
assert thumbedit.edited(folder, True), "closed right after a change: the thumbnail is saved"
assert footage and real_ready
print("storyboard checks ok:", number, "commands,", len(said), "messages", flush=True)
os._exit(0)
