"""3D what-if and Explain a topic on the engine's side: the story each page of a tab has written, the places and
textures to choose from, and making the video (5.7's vidgen.explainer). The choices themselves live in the page."""
import copy
import hashlib
import io
import os
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import storyboard as sb

SHOWN = 40        # textures in the panel at once, as in 5.7
_tabs = {}        # (tab, "whatif" / "explain") -> {"story", "sets"}: what was written there
_closed = set()   # tabs that are gone: a story still being written for one is let go


def _page(msg):
    return "explain" if msg.get("page") == "explain" else "whatif"


def here(msg):
    return _tabs.get((msg.get("tab"), _page(msg)))


def parts(story):
    return getattr(story, "parts", None) or [story]


# --- the page --------------------------------------------------------------------------------------------------
def open_(msg):
    from gui.whatif_window import PERSONS

    _closed.discard(msg.get("tab"))
    sb.core.send(msg, type="whatif_people", people=[[name, who] for name, who in PERSONS.items()])


def rows(story):
    """The story as the page shows it: a title for each part of a long one, then its steps, each with what the
    whiteboard says and the facts behind it. ``tone``: "" from the facts, "dim" honest, "warn" to be checked."""
    from vidgen.explainer import board

    out = []
    for part in parts(story):
        if part is not story:
            out.append({"head": part.title or part.question})
        for n, step in enumerate(part.chain, 1):
            backed = bool(step.get("because"))
            doubt = backed and n <= len(part.doubts) and part.doubts[n - 1]
            honest = "facts" in step["text"].lower()   # it says so itself
            note = ("Check this: it is not clearly in the facts below." if doubt
                    else "" if backed or honest else "The facts don't say this.")
            line = step.get("board") or ""
            written = board.checked(line) if line else ""
            out.append({"n": n, "text": step["text"], "note": note, "tone": "warn" if doubt else "" if backed else "dim",
                        "board": f"Board: {written}" if written else f"Board: {line}  (not written: {board.why_not(line)})" if line else "",
                        "wrong": bool(line and not written),
                        "facts": "  ".join(f"[{i}] {part.facts[i - 1]}" for i in step["because"] if i <= len(part.facts)) if backed else ""})
    return out


def tell(msg, story):
    from gui.whatif_window import place_name, thin_note, writer_line
    from vidgen.explainer import whatif

    every = parts(story)
    long = len(every) > 1 or every[0] is not story
    places = list(dict.fromkeys(p.set for p in every))
    unsure, honest = sum(sum(p.doubts) for p in every), whatif.honest_steps(story)
    names = ", ".join(map(place_name, places))
    status = f"{len(every)} parts. Places: {names}. You can pick one place for the whole video in Options." if long else f"Place: {names}. You can change it in Options."
    warn = f"{unsure} step{'s' * (unsure > 1)} in yellow may go beyond the facts: check before making the video." if unsure else ""
    if honest >= 3:
        status += f" {honest} steps say the facts don't cover something, so the video may say that a lot: Options can have it said short."
    sources = ("Facts from Wikipedia and Wiktionary (CC BY-SA 4.0): " if "Wiktionary" in story.pages
               else "Facts from Wikipedia (CC BY-SA 4.0): ") + ", ".join(story.pages) if story.pages else ""
    line, amber = writer_line(story)
    sb.core.send(msg, type="whatif_story", page=_page(msg), question=story.question, rows=rows(story), status=status, warn=warn, sources=sources, thin=thin_note(story, _page(msg) == "explain"),
                 writer=line, writer_amber=amber, places=places, long=long)


# --- jobs ---------------------------------------------------------------------------------------------------------
def _job(msg, work, title):
    """``work(msg, stop)`` when its turn comes; how it went wrong is told in plain words."""
    from vidgen import writer
    from vidgen.explainer import ExplainerError
    from vidgen.promo import browser

    stop = sb.core._stops.setdefault(msg["id"], threading.Event())

    def run(m):
        try:
            if m["id"] in sb.core._cancelled:
                stop.set()
            work(m, stop)
        except (writer.Stopped, browser.Stopped):
            sb.core.send(m, type="cancelled")
        except (writer.WriterError, ExplainerError, browser.BrowserError, OSError, RuntimeError) as exc:
            sb.core.send(m, type="failed", title=title, text=str(exc))
        except Exception:  # noqa: BLE001 - told on the page
            traceback.print_exc()
            sb.core.send(m, type="failed", title=title, text="Something went wrong: " + traceback.format_exc().strip().splitlines()[-1])

    def line():
        try:
            sb.core.run_heavy(msg, run)
        finally:
            sb.core._stops.pop(msg["id"], None)
    threading.Thread(target=line, daemon=True).start()


def write(msg):
    """{page, text, long, place}: the facts, the steps from them, and each step checked against them."""
    from vidgen import writer
    import gui.base as base

    explain, question = _page(msg) == "explain", " ".join((msg.get("text") or "").split())
    ok, why = writer.ready()
    problem = ("Type a topic first." if explain else "Type a what-if first.") if not question else "" if ok else why
    if problem:
        sb.core.send(msg, type="failed", title="Can't write it yet", text=problem)
        return
    gpu, place, long = bool(base.load_settings().get("writer_gpu")), (msg.get("place") or "").lower() or None, bool(msg.get("long")) and not explain

    def work(m, stop):
        from vidgen.explainer import whatif

        def say(text):
            sb.core.send(m, type="stage", text=text)
        say("Looking up the facts and working out " + ("the steps..." if explain else "what would happen" + (" (a long video takes a few minutes)..." if long else "...")))
        sb.core.send(m, type="spinner", on=True)
        with writer.Session(stop.is_set, gpu=gpu) as session:
            story = (whatif.write_long(question, session, place, status=say) if long
                     else whatif.explain(question, session, place) if explain
                     else whatif.write(question, session, place))
        whatif.check(story, stop.is_set, say)
        if m.get("tab") in _closed:
            return
        _tabs[(m.get("tab"), _page(m))] = {"story": story, "sets": [p.set for p in parts(story)]}
        tell(m, story)
    _job(msg, work, "It couldn't be written")


def make(msg):
    """The written story as it is now, with the page's choices: {place, person, looks, shape, music, short}."""
    from gui.whatif_window import BROWSERS_HINT
    from vidgen import voices
    from vidgen.explainer import SIZE, WIDE, known_set
    from vidgen.promo import browser, sound
    import gui.base as base

    e, place = here(msg), (msg.get("place") or "").lower()
    problem = "Write it first." if e is None else BROWSERS_HINT if browser.find() is None else ""
    if problem:
        sb.core.send(msg, type="failed", title="Can't make it yet", text=problem)
        return
    story = copy.deepcopy(e["story"])   # what is changed on the page while it waits in line doesn't change this video
    for part, own in zip(parts(story), e["sets"]):
        part.set = place if known_set(place) else own
    st, music_dir = base.load_settings(), base.asset_path("music")
    picks = dict(voice_choice=voices.persona(st.get("voice")).id, size=WIDE if msg.get("shape") == 1 else SIZE,
                 music=sound.pick_music("cinematic", music_dir) if msg.get("music", True) and music_dir else None,   # the dramatic tracks
                 sfx_folder=base.asset_path("sfx"), short_honest=bool(msg.get("short")),
                 looks={p: v for p, v in (msg.get("looks") or {}).items() if v},
                 drawing=base.DRAWING_3D.get(st.get("drawing_3d"), "auto"), presenter=msg.get("person") or "")
    _job(msg, lambda m, stop: _make(m, story, picks, stop), "The video couldn't be made")


def file_name(story):
    return story.question.strip(" ?.") + (" (long)" if parts(story)[0] is not story else "")


def _make(msg, story, picks, stop):
    from gui.whatif_window import log_line
    from vidgen import explainer
    from vidgen.explainer import whatif

    send = sb.core.send
    send(msg, type="stage", text="Reading the lines out...")
    send(msg, type="spinner", on=True)
    out, began = sb.core.free_out(msg, file_name(story)), []

    def progress(done, total):
        if done % 15 and done != total:
            return
        began.append(time.monotonic())   # from the first frames: the voice and the downloads before it don't count
        left = (began[-1] - began[0]) / max(done - 15, 1) * (total - done) if len(began) > 1 else 0
        send(msg, type="stage", text="Adding the sound..." if done == total else f"Drawing frame {done} of {total}" + (f", about {left:.0f} s left" if left else ""))
        send(msg, type="progress", share=round(done / total, 4))
    whatif.make_video(story, out, should_stop=stop.is_set, progress=progress, **picks)
    drawn, credits_, path = explainer.last_drawn or "", "", os.path.splitext(out)[0] + ".credits.txt"
    if os.path.isfile(path):   # parts whose makers must be named
        with open(path, encoding="utf-8") as fh:
            credits_ = "\n".join(ln for ln in fh.read().splitlines()[1:] if ln.strip())
    sb.core.log(msg, f"🎬 3D video saved: {out}" + (f"  Drawn on: {drawn}" if drawn else ""))
    sb.core.log(msg, log_line(story))
    send(msg, type="whatif_made", page=_page(msg), credits=credits_, drawn=drawn)
    send(msg, type="done", title="", text="", paths=[out])


# --- the places ------------------------------------------------------------------------------------------------------
def _thumb_file(name, data, size):
    """A small picture for a tile, cut to ``size``; kept with the app's other small pictures."""
    from PIL import Image, ImageOps
    import gui.base as base

    os.makedirs(base.THUMB_DIR, exist_ok=True)
    out = os.path.join(base.THUMB_DIR, f"3d_{hashlib.sha1(name.encode()).hexdigest()[:16]}.jpg")
    if not os.path.isfile(out):
        with Image.open(data) as image:
            image = image.convert("RGBA")
            behind = Image.new("RGBA", image.size, (51, 51, 51, 255))   # a preview's see-through corners
            image = ImageOps.fit(Image.alpha_composite(behind, image).convert("RGB"), size, centering=(0.5, 0.35))
        half = f"{out}.{os.getpid()}.tmp"
        image.save(half, "JPEG", quality=90)
        os.replace(half, out)
    os.utime(out)   # used today: the cleaning of old ones leaves it
    return out


def places(msg):
    """Every place: the photo ones with a picture, the ones drawn by the app by name."""
    def work():
        from gui.whatif_window import place_name
        from vidgen.explainer import SETS
        from vidgen.explainer import places as lib

        shown = []
        for name, entry in lib.library().items():
            try:
                pic = _thumb_file("place " + name, lib.thumb(name), (150, 112))
            except OSError:
                pic = ""
            shown.append([name, place_name(name), pic, [name, *entry.get("words", [])]])
        shown.sort(key=lambda p: p[1])
        sb.core.send(msg, type="whatif_places", photo=shown, drawn=[[n, place_name(n)] for n in SETS],
                     credit=lib.CREDIT + ". A place is a few MB, downloaded once, when a video needs it.")
    threading.Thread(target=work, daemon=True).start()


# --- the textures ------------------------------------------------------------------------------------------------------
_pool = ThreadPoolExecutor(6, thread_name_prefix="thumbs")
_asked = {}   # tab -> the number of its newest search: pictures of an older one aren't fetched any more


def textures(msg):
    """{place, looks, surface, text}: what the place's surfaces show now, and the textures to choose from for one."""
    from gui.texture_picker import describe, place_name
    from vidgen.explainer import textures as lib

    place, looks, tab = msg.get("place") or "", msg.get("looks") or {}, msg.get("tab")
    names = lib.surfaces(place)
    surface = msg.get("surface") if msg.get("surface") in names else names[0] if names else ""
    now = {s: looks.get(place, {}).get(s, lib.AUTO.get(place, {}).get(s)) or "" for s in names}
    hits = lib.find(msg.get("text") or "", lib.KIND.get(surface, ""), SHOWN) if surface else []
    sb.core.send(msg, type="whatif_textures", place=place, surface=surface,
                 surfaces=[[s, place_name(s), describe(place, s, looks), now[s]] for s in names], hits=[[t["id"], t["name"]] for t in hits],
                 credit=lib.CREDIT + ". Previews come from polyhaven.com; a texture is downloaded when the video is made.")
    _asked[tab] = number = _asked.get(tab, 0) + 1
    wanted = list(dict.fromkeys([t for t in now.values() if t] + [t["id"] for t in hits]))

    def fetch(tid):
        if _asked.get(tab) != number:
            return
        try:
            data = lib.thumb(tid)
            if data:
                sb.core.send(msg, type="whatif_thumb", tid=tid, path=_thumb_file("texture " + tid, io.BytesIO(data), (128, 128)))
        except Exception:  # noqa: BLE001 - no picture: its name is enough
            pass
    for tid in wanted:
        _pool.submit(fetch, tid)


def close(msg):
    """The tab was closed: what was written there is let go."""
    _closed.add(msg.get("tab"))
    _asked.pop(msg.get("tab"), None)
    for page in ("whatif", "explain"):
        _tabs.pop((msg.get("tab"), page), None)


sb.COMMANDS.update(whatif_open=open_, whatif_write=write, whatif_make=make, whatif_places=places, whatif_textures=textures)
