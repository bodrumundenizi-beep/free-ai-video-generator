"""Promo video on the engine's side: each tab's pictures, logo and README, the Smart writer that fills in the
lines, and making it (5.7's vidgen.promo). The lines themselves live in the page and come with each command."""
import os
import re
import shutil
import tempfile
import threading
import time
import traceback

import storyboard as sb

MAX_SHOTS = 6          # shown in the video; twice as many can be on the page, to choose from
_tabs = {}             # tab -> its pictures and where they came from
BROWSERS = ("Promo videos are drawn by a web browser, offline: install Google Chrome or Brave (both free), "
            "then try again. Microsoft Edge works too.")


def _new():
    return {"items": [], "logo": "", "logo_small": "", "readme": "", "project": "", "palette": None, "busy": "",
            "stop": None, "note": "", "bad": False, "told": "", "told_bad": False}


def here(msg):
    return _tabs.setdefault(msg.get("tab"), _new())


def used(e):
    """The ticked pictures, at most six, in the order shown."""
    return [it["path"] for it in e["items"] if it["on"]][:MAX_SHOTS]


def tell(msg, e):
    from vidgen.promo import form

    if _tabs.get(msg.get("tab")) is not e:
        return   # the tab was closed meanwhile
    ticked = sum(it["on"] for it in e["items"])
    count = f"{min(ticked, MAX_SHOTS)} of {len(e['items'])} used" + (" (at most 6)" if ticked > MAX_SHOTS else "") if e["items"] else ""
    source = ""
    if e["project"]:
        source = e["project"] + ("" if form.find_readme(e["project"]) else "  (no README found)")
    elif e["readme"]:
        source = "The README from GitHub"
    sb.core.send(msg, type="promo", items=[[it["path"], it["small"], os.path.basename(it["path"]), it["on"]] for it in e["items"]],
                 logo=e["logo_small"], count=count, source=source, busy=e["busy"], note=e["note"], bad=e["bad"],
                 told=e["told"], told_bad=e["told_bad"])


def _small(path, size=(300, 188), whole=False):
    """The picture for its tile: cut to fill it, or (a logo) all of it, see-through where it is."""
    from PIL import Image, ImageOps
    import gui.base as base

    os.makedirs(base.THUMB_DIR, exist_ok=True)
    out = os.path.join(base.THUMB_DIR, f"promo_{os.getpid()}_{next(sb._names)}.png")
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert("RGBA")
        image = ImageOps.contain(image, size) if whole else ImageOps.fit(image, size, centering=(0.5, 0.0))
    image.save(out)
    return out


def _work():
    """A folder for pictures copied or fetched; those of earlier days go."""
    import gui.base as base

    root = os.path.join(base.CACHE_ROOT, "promo")
    os.makedirs(root, exist_ok=True)
    with os.scandir(root) as every:
        for item in every:
            if item.is_dir() and time.time() - item.stat().st_mtime > 2 * 86400:
                shutil.rmtree(item.path, ignore_errors=True)
    return tempfile.mkdtemp(prefix="pics-", dir=root)


def _add(e, paths):
    from vidgen import photos

    known = {os.path.normcase(it["path"]) for it in e["items"]}
    left_out = 0
    for path in map(os.path.normpath, paths):
        if os.path.normcase(path) in known or not photos.is_photo(path):
            continue
        if len(e["items"]) >= MAX_SHOTS * 2:
            left_out += 1
            continue
        try:
            small = _small(path)
        except Exception:  # noqa: BLE001 - not a picture after all
            continue
        e["items"].append({"path": path, "small": small, "on": len(used(e)) < MAX_SHOTS})
        known.add(os.path.normcase(path))
    e["palette"] = None   # the colours come from the pictures too
    return left_out


# --- the page's buttons -----------------------------------------------------------------------------------------
def open_(msg):
    from vidgen.promo import tones

    sb.core.send(msg, type="promo_tones", tones=[[t.name, t.label, t.about] for t in tones.TONES.values()])
    tell(msg, here(msg))


def play(msg):
    """A finished promo in the PC's own video player."""
    path = msg.get("path") or ""
    if path.lower().endswith(".mp4") and os.path.isfile(path):
        os.startfile(path)


def add(msg):
    """Screenshots chosen in the panel: {paths}."""
    e = here(msg)
    left_out = _add(e, msg.get("paths") or [])
    e["note"], e["bad"] = (f"At most {MAX_SHOTS * 2} pictures: {left_out} left out.", True) if left_out else ("", False)
    tell(msg, e)


def tick(msg):
    e = here(msg)
    for it in e["items"]:
        if it["path"] == msg.get("path"):
            it["on"] = bool(msg.get("on"))
    tell(msg, e)


def logo(msg):
    """{path}: the logo for the ending; "" takes it away."""
    e, path = here(msg), msg.get("path") or ""
    try:
        e["logo_small"] = _small(path, (300, 188), whole=True) if path else ""
        e["logo"] = path
        e["note"], e["bad"] = "", False
    except Exception:  # noqa: BLE001
        e["note"], e["bad"] = "That picture couldn't be opened.", True
    tell(msg, e)


def clear(msg):
    e = here(msg)
    e.update(items=[], logo="", logo_small="", palette=None, note="", bad=False)
    tell(msg, e)


def source(msg):
    """The project's folder or README file: {path}."""
    from vidgen.promo import pictures

    e, path = here(msg), msg.get("path") or ""
    if e["busy"] or not os.path.exists(path):
        return
    e["project"], e["readme"] = path, ""
    _find(msg, e, lambda: pictures.from_folder(path, _work()), "Looking for pictures in the project...")


def github(msg):
    from vidgen.promo import pictures
    import gui.base as base

    e, link = here(msg), (msg.get("link") or "").strip()
    if e["busy"]:
        return
    if not pictures.parse_github(link):
        e["note"], e["bad"] = "Paste a link like github.com/you/your-app.", True
        tell(msg, e)
        return
    e["project"] = ""
    _find(msg, e, lambda: pictures.from_github(link, _work(), cache=os.path.join(base.CACHE_ROOT, "github")),
          "Fetching the README and its pictures from GitHub...")


def _find(msg, e, job, text):
    from vidgen.promo import pictures

    e.update(busy="find", note=text, bad=False)
    tell(msg, e)

    def work():
        try:
            found = job()
        except Exception:  # noqa: BLE001 - told on the page
            found = pictures.Found(notes=["The pictures couldn't be read: " + traceback.format_exc().strip().splitlines()[-1]])
        sb.post(done, found)

    def done(found):
        e.update(busy="", note=" ".join(found.notes), bad=bool(found.notes))
        if found.readme:
            e["readme"] = found.readme
        if found.logo:
            try:
                e["logo"], e["logo_small"] = found.logo, _small(found.logo, whole=True)
            except Exception:  # noqa: BLE001 - no logo then
                e["logo"] = e["logo_small"] = ""
        _add(e, found.pictures)
        tell(msg, e)
    threading.Thread(target=work, daemon=True).start()


# --- the Smart writer fills in the lines --------------------------------------------------------------------------
def fill(msg):
    from vidgen import photos, writer
    from vidgen.promo import form
    import gui.base as base

    e = here(msg)
    if e["busy"]:
        return
    readme = form.read_readme(e["project"]) if e["project"] else e["readme"]
    shots = used(e)
    ok, why = writer.ready()
    problem = "Add screenshots or a README first." if not readme and not shots else "" if ok else why + " You can fill in the lines yourself."
    if problem:
        e["told"], e["told_bad"] = problem, True
        tell(msg, e)
        return
    gpu, stop, end = bool(base.load_settings().get("writer_gpu")), threading.Event(), {}
    e.update(busy="fill", stop=stop, told="Waiting for its turn: something else is being made now." if sb.core._line
             else "The Smart writer is reading it...", told_bad=False)
    sb.core._stops[msg["id"]] = stop
    e["job"] = msg["id"]
    tell(msg, e)

    def reading():
        e["told"] = "The Smart writer is reading it..."
        tell(msg, e)

    def work(_m):
        sb.post(reading)
        try:
            text = readme
            if not text:   # no README: what the screenshots show is the text to work from
                seen = photos.describe(shots, should_stop=stop.is_set, gpu=gpu, detail=True)
                text = "Screenshots of the app:\n" + "\n".join(f"- {s}" for s in seen if s)
            with writer.Session(stop.is_set, gpu=gpu) as session:
                filled, notes = form.fill(text, lambda system, user, schema: session._ask(system, [("user", user)], schema, 600, 0.3))
            end.update(filled=filled, notes=notes)
        except writer.Stopped:
            pass
        except (writer.WriterError, form.FormError) as exc:
            end["problem"] = str(exc)
        except Exception:  # noqa: BLE001 - told on the page
            end["problem"] = "The Smart writer hit a problem: " + traceback.format_exc().strip().splitlines()[-1]

    def done():
        sb.core._stops.pop(msg["id"], None)
        e.update(busy="", stop=None)
        f = end.get("filled")
        if f:
            e["told"] = "Filled in. " + " ".join(end["notes"]) if end["notes"] else "Filled in. Check every line."
            e["told_bad"] = bool(end["notes"])
            if _tabs.get(msg.get("tab")) is e:
                features = [[x.title, x.detail] for x in f.features[:3]]
                sb.core.send(msg, type="promo_filled", name=f.name, hook=f.hook, what=f.what, result=f.result,
                             features=features + [["", ""]] * (3 - len(features)))
        else:
            e["told"], e["told_bad"] = end.get("problem") or "Stopped.", "problem" in end
        tell(msg, e)

    def line():
        sb.core.run_heavy(msg, work, quiet=True)
        sb.post(done)
    threading.Thread(target=line, daemon=True).start()


def stop(msg):
    e = here(msg)
    if e["busy"] == "fill":
        e["told"], e["told_bad"] = "Stopping...", False
        tell(msg, e)
        sb.core.cancel(e["job"])


# --- making it ----------------------------------------------------------------------------------------------------
def make(msg):
    """The lines and choices as they are now, with this tab's pictures; made when its turn comes."""
    from vidgen import promo
    from vidgen.promo import browser, tones

    e, t = here(msg), lambda key: " ".join(str(msg.get(key) or "").split())
    problem = ""
    if e["busy"]:
        problem = "Wait until the pictures and the lines are there."
    elif not t("name") or not t("hook"):
        problem = "Fill in at least the name and the first line."
    elif browser.find() is None:
        problem = BROWSERS
    if problem:
        sb.core.send(msg, type="failed", title="Can't make it yet", text=problem)
        return
    features = [promo.Feature(" ".join(a.split()), " ".join(b.split())) for a, b in (msg.get("features") or [])[:3] if a.strip()]
    p = promo.Promo(name=t("name"), hook=t("hook"), what=t("what"), link=t("link"), features=features,
                    shots=[s for s in used(e) if os.path.isfile(s)], result=t("result"), claim=t("claim"),
                    tone=msg.get("tone") if msg.get("tone") in tones.TONES else tones.DEFAULT,
                    aspect=msg.get("aspect") if msg.get("aspect") in promo.SIZES else "16:9", seconds=float(msg.get("seconds") or 20))
    logo_, project, colours = e["logo"] if os.path.isfile(e["logo"]) else "", e["project"], e["palette"]
    stopped = sb.core._stops.setdefault(msg["id"], threading.Event())
    work = lambda m: _make(m, p, logo_, project, colours, stopped)  # noqa: E731
    threading.Thread(target=sb.core.run_heavy, args=(msg, work), daemon=True).start()


def out_path(msg, p):
    """"Name promo (Tone)" in Settings' folder, or the place chosen for it."""
    from vidgen.promo import tones

    return sb.core.free_out(msg, f"{re.sub(r'[<>:\"/|?*]+', '', p.name)[:60] or 'Promo'} promo ({tones.get(p.tone).label})")


def _make(msg, p, logo_, project, palette, stopped):
    from vidgen import mastering, promo, writer
    from vidgen.promo import form, sound
    import gui.base as base

    send = sb.core.send
    try:
        if msg["id"] in sb.core._cancelled:
            stopped.set()
        send(msg, type="stage", text="Checking the lines and laying out the scenes...")
        send(msg, type="spinner", on=True)
        if palette is None and project and os.path.isdir(project):
            palette = form.palette_from_folder(project)
        out, began = out_path(msg, p), time.monotonic()
        music_dir = base.asset_path("music")

        def progress(done, total):
            if done % 15 and done != total:
                return
            left = (time.monotonic() - began) / done * (total - done)
            send(msg, type="stage", text=f"Drawing frame {done} of {total}, about {left:.0f} s left" if done < total else "Adding the sound...")
            send(msg, type="progress", share=round(done / total, 4))
        scenes = promo.make(p, out, palette=palette, logo=logo_,
                            music=sound.pick_music(p.tone, music_dir) if msg.get("music", True) and music_dir else None,
                            sfx_folder=base.asset_path("sfx"), effects_volume=float(msg.get("effects", 1.0)),
                            volume=float(msg.get("volume", 1.0)), should_stop=stopped.is_set, progress=progress)
        poster, last = os.path.splitext(out)[0] + " poster.jpg", scenes[-1]
        try:   # the ending, settled, as a picture beside the video
            mastering.run_ffmpeg(["-y", "-ss", f"{last.start + last.duration * 0.8:.2f}", "-i", out,
                                  "-frames:v", "1", "-q:v", "2", poster])
        except RuntimeError:
            poster = ""
        words = f"{p.hook}\n\n{p.name}" + (f": {p.what}" if p.what else "") + (f"\n{p.link}" if p.link else "")
        sb.core.log(msg, f"🎬 Promo video saved: {out}")
        send(msg, type="promo_made", words=words, poster=poster)
        send(msg, type="done", title="", text="", paths=[out])
    except writer.Stopped:
        send(msg, type="cancelled")
    except (promo.PromoError, promo.BrowserError, OSError, RuntimeError) as exc:
        send(msg, type="failed", title="The promo couldn't be made", text=str(exc))
    finally:
        sb.core._stops.pop(msg["id"], None)


def close(msg):
    """The tab was closed: a fill stops, its pictures are let go."""
    e = _tabs.pop(msg.get("tab"), None)
    if e and e["busy"] == "fill":
        sb.core.cancel(e["job"])


sb.COMMANDS.update(promo_open=open_, promo_add=add, promo_tick=tick, promo_logo=logo, promo_clear=clear, promo_source=source,
                   promo_github=github, promo_fill=fill, promo_stop=stop, promo=make, play_file=play)
