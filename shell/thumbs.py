"""The Storyboard's Thumbnail tab: vidgen.thumbedit's layers, changed by the app's messages.

Runs on storyboard.py's worker. The app gets the state at once ("thumb": layers, the chosen
layer's box and numbers) and the picture after it ("thumb_pic", newest wins). It saves itself;
until the first real change nothing is saved, so the automatic thumbnail stays automatic.
"""
import copy
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import storyboard as sb

SCALE = {True: 0.6, False: 0.75}        # the preview's size (tall, wide)
NUMBERS = {"size": (12, 480), "outline": (0, 30), "tilt": (-180, 180), "glow": (0, 40), "width": (2, 40),
           "blur": (0, 30), "darken": (0, 80), "brightness": (-50, 50), "contrast": (-50, 50)}
COLOURS = ("color", "outline_color", "glow_color")
GLYPHS = {"background": "\ueb9f", "text": "\ue8d2", "image": "\ueb9f", "sticker": "\ue76e", "box": "\ue739",
          "circle": "\uea3a", "arrow": "\ue72a", "brush": "\ue70f"}
_stickers = []
_http = None
_beside = ThreadPoolExecutor(1, thread_name_prefix="beside")   # the made videos' own thumbnails, one at a time
_beside_jobs = []
_waiting = {}        # project -> what its video's thumbnail becomes; the newest wins


_desks = {}          # tab -> a free thumbnail (of no video) open on the Thumbnails page; its messages say desk: true
_desk_no = 0


def here(msg):
    """What this tab has open: a free thumbnail on the Thumbnails page, else its Storyboard."""
    return _desks.get(msg.get("tab")) if msg.get("desk") else sb.here(msg)


def _folder(entry):
    from vidgen import projects

    return entry["folder"] if entry.get("desk") else projects.folder(entry["project"])


def _pictures(entry):
    """[(small picture or None, the full one)] for the background strip: the scenes' pictures, then
    pictures cut from the made video."""
    if entry.get("desk"):
        return []
    out = [((entry["stills"].get(sb.still_key(entry, entry["board"].scenes[i])) or ("",))[0], p) for i, p in sb.pictures(entry)]
    return out + entry.get("frames", [])


def _find_frames(msg, entry):
    """The made video's pictures, once, on a thread (ffmpeg); as 5.7's Thumbnails page offers them."""
    from vidgen import thumbedit

    if "frames" in entry or entry.get("desk"):
        return
    entry["frames"] = []
    videos = [v for v in entry["data"].get("videos") or [] if os.path.isfile(v)]
    if not videos:
        return

    def work():
        found = [(sb.small(entry, p), p) for label, p in thumbedit.video_backgrounds(_folder(entry), videos) if label.startswith("Frame")]

        def show():
            entry["frames"] = found
            if found and entry["thumb"] and here(msg) is entry:
                pictures_came(msg, entry)
        sb.post(show)
    threading.Thread(target=work, daemon=True).start()


def _fresh(entry):
    """The thumbnail as it is now: the saved edit in this shape, else the automatic one."""
    from vidgen import projects, thumbedit, thumbnail

    tall = entry["st"].get("aspect", "9:16") == "9:16"
    size = thumbnail.PORTRAIT if tall else thumbnail.LANDSCAPE
    folder = _folder(entry)
    if thumbedit.edited(folder, tall):
        layers, edited = thumbedit.load(folder)[0], True
    else:
        found, kept = sb.pictures(entry), entry["data"].get("thumbnail") or {}
        picture = next((p for i, p in found if i == kept.get("scene")), "") or next((p for _s, p in _pictures(entry)), "")
        title = kept.get("title") or projects.default_title(entry["board"].text(), 60)
        layers, edited = thumbedit.automatic(picture, title, size), False
    return _state(layers, size, edited)


def _state(layers, size, edited):
    from vidgen import thumbedit

    return {"layers": layers, "size": size, "tall": size[1] > size[0], "history": thumbedit.History(layers), "edited": edited,
            "blank": False, "selected": min(1, len(layers) - 1), "dirty": False, "timer": None, "drag": None, "drags": 0,
            "want": 0, "drawing": False, "photos": [], "query": "", "busy": ""}


def _again(entry, force=False):
    """The automatic thumbnail from the scenes as they are now. What was searched for stays, and while
    its picture is being changed with words the thumbnail is left alone (the new picture lands in it)."""
    t = entry["thumb"]
    if t and not force and (t["busy"] or t["edited"] or t["dirty"]):
        return
    entry["thumb"] = _fresh(entry)
    if t:
        entry["thumb"].update(photos=t["photos"], query=t["query"])


def tell(msg, entry, focus=False):
    """The state to the app; the picture follows."""
    from vidgen import thumbedit

    t = entry["thumb"]
    W, H = t["size"]
    at = t["selected"] = max(0, min(t["selected"], len(t["layers"]) - 1))
    layer = t["layers"][at] if t["layers"] else {"kind": "background"}
    box = None
    if layer["kind"] != "background" and not layer.get("hidden"):
        l, top, r, b = thumbedit.box(layer, t["size"])
        box = [l / W, top / H, r / W, b / H]
    moving = t["drag"] is not None and t["drag"].get("mode") == "move"
    now = t["layers"][0].get("path", "") if t["layers"] and t["layers"][0]["kind"] == "background" else ""
    sb.core.send(msg, type="thumb", gen=entry["gen"], seq=msg.get("seq", 0), drag=msg.get("drag", 0), tall=t["tall"], selected=at,
                 layers=[{"at": i, "label": thumbedit.label(x), "glyph": GLYPHS.get(x.get("shape") or x["kind"], ""),
                          "hidden": bool(x.get("hidden"))} for i, x in reversed(list(enumerate(t["layers"])))],
                 layer={k: v for k, v in layer.items() if k not in ("points",)}, box=box,
                 snap=[moving and layer.get("x") == 0.5, moving and layer.get("y") == 0.5],
                 backgrounds=[[p, small, _same(p, now, entry)] for small, p in _pictures(entry)],
                 stickers=_sticker_pictures(), fonts=list(thumbedit.FONTS), undo=len(t["history"].past) > 1,
                 redo=bool(t["history"].future), edited=t["edited"], saved=not t["dirty"], busy=t["busy"], focus=focus)
    draw(msg, entry)


def _same(path, now, entry):
    """Whether the background in use is this scene's picture (a saved edit keeps its own copy)."""
    import hashlib

    if not now:
        return False
    if os.path.abspath(path) == os.path.abspath(now):
        return True
    return os.path.splitext(os.path.basename(now))[0] == hashlib.sha1(
        os.path.abspath(path).encode("utf-8"), usedforsecurity=False).hexdigest()[:10]


def draw(msg, entry):
    """Draw the preview on its own thread, one at a time; what changed meanwhile is drawn after it."""
    t = entry["thumb"]
    t["want"] += 1
    if not t["drawing"]:
        t["drawing"] = True
        threading.Thread(target=_draw, args=(msg, entry, t, copy.deepcopy(t["layers"]), t["want"]), daemon=True).start()


def _draw(msg, entry, t, layers, number):
    from vidgen import thumbedit
    import gui.base as base

    out = ""
    try:
        os.makedirs(base.THUMB_DIR, exist_ok=True)
        out = os.path.join(base.THUMB_DIR, f"thumb_{os.getpid()}_{next(sb._names)}.jpg")
        thumbedit.render(layers, t["size"], SCALE[t["tall"]]).save(out, quality=93)
    except Exception as exc:  # noqa: BLE001 - the last picture stays
        print("thumbnail:", repr(exc))
        out = ""
    sb.post(_drawn, msg, entry, t, out, number)


def _drawn(msg, entry, t, out, number):
    t["drawing"] = False
    if entry["thumb"] is not t:
        return
    if out:
        sb.core.send(msg, type="thumb_pic", gen=entry["gen"], path=out)
    if number != t["want"]:
        t["want"] -= 1
        draw(msg, entry)


def _sticker_pictures():
    from vidgen import thumbedit
    import gui.base as base

    if not _stickers or not os.path.isfile(_stickers[0]):
        _stickers.clear()
        os.makedirs(base.THUMB_DIR, exist_ok=True)
        for n, emoji in enumerate(thumbedit.STICKERS):
            path = os.path.join(base.THUMB_DIR, f"sticker_{os.getpid()}_{n}.png")
            image = thumbedit._emoji(emoji).copy()
            image.thumbnail((64, 64))
            image.save(path)
            _stickers.append(path)
    return _stickers


# --- opening, keeping, starting over ----------------------------------------------------------------
def open_(msg):
    entry = here(msg)
    if not entry:
        return
    if entry.get("desk"):
        tell(msg, entry)
        return
    _again(entry)
    _find_frames(msg, entry)
    tell(msg, entry)


def desk(msg):
    """A free thumbnail on the Thumbnails page: {folder: its name} or a new one {shape}. Nothing is
    kept of a new one before its first change."""
    from vidgen import projects, thumbedit, thumbnail
    import gui.base as base

    global _desk_no
    close_desk(msg["tab"])
    name = os.path.basename(msg.get("folder") or "")
    folder = os.path.join(base.FREE_THUMBS_DIR, name or projects.new_id())
    loaded = thumbedit.load(folder) if name else None
    if name and not loaded:
        sb.core.send(msg, type="thumb_gone", folder=name)
        return
    size = tuple(loaded[1]) if loaded else thumbnail.PORTRAIT if msg.get("shape") == "9:16" else thumbnail.LANDSCAPE
    layers = loaded[0] if loaded else thumbedit.blank(size)
    _desk_no -= 1
    entry = _desks[msg["tab"]] = {"tab": msg["tab"], "desk": True, "folder": folder, "gen": _desk_no, "st": base.load_settings(),
                                  "stills": {}, "thumb": _state(layers, size, bool(loaded))}
    sb.core.send(msg, type="thumb_desk", gen=_desk_no, folder=os.path.basename(folder), new=not loaded)
    tell(msg, entry)


def close_desk(tab):
    entry = _desks.pop(tab, None)
    if entry:
        if entry["thumb"]["busy"]:
            sb.core.cancel(entry["thumb"]["busy"])
        flush(entry)


def flush_all():
    """Every thumbnail that is being changed, a free one or a Storyboard's, is on the disk after this."""
    for entry in list(_desks.values()) + [e for e in sb.boards_.values() if e.get("thumb")]:
        flush(entry)


def pictures_came(msg, entry):
    """A scene's picture was found or made: the automatic thumbnail and the strip follow."""
    t = entry["thumb"]
    if t is None:
        return
    if t["blank"]:   # started over before any picture was there: the first one is its background
        first = next((p for _s, p in _pictures(entry)), "")
        if first and t["layers"] and t["layers"][0]["kind"] == "background" and not t["layers"][0].get("path"):
            set_background(entry, first)
        t["blank"] = not first
    _again(entry)
    _automatic_beside(entry)
    tell(msg, entry)


def _changed(entry, key=None):
    t = entry["thumb"]
    t["history"].record(t["layers"], key=key)
    _keep(entry)


def _keep(entry):
    t = entry["thumb"]
    t["dirty"] = t["edited"] = True
    if t["timer"]:
        t["timer"].cancel()
    t["timer"] = sb.later(1.0, _save_now, {"tab": entry["tab"], "desk": bool(entry.get("desk"))}, entry)


def _save_now(msg, entry):
    if entry["thumb"] and entry["thumb"]["dirty"]:
        flush(entry)
        if here(msg) is entry and entry["thumb"]:
            sb.core.send(msg, type="thumb_saved", gen=entry["gen"])


def flush(entry):
    t = entry["thumb"]
    if not t or not t["dirty"]:
        return
    from vidgen import thumbedit

    t["dirty"] = False
    if t["timer"]:
        t["timer"].cancel()
        t["timer"] = None
    picture = thumbedit.save(_folder(entry), t["layers"], t["size"])
    videos = [] if entry.get("desk") else [v for v in entry["data"].get("videos") or [] if os.path.isfile(v)]
    if videos:   # the thumbnail beside the made video follows, as from 5.7's Thumbnails page
        _beside_soon(entry["project"], (picture, None, videos, t["tall"]))


def _beside_soon(project, job):
    """One waiting job per video: a newer one takes its place."""
    first = project not in _waiting
    _waiting[project] = job
    if first:
        _beside_jobs[:] = [f for f in _beside_jobs if not f.done()] + [_beside.submit(_put_beside, project)]


def _put_beside(project):
    from vidgen import thumbedit
    import gui.base as base

    picture, layers, videos, tall = _waiting.pop(project)
    made = ""
    try:
        if layers:   # Reset to automatic: there is no edited picture to copy, so it is drawn here
            size = thumbnail_size(tall)
            os.makedirs(base.PREVIEW_DIR, exist_ok=True)
            picture = made = os.path.join(base.PREVIEW_DIR, f"automatic_{os.getpid()}_{next(sb._names)}.png")
            thumbedit.render(layers, size).save(made)
        thumbedit.replace_video_thumbnails(picture, videos, tall)
    except Exception as exc:  # noqa: BLE001 - the edit itself is saved
        print("thumbnail beside the video:", repr(exc))
    finally:
        if made and os.path.isfile(made):
            os.remove(made)


def thumbnail_size(tall):
    from vidgen import thumbnail

    return thumbnail.PORTRAIT if tall else thumbnail.LANDSCAPE


def finish_beside(seconds=4.0):
    """The app is closing: the made videos' own thumbnails are written first."""
    from concurrent.futures import wait

    wait(list(_beside_jobs), seconds)


def _automatic_beside(entry):
    """After Reset to automatic the made video's own thumbnail is the automatic one again, as soon as its
    picture is there."""
    import copy

    t = entry["thumb"]
    if not entry.get("reset_beside") or t["edited"] or not t["layers"] or not t["layers"][0].get("path"):
        return
    entry["reset_beside"] = False
    videos = [v for v in entry["data"].get("videos") or [] if os.path.isfile(v)]
    if videos:
        _beside_soon(entry["project"], ("", copy.deepcopy(t["layers"]), videos, t["tall"]))


def _added(entry, layer):
    t = entry["thumb"]
    t["layers"].append(layer)
    t["selected"] = len(t["layers"]) - 1
    _changed(entry)


def set_background(entry, path):
    t = entry["thumb"]
    if t["layers"] and t["layers"][0]["kind"] == "background":
        t["layers"][0] = dict(t["layers"][0], path=path, hidden=False)
    else:
        t["layers"].insert(0, {"kind": "background", "path": path, "hidden": False})
        t["selected"] += 1
    _changed(entry)


def do(msg):
    """{what, ...}: everything pressed on the tab except dragging."""
    from vidgen import thumbedit

    entry = here(msg)
    if not entry or not entry["thumb"]:
        return
    t, what = entry["thumb"], msg.get("what")
    layers, at, size, focus = t["layers"], t["selected"], t["size"], False
    layer = layers[at]
    if what == "text":
        _added(entry, thumbedit.new_text(y=0.3, size=int(size[0] * 0.08)))
        focus = True
    elif what == "sticker" and 0 <= int(msg.get("n", -1)) < len(thumbedit.STICKERS):
        _added(entry, thumbedit.new_sticker(thumbedit.STICKERS[int(msg["n"])], size))
    elif what == "shape":
        _shape(entry, msg)
    elif what == "brush":
        points = [(x * size[0], y * size[1]) for x, y in msg.get("points") or []]
        if len(points) > 1:
            _added(entry, thumbedit.brush(points, size, _line(size)))
    elif what == "select":
        t["selected"] = int(msg.get("at", 0))
    elif what == "hide" and 0 <= int(msg.get("at", -1)) < len(layers):
        layers[int(msg["at"])]["hidden"] = not layers[int(msg["at"])].get("hidden")
        _changed(entry)
    elif what in ("up", "down"):
        to = at + (1 if what == "up" else -1)
        if layer["kind"] != "background" and 1 <= to < len(layers):
            layers[at], layers[to] = layers[to], layers[at]
            t["selected"] = to
            _changed(entry)
    elif what == "delete" and layer["kind"] != "background":
        del layers[at]
        t["selected"] = max(at - 1, 0)
        _changed(entry)
    elif what == "background" and os.path.isfile(msg.get("path") or ""):
        set_background(entry, msg["path"])
    elif what == "picture" and os.path.isfile(msg.get("path") or ""):
        _added(entry, thumbedit.new_image(msg["path"], size))
    elif what == "to_background" and layer["kind"] == "image":
        del layers[at]
        t["selected"] = 0
        set_background(entry, layer["path"])
    elif what == "nudge" and layer["kind"] != "background":
        layer["x"] = min(max(layer["x"] + msg["dx"] / size[0], 0.0), 1.0)
        layer["y"] = min(max(layer["y"] + msg["dy"] / size[1], 0.0), 1.0)
        _changed(entry, ("nudge", at))
    elif what in ("undo", "redo"):
        back = t["history"].undo() if what == "undo" else t["history"].redo()
        if back is not None:
            t["layers"] = back
            _keep(entry)
    elif what == "set":
        _set(entry, layer, msg.get("key"), msg.get("value"))
    elif what == "blank" and not entry.get("desk"):   # Start over: one empty picture; Undo brings the old one back
        t["layers"] = thumbedit.blank(size)
        t["selected"] = 1   # its words, to type over
        first = next((p for _s, p in _pictures(entry)), "")
        t["blank"] = not first
        if first:
            t["layers"][0]["path"] = first
        _changed(entry)
    elif what == "reset" and not entry.get("desk"):
        if t["timer"]:
            t["timer"].cancel()
        if t["busy"]:
            sb.core.cancel(t["busy"])
        entry["reset_beside"] = t["edited"] or entry.get("reset_beside", False)
        thumbedit.remove(_folder(entry))
        _again(entry, force=True)
        _automatic_beside(entry)
        sb.core.send(msg, type="thumb_change", gen=entry["gen"], text="", tone="")
    tell(msg, entry, focus)


def _set(entry, layer, key, value):
    from vidgen import thumbedit

    if key in NUMBERS:
        low, high = NUMBERS[key]
        value = int(min(max(float(value), low), high))
    elif key in COLOURS:
        value = str(value).lower()
        if len(value) != 7 or value[0] != "#" or any(c not in "0123456789abcdef" for c in value[1:]):
            return
    elif key in ("shadow", "band"):
        value = bool(value)
    elif key == "font":
        if value not in thumbedit.FONTS:
            return
    elif key == "text":
        value = str(value)[:400]
    else:
        return
    if layer.get(key) != value:
        layer[key] = value
        _changed(entry, (key, entry["thumb"]["selected"]))


def _line(size):
    return max(int(min(size) * 0.02), 6)


def _shape(entry, msg):
    """A shape dragged on the picture, or a ready-made one where it was clicked (5.7's sizes)."""
    from vidgen import thumbedit

    size, tool = entry["thumb"]["size"], msg.get("tool")
    W, H = size
    ax, ay, bx, by = msg["x1"] * W, msg["y1"] * H, msg["x2"] * W, msg["y2"] * H
    if tool == "arrow":
        length = math.hypot(bx - ax, by - ay)
        if length < 20:
            ax, ay, length = bx - 0.2 * W, by + 0.1 * H, math.hypot(0.2 * W, 0.1 * H)
        _added(entry, thumbedit.new_shape("arrow", (ax + bx) / 2 / W, (ay + by) / 2 / H, length / W, 0.05,
                                          width=_line(size), tilt=thumbedit.turned(-math.degrees(math.atan2(by - ay, bx - ax)))))
    elif tool in ("circle", "box"):
        w, h = abs(bx - ax), abs(by - ay)
        if w < 20 or h < 20:
            ax, ay, w, h = bx - 0.12 * W, by - 0.12 * W, 0.24 * W, 0.24 * W
            bx, by = ax + w, ay + h
        _added(entry, thumbedit.new_shape(tool, (ax + bx) / 2 / W, (ay + by) / 2 / H, w / W, h / H, width=_line(size)))


# --- dragging: move, a corner, the round handle ---------------------------------------------------------
def press(msg):
    """{x, y (fractions), unit: full-size pixels in one screen pixel}: what is under the mouse?"""
    from vidgen import thumbedit

    entry = here(msg)
    if not entry or not entry["thumb"]:
        return
    t = entry["thumb"]
    W, H = t["size"]
    x, y, unit = msg["x"] * W, msg["y"] * H, float(msg.get("unit") or 1)
    layer, t["drag"] = t["layers"][t["selected"]], None
    t["drags"] += 1
    if layer["kind"] != "background" and not layer.get("hidden"):
        l, top, r, b = thumbedit.box(layer, t["size"])
        near, centre = 12 * unit, ((l + r) / 2, (top + b) / 2)
        spots = [("turn", (l + r) / 2, top - 28 * unit)] + [("size", px, py) for px in (l, r) for py in (top, b)]
        for mode, px, py in spots:
            if abs(x - px) <= near and abs(y - py) <= near:
                t["drag"] = {"mode": mode, "centre": centre, "from": (x, y), "layer": copy.deepcopy(layer)}
                return
    at = thumbedit.hit(t["layers"], t["size"], (x, y))
    t["selected"] = at if at is not None else 0
    if at is not None:
        layer = t["layers"][at]
        t["drag"] = {"mode": "move", "off": (x - layer["x"] * W, y - layer["y"] * H), "unit": unit}
    tell(msg, entry)


def drag(msg):
    from vidgen import thumbedit

    entry = here(msg)
    if not entry or not entry["thumb"]:
        return
    t = entry["thumb"]
    d, (W, H) = t["drag"], t["size"]
    if d and not msg.get("still"):
        layer, x, y = t["layers"][t["selected"]], msg["x"] * W, msg["y"] * H
        if d["mode"] == "move":
            near = 8 * d["unit"]
            layer["x"] = thumbedit.snapped(min(max((x - d["off"][0]) / W, 0.0), 1.0), W, near)
            layer["y"] = thumbedit.snapped(min(max((y - d["off"][1]) / H, 0.0), 1.0), H, near)
        else:
            cx, cy = d["centre"]
            if d["mode"] == "turn":
                start = math.atan2(d["from"][1] - cy, d["from"][0] - cx)
                layer["tilt"] = thumbedit.turned(d["layer"].get("tilt", 0) - math.degrees(math.atan2(y - cy, x - cx) - start))
            else:
                ratio = math.hypot(x - cx, y - cy) / (math.hypot(d["from"][0] - cx, d["from"][1] - cy) or 1)
                layer.update(thumbedit.resize(dict(d["layer"]), max(ratio, 0.05)))
        _changed(entry, ("drag", t["drags"]))
    if msg.get("end"):
        t["drag"] = None
    tell(msg, entry)


# --- photos from Pexels and Pixabay -----------------------------------------------------------------------
def _photos_say(msg, entry, note, busy=False, found=None):
    sb.core.send(msg, type="thumb_photos", gen=entry["gen"], note=note, busy=busy, **({} if found is None else {"found": found}))


def photos(msg):
    """Search {query}; the small pictures come together."""
    entry, query = here(msg), " ".join((msg.get("query") or "").split())
    if not entry or not entry["thumb"]:
        return
    st, t = entry["st"], entry["thumb"]
    if not query:
        _photos_say(msg, entry, "Type what the photo should show.")
        return
    if not ((st.get("api_key") or "").strip() or (st.get("pixabay_key") or "").strip()):
        _photos_say(msg, entry, "Add a Pexels or Pixabay key in Settings > Footage keys first. Both are free.")
        return
    t["query"] = query
    _photos_say(msg, entry, "Searching...", True)
    threading.Thread(target=_find_photos, args=(msg, entry, t, query, dict(st)), daemon=True).start()


def _connection():
    global _http
    if _http is None:   # one connection kept open for all the small pictures (much faster, as in 5.7)
        import requests

        _http = requests.Session()
        _http.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=8))
    return _http


def _find_photos(msg, entry, t, query, st):
    from PIL import Image, ImageOps
    from vidgen import footage, scenes
    import gui.base as base

    found, problem = [], ""
    try:
        search = footage.FootageSearch(st.get("api_key") or "", st.get("pixabay_key") or "", t["size"][0], t["size"][1],
                                       "portrait" if t["tall"] else "landscape", st.get("resolution", "1080p"),
                                       base.SEARCH_CACHE_DIR, lambda _m: None, session=_connection())
        every = search.photos(query)
        problem = "; ".join(f"{name}: {why}" for name, why in search.disabled.items())

        def one(candidate):
            try:
                path = scenes.fetch_thumb(candidate, base.THUMB_DIR, _connection())
                out = os.path.join(base.THUMB_DIR, f"photo_{os.getpid()}_{next(sb._names)}.jpg")
                with Image.open(path) as image:
                    ImageOps.fit(image.convert("RGB"), (184, 184)).save(out, quality=86)
                return candidate, out
            except Exception:  # noqa: BLE001 - that one is left out
                return None
        with ThreadPoolExecutor(8) as pool:
            found = [x for x in pool.map(one, every) if x]
    except Exception as exc:  # noqa: BLE001 - shown in the panel
        problem = f"The search didn't work ({type(exc).__name__}). Is the internet on?"

    def show():
        if entry["thumb"] is None or entry["thumb"]["query"] != query:
            return
        entry["thumb"]["photos"] = [c for c, _p in found]
        note = problem or ("" if found else f'Nothing found for "{query}". Try other words.')
        _photos_say(msg, entry, note, found=[p for _c, p in found])
    sb.post(show)


def photo(msg):
    """Get the big photo {n} into the project and put it on the thumbnail."""
    from vidgen import thumbedit

    entry, n = here(msg), int(msg.get("n", -1))
    if not entry or not entry["thumb"] or not 0 <= n < len(entry["thumb"]["photos"]):
        return
    candidate = entry["thumb"]["photos"][n]
    dest = os.path.join(_folder(entry), thumbedit.FILES, f"{candidate.provider}-{candidate.id}.jpg".lower())
    _photos_say(msg, entry, "Getting the photo...", True)

    def work():
        from vidgen import footage

        problem = ""
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if not os.path.isfile(dest):
                footage.download(candidate.url, dest, _connection())
        except Exception as exc:  # noqa: BLE001 - shown in the panel
            problem = f"Couldn't get the photo ({type(exc).__name__}). Try another."

        def show():
            _photos_say(msg, entry, problem)
            if not problem and entry["thumb"]:
                _added(entry, thumbedit.new_image(dest, entry["thumb"]["size"], candidate.credit()))
                tell(msg, entry)
        sb.post(show)
    threading.Thread(target=work, daemon=True).start()


# --- "Change it with words": the chosen picture drawn again (in the heavy line) -----------------------------
def change(msg):
    from vidgen import imagegen

    entry, words = here(msg), " ".join((msg.get("text") or "").split())
    if not entry or not entry["thumb"]:
        return
    t = entry["thumb"]
    if t["busy"]:
        sb.core.cancel(t["busy"])
        return
    layer = t["layers"][t["selected"]]
    path = layer.get("path") or ""

    def note(text, tone="bad"):
        sb.core.send(msg, type="thumb_change", gen=entry["gen"], text=text, tone=tone)
    if not words:
        note("Say what to change first, for example: make it night.")
        return
    if not os.path.isfile(path):
        note("There is no picture to change yet.")
        return
    if not imagegen.installed():
        note("This needs AI pictures. Get them in Settings > AI pictures.")
        return
    t["busy"] = msg["id"]
    note("Changing the picture..." if not sb.core._line else "Waiting for its turn, then the picture is changed...", "")
    tell(msg, entry)
    st, result = dict(entry["st"]), {}
    out = os.path.join(_folder(entry), "thumb_files", f"changed-{int(time.time() * 1000)}.png")

    def work(m):
        stop = sb.core._stops.setdefault(m["id"], threading.Event())
        if m["id"] in sb.core._cancelled:
            stop.set()
        try:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            imagegen.redraw(path, words, out, backend=sb.ai_backend(st), log=lambda x: sb.core.log(m, x), speed=sb.ai_speed(st),
                            threads=sb.ai_threads(st), should_stop=stop.is_set)
            result["path"] = out
        except imagegen.Stopped:
            pass
        except Exception as exc:  # noqa: BLE001 - told under the box
            result["error"] = str(exc)
        finally:
            sb.core._stops.pop(m["id"], None)

    def done():
        t["busy"] = ""
        if entry["thumb"] is not t or here(msg) is not entry:
            return
        if result.get("path"):
            at = next((i for i, x in enumerate(t["layers"]) if x.get("path") == path), None)
            if at is not None:   # Undo puts the old one back
                t["layers"][at]["path"] = result["path"]
                _changed(entry)
            note("Changed. Undo brings the old picture back.", "good")
        else:
            note(result.get("error") or "Stopped. Nothing was changed.", "bad" if result.get("error") else "")
        tell(msg, entry)

    def run():
        sb.core.run_heavy(msg, work, quiet=True)
        sb.post(done)
    threading.Thread(target=run, daemon=True).start()


sb.COMMANDS.update({"thumb_open": open_, "thumb_do": do, "thumb_press": press, "thumb_drag": drag, "thumb_photos": photos,
                    "thumb_photo": photo, "thumb_change": change, "thumb_desk": desk,
                    "thumb_desk_close": lambda msg: close_desk(msg["tab"])})
