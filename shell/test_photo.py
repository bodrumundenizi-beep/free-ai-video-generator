"""The Thumbnails page, free thumbnails in the editor and the Image editor on the engine's side: offline, in
a throw-away APPDATA; the AI tools are stand-ins, so no model is loaded and the graphics card stays free."""
import os
import sys
import tempfile
import threading
import time
import types

home = tempfile.mkdtemp(prefix="avs-photo-test-")
os.environ.update(APPDATA=home, LOCALAPPDATA=os.path.join(home, "local"), AVS_OFFLINE="1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import gallery  # noqa: E402
import photo  # noqa: E402
import storyboard as sb  # noqa: E402
import thumbs  # noqa: E402
import gui.base as base  # noqa: E402
from PIL import Image  # noqa: E402
from vidgen import cutout, draft, eraser, imagegen, keyvault, photos, projects, thumbedit  # noqa: E402

assert base.SETTINGS_DIR.startswith(home) and base.FREE_THUMBS_DIR.startswith(home), "never the real settings"
keyvault.PREFIX = "AIVideoStudioTest_photo/"
threading.Timer(100, lambda: (print("WATCHDOG", flush=True), os._exit(3))).start()
base.PREVIEW_DIR = os.path.join(home, "preview")
base.THUMB_DIR = os.path.join(home, "preview", "thumbs")
said = []
engine.send = lambda msg, **more: said.append(dict(more, id=msg.get("id"), tab=msg.get("tab")))
number = 0


def cmd(name, /, **more):
    global number
    number += 1
    sb.post(sb.COMMANDS[name], {"id": f"t{number}", "tab": more.pop("tab", 1), "cmd": name, **more})
    sb._work.join()


def last(kind):
    return next(m for m in reversed(said) if m["type"] == kind)


def wait(test, what, seconds=15):
    end = time.time() + seconds
    while not test():
        assert time.time() < end, f"waited for {what}"
        time.sleep(0.02)
    sb._work.join()


def got(kind):
    return any(m["type"] == kind for m in said)


def ask(kind, name, /, **more):
    said.clear()
    cmd(name, **more)
    wait(lambda: got(kind), kind)
    return last(kind)


def pic(name, size=(800, 600), colour=(200, 30, 30)):
    path = os.path.join(home, name)
    Image.new("RGB", size, colour).save(path)
    return path


def project(title, aspect, video=False):
    pid = projects.new_id()
    data = {"script": f"Visual: a fox\nVoice: {title}.", "title": title, "settings": {"aspect": aspect}}
    if video:
        path = os.path.join(home, title + ".mp4")
        open(path, "wb").write(b"not a real video")
        data["videos"] = [path]
    projects.save(pid, data)
    time.sleep(0.01)
    return pid


def thumbnails():
    fox, city = project("Fox", "9:16"), project("City", "16:9", video=True)
    # --- the list: by shape, edited or automatic, search
    g = ask("gallery", "gallery")
    assert [x["key"] for x in g["tall"]] == [fox] and [x["key"] for x in g["wide"]] == [city], g
    assert not g["tall"][0]["has"] and g["tall"][0]["tag"] == "Automatic"
    Image.new("RGB", (640, 360), "green").save(os.path.join(home, "City.thumbnail.jpg"))
    ask("gallery_pic", "gallery")
    assert last("gallery_pic")["key"] == city and os.path.isfile(last("gallery_pic")["picture"])
    wait(lambda: got("gallery"), "the list")
    assert last("gallery")["wide"][0]["has"]
    assert not ask("gallery", "gallery", query="zzz")["wide"]

    # --- a new free thumbnail: nothing is kept before the first change
    d = ask("thumb_desk", "thumb_desk", shape="16:9")
    assert d["gen"] < 0 and d["new"] and not last("thumb")["tall"]
    cmd("thumb_desk_close")
    assert not gallery.free() and not thumbs._desks
    d = ask("thumb_desk", "thumb_desk", shape="9:16")
    folder = d["folder"]
    at = next(x["at"] for x in last("thumb")["layers"] if x["at"] > 0)      # a new one starts with words to type over
    cmd("thumb_do", desk=True, what="select", at=at)
    cmd("thumb_do", desk=True, what="set", key="text", value="My channel")
    cmd("thumb_do", desk=True, what="background", path=pic("red.png"))
    assert last("thumb")["edited"] and last("thumb")["gen"] == d["gen"] and last("thumb")["undo"]
    cmd("thumb_do", desk=True, what="undo")
    cmd("thumb_do", desk=True, what="redo")
    layers = len(thumbs._desks[1]["thumb"]["layers"])
    cmd("thumb_do", desk=True, what="reset")      # only a video's thumbnail has an automatic one
    assert len(thumbs._desks[1]["thumb"]["layers"]) == layers
    # a Storyboard in the same tab: the two never mix
    cmd("board_open", project=fox)
    cmd("thumb_open")
    assert last("thumb")["gen"] > 0
    cmd("thumb_do", desk=True, what="nudge", dx=5, dy=0)
    assert last("thumb")["gen"] == d["gen"] and not sb.boards_[1]["thumb"]["dirty"]
    cmd("thumb_desk_close")
    assert [x[0] for x in gallery.free()] == [folder]
    g = ask("gallery", "gallery", query="channel")
    assert g["tall"][0]["key"] == "free/" + folder and g["tall"][0]["title"] == "My channel" and g["tall"][0]["tag"] == "Free"
    # opened again as it was; deleted while open: the tab hears it and nothing brings it back
    cmd("thumb_desk", folder=folder, tab=2)
    assert len(last("thumb")["layers"]) == layers and last("thumb")["edited"]
    cmd("thumb_do", desk=True, what="nudge", dx=5, dy=0, tab=2)
    q = ask("ask", "gallery_delete", key="free/" + folder)
    assert q["danger"] and gallery.free()
    said.clear()
    cmd(q["cmd"], **q["args"])
    assert last("thumb_gone")["tab"] == 2 and not gallery.free()
    time.sleep(1.2)
    sb._work.join()
    assert not gallery.free()
    said.clear()
    cmd("gallery_delete", key=fox)                # a video isn't deleted here: nothing is even asked
    cmd("gallery_delete", key="free/unknown")
    assert not got("ask") and projects.load(fox)

    # --- Start over on a video: Undo brings the old one back; the made video's own thumbnail follows
    beside = []
    thumbedit.replace_video_thumbnails = lambda picture, videos, tall: beside.append((picture, videos, tall))
    thumbedit.video_backgrounds = lambda folder, videos: [("Frame 1", pic("frame.png", (640, 360), (20, 60, 200)))]
    cmd("board_open", project=city)
    cmd("thumb_open")
    wait(lambda: last("thumb")["backgrounds"], "the video's own pictures")
    before = [x["label"] for x in last("thumb")["layers"]]
    cmd("thumb_do", what="blank")
    assert [x["label"] for x in last("thumb")["layers"]] != before and last("thumb")["backgrounds"][0][2], "a frame is its background"
    wait(lambda: beside, "the video's own thumbnail")
    assert beside[0][1][0].endswith("City.mp4") and beside[0][2] is False
    # changed and Back at once: the list has it already; many changes: the video's thumbnail is written a few times
    cmd("thumb_do", what="set", key="text", value="Quick")
    assert sb.boards_[1]["thumb"]["dirty"]
    assert ask("gallery", "gallery")["wide"][0]["tag"] == "Edited" and not sb.boards_[1]["thumb"]["dirty"]
    thumbs.finish_beside()
    slow, n = threading.Event(), len(beside)
    thumbedit.replace_video_thumbnails = lambda *a: (slow.wait(5), beside.append(a))
    for i in range(6):
        cmd("thumb_do", what="nudge", dx=5, dy=0)
        thumbs.flush_all()
    slow.set()
    thumbs.finish_beside()
    assert len(beside) - n <= 2, len(beside) - n
    # Reset to automatic: the made video gets the automatic one back
    looked = []
    thumbedit.replace_video_thumbnails = lambda picture, videos, tall: looked.append((picture, Image.open(picture).size))
    cmd("thumb_do", what="reset")
    thumbs.finish_beside()
    assert len(looked) == 1 and looked[0][1] == (1280, 720) and not os.path.exists(looked[0][0]), looked
    assert ask("gallery", "gallery")["wide"][0]["tag"] == "Automatic"
    thumbedit.replace_video_thumbnails = lambda *a: beside.append(a)
    cmd("thumb_do", what="blank")
    cmd("thumb_do", what="undo")
    assert [x["label"] for x in last("thumb")["layers"]] == before
    cmd("board_close")
    assert ask("gallery", "gallery")["wide"][0]["tag"] == "Edited"
    out = os.path.join(home, "out")
    os.makedirs(out)
    for _ in range(2):
        assert ask("gallery_told", "gallery_save", key=city, folder=out, name="a:b?", jpg=True)["tone"] == "good"
    assert len(os.listdir(out)) == 2 and all(x.endswith(".jpg") for x in os.listdir(out)), os.listdir(out)
    assert ask("gallery_told", "gallery_save", key=fox, folder=out, name="x")["tone"] == "bad"
    return fox, out


def editor(fox, out):
    red = pic("photo.png")
    assert ask("photo_failed", "photo_open", path=os.path.join(home, "nothing.png"))
    ask("photo_pic", "photo_open", path=red)
    p = last("photo")
    assert p["name"] == "photo.png" and abs(p["shape"] - 4 / 3) < 0.01 and not p["painted"] and len(p["tries"]) == 1
    e = photo._eds[1]
    cmd("photo_stroke", points=[[0.5, 0.5]], size=0.1, n=1)      # one click is a dot
    assert e["mask"].getpixel((400, 300)) == 255 and e["mask"].getpixel((400, 345)) == 0 and last("photo")["painted"]
    wait(lambda: last("photo_pic").get("stroke") == 1, "the painted picture")
    cmd("photo_stroke", points=[[0.5, 0.5]], size=0.3, out=True, n=2)
    assert not last("photo")["painted"]
    cmd("photo_do", what="all")
    assert e["mask"].getextrema() == (255, 255)
    cmd("photo_do", what="clear")

    # --- what is missing is said
    imagegen.installed = eraser.installed = lambda: False
    photos.ready = lambda: (False, "")
    cmd("photo_run", mode="Change", words="blue")
    assert last("photo")["tone"] == "bad" and "Paint" in last("photo")["text"]
    cmd("photo_stroke", points=[[0.2, 0.2], [0.4, 0.2]], size=0.1, n=3)
    cmd("photo_run", mode="Change", words=" ")
    assert "Say what" in last("photo")["text"]
    cmd("photo_run", mode="Change", words="make it blue")
    assert "Settings" in last("photo")["text"]
    q = ask("ask", "photo_run", mode="Erase")
    assert q["cmd"] == "photo_download" and "MB" in q["text"]
    eraser.download = lambda progress, stop: (progress(5e6, 1e7), setattr(eraser, "installed", lambda: True))
    cmd(q["cmd"], **q["args"])
    wait(lambda: not e["busy"], "the download")
    assert last("photo")["tone"] == "good"

    # --- Change: the painted part of the picture that is shown; Stop; Try again
    imagegen.installed = lambda: True
    calls, gate = [], threading.Event()

    def redraw(source, words, path, amount, mask=None, should_stop=None, **more):
        calls.append((source, words, amount, mask and Image.open(mask).getbbox()))
        while not gate.is_set():
            if should_stop():
                raise imagegen.Stopped()
            time.sleep(0.01)
        Image.new("RGB", (400, 300), "blue").save(path)
        return types.SimpleNamespace(seconds=3.2, backend="vulkan")
    imagegen.redraw = redraw
    cmd("photo_run", mode="Change", words=" make  it blue ", amount="A lot")
    wait(lambda: calls, "the change")
    assert last("photo")["busy"] and calls[0][:3] == (os.path.normpath(red), "make it blue", "A lot") and calls[0][3]
    cmd("photo_run", mode="Change", words="twice")
    cmd("photo_open", path=pic("other.png"))
    assert len(calls) == 1 and photo._eds[1] is e, "busy: no second job, no other photo"
    cmd("photo_do", what="stop")
    wait(lambda: not e["busy"], "the stop")
    assert last("photo")["text"] == "Stopped." and len(last("photo")["tries"]) == 1 and last("photo")["painted"]
    gate.set()
    cmd("photo_run", mode="Change", words="make it blue", amount="Some")
    wait(lambda: not e["busy"], "the change")
    p = last("photo")
    assert len(p["tries"]) == 2 and p["at"] == 1 and not p["painted"] and p["again"] and not p["kept"] and "3 s" in p["text"], p
    cmd("photo_run", again=True)
    wait(lambda: not e["busy"] and len(e["items"]) == 3, "Try again")
    assert calls[-1] == calls[-2], "the same picture, words and painting"
    cmd("photo_do", what="all")
    cmd("photo_run", mode="Change", words="night")
    wait(lambda: not e["busy"] and len(e["items"]) == 4, "all of it")
    assert calls[-1][0] == e["items"][2]["path"] and calls[-1][3] is None, "the shown try is changed, all of it"
    cmd("photo_do", what="pick", n=0)
    assert e["mask"].size == (800, 600) and last("photo")["at"] == 0

    # --- Erase: the plain one at once, then the touched-up one; stopped between: the plain one stays
    def erase(source, mask, path, stop):
        Image.new("RGB", (800, 600), "white").save(path)
        return 2.0, None
    eraser.share, eraser.erase = lambda mask: 0.5, erase
    touched = threading.Event()

    def touch_up(source, filled, hole, path, describe, should_stop=None, **more):
        touched.set()
        while not gate.is_set():
            if should_stop():
                raise imagegen.Stopped()
            time.sleep(0.01)
        Image.new("RGB", (800, 600), "white").save(path)
        return types.SimpleNamespace(seconds=9, backend="vulkan")
    eraser.touch_up = touch_up
    cmd("photo_do", what="clear")
    cmd("photo_stroke", points=[[0.2, 0.2], [0.4, 0.2]], size=0.1, n=4)
    gate.clear()
    cmd("photo_run", mode="Erase")
    wait(touched.is_set, "the touch-up")
    assert len(e["items"]) == 5 and "smudge" in last("photo")["text"]
    cmd("photo_do", what="stop")
    wait(lambda: not e["busy"], "the stop")
    assert len(e["items"]) == 5
    gate.set()
    cmd("photo_run", again=True)
    wait(lambda: not e["busy"] and len(e["items"]) == 7, "both results")

    # --- Remove background, the brush on it, saving (see-through) and using it (on white)
    cutout.installed = lambda: True

    def cut_out(source, path, stop):
        image = Image.new("RGBA", (800, 600), (200, 30, 30, 0))
        image.paste((200, 30, 30, 255), (200, 100, 600, 500))
        image.save(path)
        return 6.0
    cutout.cut_out = cut_out
    cmd("photo_do", what="pick", n=0)
    cmd("photo_run", mode="Remove background")
    wait(lambda: not e["busy"] and len(e["items"]) == 8, "the cut-out")
    assert last("photo")["cut"] and "Rub out" in last("photo")["text"]
    cmd("photo_stroke", points=[[0.05, 0.05]], size=0.1, fix=True, n=5)
    cmd("photo_stroke", points=[[0.5, 0.5]], size=0.1, fix=True, out=True, n=6)
    with Image.open(e["items"][7]["path"]) as image:
        assert image.getpixel((40, 30))[3] == 255 and image.getpixel((400, 300))[3] == 0
    assert not last("photo")["painted"]
    cmd("photo_do", what="all")      # Change on a cut-out: what was removed stays gone
    cmd("photo_run", mode="Change", words="gold")
    wait(lambda: not e["busy"] and len(e["items"]) == 9, "a changed cut-out")
    with Image.open(calls[-1][0]) as image:
        assert image.mode == "RGB" and image.getpixel((790, 590)) == (255, 255, 255)
    cmd("photo_do", what="pick", n=7)
    cmd("photo_save", folder=out, name="cut", jpg=False)
    assert last("photo")["tone"] == "good" and last("photo")["kept"] and Image.open(os.path.join(out, "cut.png")).mode == "RGBA"
    u = ask("photo_used", "photo_use")
    assert Image.open(u["path"]).mode == "RGB" and Image.open(u["path"]).getpixel((400, 300)) == (255, 255, 255)
    assert os.path.dirname(u["path"]) == os.path.join(base.SETTINGS_DIR, "photos")

    # --- closing the tab stops what runs there
    gate.clear()
    cmd("photo_stroke", points=[[0.2, 0.2]], size=0.1, n=7)
    n = len(calls)
    cmd("photo_run", mode="Change", words="x")
    wait(lambda: len(calls) > n, "a change")
    said.clear()
    cmd("board_close")
    wait(lambda: not engine._line, "the job to end")
    assert not photo._eds and not got("photo")
    folder = os.path.join(projects.folder(fox), "pictures")
    os.makedirs(folder, exist_ok=True)
    Image.new("RGB", (720, 1280), "navy").save(os.path.join(folder, "a.png"))
    assert ask("photo_recent", "photo_recent")["found"][0][2] == "Fox"

    # --- Classic takes photos: described when they have no words, given to the writer, kept in the project
    photos.ready = lambda: (True, "")
    photos.describe = lambda paths, *a, **k: ["a red wall"] * len(paths)
    shots = engine.own_photos({"id": "x", "photos": [{"path": red, "about": "", "show": True}, {"path": red, "about": "mine", "show": False},
                                                    {"path": "gone.png"}]}, threading.Event(), {})
    assert [(s.about, s.show) for s in shots] == [("a red wall", True), ("mine", False)]
    result = draft.write("A fox runs home. The city sleeps at night. Morning comes slowly.", photos=shots)
    script = projects.keep_photos(projects.folder(fox), result.script)
    assert "local:" in script and os.path.join(fox, "photos") in script, script


try:
    editor(*thumbnails())
except BaseException:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    os._exit(1)
print(f"test_photo: ok, {number} commands", flush=True)
os._exit(0)
