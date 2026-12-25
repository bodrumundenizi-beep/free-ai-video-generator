"""The Image editor behind the Rust app (5.8): 5.7's tools (Change, Erase, Remove background), one photo per
tab. The app draws the brush line while the mouse moves; the painting itself is kept here, on the photo's
own pixels. A tool works on the picture that is shown: the photo, or a try picked under it."""
import os
import shutil
import threading
import time

import storyboard as sb

SIDE = 1400                       # the longest side of the picture the app shows
PAINT = (61, 220, 176)            # the painted part, seen through
CHANGE, ERASE, CUT = "Change", "Erase", "Remove background"
_eds = {}                         # tab -> what is open there
_gen = 0
_idle = None                      # lets the models go after a while


def _new(tab, path, about, size):
    from PIL import Image

    global _gen
    _gen += 1
    return {"tab": tab, "gen": _gen, "photo": path, "about": about, "items": [{"path": path, "cut": None, "small": ""}], "at": 0,
            "mask": Image.new("L", size, 0), "painted": False, "last": None, "busy": "", "stop": None, "text": "", "tone": "",
            "want": 0, "drawing": False, "base": None, "stroke": 0, "kept": True}


def here(msg):
    return _eds.get(msg.get("tab"))


def _files(kind):
    from vidgen import projects
    import gui.base as base

    os.makedirs(base.PREVIEW_DIR, exist_ok=True)
    return os.path.join(base.PREVIEW_DIR, f"{kind}_{projects.new_id()}.png")


# --- opening ---------------------------------------------------------------------------------------------
def open_(msg):
    """{path, about}: a photo from the PC, or a picture of one of the videos."""
    from PIL import Image, ImageOps

    path, old = os.path.normpath(msg.get("path") or ""), here(msg)
    if old and old["busy"]:
        return
    try:
        with Image.open(path) as image:
            size = ImageOps.exif_transpose(image).size
    except Exception:  # noqa: BLE001 - not a picture Pillow can read
        sb.core.send(msg, type="photo_failed", text="This picture can't be opened.")
        return
    e = _eds[msg["tab"]] = _new(msg["tab"], path, msg.get("about") or "", size)
    tell(msg, e)


def recent(msg):
    """The newest AI pictures of the videos, to start from."""
    import library

    library._thread(_recent, msg)


def _recent(msg):
    import hashlib
    from PIL import Image, ImageOps
    from vidgen import projects
    import gui.base as base

    found = []
    for project in projects.all_projects():
        folder = os.path.join(projects.folder(project["id"]), "pictures")
        try:
            with os.scandir(folder) as every:
                found += [(x.stat().st_mtime, x.path, project.get("title") or "Untitled video") for x in every
                          if x.name.lower().endswith(".png")]
        except OSError:
            continue
    out = []
    for at, path, title in sorted(found, reverse=True)[:14]:
        small = os.path.join(base.THUMB_DIR, "recent_" + hashlib.sha1(f"{path}|{at}".encode(), usedforsecurity=False).hexdigest()[:16] + ".jpg")
        try:
            if not os.path.isfile(small):
                os.makedirs(base.THUMB_DIR, exist_ok=True)
                with Image.open(path) as image:
                    ImageOps.fit(image.convert("RGB"), (300, 300), centering=(0.5, 0.35)).save(small, quality=88)
            out.append([path, small, title])
        except Exception:  # noqa: BLE001 - that one is left out
            continue
    sb.core.send(msg, type="photo_recent", found=out)


# --- what the app shows --------------------------------------------------------------------------------------
def tell(msg, e, picture=True):
    item = e["items"][e["at"]]
    w, h = _size(e)
    for it in e["items"]:
        if not it["small"]:
            it["small"] = _small(it["path"])
    sb.core.send(msg, type="photo", gen=e["gen"], name=os.path.basename(e["photo"]), tries=[it["small"] for it in e["items"]],
                 at=e["at"], shape=round(w / h, 4), painted=e["painted"], cut=item["cut"] is not None, busy=e["busy"],
                 again=e["last"] is not None, changed=len(e["items"]) > 1, kept=e["kept"], text=e["text"], tone=e["tone"])
    if picture:
        draw(msg, e)


def _size(e):
    return e["mask"].size


def _small(path):
    from PIL import Image, ImageOps
    import gui.base as base

    os.makedirs(base.THUMB_DIR, exist_ok=True)
    out = os.path.join(base.THUMB_DIR, f"try_{os.getpid()}_{next(sb._names)}.jpg")
    with Image.open(path) as image:
        image = _on_squares(ImageOps.exif_transpose(image), (240, 240), 6)
    image.save(out, quality=88)
    return out


def _squares(size, square):
    """The grey squares that show where a picture is see-through."""
    import numpy as np
    from PIL import Image

    ys, xs = np.indices((size[1], size[0]))
    return Image.fromarray(np.where((xs // square + ys // square) % 2, 205, 245).astype(np.uint8)).convert("RGB")


def _on_squares(image, box, square=12):
    from PIL import Image

    alpha = image.convert("RGBA").getchannel("A") if "A" in image.getbands() or "transparency" in image.info else None
    image = image.convert("RGB")
    image.thumbnail(box, Image.LANCZOS)
    if alpha is None:
        return image
    return Image.composite(image, _squares(image.size, square), alpha.resize(image.size, Image.BILINEAR))


def draw(msg, e):
    """The shown picture with its painting, on a thread, one at a time; the newest wins."""
    e["want"] += 1
    if not e["drawing"]:
        e["drawing"] = True
        item = e["items"][e["at"]]
        cut = item["cut"][1].copy() if item["cut"] else None
        mask = e["mask"].copy() if e["painted"] else None
        threading.Thread(target=_draw, args=(msg, e, item["path"], cut, mask, e["want"], e["stroke"]), daemon=True).start()


def _draw(msg, e, path, cut, mask, number, stroke):
    from PIL import Image, ImageOps
    import gui.base as base

    out = ""
    try:
        base_ = e["base"]
        if not base_ or base_[0] != path:   # read and shrunk once
            with Image.open(path) as image:
                image = ImageOps.exif_transpose(image)
                alpha = image.convert("RGBA").getchannel("A") if "A" in image.getbands() or "transparency" in image.info else None
                image = image.convert("RGB")
            image.thumbnail((SIDE, SIDE), Image.LANCZOS)
            base_ = e["base"] = (path, image, alpha.resize(image.size, Image.BILINEAR) if alpha else None)
        image, alpha = base_[1], cut.resize(base_[1].size, Image.BILINEAR) if cut is not None else base_[2]
        if alpha is not None:
            image = Image.composite(image, _squares(image.size, 12), alpha)
        if mask is not None:
            tint = Image.blend(image, Image.new("RGB", image.size, PAINT), 0.55)
            image = Image.composite(tint, image, mask.resize(image.size, Image.BILINEAR))
        os.makedirs(base.THUMB_DIR, exist_ok=True)
        out = os.path.join(base.THUMB_DIR, f"photo_{os.getpid()}_{next(sb._names)}.jpg")
        image.save(out, quality=93)
    except Exception as exc:  # noqa: BLE001 - the last picture stays
        print("image editor:", repr(exc))
        out = ""
    sb.post(_drawn, msg, e, out, number, stroke)


def _drawn(msg, e, out, number, stroke):
    e["drawing"] = False
    if here(msg) is not e:
        return
    if out:
        sb.core.send(msg, type="photo_pic", gen=e["gen"], path=out, stroke=stroke)
    if number != e["want"]:
        e["want"] -= 1
        draw(msg, e)


# --- the brush ------------------------------------------------------------------------------------------------
def stroke(msg):
    """One line of the brush: {points [[x, y]] and size (its width) as shares of the photo's width/height,
    out: rub out, fix: on a cut-out, bring a part back or remove more}. One click is a dot."""
    from PIL import ImageDraw

    e = here(msg)
    points = msg.get("points") or []
    if not e or not points:
        return
    e["stroke"] = msg.get("n", 0)
    item = e["items"][e["at"]]
    fix = bool(msg.get("fix")) and item["cut"] is not None
    if e["busy"] and fix:
        tell(msg, e)
        return
    target = item["cut"][1] if fix else e["mask"]
    w, h = target.size
    radius, fill = max(float(msg.get("size") or 0.05) * w / 2, 0.5), 0 if msg.get("out") else 255
    dots = [(x * w, y * h) for x, y in points]
    draw_ = ImageDraw.Draw(target)
    for a, b in zip(dots, dots[1:]):
        draw_.line((a, b), fill=fill, width=max(round(radius * 2), 1))
    for x, y in dots:
        draw_.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill)
    if fix:
        item["small"], e["kept"] = "", False
        _keep_cut(item)
    else:
        e["painted"] = e["mask"].getbbox() is not None
    tell(msg, e)


def _keep_cut(item):
    """The cut-out's file follows the brush: Save and Use take it as it is fixed."""
    colours, alpha = item["cut"]
    fixed = colours.copy()
    fixed.putalpha(alpha)
    fixed.save(item["path"], "PNG", compress_level=1)


def do(msg):
    """{what}: clear, all, pick (n), stop."""
    e, what = here(msg), msg.get("what")
    if not e:
        return
    if what == "stop":
        if e["busy"]:
            sb.core.cancel(e["busy"])
            if e["stop"]:
                e["stop"].set()
        return
    if what == "clear":
        _paint_all(e, 0)
    elif what == "all":
        _paint_all(e, 255)
    elif what == "pick" and 0 <= int(msg.get("n", -1)) < len(e["items"]):
        _pick(e, int(msg["n"]))
    tell(msg, e)


def _paint_all(e, value):
    e["mask"].paste(value, (0, 0, *e["mask"].size))
    e["painted"] = bool(value)


def _pick(e, n):
    """Show this one; the painting goes with it (a try can have another size than the photo)."""
    from PIL import Image, ImageOps

    e["at"] = n
    with Image.open(e["items"][n]["path"]) as image:
        size = ImageOps.exif_transpose(image).size
    if size != e["mask"].size:
        e["mask"] = e["mask"].resize(size, Image.NEAREST)


# --- the three tools (in the heavy line) ---------------------------------------------------------------------------
def _say(msg, e, text, tone=""):
    e["text"], e["tone"] = text, tone
    tell(msg, e, picture=False)


def run(msg):
    """{mode, words, amount, again}: the chosen tool's button, or Try again (the same picture, painting and
    words, another result)."""
    from vidgen import cutout, eraser, imagegen

    e = here(msg)
    if not e or e["busy"]:
        return
    if msg.get("again"):
        if not e["last"]:
            return
        job = dict(e["last"])
    else:
        job = {"mode": msg.get("mode"), "words": " ".join((msg.get("words") or "").split()), "amount": msg.get("amount"),
               "source": e["items"][e["at"]]["path"], "mask": e["mask"].copy()}
    mode = job["mode"]
    if mode in (CHANGE, ERASE) and not job["mask"].getbbox():
        _say(msg, e, "Paint the part to change first, or press Select all." if mode == CHANGE
             else "Paint over what to erase first, and its shadow.", "bad")
        return
    if mode == CHANGE:
        if not job["words"]:
            _say(msg, e, "Say what the painted part should become first.", "bad")
            return
        if not imagegen.installed():
            _say(msg, e, "Changing a photo uses AI pictures: download them in Settings > AI pictures first.", "bad")
            return
        if job["amount"] not in imagegen.AMOUNTS:
            job["amount"] = imagegen.SOME
        work = _change
    elif mode == ERASE:
        if not _there(msg, eraser, "eraser"):
            return
        work = _erase
    elif mode == CUT:
        if not _there(msg, cutout, "cutout"):
            return
        work = _cut
    else:
        return
    e["last"] = job
    _go(msg, e, lambda m, stop: work(m, e, job, stop))


def _go(msg, e, work):
    """Run ``work`` in the heavy line; the page is busy until it ends."""
    from vidgen import imagegen

    global _idle
    if _idle:
        _idle.cancel()
        _idle = None
    e["busy"], e["stop"] = msg["id"], threading.Event()
    if sb.core._line:
        _say(msg, e, "Waiting for its turn: something else is being made now.")
    stop = e["stop"]
    end = {}

    def job(m):
        sb.core._stops[m["id"]] = stop
        if m["id"] in sb.core._cancelled:
            stop.set()
        try:
            if stop.is_set():
                raise imagegen.Stopped()
            work(m, stop)
        except imagegen.Stopped:
            end.update(text=end.get("text") or "Stopped.", tone="")
        except Exception as exc:  # noqa: BLE001 - told under the picture
            end.update(text=str(exc) or type(exc).__name__, tone="bad")
        finally:
            sb.core._stops.pop(m["id"], None)

    def done():
        global _idle
        e["busy"], e["stop"] = "", None
        _idle = sb.later(120, _let_go)
        if here(msg) is e:
            if end:
                e["text"], e["tone"] = end["text"], end["tone"]
            tell(msg, e, picture=False)

    def line():
        sb.core.run_heavy(msg, job, quiet=True)
        sb.post(done)
    threading.Thread(target=line, daemon=True).start()


def _let_go():
    """The background remover and the eraser leave the memory when nobody needs them."""
    from vidgen import cutout, eraser

    if not any(e["busy"] for e in _eds.values()):
        cutout.release()
        eraser.release()


def _add(msg, e, path, text, tone="", cut=False):
    """A result: under the picture and shown. Dropped when another photo was opened meanwhile."""
    from PIL import Image

    loaded = None
    if cut:
        with Image.open(path) as image:
            image = image.convert("RGBA")
        loaded = (image.convert("RGB"), image.getchannel("A"))

    def show():
        if here(msg) is not e:
            return
        e["items"].append({"path": path, "cut": loaded, "small": ""})
        _pick(e, len(e["items"]) - 1)
        _paint_all(e, 0)   # the result is seen as it is; Try again keeps its own copy of the painting
        e["kept"], e["text"], e["tone"] = False, text, tone
        tell(msg, e)
    sb.post(show)


def _status(msg, e, text):
    sb.post(lambda: here(msg) is e and _say(msg, e, text))


def _plain(path):
    """The picture as Change and Erase read it. They know no see-through: a cut-out goes on white, or its
    removed background would come back."""
    from PIL import Image
    from vidgen import cutout

    with Image.open(path) as image:
        if "A" not in image.getbands() and "transparency" not in image.info:
            return path
        flat = cutout.flatten(image)
    out = _files("plain")
    flat.save(out)
    return out


def _change(m, e, job, stop):
    from vidgen import imagegen
    import gui.base as base

    whole = job["mask"].getextrema() == (255, 255)   # Select all: no part is kept as it was
    _status(m, e, ("Changing your photo. " if whole else "Changing only the painted part; the rest stays as it is. ")
            + "This takes about 20 seconds with a graphics card, a few minutes without one...")
    mask, st = None, base.load_settings()
    if not whole:
        mask = _files("area")
        job["mask"].save(mask)
    out = _files("redraw")
    made = imagegen.redraw(_plain(job["source"]), job["words"], out, job["amount"], mask=mask, should_stop=stop.is_set,
                           log=lambda x: sb.core.log(m, x), backend=sb.ai_backend(st), speed=sb.ai_speed(st), threads=sb.ai_threads(st))
    if made.backend == imagegen.CPU:
        sb.note_backend(imagegen.CPU)
    _add(m, e, out, f"Made in {made.seconds:.0f} s. Try again for another version, or pick one under the picture.")


def _erase(m, e, job, stop):
    """Erased by LaMa and shown at once; with AI pictures a touched-up version comes after it."""
    from vidgen import eraser, imagegen, photos
    import gui.base as base

    _status(m, e, "Erasing...")
    mask = _files("erase")
    job["mask"].save(mask)
    big = " This is a big part of the photo, so it may leave a smudge." if eraser.share(mask) >= eraser.BIG else ""
    touch, st = imagegen.installed(), base.load_settings()
    out, source = _files("erased"), _plain(job["source"])
    seconds, hole = eraser.erase(source, mask, out, stop.is_set)
    _add(m, e, out, f"Erased in {seconds:.0f} s." + (
        " Now making it look like a real photo (about 30 seconds). Stop keeps this one..." if touch
        else " AI pictures (Settings > AI pictures) can make it look more real.") + big)
    if not touch:
        return
    describe = None
    if photos.ready()[0]:
        describe = lambda path: photos.describe([path], stop.is_set, bool(st.get("writer_gpu")), detail=True)[0]  # noqa: E731
    real = _files("erased_real")
    made = eraser.touch_up(source, out, hole, real, describe, should_stop=stop.is_set, log=lambda x: sb.core.log(m, x),
                           backend=sb.ai_backend(st), speed=sb.ai_speed(st), threads=sb.ai_threads(st))
    if made.backend == imagegen.CPU:
        sb.note_backend(imagegen.CPU)
    _add(m, e, real, f"Touched up in {made.seconds:.0f} s. The plain erase is next to it, under the picture: pick whichever looks better."
         + (" Big parts may leave a smudge." if big else ""))


def _cut(m, e, job, stop):
    from PIL import Image
    from vidgen import cutout

    _status(m, e, "Removing the background. This takes about 10 seconds (the first time a little longer, and up to half a "
                  "minute on a slower PC)...")
    out = _files("cutout")
    seconds = cutout.cut_out(job["source"], out, stop.is_set)
    with Image.open(out) as image:
        clear = cutout.clear_subject(image.convert("RGBA").getchannel("A"))
    if clear:
        _add(m, e, out, f"Background removed in {seconds:.0f} s. To fix it, brush on the picture: Paint brings a part back, "
                        "Rub out removes more.", cut=True)
    else:
        _add(m, e, out, "No clear subject found. This works best on a person or thing in front.", "bad", cut=True)


# --- the two small models: downloaded when first needed -----------------------------------------------------------
def _module(name):
    from vidgen import cutout, eraser

    return {"cutout": cutout, "eraser": eraser}[name]


def _there(msg, module, name):
    if module.installed():
        return True
    sb.core.send(msg, type="ask", title="One-time download", yes="Download", danger=False, cmd="photo_download",
                 text=f"The {module.WEIGHTS.name} runs on your PC. It needs a one-time download of {module.WEIGHTS.size / 1e6:.0f} MB; "
                      "after that it works offline.", args={"module": name})
    return False


def download(msg):
    """{module}: asked and answered; the progress goes under the picture."""
    from vidgen import imagegen

    e = here(msg)
    if not e or e["busy"] or msg.get("module") not in ("cutout", "eraser"):
        return
    module = _module(msg["module"])
    name = module.WEIGHTS.name
    e["busy"], e["stop"] = msg["id"], threading.Event()
    stop, last = e["stop"], [0.0]
    _say(msg, e, f"Downloading the {name}...")

    def shown(done, total):
        if time.time() - last[0] > 0.3:
            last[0] = time.time()
            _status(msg, e, f"Downloading the {name}: {done / 1e6:.0f} of {total / 1e6:.0f} MB...")

    def work():
        text, tone = f"The {name} is ready. Press the button again.", "good"
        try:
            module.download(shown, stop.is_set)
        except imagegen.Stopped:
            text, tone = "Stopped. The download carries on next time.", ""
        except Exception as exc:  # noqa: BLE001 - shown under the picture
            text, tone = f"The {name} couldn't be downloaded: {exc or type(exc).__name__}", "bad"

        def show():
            e["busy"], e["stop"] = "", None
            if here(msg) is e:
                _say(msg, e, text, tone)
        sb.post(show)
    threading.Thread(target=work, daemon=True).start()


# --- keeping a result ------------------------------------------------------------------------------------------------
def save(msg):
    """The shown picture at {folder, name, jpg}."""
    import gallery

    e = here(msg)
    if not e or not e["at"]:
        return
    text, good = gallery.keep_as(e["items"][e["at"]]["path"], msg)
    e["kept"] = e["kept"] or good
    _say(msg, e, text, "good" if good else "bad")


def use(msg):
    """The shown picture for a new video (or, with {row}, in place of a photo Classic already has): a copy
    that stays; a cut-out goes on white (videos have no see-through)."""
    from PIL import Image
    from vidgen import cutout
    import gui.base as base

    e = here(msg)
    if not e or not e["at"]:
        return
    item = e["items"][e["at"]]
    keep = os.path.join(base.SETTINGS_DIR, "photos")
    out = os.path.join(keep, os.path.basename(item["path"]))
    try:
        os.makedirs(keep, exist_ok=True)
        if item["cut"]:
            with Image.open(item["path"]) as image:
                cutout.flatten(image).save(out)
        else:
            shutil.copyfile(item["path"], out)
    except OSError as exc:
        _say(msg, e, f"Couldn't keep the picture: {exc}", "bad")
        return
    e["kept"] = True
    tell(msg, e, picture=False)
    sb.core.send(msg, type="photo_used", path=out, about=e["about"], row=msg.get("row", -1), small=_small(out))


def added(msg):
    """Classic's Add photos: {path}; its small picture comes back."""
    from vidgen import photos

    path = os.path.normpath(msg.get("path") or "")
    if photos.is_photo(path) and os.path.isfile(path):
        try:
            sb.core.send(msg, type="photo_used", path=path, about="", row=-1, small=_small(path), stay=True)
        except Exception:  # noqa: BLE001 - not a picture
            pass


def close(msg):
    """The tab was closed, or its photo let go."""
    e = _eds.pop(msg.get("tab"), None)
    if e and e["busy"]:
        sb.core.cancel(e["busy"])
        if e["stop"]:
            e["stop"].set()
    if e and not _eds:
        _let_go()


sb.COMMANDS.update(photo_open=open_, photo_recent=recent, photo_stroke=stroke, photo_do=do, photo_run=run, photo_download=download,
                   photo_save=save, photo_use=use, photo_added=added, photo_close=close)
