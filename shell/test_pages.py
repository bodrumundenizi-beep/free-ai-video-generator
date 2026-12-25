"""My videos, the Dashboard and Settings on the engine's side: offline, in a throw-away APPDATA and
LOCALAPPDATA, with keys under a test name in Windows, so nothing real is read or changed."""
import json
import os
import sys
import tempfile
import threading
import time

home = tempfile.mkdtemp(prefix="avs-pages-test-")
os.environ.update(APPDATA=home, LOCALAPPDATA=os.path.join(home, "local"), AVS_OFFLINE="1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
import library  # noqa: E402
import prefs  # noqa: E402
import storyboard as sb  # noqa: E402
import gui.base as base  # noqa: E402
from PIL import Image  # noqa: E402
from vidgen import animate, cache, footage, imagegen, keyvault, localvoice, myvoice, projects, updates, writer  # noqa: E402

keyvault.PREFIX = "AIVideoStudioTest_pages/"
threading.Timer(150, lambda: (print("WATCHDOG", flush=True), os._exit(3))).start()
base.CACHE_ROOT = os.path.join(home, "cache")
base.RECORDINGS_DIR = os.path.join(home, "rec")
myvoice._available = "No NVIDIA card (test)"
opened = []
os.startfile = opened.append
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


def wait(test, what, seconds=20):
    end = time.time() + seconds
    while not test():
        assert time.time() < end, f"waited for {what}"
        time.sleep(0.03)
    sb._work.join()


def got(kind):
    return any(m["type"] == kind for m in said)


def ask(kind, name, /, **more):
    said.clear()
    cmd(name, **more)
    wait(lambda: got(kind), kind)
    return last(kind)


def row(key):
    return next(r for r in last("prefs")["rows"] if r["key"] == key)


def stored():
    return json.load(open(base.SETTINGS_FILE, encoding="utf-8"))


try:
    # --- nothing yet
    assert ask("videos", "videos")["total"] == 0
    none = ask("dash_more", "dash")
    assert last("dash")["made"] == 0 and not none["setup"][0][1] and none["used"] == "Nothing kept yet"

    # --- three videos: made, draft, its file gone
    script = "Visual: city at night\nVoice: The city keeps moving.\n\nVisual: ai: a red fox\nVoice: A fox crosses."
    video = os.path.join(home, "fox.mp4")
    open(video, "wb").close()
    ids = []
    for n, (title, videos) in enumerate((("Fox", [video]), ("Draft one", []), ("Gone", [os.path.join(home, "no.mp4")]))):
        pid = f"2026010{n + 1}-000000-test"
        projects.save(pid, {"title": title, "script": script, "videos": videos, "length": 61, "took": 40,
                            "settings": {"aspect": "16:9" if n else "9:16", "voice": "en-US-ChristopherNeural"}})
        ids.append(pid)
        time.sleep(0.02)
    Image.new("RGB", (202, 360), "#a33").save(os.path.join(projects.folder(ids[0]), projects.THUMB))
    items = {v["id"]: v for v in ask("videos", "videos")["items"]}
    assert len(items) == 3 and items[ids[1]]["draft"] and items[ids[2]]["missing"] and items[ids[0]]["video"] == video
    assert "1:01" in items[ids[0]]["info"] and items[ids[1]]["words"].startswith("The city keeps")
    wait(lambda: got("video_pic"), "the card picture")
    assert Image.open(last("video_pic")["picture"]).size == (420, 560)
    assert ask("videos", "videos")["items"][2]["picture"], "kept, not made again"
    assert [v["title"] for v in ask("videos", "videos", query="DRAFT")["items"]] == ["Draft one"]
    assert ask("videos", "videos", query="fox crosses")["total"] == 3 and len(last("videos")["items"]) == 3   # scripts too
    # the newest search wins
    said.clear()
    for q in ("f", "fo", "gone"):
        sb.post(sb.COMMANDS["videos"], {"id": q, "tab": 1, "query": q})
    wait(lambda: any(m["type"] == "videos" and m["query"] == "gone" for m in said), "the last search")
    time.sleep(0.2)
    assert last("videos")["query"] == "gone"
    cmd("video_play", project=ids[0])
    assert opened == [video]
    cmd("video_play", project=ids[2])
    assert len(opened) == 1

    # --- rename: keeps its place, the open Storyboard hears it
    cmd("board_open", project=ids[1], tab=5)
    order = [p["id"] for p in projects.all_projects()]
    ask("videos", "video_rename", project=ids[1], title="  New   name ")
    assert projects.load(ids[1])["title"] == "New name" and [p["id"] for p in projects.all_projects()] == order
    assert [m for m in said if m["type"] == "board"][-1]["title"] == "New name"
    ask("videos", "video_rename", project=ids[1], title="   ")
    assert projects.load(ids[1])["title"] == "New name"

    # --- delete: asks, refuses while it is made, and an open one with unsaved typing doesn't come back
    q = ask("ask", "video_delete", project=ids[1])
    assert q["danger"] and "New name" in q["text"] and projects.load(ids[1])
    engine._jobs["x"] = {"_project": ids[1]}
    q = ask("ask", "video_delete", project=ids[1], sure=True)
    assert not q["cmd"] and projects.load(ids[1])
    engine._jobs.clear()
    cmd("board_edit", tab=5, index=0, field="voice", value="typed just now")
    ask("videos", "video_delete", **{**q["args"], "project": ids[1], "sure": True})
    assert last("board_gone")["tab"] == 5 and 5 not in sb.boards_
    time.sleep(1.2)
    sb._work.join()
    assert projects.load(ids[1]) is None and not os.path.isdir(projects.folder(ids[1]))
    assert os.path.isfile(video)
    d = ask("dash_more", "dash")
    assert last("dash")["tiles"][0][0] == "2" and last("dash")["most"][0][1] != "–" and sum(last("dash")["weeks"]) == 2, last("dash")
    assert d["sizes"][1][1] != "0 MB" or d["used"]

    # --- Settings: each page has its rows; one change writes one key
    assert not os.path.exists(base.SETTINGS_FILE)
    cmd("prefs_open", page="video")
    cmd("prefs_set", key="resolution", value="720p")
    first = stored()
    assert first["resolution"] == "720p" and first["voice"] and "theme" in first
    odd = dict(first, theme="system", music_path=r"Z:\gone.mp3", from_the_future=[1])
    json.dump(odd, open(base.SETTINGS_FILE, "w", encoding="utf-8"))
    cmd("prefs_set", key="padding", value="1s")
    assert stored() == dict(odd, padding=1.0), "every other key stays as it is"
    assert row("padding")["pick"] == 3
    for bad in (("padding", "9s"), ("resolution", 4), ("script", "x"), ("music_path", r"Z:\no.mp3")):
        cmd("prefs_set", key=bad[0], value=bad[1])
    assert stored() == dict(odd, padding=1.0)
    want = {"footage": ["api_key", "pixabay_key", "footage_order"],
            "video": ["output_path", "ask_save", "resolution", "padding", "smart_motion", "gpu_encode", "clear_kept", "intro_on", "outro_on"],
            "voice": ["myvoice", "voice", "voice_online", "music_enabled", "music_path", "sound_effects"],
            "writer": ["web_facts", "writer", "writer_gpu", "drawing_3d", "auto_cards"],
            "images": ["images", "ai_images_for", "ai_device", "ai_images_speed", "speed_test", "moving", "animate", "ai_threads"],
            "app": ["theme", "translucent", "check_updates"], "help": ["sys:python", "sys:file"], "advanced": []}
    for page, keys in want.items():
        cmd("prefs_open", page=page)
        have = [r["key"] for r in last("prefs")["rows"]]
        assert last("prefs")["page"] == page and all(k in have for k in keys), (page, have)
    # every switch and choice on every page can be saved, and comes back
    for page in want:
        cmd("prefs_open", page=page)
        for r in list(last("prefs")["rows"]):
            if "on" in r:
                cmd("prefs_set", key=r["key"], value=not r["on"])
                assert row(r["key"])["on"] is (not r["on"]), r["key"]
            for value in r.get("options") or []:
                cmd("prefs_set", key=r["key"], value=value)
                assert row(r["key"])["options"][row(r["key"])["pick"]] == value, (r["key"], value)
            if r["key"] in ("drawing_3d", "ai_threads"):
                cmd("prefs_set", key=r["key"], value=r["choices"][-1][0])
                assert row(r["key"])["choice"] == r["choices"][-1][1]
    assert stored()["theme"] == "light" and stored()["from_the_future"] == [1]   # "system" was shown as dark, and was switched off

    # --- typing: written after the pause, or when the app closes; keys only to Windows' test name
    cmd("prefs_open", page="footage")
    cmd("prefs_set", key="api_key", value=" test-key-1 ")
    assert keyvault.get("api_key") == ""
    wait(lambda: keyvault.get("api_key") == "test-key-1", "the key is kept")
    assert stored()["api_key"] == "" and base.load_settings()["api_key"] == "test-key-1"
    cmd("prefs_set", key="intro_text", value="My  channel")
    sb.finish()
    assert stored()["intro_text"] == "My channel"
    footage.check_key = lambda provider, key: (key == "test-key-1", "Key works." if key == "test-key-1" else "Pexels rejected this key")
    cmd("prefs_do", what="test:api_key")
    wait(lambda: row("api_key").get("state") == "Works", "the key test")
    cmd("prefs_set", key="api_key", value="wrong")
    assert not row("api_key").get("state"), "the answer was about the other key"
    cmd("prefs_do", what="test:api_key")
    wait(lambda: row("api_key").get("tone") == "bad", "the wrong key")
    # an open Storyboard searches again with the new key, and keeps its own choices
    cmd("board_open", project=ids[0], tab=6)
    entry = sb.boards_[6]
    entry["own"]["padding"] = entry["st"]["padding"] = 0.25
    cmd("prefs_set", key="padding", value="0s")
    cmd("prefs_set", key="footage_order", value="Pexels first")
    assert entry["st"]["padding"] == 0.25 and entry["st"]["footage_order"] == "Pexels first"

    # --- where videos go
    out = os.path.join(home, "My out")
    os.makedirs(out)
    cmd("prefs_set", key="output_path", value=out)
    prefs.flush()
    assert prefs.output_folder(base.load_settings()) == out and stored()["output_path"].endswith(".mp4")
    import vidgen.render as render
    seen = []
    render.render_worker = lambda cfg, ui: seen.append(cfg)
    st = {"aspect": "9:16"}
    engine.render_project({"id": "r1", "tab": 1}, threading.Event(), ids[0], projects.load(ids[0]), script, st)
    assert seen[-1]["output_path"] == os.path.join(out, "Fox.mp4")
    open(os.path.join(out, "Fox.mp4"), "wb").close()
    engine.render_project({"id": "r2", "tab": 1}, threading.Event(), ids[0], projects.load(ids[0]), script, st)
    assert os.path.basename(seen[-1]["output_path"]) == "Fox (2).mp4"
    engine.render_project({"id": "r3", "tab": 1, "save_to": home, "save_name": "a: b?.mp4"}, threading.Event(), ids[0],
                          projects.load(ids[0]), script, st)
    assert seen[-1]["output_path"] == os.path.join(home, "a b.mp4")
    # every setting on the pages reaches the render
    cmd("prefs_open", page="app")
    for key, value in (("smart_motion", False), ("gpu_encode", False), ("intro_on", True), ("outro_on", True), ("voice_online", True),
                       ("sound_effects", False), ("check_clips", False), ("writer_gpu", True), ("resolution", "720p"),
                       ("footage_order", "Pixabay first"), ("animate", animate.CHOICES[1]), ("ai_device", "Processor")):
        cmd("prefs_set", key=key, value=value)
        cfg = engine.render_cfg({"id": "c", "script": script}, None)
        assert cfg["ai_images_backend"] == imagegen.CPU if key == "ai_device" else cfg[key] == value, key

    # --- kept clips
    os.makedirs(os.path.join(base.CACHE_ROOT, "clips"))
    open(os.path.join(base.CACHE_ROOT, "clips", "a.mp4"), "wb").write(b"x" * 3_000_000)
    cmd("prefs_open", page="video")
    assert row("clear_kept")["state"] == "3 MB kept"
    engine._line.append("job")
    cmd("prefs_do", what="clear_kept")
    assert row("clear_kept")["state"] == prefs.WAIT and cache.size(base.CACHE_ROOT)
    engine._line.clear()
    cmd("prefs_do", what="clear_kept")
    assert "3 MB freed" in row("clear_kept")["state"] and not cache.size(base.CACHE_ROOT)

    # --- downloads: progress, stop, failure, done; asked before anything is removed
    ready = {"images": False, "moving": False}
    imagegen.installed, animate.installed = (lambda: ready["images"]), (lambda: ready["moving"])
    removed = []
    imagegen.remove = lambda: (removed.append("images"), ready.update(images=False))
    animate.remove = lambda: (removed.append("moving"), ready.update(moving=False))
    gate = threading.Event()

    def slow(progress, should_stop):
        progress(1_000_000_000, 4_000_000_000)
        while not gate.is_set():
            if should_stop():
                raise imagegen.Stopped()
            time.sleep(0.02)
        ready["images"] = True
    imagegen.download = slow
    cmd("prefs_open", page="images")
    assert row("moving")["buttons"][0][2] is False
    cmd("prefs_do", what="download:images")
    wait(lambda: row("images")["state"] == "Downloading 1.00 of 4.00 GB", "its progress")
    assert row("images")["buttons"][0][1] == "Cancel"
    cmd("prefs_do", what="stop:images")
    wait(lambda: row("images")["state"].startswith("Paused"), "paused")
    cmd("prefs_do", what="download:images")
    gate.set()
    wait(lambda: row("images")["state"].startswith("Installed"), "installed")
    animate.download = lambda progress, stop: (_ for _ in ()).throw(imagegen.ImageError("The internet went away"))
    cmd("prefs_do", what="download:moving")
    wait(lambda: row("moving")["state"] == "The internet went away" and row("moving")["tone"] == "bad", "why it failed")
    q = ask("ask", "prefs_do", what="remove_images")
    assert not removed and q["cmd"] == "prefs_do"
    cmd("prefs_do", **q["args"])
    assert removed == ["images"] and row("images")["buttons"][0][1] == "Download"
    ready["images"] = True

    # --- Try it, and the speed test
    def draw(prompt, size, path, look, **more):
        Image.new("RGB", (32, 48), "#0a0").save(path)
        return imagegen.Made(seconds=9.0, size=(32, 48), backend=imagegen.CPU) if False else type("M", (), dict(
            seconds=9.0, size=(32, 48), backend=imagegen.CPU))()
    imagegen.make = draw
    cmd("prefs_set", key="ai_device", value="Auto")
    cmd("prefs_do", what="try", text="a fox")
    wait(lambda: last("prefs")["trying"]["text"].startswith("Made in 9 s on the processor") and not last("prefs")["trying"]["busy"], "a picture")
    wait(lambda: stored()["ai_images_backend"] == imagegen.CPU and stored()["ai_fast_seconds"] > 0, "what it learnt")
    assert [b[1] for b in row("images")["buttons"]] == ["Remove", "Try the graphics card again"]
    cmd("prefs_do", what="retry_card")
    assert stored()["ai_images_backend"] == "" and len(row("images")["buttons"]) == 1
    cmd("prefs_do", what="save_try", folder=out, name="fox?")
    cmd("prefs_do", what="save_try", folder=out, name="fox")
    assert os.path.isfile(os.path.join(out, "fox.png")) and os.path.isfile(os.path.join(out, "fox (2).png"))
    imagegen.benchmark = lambda choices, folder, log=None: [("4 threads", 4, 0, 12.0), ("8 threads", 8, 255, 9.0), ("2 threads", 2, 0, None)]
    cmd("prefs_do", what="speed_test")
    wait(lambda: "Auto now uses: 8 threads" in row("speed_test")["hint"] and row("speed_test")["buttons"][0][2], "the speed test")
    wait(lambda: stored()["ai_threads_best"] == "8:255", "the fastest is kept")

    # --- updates: a newer one tells the window, a failed check only when asked for
    rel = lambda tag: updates.Release(tag=tag, page="https://github.com/x/y/releases/tag/" + tag)
    cmd("prefs_open", page="help")
    updates.latest = lambda now: rel("v99.0.0")
    said.clear()
    cmd("prefs_do", what="check_updates")
    wait(lambda: got("update"), "the newer version")
    assert "99.0.0" in last("prefs")["update"][0]
    updates.latest = lambda now: rel("v1.0.0")
    cmd("prefs_do", what="check_updates")
    wait(lambda: last("prefs")["update"][0] == "You have the latest version.", "the latest version")
    updates.latest = lambda now: (_ for _ in ()).throw(OSError("no net"))
    cmd("prefs_do", what="check_updates")
    wait(lambda: last("prefs")["update"][0].startswith("Couldn't check"), "no internet")
    cmd("prefs_do", what="open:log")
    assert opened[-1] == base.LOG_DIR

    # --- Advanced: typing changes the open video after a pause; a mistake is said and changes nothing
    cmd("adv_script", of=6)
    text = last("adv_script")["text"]
    assert "The city keeps moving." in text and last("adv_script")["title"] == "Fox"
    cmd("adv_typed", of=6, project=ids[0], text=text.replace("keeps moving", "sleeps"))
    cmd("adv_script", of=6)      # leaving and coming back at once: nothing typed is lost
    assert "The city sleeps." in last("adv_script")["text"]
    cmd("adv_typed", of=6, project=ids[0], text="just some words about a fox")
    wait(lambda: last("adv_mistake")["text"], "the mistake")
    assert last("adv_mistake")["plain"] and "sleeps" in sb.boards_[6]["board"].text()
    cmd("adv_script", of=6)      # leaving and coming back: the words with the mistake are still there, and so is the reason
    assert last("adv_script")["text"] == "just some words about a fox" and last("adv_mistake")["plain"]
    kept, prefs._wrong = prefs._wrong, prefs._wrong[:4] + ("changed since",)
    cmd("adv_script", of=6)      # the video was changed in the Storyboard since: its own script is shown
    assert "sleeps" in last("adv_script")["text"]
    prefs._wrong = kept
    cmd("adv_use", of=6, project=ids[0], text=text, make=True)
    assert last("adv_use")["step"] == "ready" and sb.boards_[6]["board"].text().count("moving") == 1
    cmd("board_undo", tab=6)
    assert "sleeps" in sb.boards_[6]["board"].text(), "undo works across it"
    count = len(projects.all_projects())
    cmd("adv_use", of=9, project="", text=script)
    assert len(projects.all_projects()) == count + 1 and sb.boards_[9]

    # --- a settings file that can't be read is never replaced
    open(base.SETTINGS_FILE, "w").write("{ broken")
    cmd("prefs_open", page="app")
    cmd("prefs_set", key="translucent", value=True)
    assert open(base.SETTINGS_FILE).read() == "{ broken" and row("translucent")["tone"] == "bad"
    print("test_pages: ok,", number, "commands")
    code = 0
except BaseException:
    import traceback
    traceback.print_exc()
    code = 1
finally:
    for name in base.SECRET_SETTINGS:
        keyvault.PREFIX = "AIVideoStudioTest_pages/"
        keyvault.delete(name)
sys.stdout.flush()
os._exit(code)
