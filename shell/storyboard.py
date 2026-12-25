"""The Storyboard behind the Rust app (5.8, B3.3): each tab's open video, held as 5.7's
vidgen.board.Board, with its settings, undo steps, pictures and autosave.

Every command runs on one worker, in the order it came (``post``): typing, undo and Make video
can't overtake each other. Slow things (stills, searches, voices) have their own threads and
come back through the same worker. ``core`` is the engine module (send, run_heavy, render...).
"""
import itertools
import os
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor

core = None                      # set by engine.py: the module that owns the pipes and the heavy line
boards_ = {}                     # tab -> entry (see _entry)
_work = queue.Queue()
_save_lock = threading.Lock()    # project.json: read, change, write as one step
_pool = ThreadPoolExecutor(3, thread_name_prefix="still")
_side = ThreadPoolExecutor(2, thread_name_prefix="side")
_names = itertools.count(1)
learnt = {}                      # this run's picture time and backend (settings.json is never written)
SAVE_AFTER, LOOK_AFTER = 0.8, 1.2
TEXT_FIELDS = ("voice", "visual", "card")


# --- the one worker ------------------------------------------------------------------------------
def post(fn, *args):
    _work.put((fn, args))


def later(seconds, fn, *args):
    t = threading.Timer(seconds, post, (fn, *args))
    t.daemon = True
    t.start()
    return t


def _run():
    while True:
        fn, args = _work.get()
        try:
            if fn is None:
                return
            fn(*args)
        except Exception as exc:  # noqa: BLE001 - one bad command never stops the Storyboard
            import traceback
            traceback.print_exc()
            msg = args[0] if args and isinstance(args[0], dict) else {}
            if msg.get("tab") is not None:
                say(msg, f"That didn't work ({type(exc).__name__}: {exc})", "bad")
        finally:
            _work.task_done()


threading.Thread(target=_run, daemon=True, name="storyboard").start()


def finish(seconds=5.0):
    """The app is closing: what is still waiting runs, then every open video is saved."""
    post(_flush_all)
    done = threading.Event()
    post(done.set)
    done.wait(seconds)
    import thumbs
    thumbs.finish_beside()


def _flush_all():
    import prefs
    prefs.use_draft()
    prefs.flush()
    for entry in list(boards_.values()):
        flush(entry)
    import thumbs
    thumbs.flush_all()


# --- the project file ----------------------------------------------------------------------------
def update_project(pid, change, touch=True):
    """Read the project, let ``change(data)`` alter it, write it: nobody else's keys are lost."""
    from vidgen import projects

    with _save_lock:
        data = projects.load(pid)
        if data is None:
            return None
        change(data)
        return projects.save(pid, data, touch=touch)


def flush(entry):
    """Write the open video's script, settings and clip choices now, when something changed."""
    if entry.get("thumb"):
        import thumbs
        thumbs.flush(entry)
    if not entry["dirty"]:
        return
    entry["dirty"] = False
    script, own, pos = entry["board"].text(), dict(entry["own"]), dict(entry["pos"])

    def change(data):
        data["script"] = script
        data["settings"] = dict(data.get("settings") or {}, **own)
        data["clip_pos"] = pos
    update_project(entry["project"], change)


def _autosave(entry):
    entry["dirty"] = True
    if entry["save_timer"]:
        entry["save_timer"].cancel()
    entry["save_timer"] = later(SAVE_AFTER, flush, entry)


# --- what the app shows --------------------------------------------------------------------------
def say(msg, text, tone="", busy=False):
    """The line under "Say what to change". tone: "" quiet, "good", "bad"."""
    entry = here(msg)
    core.send(msg, type="board_say", text=text, tone=tone, busy=busy or bool(entry and entry.get("revising")))


def persona(st):
    from vidgen import voices

    return voices.at_speed(voices.persona(st.get("voice") or voices.DEFAULT_ID),
                           st.get("voice_speed") or voices.DEFAULT_SPEED)


def _hero(st):
    return " ".join((st.get("ai_hero") or "").split())


def picture_key(entry, scene):
    from vidgen import imagegen

    st = entry["st"]
    return imagegen.picture_key(scene.ai_prompt, st.get("ai_images_look"), st.get("aspect", "9:16"),
                                _hero(st), st.get("ai_seed") or 0)


def picture_path(entry, scene):
    from vidgen import projects

    return projects.picture_file(projects.folder(entry["project"]), picture_key(entry, scene))


def still_key(entry, scene):
    """What a scene's still depends on: the same key = the same still, wherever the scene is."""
    st = entry["st"]
    style = st.get("style") or "Normal"
    if scene.is_local:
        return f"local|{scene.local_path}|{style}"
    if scene.is_ai:
        return f"ai|{picture_key(entry, scene)}|{style}"
    return f"stock|{scene.visual}|{entry['pos'].get(scene.visual, 0)}|{st.get('aspect')}|{style}"


def rows(entry):
    from vidgen import board as boards, pacing

    b, st = entry["board"], entry["st"]
    who = persona(st)
    lengths = b.lengths(who, float(st.get("padding") or 0))
    out = []
    for i, scene in enumerate(b.scenes):
        key = still_key(entry, scene)
        path, note = entry["stills"].get(key) or (entry["typing"].get(i, ""), "")
        fixed = scene.duration is not None
        spoken = pacing.estimate_voice(scene.voice or "", who.rate, who.pause_scale, who.enhanced)
        out.append({"voice": scene.voice or "", "shown": b.shown(i), "kind": b.source(i), "card": scene.card or "",
                    "length": round(lengths[i], 1), "fixed": fixed,
                    "cut": fixed and spoken > scene.duration + 0.05,   # the line won't fit: shown on the strip
                    "key": key, "path": path, "note": note, "busy": entry["busy"].get(key, ""),
                    "changed": boards._identity(scene) in entry["marked"]})
    return out, lengths


def push(msg, entry, why, select=None, fill=True):
    """The whole board to the app. ``fill``: the chosen scene's boxes may be written again (only
    done there when nothing newer was typed: ``seq`` is the app's own number, sent back)."""
    from vidgen import board as boards, imagegen, projects

    scene_rows, lengths = rows(entry)
    b, st, data = entry["board"], entry["st"], entry["data"]
    core.send(msg, type="board", gen=entry["gen"], project=entry["project"], why=why, fill=fill,
              seq=msg.get("seq", 0), title=data.get("title") or projects.default_title(b.text()),
              tall=st.get("aspect", "9:16") == "9:16", length=round(sum(lengths)), scenes=scene_rows,
              chapters=[[a, z, t] for a, z, t in boards.chapters(b.scenes) if t is not None],
              undo=bool(entry["past"]), redo=bool(entry["future"]), ai=imagegen.installed(),
              made=bool([v for v in data.get("videos") or [] if os.path.isfile(v)]),
              **({} if select is None else {"select": select}))


def refresh(msg, entry, why, select=None, fill=True):
    """After any change: the rows, the stills that are missing, the settings page's numbers."""
    push(msg, entry, why, select, fill)
    load_stills(msg, entry)
    if why != "type":
        settings_out(msg, entry)


# --- opening -------------------------------------------------------------------------------------
def _entry(tab, pid, b, data, st, own):
    return {"tab": tab, "project": pid, "board": b, "gen": boards_.get(tab, {}).get("gen", 0) + 1,
            "st": st, "own": own, "data": data, "past": [], "future": [], "typed": None, "marked": set(),
            "stills": {}, "full": {}, "loading": set(), "busy": {}, "typing": {}, "clips": {},
            "pos": dict(data.get("clip_pos") or {}), "search": None, "search_for": None, "broken": "",
            "dirty": False, "save_timer": None, "look_timer": None, "thumb": None, "sample": 0,
            "search_lock": threading.Lock()}


def remembered(folder, scenes, st):
    """(hero, seed) of a 5.7 story that never saved them, or None. Each AI picture has the words and the
    seed it was drawn with inside; a hero read from there counts only when a scene's key then gives
    exactly that picture's file name, so nothing is guessed."""
    import re
    from PIL import Image
    from vidgen import imagegen, projects

    look, aspect = st.get("ai_images_look"), st.get("aspect", "9:16")
    prompts = {scene.ai_prompt for scene in scenes if scene.is_ai}

    def named(prompt, hero, seed):
        return os.path.basename(projects.picture_file(folder, imagegen.picture_key(prompt, look, aspect, hero, seed)))
    try:
        files = {n for n in os.listdir(os.path.join(folder, "pictures")) if n.endswith(".png")}
    except OSError:
        return None
    if not files or any(named(p, "", 0) in files for p in prompts):
        return None   # no pictures, or from before heroes and seeds: found as they are
    drawn = []
    for name in files:
        try:
            with Image.open(os.path.join(folder, "pictures", name)) as image:
                words, _, rest = str(image.info.get("parameters") or "").partition("\nSteps:")
        except OSError:
            continue
        seed = re.search(r"\bSeed: (\d+)", rest)
        if seed and int(seed[1]):
            drawn.append((words, int(seed[1])))
    tries = {("", seed) for _words, seed in drawn}
    for prompt in prompts:
        before, mark, after = " ".join(prompt.split()).partition(imagegen.HERO)
        if not mark:
            continue
        # up to the next {hero}, or the scene's end (its last dots and commas are left out)
        after = after.partition(imagegen.HERO)[0].rstrip(" ,.") or ", " + imagegen.LOOKS.get(look, "")   # then the look
        shape = re.compile(re.escape(before) + "(.+?)" + re.escape(after))
        first = f"{imagegen.LOOKS.get(look, '')}: " if look in imagegen.STORY_LOOKS else ""
        for words, seed in drawn:
            found = shape.match(words, len(first))
            if found:
                tries |= {(found[1] + end, seed) for end in ("", ".", ",")}
    score, hero, seed = max(((sum(named(p, h, n) in files for p in prompts), h, n) for h, n in tries), default=(0, "", 0))
    return (hero, seed) if score else None


def open_(msg):
    """Open a project in this tab's Storyboard: the scenes now, their pictures as they come."""
    import gui.base as base
    from vidgen import board as boards, projects
    from vidgen.script import ScriptError, looks_like_plain_text

    tab, pid = msg["tab"], msg.get("project") or ""
    old = boards_.get(tab)
    if old:
        flush(old)   # what is open now is kept first
    data = projects.load(pid)
    if data is None:
        core.send(msg, type="board_failed", project=pid, text="This video can't be found any more.")
        return
    own = {k: v for k, v in (data.get("settings") or {}).items() if v is not None}
    # As 5.7 reopens a project: its own hero and seed (none: 0, the pictures from before 5.5)
    own.update(ai_hero=own.get("ai_hero") or "", ai_seed=own.get("ai_seed") or 0)
    st = dict(base.load_settings(), **own)
    try:
        b = boards.Board.from_text(data["script"])
    except ScriptError as exc:
        core.send(msg, type="board_failed", project=pid, script=data["script"], mistake=True,
                  plain=looks_like_plain_text(data["script"]), text=str(exc))
        return
    if not own["ai_seed"]:
        try:
            found = remembered(projects.folder(pid), b.scenes, st)
        except Exception as exc:  # noqa: BLE001 - the video opens anyway
            print("old pictures:", repr(exc))
            found = None
        if found:   # kept with the next change, or when the video is made
            for place in (own, st):
                place.update(ai_hero=found[0], ai_seed=found[1])
    entry = boards_[tab] = _entry(tab, pid, b, data, st, own)
    refresh(msg, entry, "open", select=0)


def close(msg):
    """The tab was closed: saved and let go."""
    entry = boards_.pop(msg["tab"], None)
    if entry:
        flush(entry)
    import draftpage
    import myvoicepage
    import photo
    import promos
    import results
    import thumbs
    import tippage
    import tutorials
    import whatifs
    thumbs.close_desk(msg["tab"])
    for feature in (photo, promos, whatifs, tutorials, draftpage, results, myvoicepage, tippage):
        feature.close(msg)


def here(msg):
    return boards_.get(msg.get("tab"))


# --- changes to the script -----------------------------------------------------------------------
def _step(entry, before, key=None):
    """One undo step. Typing in one box is one step (``key``), as long as nothing came between."""
    import gui.base as base

    if key is None or key != entry["typed"]:
        entry["past"] = (entry["past"] + [before])[-base.UNDO_STEPS:]
    entry["typed"] = key
    entry["future"] = []
    _autosave(entry)


def edit(msg):
    """A box is being typed in: {index, field, value}. Kept at once; its picture waits for a pause."""
    entry = here(msg)
    index, field = int(msg.get("index", -1)), msg.get("field")
    if not entry or field not in TEXT_FIELDS or not 0 <= index < len(entry["board"]):
        return
    b = entry["board"]
    before, old_key = b.text(), still_key(entry, b.scenes[index])
    b.set(index, field, msg.get("value") or "")
    if b.text() == before:
        return
    _step(entry, before, (index, field))
    if field == "visual":   # the old picture stays until the typing pauses, then the new one is looked for
        shown = entry["stills"].get(old_key)
        if shown and shown[0]:
            entry["typing"][index] = shown[0]
        if entry["look_timer"]:
            entry["look_timer"].cancel()
        entry["look_timer"] = later(LOOK_AFTER, _typing_done, msg, entry)
    push(msg, entry, "type", fill=False)


def _typing_done(msg, entry):
    if here(msg) is not entry:
        return
    if entry["look_timer"]:
        entry["look_timer"].cancel()
        entry["look_timer"] = None
    entry["typing"].clear()
    load_stills(msg, entry)
    push(msg, entry, "type", fill=False)


def commit(msg):
    """The box was left, or Enter was pressed: its cleaned text comes back (an empty line can't stay)."""
    entry = here(msg)
    if not entry:
        return
    entry["typed"] = None
    _keep_photos(entry)
    _typing_done(msg, entry)
    push(msg, entry, "commit")


def _keep_photos(entry):
    """The user's own photos named in the script are copied into the project, as 5.7 does on saving."""
    from vidgen import board as boards, projects

    if not any(s.is_local for s in entry["board"].scenes):
        return
    text = entry["board"].text()
    kept = projects.keep_photos(projects.folder(entry["project"]), text)
    if kept != text:
        entry["board"] = boards.Board.from_text(kept)
        _autosave(entry)


def do(msg):
    """The ⋯ menu and the strip: {what, index[, seconds]}. One undo step each."""
    from vidgen import board as boards

    entry = here(msg)
    index, what = int(msg.get("index", -1)), msg.get("what")
    if not entry or not 0 <= index < len(entry["board"]):
        return
    b, before = entry["board"], entry["board"].text()
    select = index
    if what in ("up", "down"):
        select = b.move(index, -1 if what == "up" else 1)
    elif what == "add":
        select = b.insert(index)
    elif what == "delete":
        if not b.delete(index):
            say(msg, "A video needs at least one scene.")
            return
        select = min(index, len(b) - 1)
    elif what in (boards.AI, boards.STOCK):
        b.set_source(index, what)
    elif what == "length":
        b.set_length(index, msg.get("seconds"))
    elif what == "another":
        _another(msg, entry, index)
        return
    if b.text() == before:
        return
    entry["typing"].clear()
    if what not in ("length",):
        entry["marked"] = set()
    _step(entry, before)
    refresh(msg, entry, "do", select)


def undo(msg):
    """Back one change, or forward again ({redo: true})."""
    from vidgen import board as boards

    entry = here(msg)
    if not entry:
        return
    steps, other = (entry["future"], entry["past"]) if msg.get("redo") else (entry["past"], entry["future"])
    if not steps:
        return
    other.append(entry["board"].text())
    text = steps.pop()
    old = entry["board"].scenes
    entry["board"] = boards.Board.from_text(text)
    entry["marked"], entry["typed"] = set(), None
    entry["typing"].clear()
    _autosave(entry)
    # the scene the step changed is the one to look at
    new = entry["board"].scenes
    at = next((i for i, (a, z) in enumerate(zip(old, new)) if a != z), min(len(old), len(new)) - 1)
    refresh(msg, entry, "undo", max(at, 0))


def _another(msg, entry, index):
    """The next stock clip found for this scene's words."""
    scene = entry["board"].scenes[index]
    found = entry["clips"].get(scene.visual) or []
    if len(found) < 2:
        say(msg, "No other clip was found for these words. Try other words under Shows.")
        return
    entry["pos"][scene.visual] = (entry["pos"].get(scene.visual, 0) + 1) % len(found)
    _autosave(entry)
    refresh(msg, entry, "do", index)


# --- the script as text: a mistake to fix, or a script the user already has -------------------------
def script_out(msg):
    entry = here(msg)
    core.send(msg, type="board_script", text=entry["board"].text() if entry else "")


def script_in(msg):
    """The script text from the script page: {text, project}. A good one opens (or changes) the video."""
    from vidgen import board as boards, projects
    from vidgen.script import ScriptError, looks_like_plain_text
    import gui.base as base

    text, pid = (msg.get("text") or "").strip(), msg.get("project") or ""
    if not text:
        core.send(msg, type="board_mistake", text="Paste a script first.", plain=False)
        return
    try:
        b = boards.Board.from_text(text)
    except ScriptError as exc:
        core.send(msg, type="board_mistake", text=str(exc), plain=looks_like_plain_text(text))
        return
    entry = here(msg)
    if entry and entry["project"] == pid:
        before = entry["board"].text()
        entry["board"] = b
        if b.text() != before:
            _step(entry, before)
        refresh(msg, entry, "do", 0)
        return
    if pid and update_project(pid, lambda data: data.update(script=b.text())):
        pass   # a saved video whose script had a mistake
    else:
        pid = projects.new_id()
        saved = base.load_settings()
        projects.save(pid, {"script": b.text(), "settings": {k: saved.get(k) for k in projects.KEYS}})
    open_(dict(msg, project=pid))


# --- the stills ------------------------------------------------------------------------------------
def _search(entry):
    """The footage search for this video's shape (made once), or None with the reason in "broken"."""
    from vidgen import footage
    from vidgen.formats import resolve_target
    import gui.base as base

    st = entry["st"]
    want = (st.get("aspect"), st.get("resolution"))
    with entry["search_lock"]:
        if entry["search_for"] == want:
            return entry["search"]
        entry["search"], entry["search_for"], entry["broken"] = None, want, ""
        if (st.get("api_key") or "").strip() or (st.get("pixabay_key") or "").strip():
            try:
                width, height, orientation, _rate = resolve_target(st.get("aspect", "9:16"), st.get("resolution", "1080p"))
                entry["search"] = footage.FootageSearch(
                    st.get("api_key") or "", st.get("pixabay_key") or "", width, height, orientation,
                    st.get("resolution", "1080p"), base.SEARCH_CACHE_DIR, lambda _m: None,
                    order=st.get("footage_order", "Both"))
            except Exception as exc:  # noqa: BLE001 - the scenes still get their notes
                entry["broken"] = f"Stock clip: couldn't search for clips ({type(exc).__name__})"
        return entry["search"]


def small(entry, path):
    """A smaller copy of a still for the app, under a name never used before (the app keeps
    pictures by name)."""
    from PIL import Image
    import gui.base as base

    os.makedirs(base.THUMB_DIR, exist_ok=True)
    out = os.path.join(base.THUMB_DIR, f"b{os.getpid()}_{next(_names)}.jpg")
    with Image.open(path) as image:
        image = image.convert("RGB")
        image.thumbnail((540, 540))
        image.save(out, quality=88)
    return out


def load_stills(msg, entry):
    """Look for every still that isn't known yet, three at a time."""
    if entry["look_timer"]:
        return   # typing in Shows: after the pause
    for i, scene in enumerate(entry["board"].scenes):
        key = still_key(entry, scene)
        if key in entry["stills"] or key in entry["loading"]:
            continue
        entry["loading"].add(key)
        _pool.submit(_one_still, msg, entry, i, scene, key)


def _one_still(msg, entry, index, scene, key):
    """Worker: one scene's still and what to say beside it (5.7's _board_load_one)."""
    from vidgen import drawn, footage, imagegen, preview, scenes
    import gui.base as base

    if boards_.get(entry["tab"]) is not entry:
        return   # another video was opened in this tab meanwhile
    st = entry["st"]
    path, note = None, ""
    try:
        if scene.is_local:
            where = os.path.dirname(os.path.abspath(st.get("output_path") or base.default_output_dir()))
            found, kind = footage.resolve_local(scene.local_path, where)
            note = "Your own file"
            if kind == "image":
                path = found
            else:
                w, h, _len = preview.probe(found)
                os.makedirs(base.THUMB_DIR, exist_ok=True)
                path = os.path.join(base.THUMB_DIR, f"local_{os.getpid()}_{entry['tab']}_{entry['gen']}_{index}.jpg")
                preview.poster(found, preview.fit((w, h), (960, 960)), at=0.5).save(path)
        elif scene.is_ai:
            kept = picture_path(entry, scene)
            path = kept if os.path.isfile(kept) else None
            note = "AI picture" if path else (
                "AI picture: made with the video, or press Make picture to see it now"
                if imagegen.installed() else "AI picture: download AI pictures in Settings to use it")
        else:
            search = _search(entry)
            if search is None:
                note = entry["broken"] or "Stock clip: add a free key in Settings > Footage keys to see it"
            else:
                query = scene.visual
                if query not in entry["clips"]:   # ranked as the render ranks them: the card shows the clip it uses
                    entry["clips"][query] = footage.rank(search.find(query, 6), query, scene.voice or "")
                found = entry["clips"][query]
                if found:
                    at = entry["pos"].get(query, 0) % len(found)
                    path = scenes.fetch_thumb(found[at], base.THUMB_DIR)
                    told = found[at].about if len(found[at].about) <= 48 else found[at].about[:48].rsplit(" ", 1)[0].rstrip(" ,") + "..."
                    note = f"Stock clip {at + 1} of {len(found)}" + (f": {told}" if told else "")
                else:
                    note = "No stock clip found for these words"
        full = path
        style = st.get("style")
        if path and style in drawn.STYLES and style != drawn.NORMAL:
            from PIL import Image

            with Image.open(path) as image:
                finished = drawn.prepare(image, preview.fit(image.size, (540, 540)), style)[0]
            os.makedirs(base.THUMB_DIR, exist_ok=True)
            path = os.path.join(base.THUMB_DIR, f"drawn_{os.getpid()}_{entry['tab']}_{entry['gen']}_{abs(hash(key))}.jpg")
            Image.fromarray(finished).save(path)
            note += f" · drawn as {style}"
        shown = small(entry, path) if path else ""
    except Exception as exc:  # noqa: BLE001 - a missing still is not worth an error
        note = note or f"Could not load a picture ({type(exc).__name__})"
        full, shown = None, ""
    post(_still_ready, msg, entry, key, shown, full, note)


def _still_ready(msg, entry, key, shown, full, note):
    entry["loading"].discard(key)
    if boards_.get(entry["tab"]) is not entry:
        return
    entry["stills"][key] = (shown, note)
    entry["full"][key] = full
    core.send(msg, type="still", gen=entry["gen"], key=key, path=shown, note=note, busy=entry["busy"].get(key, ""))
    _sample_soon(msg, entry)
    if entry["thumb"] and full:
        import thumbs
        thumbs.pictures_came(msg, entry)


def pictures(entry):
    """[(scene index, the full picture)] of the scenes that have one now."""
    out = []
    for i, scene in enumerate(entry["board"].scenes):
        full = entry["full"].get(still_key(entry, scene))
        if full and os.path.isfile(full):
            out.append((i, full))
    return out


# --- this video's settings ---------------------------------------------------------------------------
def _choices():
    """key -> the values the app may send (None: any text)."""
    from vidgen import captions, drawn, imagegen, pacing, voices

    return {"aspect": ("9:16", "16:9"), "target_length": tuple(pacing.TARGETS), "style": drawn.STYLES,
            "captions": (True, False), "caption_style": captions.STYLES, "caption_size": tuple(captions.SIZES),
            "caption_color": tuple(captions.COLORS), "caption_position": tuple(captions.POSITIONS),
            "voice": tuple(p.id for p in voices.CATALOG), "voice_speed": tuple(voices.SPEEDS),
            "ai_images_look": tuple(imagegen.LOOKS), "ai_images_speed": (imagegen.BEST, imagegen.BALANCED, imagegen.FAST),
            "ai_hero": None, "versions": (1, 2), "both_shapes": (True, False)}


def set_(msg):
    """One setting of this video: {key, value}. Kept in the project, never in settings.json."""
    from vidgen import imagegen

    entry = here(msg)
    key, value = msg.get("key"), msg.get("value")
    if not entry:
        return
    if key == "new_pictures":   # another seed: every AI picture is drawn again, still matching each other
        key, value = "ai_seed", imagegen.new_seed()
    else:
        allowed = _choices()
        if key not in allowed or (allowed[key] is not None and value not in allowed[key]):
            return
        if key == "ai_hero":
            value = " ".join(str(value or "").split())[:200]
    if entry["st"].get(key) == value and key in entry["own"]:
        return
    if key == "aspect" and entry["st"].get("aspect") != value:
        entry["pos"], entry["clips"] = {}, {}   # clip picks belong to the other shape's search
        if entry["thumb"]:
            import thumbs
            thumbs.flush(entry)
            entry["thumb"] = None               # made again for the new shape
    entry["st"][key] = entry["own"][key] = value
    _autosave(entry)
    if key == "ai_hero":   # typed letter by letter: the pictures are looked for after a pause
        if entry["look_timer"]:
            entry["look_timer"].cancel()
        entry["look_timer"] = later(LOOK_AFTER, _hero_done, msg, entry)
        return
    refresh(msg, entry, "settings", fill=False)


def _hero_done(msg, entry):
    if here(msg) is entry:
        entry["look_timer"] = None
        refresh(msg, entry, "settings", fill=False)


# How AI pictures are made on this PC (5.7's ai_backend_now, ai_slow, ai_speed_now, threads_pair)
def ai_backend(st):
    import gui.base as base

    return base.AI_DEVICES.get(st.get("ai_device"), "") or learnt.get("backend") or st.get("ai_images_backend") or ""


def ai_slow(st):
    from vidgen import imagegen
    import gui.base as base

    backend = ai_backend(st)
    if backend == imagegen.CPU or (backend != imagegen.GPU and st.get("ai_gpu") in ("integrated", "none")):
        return True
    return (learnt.get("fast") or st.get("ai_fast_seconds") or 0) > base.SLOW_FAST_SECONDS


def ai_speed(st):
    """The size and steps for a picture now: the processor never goes above Fast."""
    from vidgen import imagegen

    if ai_backend(st) == imagegen.CPU:
        return imagegen.FAST
    return st.get("ai_images_speed") or (imagegen.FAST if ai_slow(st) else imagegen.BALANCED)


def ai_threads(st):
    from vidgen import imagegen

    chosen = str(st.get("ai_threads") or "Auto")
    if chosen != "Auto":
        return int(chosen), 0
    try:
        threads, affinity = (int(part) for part in str(st.get("ai_threads_best") or "").split(":"))
        return threads, affinity
    except ValueError:
        return imagegen.auto_threads(imagegen.cpu_cores())


def note_time(seconds, speed):
    from vidgen import imagegen
    import gui.base as base

    import prefs

    now = seconds / imagegen.cost(speed)
    kept = learnt.get("fast") or base.load_settings().get("ai_fast_seconds")
    learnt["fast"] = round(min(now, kept * base.SLOW_RISE) if kept else now, 1)
    prefs.remember(ai_fast_seconds=learnt["fast"])


def note_backend(backend):
    """The graphics card couldn't make a picture and the processor did (or the other way round)."""
    import prefs
    import gui.base as base

    learnt["backend"] = backend
    if (base.load_settings().get("ai_images_backend") or "") != (backend or ""):
        prefs.remember(ai_images_backend=backend or "")


def how_made(st):
    """The render's AI picture settings for this PC."""
    return {"ai_images_speed": ai_speed(st), "ai_images_backend": ai_backend(st), "ai_threads": ai_threads(st)}


def estimate(entry):
    """(About how long the video is and what it waits for, whether that is a warning) as 5.7 says it."""
    from vidgen import imagegen, pacing

    st, scenes = entry["st"], entry["board"].scenes
    guess = pacing.estimate(scenes, persona(st), float(st.get("padding") or 0))
    text, warning = pacing.describe(guess, len(scenes), pacing.TARGETS.get(st.get("target_length")))
    left = sum(1 for s in scenes if s.is_ai and not os.path.isfile(picture_path(entry, s)))
    if left and imagegen.installed():
        fast = learnt.get("fast") or st.get("ai_fast_seconds") or (270.0 if ai_slow(st) else 8.0)
        wait = round(left * fast * imagegen.cost(ai_speed(st)) * (2 if str(st.get("versions")) == "2" else 1))
        text += (f" · {left} AI picture{'s' if left != 1 else ''} to make, about "
                 + (f"{wait} s" if wait < 90 else f"{round(wait / 60)} min") + " more")
        if ai_slow(st):
            text += " (this PC draws them on the processor, which is slow)"
            warning = True
    return text, warning


def settings_out(msg, entry):
    from vidgen import captions, drawn, imagegen, pacing, voices
    import gui.base as base

    st = entry["st"]
    text, warning = estimate(entry)
    looks = list(imagegen.LOOKS)
    look = st.get("ai_images_look")
    who = voices.persona(st.get("voice") or voices.DEFAULT_ID)
    labels = voices.labels()
    by_label = {p.label: p.id for p in voices.CATALOG}
    core.send(msg, type="board_settings", gen=entry["gen"], seq=msg.get("seq", 0),
              tall=st.get("aspect", "9:16") == "9:16",
              lengths=list(pacing.TARGETS), length=st.get("target_length") or pacing.DEFAULT_TARGET,
              styles=list(drawn.STYLES), style=st.get("style") or drawn.NORMAL,
              captions=bool(st.get("captions")),
              caption_styles=list(captions.STYLES), caption_style=st.get("caption_style"),
              caption_sizes=list(captions.SIZES), caption_size=st.get("caption_size"),
              caption_colors=[[name, c.fill] for name, c in captions.COLORS.items()], caption_color=st.get("caption_color"),
              caption_positions=list(captions.POSITIONS), caption_position=st.get("caption_position"),
              voices=[[by_label[v], v] for v in labels if v in by_label], voice=who.id, voice_label=who.label,
              speeds=list(voices.SPEEDS), speed=st.get("voice_speed") or voices.DEFAULT_SPEED,
              ai=imagegen.installed(),
              looks=[[name, base.asset_path(base.look_picture_name(name)) or ""] for name in looks], look=look,
              look_hint=base.AI_LOOK_HINTS.get(look, ""),
              qualities=[[k, v] for k, v in base.AI_SPEED_LABELS.items()], quality=ai_speed(st),
              hero=st.get("ai_hero") or "", versions=2 if str(st.get("versions")) == "2" else 1,
              both=bool(st.get("both_shapes")), estimate=text, warning=warning)
    _sample_soon(msg, entry)


def _sample_soon(msg, entry):
    """The picture beside the settings: the first scene with the captions as chosen. Newest wins."""
    entry["sample"] += 1
    later(0.12, _sample_now, msg, entry, entry["sample"])


def _sample_now(msg, entry, number):
    if number != entry["sample"] or here(msg) is not entry:
        return
    found = pictures(entry)
    voice = next((s.voice for s in entry["board"].scenes if s.voice), "")
    _side.submit(_sample, msg, entry, number, dict(entry["st"]), found[0][1] if found else None, voice)


def _sample(msg, entry, number, st, picture, voice):
    from PIL import Image, ImageOps
    from vidgen import captions

    tall = st.get("aspect", "9:16") == "9:16"
    size = (540, 960) if tall else (960, 540)
    try:
        if picture:
            with Image.open(picture) as opened:
                image = ImageOps.fit(opened.convert("RGB"), size)
        else:
            image = Image.new("RGB", size, "#2a2a2d")
        if st.get("captions"):
            options = captions.CaptionOptions.from_cfg(st)
            pixels = captions.font_pixels(*size, options)
            words = (voice or "This is how it looks").split()
            colour = captions.COLORS[options.color]
            if options.style == "One word":   # the first word that carries the line, big and in colour
                word = next((w for w in words if captions.key_word(w)), words[0])
                big = captions.key_word(word)
                strip = captions.render_state([word], 0 if big else None, size[0],
                                              round(pixels * captions.KEY_SCALE) if big else pixels, colour if big else None)
            else:
                shown = words[:3] if len(" ".join(words[:3])) <= captions.MAX_CHARS else words[:2]
                strip = captions.render_state(shown, min(1, len(shown) - 1), size[0], pixels,
                                              None if options.style == "Plain" else colour)
            image.paste(strip, (0, round(captions.POSITIONS[options.position] * size[1] - strip.height / 2)), strip)
        import gui.base as base

        os.makedirs(base.THUMB_DIR, exist_ok=True)
        out = os.path.join(base.THUMB_DIR, f"sample_{os.getpid()}_{entry['tab']}_{entry['gen']}_{number}.jpg")
        image.save(out, quality=90)
    except Exception as exc:  # noqa: BLE001 - only an example
        print("sample:", exc)
        return
    if number == entry["sample"]:
        core.send(msg, type="board_sample", gen=entry["gen"], path=out, tall=tall)


# --- one scene's AI picture (in the heavy line) --------------------------------------------------------
def picture(msg):
    """Make, or make again, the AI picture of scene {index}; the video will use this one."""
    from vidgen import imagegen

    entry, index = here(msg), int(msg.get("index", -1))
    if not entry or not 0 <= index < len(entry["board"]):
        return
    scene = entry["board"].scenes[index]
    if not scene.is_ai:
        return
    if not imagegen.installed():
        say(msg, "AI pictures aren't downloaded yet. Get them in Settings > AI pictures.", "bad")
        return
    key = still_key(entry, scene)
    if key in entry["busy"]:   # pressed again while it is made: stop it
        core.cancel(entry["busy_ids"][key])
        return
    keep = picture_path(entry, scene)
    entry.setdefault("busy_ids", {})[key] = msg["id"]
    entry["busy"][key] = "making the picture..." if not core._line else "waiting for its turn..."
    st = dict(entry["st"])
    job = {"prompt": scene.ai_prompt, "keep": keep, "st": st, "key": key, "again": os.path.isfile(keep)}
    push(msg, entry, "picture", fill=False)

    def run():
        result = {}
        core.run_heavy(msg, lambda m: _make_picture(m, entry, job, result), quiet=True)
        post(_picture_done, msg, entry, key, result)
    threading.Thread(target=run, daemon=True).start()


def _make_picture(msg, entry, job, result):
    from vidgen import imagegen
    import gui.base as base

    st, stop = job["st"], core._stops.setdefault(msg["id"], threading.Event())
    if msg["id"] in core._cancelled:
        stop.set()
    post(_picture_note, msg, entry, job["key"], "making the picture...")
    try:
        os.makedirs(base.PREVIEW_DIR, exist_ok=True)
        path = os.path.join(base.PREVIEW_DIR, f"board_{msg['tab']}_{msg['id']}_{int(time.time())}.png")
        speed = ai_speed(st)
        # The video's seed gives the same picture again: "make it again" takes another one.
        seed = imagegen.new_seed() if job["again"] else st.get("ai_seed") or None
        made = imagegen.make(job["prompt"], imagegen.size_for(st.get("aspect", "9:16")), path,
                             st.get("ai_images_look") or imagegen.DEFAULT_LOOK, backend=ai_backend(st),
                             log=lambda t: core.log(msg, t), speed=speed, threads=ai_threads(st), seed=seed,
                             hero=_hero(st), should_stop=stop.is_set)
        os.makedirs(os.path.dirname(job["keep"]), exist_ok=True)
        os.replace(path, job["keep"]) if os.path.splitdrive(path)[0] == os.path.splitdrive(job["keep"])[0] \
            else _copy_over(path, job["keep"])
        note_time(made.seconds, speed)
        if made.backend == imagegen.CPU:
            learnt["backend"] = imagegen.CPU
        result["seconds"] = made.seconds
    except imagegen.Stopped:
        result["stopped"] = True
    except Exception as exc:  # noqa: BLE001 - told on the scene
        result["error"] = str(exc)
    finally:
        core._stops.pop(msg["id"], None)


def _copy_over(path, dest):
    import shutil

    shutil.copyfile(path, dest + ".part")
    os.replace(dest + ".part", dest)
    os.remove(path)


def _picture_note(msg, entry, key, text):
    if key in entry["busy"]:
        entry["busy"][key] = text
        core.send(msg, type="still", gen=entry["gen"], key=key, busy=text)


def _picture_done(msg, entry, key, result):
    entry["busy"].pop(key, None)
    entry.get("busy_ids", {}).pop(key, None)
    if here(msg) is not entry:
        return   # kept in its project all the same
    if result.get("seconds"):
        entry["stills"].pop(key, None)
        scene = next((s for s in entry["board"].scenes if still_key(entry, s) == key), None)
        if scene is not None:
            entry["loading"].add(key)
            _pool.submit(_one_still, msg, entry, 0, scene, key)
        settings_out(msg, entry)
    else:
        shown, note = entry["stills"].get(key, ("", ""))
        if result.get("error"):
            note = result["error"][:140]
            say(msg, f"The picture couldn't be made: {result['error']}", "bad")
        core.send(msg, type="still", gen=entry["gen"], key=key, path=shown, note=note, busy="")


# --- hearing it ------------------------------------------------------------------------------------------
_voice_lock = threading.Lock()
_heard = 0


def play(path):
    import winsound

    winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)


def hear(msg):
    """Read scene {index} out, or a short sample of the voice (no index), as the video will."""
    global _heard
    import gui.base as base

    entry = here(msg)
    if not entry:
        return
    index = msg.get("index")
    text = base.PREVIEW_TEXT if index is None else entry["board"].scenes[int(index)].voice \
        if 0 <= int(index) < len(entry["board"]) else ""
    if not text:
        return
    _heard += 1
    core.send(msg, type="board_sound", state="making", index=-1 if index is None else index)
    threading.Thread(target=_hear, args=(msg, _heard, text, dict(entry["st"])), daemon=True).start()


def _hear(msg, number, text, st):
    import hashlib
    from vidgen import localvoice, mastering, voices
    from vidgen.voice import generate_voiceover
    import gui.base as base

    problem = ""
    try:
        with _voice_lock:
            if number != _heard:
                return   # something else was asked for meanwhile
            online = bool(st.get("voice_online"))
            if not online and not localvoice.installed():
                say(msg, f"Getting the voice, once ({localvoice.SIZE / 1e6:.0f} MB)...", busy=False)
                localvoice.download(lambda done, total: None)
                say(msg, "The voice is ready.", "good")
            who, speed = voices.persona(st.get("voice")), st.get("voice_speed") or voices.DEFAULT_SPEED
            os.makedirs(base.PREVIEW_DIR, exist_ok=True)
            name = hashlib.sha1(f"{who.id}|{speed}|{online}|{text}".encode(), usedforsecurity=False).hexdigest()[:16]
            stem = os.path.join(base.PREVIEW_DIR, f"line_{name}")
            playable = stem + ".play.wav"
            if not os.path.exists(playable):
                made = generate_voiceover(text, stem + ".mp3", lambda _line: None, who.id, online, speed)
                partial = stem + ".tmp.wav"
                mastering.run_ffmpeg(["-y", "-i", made, "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", partial])
                os.replace(partial, playable)
        if number == _heard:
            play(playable)
    except Exception as exc:  # noqa: BLE001 - told under the scenes
        problem = f"Could not read it out: {exc}"
        core.log(msg, "⚠️ " + problem)
        say(msg, problem, "bad")
    finally:
        if number == _heard:
            core.send(msg, type="board_sound", state="", index=-1)


# --- "Change it": the Smart writer rewrites the script from a comment ----------------------------------------
def revise(msg):
    from vidgen import writer

    entry, comment = here(msg), (msg.get("text") or "").strip()
    if not entry or entry.get("revising"):
        return
    if not comment:
        say(msg, "Say what to change first, for example: make it shorter.")
        return
    ok, why = writer.ready()
    if not ok:
        say(msg, f"Change it needs the Smart writer. {why}", "bad")
        return
    if any(not s.voice for s in entry["board"].scenes):
        say(msg, "Change it can't rewrite a script with silent scenes yet. Edit the scenes instead.", "bad")
        return
    before = list(entry["board"].scenes)
    shown = [(entry["board"].shown(i), s.voice) for i, s in enumerate(before)]
    entry["revising"] = msg["id"]
    say(msg, f"The Smart writer is changing the script: {comment}" if not core._line
        else "Waiting for its turn, then the Smart writer changes the script...", busy=True)
    st, source = dict(entry["st"]), entry["data"].get("source") or ""

    def work(m):
        stop = core._stops.setdefault(m["id"], threading.Event())
        if m["id"] in core._cancelled:
            stop.set()
        say(m, f"The Smart writer is changing the script: {comment}", busy=True)
        try:
            with writer.Session(stop.is_set, gpu=bool(st.get("writer_gpu"))) as session:
                result["answer"] = session.revise(shown, comment, source)
        except writer.Stopped:
            pass
        except Exception as exc:  # noqa: BLE001 - told under the box
            result["error"] = str(exc)
        finally:
            core._stops.pop(m["id"], None)
    result = {}

    def run():
        core.run_heavy(msg, work, quiet=True)
        post(_revised, msg, entry, before, result)
    threading.Thread(target=run, daemon=True).start()


def stop_revise(msg):
    entry = here(msg)
    if entry and entry.get("revising"):
        core.cancel(entry["revising"])


def _revised(msg, entry, before, result):
    from vidgen import board as boards, draft

    entry["revising"] = None
    if here(msg) is not entry:
        return
    if "error" in result:
        say(msg, result["error"], "bad")
        return
    if "answer" not in result:
        say(msg, "Stopped. Nothing was changed.")
        return
    if entry["board"].scenes != before:
        say(msg, "The script changed meanwhile, so the rewrite was not used.", "bad")
        return
    after = boards.apply_revision(before, result["answer"], draft.suggest_card if entry["st"].get("auto_cards") else None)
    marked = boards.changed(before, after)
    if after == before:
        say(msg, "Nothing was changed. Try saying it another way.")
        return
    text = entry["board"].text()
    entry["board"] = boards.Board(after)
    entry["marked"] = {boards._identity(after[i]) for i in marked}
    _step(entry, text)
    refresh(msg, entry, "revised", marked[0] if marked else 0)
    gone = len(before) - len(after)
    parts = [f"{len(marked)} scene{'s' if len(marked) != 1 else ''} changed"] if marked else []
    if gone:
        parts.append(f"{abs(gone)} {'removed' if gone > 0 else 'added'}")
    say(msg, (", ".join(parts) or "the order changed").capitalize()
        + ". Look them over, then press Make video. Undo brings the old script back.", "good")
    core.send(msg, type="board_say_clear")


# --- Make video ---------------------------------------------------------------------------------------------
def make(msg):
    """Take this video as it is now, whatever is opened or changed while it waits, and line it up."""
    entry = here(msg)
    if entry:
        _keep_photos(entry)
        flush(entry)
        msg = dict(msg, project=entry["project"], script=entry["board"].text(), snap=snapshot(entry))
    threading.Thread(target=_line_up, args=(msg,), daemon=True).start()


def _line_up(msg):
    """On a slow PC the wait is agreed to before the video takes its place in the line."""
    import asks

    stop = core._stops.setdefault(msg["id"], threading.Event())
    snap = msg.get("snap")
    if snap:
        try:
            ready = chosen(dict(snap, search=None), msg["project"], snap["st"].get("aspect", "9:16"))[1]
            quicker = asks.slow(msg, stop, snap["st"], snap["scenes"], ready)
        except Exception as exc:  # noqa: BLE001 - the question is a courtesy: the video is made without it
            print("slow question:", repr(exc))
            quicker = {}
        if quicker is None:
            core._stops.pop(msg["id"], None)
            core._cancelled.discard(msg["id"])
            core.send(msg, type="cancelled")
            return
        msg = dict(msg, quicker=quicker)
    core.run_heavy(msg, core.board_make)


def snapshot(entry):
    """What the render needs from the open Storyboard, copied."""
    from vidgen import projects

    st = dict(entry["st"])
    found = [i for i, _p in pictures(entry)]
    thumb = entry["data"].get("thumbnail") or {}
    return {"own": dict(entry["own"]), "st": st, "scenes": list(entry["board"].scenes), "pos": dict(entry["pos"]),
            "clips": dict(entry["clips"]), "search": entry["search"],
            "thumb_scene": thumb.get("scene") if thumb.get("scene") in found else (found[0] if found else None),
            "thumb_title": thumb.get("title") or projects.default_title(entry["board"].text(), 60)}


def chosen(snap, pid, aspect):
    """(clip_choices, ai_pictures) for the render in this shape: the clips picked with "Another
    clip" and the pictures the project already has, by scene (5.7's board_choices)."""
    from vidgen import footage, imagegen, projects

    st, clips, made = snap["st"], {}, {}
    folder = projects.folder(pid)
    for i, scene in enumerate(snap["scenes"]):
        if scene.is_ai:
            path = projects.picture_file(folder, imagegen.picture_key(
                scene.ai_prompt, st.get("ai_images_look"), aspect, _hero(st), st.get("ai_seed") or 0))
            if os.path.isfile(path):
                made[i] = path
        elif not scene.is_local and aspect == st.get("aspect", "9:16"):
            at, found = snap["pos"].get(scene.visual, 0), snap["clips"].get(scene.visual)
            if at and found is None and snap["search"] is not None:   # picked before; not looked up again yet
                try:
                    found = footage.rank(snap["search"].find(scene.visual, 6), scene.visual, scene.voice or "")
                except Exception:  # noqa: BLE001 - the render picks one itself
                    found = None
            if at and found:   # the first clip is what the search gives anyway
                at %= len(found)
                clips[i] = found[at:] + found[:at]
    return clips, made


# --- the panel for choosing a file (inside the window: never a Windows dialog) ---------------------------------
KINDS = {"pictures": (".png", ".jpg", ".jpeg", ".webp", ".bmp"), "scripts": (".txt", ".md"), "readme": (".md", ".markdown", ".txt", ".rst"),
         "music": (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"), "folder": (), "save": ()}   # the last two: folders only


def files(msg):
    """A folder's folders and files of one kind, newest first: {kind, path}."""
    from vidgen import paths

    home = os.path.expanduser("~")
    places = [[name, p] for name, p in (
        ("Downloads", os.path.join(home, "Downloads")),
        ("Pictures", paths.known_folder(39, "Pictures")), ("Desktop", paths.known_folder(paths.CSIDL_DESKTOP, "Desktop")),
        ("Documents", paths.known_folder(5, "Documents")), ("Videos", paths.known_folder(14, "Videos"))) if p and os.path.isdir(p)]
    kind = msg.get("kind") if msg.get("kind") in KINDS else "pictures"
    if kind == "music":
        import gui.base as base
        places = [[name, p] for name, p in (("Music", paths.known_folder(13, "Music")), ("App's Music folder", base.MUSIC_DIR))
                  if os.path.isdir(p)] + [p for p in places if p[0] in ("Downloads", "Desktop", "Documents")]
    path = msg.get("path")
    if path == "@pictures":   # where pictures are saved first; AVS_SAVE_DIR: tests never save among the real ones
        path = os.environ.get("AVS_SAVE_DIR") or paths.known_folder(39, "Pictures")
    path = path or (os.environ.get("AVS_SAVE_DIR") if kind == "save" else "") or (paths.known_folder(13, "Music") if kind == "music" else "") or (places[1][1] if kind == "pictures" and len(places) > 1 else places[0][1] if places else home)
    if kind in ("folder", "save") and not os.path.isdir(path):   # a folder that is gone: the nearest that is there
        path = paths.existing_dir(path, home)
    folders, found, problem = [], [], ""
    try:
        with os.scandir(path) as every:
            for item in every:
                if item.name.startswith((".", "$", "~")):
                    continue
                try:
                    if item.is_dir():
                        folders.append([item.name, item.path])
                    elif KINDS[kind] and item.name.lower().endswith(KINDS[kind]):
                        found.append((item.stat().st_mtime, item.name, item.path))
                except OSError:
                    continue
    except OSError:
        problem = "This folder can't be opened."
    folders.sort(key=lambda f: f[0].lower())
    found.sort(reverse=True)
    shown = found[:200]
    up = os.path.dirname(path.rstrip("\\/"))
    core.send(msg, type="files", kind=kind, path=path, up=up if up and up != path else "", places=places,
              folders=folders[:200], files=[[n, p] for _t, n, p in shown],
              note=problem or ("" if folders or found or kind in ("folder", "save") else "Nothing to choose in this folder.")
              or (f"The newest 200 of {len(found)}." if len(found) > 200 else ""))
    if kind == "pictures":
        for _t, _n, p in shown:
            _side.submit(_file_thumb, msg, p)


def _file_thumb(msg, path):
    import hashlib
    from PIL import Image, ImageOps
    import gui.base as base

    try:
        name = hashlib.sha1(f"{path}|{os.path.getmtime(path)}".encode(), usedforsecurity=False).hexdigest()[:16]
        out = os.path.join(base.THUMB_DIR, f"file_{name}.jpg")
        if not os.path.isfile(out):
            os.makedirs(base.THUMB_DIR, exist_ok=True)
            with Image.open(path) as image:
                image.draft("RGB", (480, 480))
                ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (240, 180)).save(out, quality=85)
        core.send(msg, type="file_thumb", path=path, thumb=out)
    except Exception:  # noqa: BLE001 - it keeps its icon
        pass


def read_script(msg):
    """A script file chosen in the panel: its text into the script page."""
    try:
        with open(msg.get("path") or "", encoding="utf-8-sig", errors="replace") as fh:
            text = fh.read(400_000)
    except OSError as exc:
        core.send(msg, type="board_mistake", text=f"The file couldn't be read ({exc.strerror}).", plain=False)
        return
    core.send(msg, type="board_script", text=text)


def folder(msg):
    """Show the made video in its folder (Windows' own)."""
    import subprocess

    entry = here(msg)
    made = [v for v in (entry["data"].get("videos") or []) if os.path.isfile(v)] if entry else []
    if made:
        subprocess.Popen(["explorer", f"/select,{os.path.normpath(made[0])}"])


def refresh_data(pid):
    """The render just added its video to the project: the open board knows it too."""
    from vidgen import projects

    for entry in boards_.values():
        if entry["project"] == pid:
            data = projects.load(pid)
            if data:
                entry["data"] = data
                push({"tab": entry["tab"]}, entry, "made", fill=False)
                load_stills({"tab": entry["tab"]}, entry)


COMMANDS = {"board_open": open_, "board_close": close, "board_edit": edit, "board_commit": commit, "board_do": do,
            "board_undo": undo, "board_set": set_, "board_picture": picture, "board_hear": hear, "board_revise": revise,
            "board_stop_revise": stop_revise, "board_make": make, "board_script": script_out, "board_script_in": script_in,
            "files": files, "read_script": read_script, "board_folder": folder}
