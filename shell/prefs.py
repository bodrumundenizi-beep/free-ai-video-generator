"""Settings behind the Rust app (5.8): the eight pages as rows the app draws, and saving them.

A change writes that one setting into settings.json (everything else in the file stays as it is); the
footage keys go to Windows Credential Manager. Downloads, tests and checks have their own threads and
belong to the app, not to a tab: they go on when Settings is left.
"""
import json
import os
import sys
import threading
import time

import storyboard as sb

_lock = threading.Lock()
page = ""                    # the page shown last: news about it is sent
_pending, _timer = {}, None  # what is being typed, written after a pause
_told = {}                   # row -> (text, tone): the last answer of its button
_doing = {}                  # "writer" / "images" / "moving" / "voice" -> {"done", "total", "stop"}
_speed_report = ""
_making = False              # a picture (Try it) or the speed test is being made
_try = {"picture": "", "text": "", "tone": ""}
_checking = set()
_update = {"text": "", "tone": "", "busy": False}
_new = {"found": None, "stop": None, "ready": ""}   # the newer version, its download's Cancel, the file once it is here


def _thread(fn, *args):
    def run():
        try:
            fn(*args)
        except Exception:  # noqa: BLE001 - in the engine log
            import traceback
            traceback.print_exc()
    threading.Thread(target=run, daemon=True).start()


# --- the file ----------------------------------------------------------------------------------------
class CantSave(Exception):
    pass


def save(changes):
    """Write these settings and nothing else."""
    import gui.base as base
    from vidgen import keyvault

    with _lock:
        try:
            with open(base.SETTINGS_FILE, encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                raise ValueError("not settings")
        except FileNotFoundError:
            data = base.default_settings()
        except (OSError, ValueError) as exc:   # never replaced by defaults: nothing in it is lost
            raise CantSave("The settings file can't be read, so nothing was changed.") from exc
        for key, value in changes.items():
            if key in base.SECRET_SETTINGS and keyvault.put(key, str(value or "").strip()):
                value = ""       # Windows keeps it; the file never shows it
            data[key] = value
        part = base.SETTINGS_FILE + ".part"
        try:
            os.makedirs(base.SETTINGS_DIR, exist_ok=True)
            with open(part, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
            os.replace(part, base.SETTINGS_FILE)
        except OSError as exc:
            raise CantSave(f"The settings couldn't be saved ({exc.strerror or exc}).") from exc


FOOTAGE = ("api_key", "pixabay_key", "footage_order")


def changed(changes):
    """On the worker: save, and let the open Storyboards know (each keeps its own video's choices)."""
    import gui.base as base

    save(changes)
    fresh = base.load_settings()
    for entry in list(sb.boards_.values()):
        st = entry["st"]
        for key in changes:
            if key not in entry["own"] and key in fresh:
                st[key] = fresh[key]
        msg = {"tab": entry["tab"]}
        if any(key in changes for key in FOOTAGE):   # search again, with the new key or order
            entry["search_for"] = None
            entry["clips"] = {}
            for key in [k for k in entry["stills"] if k.startswith("stock|")]:
                entry["stills"].pop(key, None)
            sb.refresh(msg, entry, "settings", fill=False)
        elif any(key in changes for key in ("padding", "ai_device", "ai_images_speed", "ai_images_backend",
                                            "ai_threads", "ai_fast_seconds")):
            sb.push(msg, entry, "settings", fill=False)
            sb.settings_out(msg, entry)


def remember(**changes):
    """From any thread: something learnt about this PC (a picture's time, a card that failed)."""
    sb.post(_remember, changes)


def _remember(changes):
    try:
        changed(changes)
    except CantSave as exc:
        print("settings:", exc)
    show()


def flush():
    """Write what was typed last (also when the app closes)."""
    global _pending, _timer
    if _timer:
        _timer.cancel()
        _timer = None
    if _pending:
        now, _pending = _pending, {}
        try:
            changed(now)
        except CantSave as exc:
            for key in now:
                _told[key] = (str(exc), "bad")


# --- the rows ------------------------------------------------------------------------------------------
G = {"key": "\ue72e", "scenes": "\ue8fd", "folder": "\ue8b7", "screen": "\ue7f4", "timer": "\ue916", "captions": "\ue7f0",
     "voice": "\ue720", "info": "\ue946", "music": "\ue8d6", "script": "\ue70f", "images": "\ueb9f", "play": "\ue768",
     "theme": "\ue706", "eye": "\ue890"}


def head(text):
    return {"key": "head:" + text, "head": True, "label": text}


def item(key, glyph, label, line="", **more):
    """One setting. more: on (switch), options + pick, choices + choice (a list), value (a box) with
    placeholder / secret, state + tone, button(s) [[action, text, enabled]], hint (a line under it)."""
    out = {"key": key, "glyph": G[glyph], "label": label, "line": line, **more}
    if key in _told and "state" not in more:
        out["state"], out["tone"] = _told[key]
    return out


def switch(key, glyph, label, line, st, **more):
    return item(key, glyph, label, line, on=bool(st.get(key)), **more)


def pick(key, glyph, label, line, options, now, hints=None):
    options = list(options)
    return item(key, glyph, label, line, options=options, pick=options.index(now) if now in options else -1,
                hint=(hints or {}).get(now, ""))


def choose(key, glyph, label, line, choices, now, **more):
    return item(key, glyph, label, line, choices=choices, now=now,
                choice=next((text for value, text in choices if value == now), more.pop("none", "Choose")), **more)


def _loading(what):
    going = _doing.get(what)
    if going and going.get("total"):
        done, total = going["done"], going["total"]
        if total < 1e9:
            return f"Downloading {done * 100 // total}%"
        return f"Downloading {done / 1e9:.2f} of {total / 1e9:.2f} GB"
    return "Starting the download..." if going else ""


def footage_rows(st):
    from vidgen import footage

    def key_row(key, name, line):
        return item(key, "key", f"{name} API key", line, value=st.get(key) or "", placeholder=f"Paste your {name} API key",
                    secret=True, buttons=[[f"test:{key}", "Testing..." if key in _checking else "Test", key not in _checking]])
    return [head("Stock footage"),
            key_row("api_key", "Pexels", "One footage key is enough. Kept in Windows Credential Manager, on this PC only"),
            key_row("pixabay_key", "Pixabay", "Works on its own, or together with Pexels: the best clip wins"),
            pick("footage_order", "scenes", "With both keys", "Both: each scene gets the best-fitting clip from either site",
                 footage.ORDERS, st.get("footage_order"))]


def output_folder(st):
    import gui.base as base

    return os.path.dirname((st.get("output_path") or "").strip()) or base.default_output_dir()


def video_rows(st):
    import gui.base as base
    from vidgen import cache
    from vidgen.formats import RESOLUTION_OPTIONS

    kept = cache.size(base.CACHE_ROOT)
    padding = next((name for name, value in base.PADDING_OPTIONS.items() if value == st.get("padding")), "")
    state = {} if "clear_kept" in _told else {"state": f"{kept / 1e6:.0f} MB kept" if kept else "Empty", "tone": ""}
    return [head("Output"),
            item("output_path", "folder", "Save videos to", "The folder for new videos. Each one is named after its title",
                 value=output_folder(st), placeholder="A folder on this PC", buttons=[["browse:output", "Browse", True]]),
            switch("ask_save", "folder", "Ask where to save each video",
                   "Choose the folder and the name when you press Make video. Off: saved to the folder above, numbered so "
                   "none is overwritten", st),
            head("Video"),
            pick("resolution", "screen", "Resolution", "1080p renders at 8000k, 720p at 5000k", RESOLUTION_OPTIONS, st.get("resolution")),
            pick("padding", "timer", "Scene padding", "Pause after each voice line. A script's Padding: overrides it",
                 base.PADDING_OPTIONS, padding),
            switch("smart_motion", "scenes", "Cuts on the beat, smart framing",
                   "Scene changes land on the music's beats; the picture moves toward where the detail is", st),
            switch("gpu_encode", "scenes", "Encode on the graphics card",
                   "NVIDIA, Intel or AMD: faster, and less work for the processor. Falls back to the normal encoder by "
                   "itself where it isn't there or fails", st),
            item("clear_kept", "folder", "Kept clips and voices", "Re-renders reuse downloaded clips and spoken lines. "
                 f"Limit {cache.LIMIT_BYTES // 1024 ** 3} GB; oldest go first", buttons=[["clear_kept", "Clear", bool(kept)]], **state),
            head("Start and end cards"),
            switch("intro_on", "captions", "Channel name card", "A 2-second card before every video", st,
                   value_key="intro_text", value=st.get("intro_text") or "", placeholder="Your channel name"),
            switch("outro_on", "captions", "End card", "A 2-second card after every video", st,
                   value_key="outro_text", value=st.get("outro_text") or "", placeholder="Subscribe for more")]


def tracks(st):
    """[[path, name]] of the bundled tracks, the Music folder's, and a file chosen elsewhere."""
    import gui.base as base

    found = ([[base.AUTO_TRACK, base.AUTO_LABEL]] if base.bundled_tracks() else []) \
        + [[path, name] for name, path in base.music_tracks().items()]
    now = st.get("music_path") or ""
    if now and now != base.AUTO_TRACK and os.path.isfile(now) and \
            os.path.normcase(now) not in {os.path.normcase(p) for p, _n in found}:
        found.append([now, f"{os.path.basename(now)} (browsed)"])
    return found


def voice_rows(st):
    from vidgen import localvoice, myvoice

    if myvoice._available is None:   # asks the graphics card once: not on the worker
        why_not = "Checking this PC's graphics card..."
        if "myvoice" not in _checking:
            _checking.add("myvoice")
            _thread(_look_myvoice)
    else:
        why_not = myvoice.available()
    songs = tracks(st)
    now = next((p for p, _n in songs if os.path.normcase(p) == os.path.normcase(st.get("music_path") or "")), "")
    ready, loading = localvoice.installed(), _loading("voice")
    voice = {"state": loading or ("Ready" if ready else "Not downloaded"), "tone": "good" if ready else ""}
    if "voice" in _told and not loading and not ready:
        voice = {"state": _told["voice"][0], "tone": _told["voice"][1]}
    return [head("Voice"),
            item("myvoice", "voice", "My voice (beta)", why_not or "Record six sentences, and scripts are read in a voice like "
                 "yours. Needs the voice pack (about 7 GB)", buttons=[["go:myvoice", "Make my voice", not why_not]]),
            item("voice", "voice", "Offline voice", f"{localvoice.MODEL.name}, an open-source voice that speaks on this PC. "
                 "No internet needed once it is downloaded", buttons=[] if ready or loading else [["download:voice", "Download", True]], **voice),
            switch("voice_online", "info", "Use Microsoft's online voices", "The voices the app used before 3.8. Microsoft's service "
                   "stopped answering in October 2026, so leave this off unless it works again", st),
            head("Music and sound"),
            switch("music_enabled", "music", "Background music", "Plays under the video and ducks while the voice speaks", st),
            choose("music_path", "folder", "Track", "Drop tracks in the Music folder, or browse for any file", songs, now,
                   none="Choose a track" if songs else "No tracks yet",
                   buttons=[["browse:music", "Browse", True], ["open:music", "Open folder", True]]),
            switch("sound_effects", "music", "Sound effects", "A soft pop as a card appears", st)]


def _look_myvoice():
    from vidgen import myvoice

    myvoice.available()
    _checking.discard("myvoice")
    sb.post(show)


def _old_writer():
    from vidgen import imagegen, writer

    return writer.old_files(keep_for_pictures=writer.installed(imagegen.MODEL))


def _writer_state():
    """(state, tone, [action, text, enabled]) of the Smart writer's row, as 5.7's _writer_row_changed."""
    import gui.base as base
    from vidgen import writer

    if "writer" in _doing:
        return _loading("writer"), "", ["stop:writer", "Cancel", True]
    if writer.runtime_path() is None:
        return "Not included in this copy", "", None
    if writer.can_upgrade():
        size = sum(m.size for m in writer.NEW_FILES if not writer.installed(m)) / 1e9
        now, button = (f"New version: writes and sees pictures · {size:.1f} GB", "good"), ["download:writer+", "Get it", True]
    elif writer.installed() and not writer.sees():
        now, button = (f"Photo part not downloaded · {base.writer_size()}", ""), ["download:writer", "Download", True]
    elif _old_writer():
        old = sum(m.size for m in _old_writer()) / 1e9
        now, button = (f"Installed · old model left: {old:.1f} GB", "good"), ["old_writer", "Delete old", True]
    elif writer.installed():
        now, button = (f"Installed · {sum(m.size for m in writer.files()) / 1e9:.1f} GB", "good"), ["repair", "Repair", True]
    else:
        now, button = (f"Not downloaded · {base.writer_size()}", ""), ["download:writer", "Download", True]
    return *_told.get("writer", now), button


def writer_rows(st):
    import gui.base as base
    from vidgen import writer

    state, tone, button = _writer_state()
    rows = [head("Script writer"),
            switch("web_facts", "info", "Look facts up on Wikipedia", "For an idea that asks for facts (top 5, latest, fastest...), "
                   "the Smart writer reads Wikipedia first. Only the search words are sent", st),
            item("writer", "script", "Smart writer", "Open-source AI (Qwen) that writes scripts and looks at your photos on this PC. "
                 "Nothing you paste is sent anywhere", state=state, tone=tone, buttons=[button] if button else []),
            switch("writer_gpu", "screen", "Use the graphics card", "Faster on PCs with a dedicated graphics card. Turn it off if the "
                   "Smart writer fails to start", st),
            choose("drawing_3d", "screen", "3D drawing", "Which graphics chip draws 3D what-if videos. Auto uses the graphics card and a "
                   "lighter look on built-in graphics. Built-in graphics, light saves battery",
                   [[name, name] for name in base.DRAWING_3D], st.get("drawing_3d"))]
    if writer.installed() and writer.sees():
        rows.append(switch("check_clips", "images", "Check stock clips", "Before a video is made, the Smart writer and the photo model "
                           "look at each stock clip and swap ones that show something else. Adds about a minute", st))
    return rows + [switch("auto_cards", "script", "Add cards automatically", "Puts key combos like Win + V and big numbers on screen as "
                          "animated cards. You can edit or delete them in the Storyboard", st)]


def images_rows(st):
    import gui.base as base
    from vidgen import animate, imagegen

    ready, loading = imagegen.installed(), _loading("images")
    size = sum(m.size for m in imagegen.needed_files()) / 1e9
    slow = " · using the processor (slower)" if sb.ai_backend(st) == imagegen.CPU else ""
    state, tone = _told.get("images", (f"Installed · {imagegen.SIZE / 1e9:.1f} GB{slow}", "good") if ready
                            else (f"Not downloaded · {size:.1f} GB", ""))
    buttons = [["stop:images", "Cancel", True]] if loading else [["remove_images", "Remove", True]] if ready \
        else [["download:images", "Download", True]]
    if ready and not loading and st.get("ai_device") == "Auto" and sb.ai_backend(st) == imagegen.CPU:
        buttons.append(["retry_card", "Try the graphics card again", True])
    moving, loads = animate.installed(), _loading("moving")
    m_state, m_tone = _told.get("moving", ("Downloaded", "good") if moving else (
        "Needs AI pictures first" if not ready else f"Not downloaded · {animate.SIZE / 1e9:.1f} GB", ""))
    speed = st.get("ai_images_speed") or (imagegen.FAST if sb.ai_slow(st) else imagegen.BALANCED)
    return [head("AI pictures (optional)"),
            item("images", "images", "AI pictures, made on this PC", f"{imagegen.MODEL.name}, an open-source model, draws a picture for "
                 "scenes stock footage has nothing for", state=loading or state, tone="" if loading else tone, buttons=buttons),
            {"key": "warn", "warn": True, "glyph": G["info"], "label": base.AI_IMAGES_WARNING},
            head("In your videos"),
            pick("ai_images_for", "script", "Use AI pictures for", "Which scenes of a new video get an AI picture",
                 base.AI_IMAGES_FOR, st.get("ai_images_for"),
                 {k: v.replace("New from text never adds", "The app never adds") for k, v in base.AI_FOR_HINTS.items()}),
            pick("ai_device", "screen", "Make pictures on", "Where the AI pictures are made", base.AI_DEVICES, st.get("ai_device"),
                 base.AI_DEVICE_HINTS),
            pick("ai_images_speed", "timer", "Speed", "Smaller pictures are made much faster, then enlarged", imagegen.SPEEDS, speed,
                 base.AI_SPEED_HINTS),
            item("speed_test", "timer", "Test the processor's speed", "For pictures made on the processor: makes one tiny picture a few "
                 "ways (a few minutes on a laptop) and keeps the fastest", state="", hint=_told.get("speed_test", ("", ""))[0],
                 buttons=[["speed_test", "Testing..." if _making == "test" else "Test speed", ready and not _making],
                          ["copy_speed", "Copy results", bool(_speed_report)]]),
            choose("ai_threads", "timer", "AI picture threads", "How many processor threads make an AI picture when there is no graphics "
                   "card. Auto uses the result of Test speed above", [[t, t] for t in base.AI_THREAD_OPTIONS], str(st.get("ai_threads"))),
            head("Moving pictures (beta, graphics card only)"),
            item("moving", "play", "Make AI pictures move", f"{animate.VIDEO_MODEL.name} turns a picture into a short moving clip. A "
                 f"separate download ({animate.SIZE / 1e9:.1f} GB)", state=loads or m_state, tone="" if loads else m_tone,
                 buttons=[["stop:moving", "Cancel", True]] if loads else [["remove_moving", "Remove", True]] if moving
                 else [["download:moving", "Download", ready]]),
            pick("animate", "scenes", "Which pictures move", "Each clip takes minutes, even on a good graphics card", animate.CHOICES,
                 st.get("animate"), base.MOVING_HINTS)]


def app_rows(st):
    return [head("Appearance"),
            item("theme", "theme", "Dark theme", "Switches the whole app between dark and light", on=st.get("theme") != "light"),
            switch("translucent", "eye", "Window translucency", "Lets a little of what is behind the window show through", st),
            head("Updates"),
            switch("check_updates", "info", "Check for updates on startup", "Asks GitHub for the latest version number. Nothing is "
                   "installed automatically", st)]


def help_rows(st):
    import gui.base as base

    return [head("System"),
            {"key": "sys:window", "glyph": G["eye"], "label": "Window", "line": "",
             "state": "Translucent" if st.get("translucent") else "Solid"},
            {"key": "sys:python", "glyph": G["info"], "label": "Python", "line": "", "state": sys.version.split()[0]},
            {"key": "sys:file", "glyph": G["folder"], "label": "Settings file", "line": "", "state": base.SETTINGS_FILE}]


PAGES = {"footage": footage_rows, "video": video_rows, "voice": voice_rows, "writer": writer_rows, "images": images_rows,
         "app": app_rows, "help": help_rows, "advanced": lambda _st: []}


def show(full=False):
    """Send the page that is open. ``full``: what is in its boxes too (never while they are typed in)."""
    import gui.base as base
    from vidgen import imagegen

    if page not in PAGES:
        return
    st = dict(base.load_settings(), **_pending)
    raw = _theme()
    if raw:
        st["theme"] = raw
    sb.core.send({}, type="prefs", page=page, intro=base.TAB_INTROS[page], rows=PAGES[page](st), full=full,
                 version=base.APP_VERSION, update=[_update["text"], _update["tone"], _update["busy"]],
                 trying=dict(_try, busy=_making == "try", able=imagegen.installed() and not _making))


def _theme():
    """"system" too, which load_settings doesn't know."""
    import gui.base as base

    try:
        with open(base.SETTINGS_FILE, encoding="utf-8") as fh:
            return json.load(fh).get("theme")
    except (OSError, ValueError, AttributeError):
        return None


def tell(row, text, tone=""):
    _told[row] = (text, tone)
    show()


# --- from the app ----------------------------------------------------------------------------------------
def open_(msg):
    """A page is opened: {page}."""
    global page
    flush()
    page = msg.get("page") if msg.get("page") in PAGES else "footage"
    for key in [k for k in _told if k not in ("speed_test",) and k not in _checking]:
        del _told[key]
    show(full=True)
    basics()


def basics():
    """What the app itself needs to know of the settings."""
    import gui.base as base

    st = base.load_settings()
    sb.core.send({}, type="prefs_basics", ask_save=bool(st["ask_save"]), folder=output_folder(st),
                 theme=_theme() or "dark", translucent=bool(st["translucent"]))


def _allowed():
    import gui.base as base
    from vidgen import animate, footage, imagegen
    from vidgen.formats import RESOLUTION_OPTIONS

    flags = ("ask_save", "smart_motion", "gpu_encode", "intro_on", "outro_on", "voice_online", "music_enabled", "sound_effects",
             "web_facts", "writer_gpu", "check_clips", "auto_cards", "translucent", "check_updates")
    return {**{k: (True, False) for k in flags}, "footage_order": tuple(footage.ORDERS), "resolution": tuple(RESOLUTION_OPTIONS),
            "padding": tuple(base.PADDING_OPTIONS), "drawing_3d": tuple(base.DRAWING_3D), "ai_images_for": base.AI_IMAGES_FOR,
            "ai_device": tuple(base.AI_DEVICES), "ai_images_speed": tuple(imagegen.SPEEDS), "ai_threads": base.AI_THREAD_OPTIONS,
            "animate": tuple(animate.CHOICES), "theme": (True, False)}


TYPED = ("api_key", "pixabay_key", "output_path", "intro_text", "outro_text")


def set_(msg):
    """One setting: {key, value}."""
    global _timer
    import gui.base as base

    key, value = msg.get("key"), msg.get("value")
    if key in TYPED:
        value = str(value or "").strip()
        if key == "output_path":
            value = _output(value)
        elif key.endswith("_text"):
            value = " ".join(value.split())[:60]
        _pending[key] = value
        if key in _told:      # "Works" was about the key before this one
            del _told[key]
            show()
        if _timer:
            _timer.cancel()
        _timer = sb.later(0.6, flush)
        if key in FOOTAGE:    # every letter would search the open videos again: after a longer pause
            _timer.cancel()
            _timer = sb.later(1.2, flush)
        return
    changes = {key: value}
    if key == "music_path":
        if value != base.AUTO_TRACK and not os.path.isfile(str(value)):
            return
        changes["music_enabled"] = True   # choosing a track means wanting music
    else:
        allowed = _allowed()
        if key not in allowed or value not in allowed[key]:
            return
    if key == "padding":
        changes[key] = base.PADDING_OPTIONS[value]
    if key == "theme":
        changes[key] = "dark" if value else "light"
    flush()
    try:
        changed(changes)
    except CantSave as exc:
        tell(key, str(exc), "bad")
        return
    show()
    basics()


def _output(folder):
    """The folder typed or chosen, kept as 5.7 keeps it: with a file name."""
    import gui.base as base

    folder = folder.strip().strip('"')
    if not folder:
        folder = base.default_output_dir()
    elif folder.lower().endswith(".mp4"):
        return folder
    old = os.path.basename(base.load_settings().get("output_path") or "") or "final_video.mp4"
    return os.path.join(folder, old)


def busy_making():
    return bool(sb.core._line)


WAIT = "Wait until the video is made first."


def do(msg):
    """A button: {what, ...}."""
    import gui.base as base
    from vidgen import animate, imagegen, writer

    what, sure = str(msg.get("what") or ""), bool(msg.get("sure"))
    action, _, about = what.partition(":")
    flush()

    def ask(title, text, yes, danger=True):
        sb.core.send(msg, type="ask", title=title, text=text, yes=yes, danger=danger, cmd="prefs_do", args={"what": what, "sure": True})
    if action == "test":
        if about not in _checking:
            _checking.add(about)
            _told.pop(about, None)
            show()
            _thread(_test_key, about, base.load_settings().get(about) or "")
    elif action == "clear_kept":
        tell("clear_kept", clear_kept())
    elif action == "download":
        download(about.rstrip("+"), upgrade=about.endswith("+"))
    elif action == "stop" and about in _doing:
        _doing[about]["stop"].set()
    elif action == "open":
        folder = {"music": base.MUSIC_DIR, "output": output_folder(base.load_settings()), "settings": base.SETTINGS_DIR,
                  "log": base.LOG_DIR}.get(about)
        if folder:
            os.makedirs(folder, exist_ok=True)
            os.startfile(folder)
    elif action in ("remove_images", "remove_moving", "repair", "old_writer") and busy_making():
        tell({"remove_images": "images", "remove_moving": "moving"}.get(action, "writer"), WAIT)
    elif action == "remove_images":
        if not sure:
            ask("Remove AI pictures?", f"This frees {imagegen.SIZE / 1e9:.1f} GB. The pictures you already have stay. To make new "
                "ones, you download it again.", "Remove")
            return
        imagegen.remove()
        _told.pop("images", None)
        _installed_changed()
    elif action == "remove_moving":
        if not sure:
            ask("Remove moving pictures?", f"This frees {animate.SIZE / 1e9:.1f} GB. You can download it again later.", "Remove")
            return
        animate.remove()
        _told.pop("moving", None)
        changed({"animate": animate.CHOICES[0]})
        show()
    elif action == "repair" and "writer" not in _doing:
        if not sure:
            ask("Download the Smart writer again?", "Its files are deleted and downloaded again "
                f"({sum(m.size for m in writer.files()) / 1e9:.1f} GB). Only needed when it stops working.", "Repair")
            return
        new = writer.upgraded()
        for model in writer.files():
            writer.remove(model)
        download("writer", upgrade=new)
    elif action == "old_writer":
        old = _old_writer()
        if old and not sure:
            kept = " AI pictures still use Qwen3 4B, so that one stays." if writer.MODEL not in old and writer.installed(writer.MODEL) else ""
            if msg.get("first"):   # asked once, after an update: No is an answer too
                sb.core.send(msg, type="ask", title="The new Smart writer is ready", yes="Delete old model", no="Keep it", danger=False,
                             text="It writes scripts and looks at your pictures in one model. Delete the old one to free "
                                  f"{sum(m.size for m in old) / 1e9:.1f} GB?{kept}",
                             cmd="prefs_do", args={"what": "old_writer", "sure": True}, no_args={"what": "keep_old_writer"})
                return
            ask("Delete the old Smart writer?", "The new one writes scripts and looks at your pictures in one model. Deleting the old "
                f"one frees {sum(m.size for m in old) / 1e9:.1f} GB.{kept}", "Delete old model")
            return
        for model in old:
            writer.remove(model)
        changed({"old_writer_asked": True})
        show()
    elif action == "keep_old_writer":
        changed({"old_writer_asked": True})
    elif action == "retry_card":
        sb.learnt.pop("backend", None)
        changed({"ai_images_backend": ""})
        show()
    elif action == "speed_test" and not _making and imagegen.installed():
        _heavy(msg, "test", _speed_test)
    elif action == "copy_speed" and _speed_report:
        import subprocess
        subprocess.run(["clip"], input=_speed_report.encode("utf-16"), creationflags=0x08000000, timeout=10, check=False)
        tell("speed_test", _told.get("speed_test", ("", ""))[0].replace("\nCopied.", "") + "\nCopied.")
    elif action == "try":
        words = " ".join(str(msg.get("text") or "").split())
        if words and not _making and imagegen.installed():
            _try.update(text="It is made after the video that is being made now." if busy_making()
                        else "Making the picture. The first one takes longest.", tone="", words=words)
            _heavy(dict(msg, words=words), "try", _try_picture)
    elif action == "save_try":
        _save_try(msg)
    elif action == "check_updates":
        check_updates(True)
    elif action == "update_now":
        update_now()
    elif action == "update_stop" and _new["stop"] is not None:
        _new["stop"].set()
    elif action == "update_page":
        import webbrowser
        if str(_update.get("page") or "").startswith("https://github.com/"):
            webbrowser.open(_update["page"])


def clear_kept():
    """Clear the kept clips and voices; what happened, in words."""
    import gui.base as base
    from vidgen import cache

    if busy_making():
        return WAIT
    return f"{cache.clear(base.CACHE_ROOT) / 1e6:.0f} MB freed"


def _test_key(key, value):
    from vidgen import footage

    try:
        ok, text = footage.check_key("Pexels" if key == "api_key" else "Pixabay", value)
    except Exception as exc:  # noqa: BLE001 - shown beside the key
        ok, text = False, f"The test failed ({type(exc).__name__})."

    def done():
        _checking.discard(key)
        tell(key, "Works" if ok and text == "Key works." else text, "good" if ok else "bad")
    sb.post(done)


# --- downloads ----------------------------------------------------------------------------------------------
def download(what, upgrade=False):
    from vidgen import animate, imagegen, localvoice, writer

    if what in _doing or what not in ("writer", "images", "moving", "voice"):
        return
    going = _doing[what] = {"done": 0, "total": 0, "stop": threading.Event()}
    _told.pop(what, None)
    last = [0.0]

    def progress(done, total):
        going.update(done=done, total=total)
        if time.monotonic() - last[0] >= 0.3:
            last[0] = time.monotonic()
            sb.post(show)

    def work():
        stop, end = going["stop"].is_set, None
        try:
            if what == "writer":
                writer.download_all(progress, stop, upgrade=upgrade)
            elif what == "images":
                imagegen.download(progress, stop)
            elif what == "moving":
                animate.download(progress, stop)
            else:
                localvoice.download(progress)
        except Exception as exc:  # noqa: BLE001 - said beside the button
            stopped = going["stop"].is_set() or isinstance(exc, (writer.Stopped, imagegen.Stopped))
            end = ("Paused. Download goes on where it stopped.", "") if stopped else (str(exc)[:160], "bad")

        def done():
            _doing.pop(what, None)
            if end:
                _told[what] = end
            _installed_changed()
        sb.post(done)
    _thread(work)
    show()


def _installed_changed():
    show()
    for entry in list(sb.boards_.values()):
        sb.settings_out({"tab": entry["tab"]}, entry)


# --- Try it, and the processor's speed: in the line with the other heavy work ------------------------------------
def _heavy(msg, kind, work):
    global _making
    _making = kind

    def run(job):
        try:
            work(job)
        except Exception as exc:  # noqa: BLE001 - shown on the page
            if kind == "try":
                _try.update(text=str(exc), tone="bad")
            else:
                _told["speed_test"] = (str(exc), "bad")

    def line():
        global _making
        sb.core.run_heavy(msg, run, quiet=True)
        _making = False
        sb.post(show)
    _thread(line)
    show()


def _try_picture(msg):
    import gui.base as base
    from vidgen import imagegen

    st = base.load_settings()
    _try.update(text="Making the picture. The first one takes longest.", tone="")
    sb.post(show)
    os.makedirs(base.PREVIEW_DIR, exist_ok=True)
    path = os.path.join(base.PREVIEW_DIR, f"ai_try_{int(time.time() * 1000)}.png")
    speed = sb.ai_speed(st)
    made = imagegen.make(msg["words"], imagegen.size_for(st["aspect"]), path, st["ai_images_look"], backend=sb.ai_backend(st),
                         log=lambda line: print("try:", line), speed=speed, threads=sb.ai_threads(st))
    sb.note_time(made.seconds, speed)
    if made.backend == imagegen.CPU:
        sb.note_backend(imagegen.CPU)
    old, where = _try["picture"], "the processor" if made.backend == imagegen.CPU else "the graphics card"
    _try.update(picture=path, text=f"Made in {made.seconds:.0f} s on {where}.", tone="good")
    if old and old != path:
        try:
            os.remove(old)
        except OSError:
            pass


def _save_try(msg):
    """{folder, name}: the picture to where the user chose, never over another file."""
    import re
    import shutil
    from vidgen import paths

    name = re.sub(r'[\\/:*?"<>|]+', "", str(msg.get("name") or "")).strip(" .")[:80] or "AI picture"
    if not name.lower().endswith(".png"):
        name += ".png"
    try:
        dest, moved = paths.usable_output(os.path.join(msg.get("folder") or "", name), paths.safe_folders())
        dest = paths.next_free_path(dest)
        shutil.copyfile(_try["picture"], dest)
    except (OSError, paths.SaveError) as exc:
        _try.update(text=f"Could not save the picture: {exc}", tone="bad")
    else:
        _try.update(text=("That folder is protected, so it was saved to " if moved else "Saved to ") + dest, tone="good")
    show()


def _speed_test(_msg):
    global _speed_report
    import gui.base as base
    from vidgen import imagegen

    _told["speed_test"] = ("Testing: each try makes one tiny picture...", "")
    sb.post(show)
    cores = imagegen.cpu_cores()
    results = imagegen.benchmark(imagegen.thread_choices(cores), os.path.join(base.PREVIEW_DIR, "speed"),
                                 log=lambda line: print("speed:", line))
    timed = [r for r in results if r[3] is not None]
    if not timed:
        _told["speed_test"] = ("The test failed: the processor made no picture.", "bad")
        return
    best = min(timed, key=lambda r: r[3])
    lines = [f"{label}: {seconds:.0f} s" if seconds is not None else f"{label}: failed" for label, _t, _a, seconds in results]
    _speed_report = (f"AI Video Studio {base.APP_VERSION} speed test · {len(cores)} cores, kinds {sorted({e for e, _m, _s in cores})} · "
                     f"{os.cpu_count()} logical\n" + "\n".join(lines) + f"\nFastest: {best[0]}")
    _told["speed_test"] = ("\n".join(lines) + f"\nAuto now uses: {best[0]}", "")
    remember(ai_threads_best=f"{best[1]}:{best[2]}")


# --- updates -----------------------------------------------------------------------------------------------------
def check_updates(manual):
    """Ask GitHub for the newest version. Only a check the user asked for says that it failed."""
    if _update["busy"]:
        return
    _update.update(busy=True)
    if manual:
        _update.update(text="Checking...", tone="")
        show()

    def work():
        import gui.base as base
        from vidgen import updates

        try:
            found = updates.latest(base.APP_VERSION)
        except Exception:  # noqa: BLE001 - an update check never interrupts
            found = None

        def done():
            _update["busy"] = False
            if found is None:
                _update.update(text="Couldn't check right now. Try again later." if manual else "", tone="")
            elif updates.is_newer(found.tag, base.APP_VERSION):
                _update.update(text=f"Version {found.version} is available.", tone="good", page=found.page)
                if _new["stop"] is None:   # not while one is being downloaded
                    _new.update(found=found, ready="")
                    _offer()
            else:
                _update.update(text="You have the latest version.", tone="good")
            show()
        sb.post(done)
    _thread(work)


def _app_dir():
    return os.path.dirname(os.path.abspath(sys.executable))


def _test_build():
    """Installed by a test installer (packaging/installer.iss)."""
    return os.path.exists(os.path.join(_app_dir(), "test-build.txt"))


def _can_update():
    """Can this copy replace itself? An installed one runs the new installer, a portable one takes the new ZIP."""
    import gui.base as base
    from vidgen import updates

    found = _new["found"]
    if not base.IS_FROZEN or found is None:
        return False
    if updates.is_installed_copy(_app_dir()):
        return found.can_install
    return found.can_unpack and updates.update_target(_app_dir()) is not None


def _offer(text="", page_only=False):
    """The strip under the tabs: Update now, or Download (the release page) where the app can't do it itself."""
    import gui.base as base

    found = _new["found"]
    can = not page_only and _can_update()
    sb.core.send({}, type="update", text=text or f"Version {found.version} is available. You have {base.APP_VERSION}.",
                 act="update_now" if can else "update_page", button="Update now" if can else "Download", busy=False)


def _recording():
    import tippage
    import tutorials

    return bool(tutorials._runs) or (tippage._now is not None and not tippage._now.over)


def update_now():
    """Download the new version (checked against the release's checksum), then the app closes and it installs."""
    import gui.base as base
    from vidgen import footage, updates

    if _new["stop"] is not None or not _can_update():
        return
    if busy_making() or _recording():
        _offer("Wait until your video is done, or stop it. Then press Update now.")
        return
    if _new["ready"] and os.path.exists(_new["ready"]):
        _install(_new["ready"])
        return
    found, stop = _new["found"], threading.Event()
    _new["stop"] = stop
    folder, said = os.path.join(base.TEMP_ROOT, "update"), [0.0]

    def tell_done(done, total):
        now = time.monotonic()
        if now - said[0] >= 0.25 or done >= total:
            said[0] = now
            sb.core.send({}, type="update", text=f"Downloading version {found.version}: {done / 1e6:.0f} of {total / 1e6:.0f} MB",
                         act="update_stop", button="", busy=True)

    def work():
        path, problem = "", ""
        try:
            tell_done(0, 1)
            if updates.is_installed_copy(_app_dir()):
                path = updates.download_installer(found, folder, tell_done, stop.is_set)
            else:
                archive = updates.download_portable(found, folder, tell_done, stop.is_set)
                path = updates.unpack_portable(archive, os.path.join(folder, "portable"))
                os.remove(archive)   # unpacked: the ZIP isn't needed again
        except footage.Stopped:
            pass
        except updates.UpdateError as exc:
            problem = str(exc)
        except Exception as exc:  # noqa: BLE001 - said, not lost
            problem = f"The update hit an unexpected problem ({type(exc).__name__})."

        def done():
            _new.update(stop=None, ready=path)
            if problem:
                _offer(f"{problem} You can still get it from the release page.", page_only=True)
            elif not path:
                _offer()
            elif busy_making() or _recording():   # a video was started while it downloaded
                _offer("The update is ready. When your video is done, press Update now.")
            else:
                _install(path)
        sb.post(done)
    _thread(work)


def _install(path):
    """The app's window gets the command: it closes itself and this engine first, so every file can be replaced."""
    import gui.base as base
    from vidgen import updates

    try:
        if updates.is_installed_copy(_app_dir()):
            command = updates.installer_command(path, _app_dir())
        else:   # a script copies the unpacked app over this one once the app has closed
            target = updates.update_target(_app_dir()) or _app_dir()
            script = os.path.join(base.TEMP_ROOT, "update", "update.cmd")
            with open(script, "w", encoding="utf-8") as fh:
                fh.write(updates.portable_script(path, target, os.getppid(),
                                                 shortcut=os.path.normcase(target) != os.path.normcase(_app_dir())))
            command = ["cmd", "/c", script]
    except OSError as exc:
        _offer(f"The update could not be started: {exc}. You can still get it from the release page.", page_only=True)
        return
    sb.core.send({}, type="update_run", command=command)


def _count_start(st):
    """Once per version: an install (never started here) or an update (an older version ran here) is counted, by one
    download of a 1-byte file and only with "Check for updates" on. Never from source, in a test build or in a test."""
    import gui.base as base
    from vidgen import igpu, updates

    if (st.get("version_since") or {}).get("version") == base.APP_VERSION:
        return
    if st["check_updates"] and base.IS_FROZEN and not igpu.ON and not os.environ.get("AVS_OFFLINE") \
            and not _test_build():
        _thread(updates.count, "update" if st.get("tour_seen") else "install", base.APP_VERSION)
    remember(version_since={"version": base.APP_VERSION, "at": time.time() if st.get("tour_seen") else 0})


def start(_msg):
    """The app's window is up: what it needs to know, then the checks 5.7 does at a start."""
    import gui.base as base
    from vidgen import imagegen, writer

    basics()
    st = base.load_settings()
    _count_start(st)
    if st["check_updates"] and not os.environ.get("AVS_OFFLINE") and not _test_build():
        check_updates(False)
    if not st["ai_gpu"] and imagegen.installed():   # once per PC: which graphics make the pictures
        _thread(lambda: (lambda found: found and remember(ai_gpu=found))(imagegen.graphics()))
    if not st["gpu_looked"] and writer.runtime_path() is not None:   # and the Smart writer's
        def look():
            found = writer.has_graphics()
            if found is not None:
                remember(gpu_looked=True, writer_gpu=found, check_clips=found)
        _thread(look)


# --- Advanced: the script as text --------------------------------------------------------------------------------
_draft = None     # what is typed and not used yet: (tab, project, text)
_draft_timer = None
_wrong = None     # a script with a mistake stays in the box: (project, text, problem, plain, the video's script then)


def _keep_wrong(tab, pid, text, problem, plain):
    global _wrong
    entry = sb.boards_.get(tab)
    _wrong = (pid, text, problem, plain, entry["board"].text() if entry else "") if problem and text.strip() else None


def script(msg):
    """The text of the video open in tab ``of`` (none: an empty box)."""
    use_draft()
    entry = sb.boards_.get(msg.get("of"))
    text, pid = (entry["board"].text(), entry["project"]) if entry else ("", "")
    # what was typed with a mistake comes back, unless the video was changed in the Storyboard since
    wrong = _wrong if _wrong and _wrong[0] == pid and _wrong[4] == text else None
    sb.core.send(msg, type="adv_script", text=wrong[1] if wrong else text, project=pid,
                 title=(entry["data"].get("title") or "Untitled video") if entry else "")
    if wrong:
        sb.core.send(msg, type="adv_mistake", text=wrong[2], plain=wrong[3])


def _read(text):
    from vidgen import board as boards
    from vidgen.script import ScriptError, looks_like_plain_text

    if not text.strip():
        return "Paste a script first.", False
    try:
        boards.Board.from_text(text)
        return "", False
    except ScriptError as exc:
        return str(exc), looks_like_plain_text(text)


def typed(msg):
    """Typing in the box: {text, of, project}. After a pause a good script changes the open video."""
    global _draft, _draft_timer
    _draft = (msg.get("of"), msg.get("project") or "", msg.get("text") or "")
    if _draft_timer:
        _draft_timer.cancel()
    _draft_timer = sb.later(0.9, use_draft)


def use_draft():
    global _draft, _draft_timer
    if _draft_timer:
        _draft_timer.cancel()
        _draft_timer = None
    if _draft is None:
        return
    (tab, pid, text), _draft = _draft, None
    problem, plain = _read(text)
    entry = sb.boards_.get(tab)
    if not problem and entry and pid and entry["project"] == pid:
        sb.script_in({"tab": tab, "text": text, "project": pid})
    _keep_wrong(tab, pid, text, problem, plain)
    sb.core.send({}, type="adv_mistake", text=problem if text.strip() else "", plain=plain)


def use(msg):
    """Storyboard or Make video: {text, of, project, make}."""
    global _draft
    _draft = None
    problem, plain = _read(msg.get("text") or "")
    _keep_wrong(msg.get("of"), msg.get("project") or "", msg.get("text") or "", problem, plain)
    if problem:
        sb.core.send(msg, type="adv_mistake", text=problem, plain=plain)
        return
    sb.core.send(msg, type="adv_use", of=msg.get("of"), make=bool(msg.get("make")), step="open")
    sb.script_in({"tab": msg.get("of"), "text": msg["text"], "project": msg.get("project") or ""})
    sb.core.send(msg, type="adv_use", of=msg.get("of"), make=bool(msg.get("make")), step="ready")


sb.COMMANDS.update(prefs_open=open_, prefs_set=set_, prefs_do=do, start=start, adv_script=script, adv_typed=typed, adv_use=use)
