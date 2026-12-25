"""The Python engine behind the Rust app (5.8, step B1b).

One JSON object per line. In: {"id", "tab", "cmd", ...}. Out: {"id", "tab", "type", ...}.
Every message carries the job id and the tab id. Heavy jobs run one at a time; the others wait
in line and are told their place. The engine quits when the app closes its input.
"""
import json
import os
import sys

FROZEN = bool(getattr(sys, "frozen", False))   # the built app: every module is inside it
if not FROZEN:
    sys.path.insert(0, os.environ.get("AVS_SRC") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
if "--promo-host" in sys.argv:   # the videos' WebView2 helper (vidgen.promo.webhost) is this same program: nothing else runs
    from vidgen.promo import webhost

    webhost.main(sys.argv)
    raise SystemExit(0)

import threading  # noqa: E402
import time  # noqa: E402

import storyboard  # noqa: E402

storyboard.core = sys.modules[__name__]
import thumbs  # noqa: E402,F401 - these three add their commands to storyboard.COMMANDS
import library  # noqa: E402,F401
import prefs  # noqa: E402,F401
import gallery  # noqa: E402,F401
import photo  # noqa: E402,F401
import story  # noqa: E402,F401
import asks  # noqa: E402
import draftpage  # noqa: E402,F401
import results  # noqa: E402
import firstrun  # noqa: E402
import myvoicepage  # noqa: E402
import tippage  # noqa: E402
import promos  # noqa: E402,F401
import whatifs  # noqa: E402,F401
import tutorials  # noqa: E402
from vidgen import igpu  # noqa: E402

IN = OUT = None   # the message pipes, set up in main()
_send_lock = threading.Lock()


def send(msg: dict, **more):
    which = {"n": msg["_n"]} if "_n" in msg else {}   # one video of "Several at once"
    line = json.dumps({"id": msg.get("id"), "tab": msg.get("tab"), **which, **more}, ensure_ascii=False)
    with _send_lock:
        OUT.write(line + "\n")
        OUT.flush()


# --- one heavy job at a time (render, AI pictures, writer, voices: one 8 GB card) ---------------
_line = []                       # the heavy jobs in order; the first one runs
_jobs = {}                       # id -> its message
_cancelled = set()
_heavy = threading.Condition()


def log(msg, text):
    """A line for the tab's Log, with the time it happened (kept for "Report a problem" too)."""
    firstrun.remember_line(text)
    send(msg, type="log", text=text, at=time.strftime("%H:%M:%S"))


def cancel(jid):
    """Stop a job: it leaves the line, or stops at its next check when it already runs."""
    with _heavy:
        _cancelled.add(jid)
        _heavy.notify_all()
    if jid in _stops:
        _stops[jid].set()


def _tell_places():
    for place, jid in enumerate(_line[1:], 2):   # the running job is 1st in line
        if not _jobs[jid].get("_quiet"):
            send(_jobs[jid], type="waiting", place=place)


def run_heavy(msg, work, quiet=False):
    """``quiet``: a small job inside a page (one picture, a rewrite) that tells its own story."""
    msg = dict(msg, _quiet=quiet)
    jid = msg["id"]
    with _heavy:
        _jobs[jid] = msg
        _line.append(jid)
        _tell_places()
        while _line[0] != jid and jid not in _cancelled:
            _heavy.wait()
    try:
        if jid in _cancelled:
            if not quiet:
                send(msg, type="cancelled")
            return
        if igpu.ON:   # the built-in graphics test version: no such graphics, no job; and how long each one takes
            igpu.need()
            igpu.note(f"job {msg.get('cmd')}", "started")
        began = time.time()
        try:
            work(msg)
        finally:
            if igpu.ON:
                igpu.note(f"job {msg.get('cmd')}", f"ended after {time.time() - began:.1f} s")
    except Exception as exc:     # a job's failure is reported to its tab, the engine keeps going
        if quiet:
            log(msg, f"⚠️ {exc}")
        else:
            send(msg, type="failed", text=str(exc))
    finally:
        with _heavy:
            _line.remove(jid)
            _jobs.pop(jid, None)
            _cancelled.discard(jid)
            _tell_places()
            _heavy.notify_all()


def test_job(msg):
    """A pretend heavy job: progress in steps, honours cancel."""
    steps = 20
    for i in range(1, steps + 1):
        if msg["id"] in _cancelled:
            send(msg, type="cancelled")
            return
        time.sleep(float(msg.get("seconds", 5)) / steps)
        send(msg, type="progress", share=i / steps, stage="Test job")
    send(msg, type="done")


# --- making a video: 5.7's own render, reported to the tab ---------------------------------------
def bridge(msg, on_finished=None, ends=None):
    """vidgen.render's UiBridge, its reports sent as messages to the job's tab. ``ends``: a list that
    takes how it ended instead of the tab (one of two shapes)."""
    from vidgen.render import UiBridge

    class Bridge(UiBridge):
        stage = ""

        def _post(self, kind, **p):
            if kind == "log":
                log(msg, p["msg"])
            elif kind == "status":
                self.stage = p["msg"]
                send(msg, type="stage", text=p["msg"])
            elif kind == "progress":
                send(msg, type="progress", share=round(float(p["value"]), 4), stage=self.stage)
            elif kind == "finished":
                if on_finished:
                    on_finished(p)
                if ends is not None:
                    ends.append(p)
                    return
                send(msg, type="done" if p["ok"] else "failed", title=p["title"], text=p["message"],
                     paths=p["paths"])
            elif kind == "cancelled":
                if ends is None:
                    send(msg, type="cancelled")
            elif kind == "ai_speed":     # remembered for this run's estimates
                storyboard.note_time(p["seconds"], p["speed"])
            elif kind == "ai_backend":
                storyboard.note_backend(p["backend"])
            elif kind == "spinner":   # a step with no numbers yet (clips, checks): the bar moves anyway
                send(msg, type="spinner", on=bool(p["on"]))

    return Bridge(None)


_stops = {}   # job id -> its Stop button (a threading.Event the render checks)


def render_cfg(msg, cancel):
    """The render's settings: the saved ones (as the old window collected them), then this job's."""
    import gui.base as base
    from vidgen import draft, pacing, projects

    saved = base.load_settings()
    script = msg.get("script") or ""
    cfg = dict(saved, cache_dir=base.SEARCH_CACHE_DIR, cache_root=base.CACHE_ROOT,
               app_version=base.APP_VERSION, overwrite=False, cancel=cancel, clip_choices={},
               ai_pictures={}, thumbnail_scene=None,
               # one video at a time asks about clips that may not fit; Several at once never stops to ask
               ask_clips=None if cancel is None or "_n" in msg else lambda items: asks.clips(msg, cancel, items),
               thumbnail_title=projects.default_title(script, 60),
               project_dir=projects.folder(msg["project"]) if msg.get("project") else None)
    cfg.update(msg.get("settings") or {})
    cfg["target_length"] = pacing.TARGETS.get(cfg.get("target_length"))   # "60 s" -> 60.0, Auto -> None
    cfg.update(storyboard.how_made(cfg))
    snap = msg.get("snap")
    if snap:   # from the Storyboard: the clips and pictures the user looked at are the ones used
        clips, pictures = storyboard.chosen(snap, msg["project"], cfg.get("aspect", "9:16"))
        cfg.update(clip_choices=clips, ai_pictures=pictures, thumbnail_scene=snap["thumb_scene"],
                   thumbnail_title=snap["thumb_title"])
    cfg.update(script=script, output_path=msg.get("output_path") or "")
    if cfg.get("music_path") == base.AUTO_TRACK:
        mood = draft.STORY_MOODS.get(cfg.get("ai_images_look")) if cfg.get("ai_hero") else None
        cfg["music_path"] = draft.pick_track(base.bundled_tracks(), mood or cfg.get(
            "audience_content"), script) or ""   # a template's own audience, else the saved one
    return cfg


def make_video(msg):
    from vidgen.render import render_worker

    stop = _stops.setdefault(msg["id"], threading.Event())
    if msg["id"] in _cancelled:   # Stop came between leaving the line and starting
        stop.set()
    try:
        render_worker(render_cfg(msg, stop), bridge(msg))   # it reports done / failed / cancelled
    finally:
        _stops.pop(msg["id"], None)


class Refused(Exception):
    """Something to fix before a video can be made; the text says how, in plain words."""


class NoKey(Refused):
    """Nothing to show the scenes with: the page for the free key opens (5.7's WelcomeDialog)."""


def ai_mode(saved):
    """Which scenes get an AI picture (the old window's ai_mode)."""
    import gui.base as base
    from vidgen import draft, imagegen

    if not imagegen.installed():
        return draft.AI_NONE
    if not (saved.get("api_key") or saved.get("pixabay_key")):
        return draft.AI_ALL   # nothing else to show a scene with
    return {base.AI_IMAGES_FOR[0]: draft.AI_UNFILMABLE,
            base.AI_IMAGES_FOR[1]: draft.AI_ALL}.get(saved.get("ai_images_for"), draft.AI_NONE)


def project_thumb(pid, video):
    """The project's card picture: the render's own thumbnail, else a frame of the video."""
    from PIL import Image
    from vidgen import preview, projects

    try:
        made = os.path.splitext(video)[0] + ".thumbnail.jpg"
        width, height, length = preview.probe(video)
        if os.path.isfile(made):
            with Image.open(made) as image:
                image = image.convert("RGB")
            image.thumbnail((360, 360))
        else:
            image = preview.poster(video, preview.fit((width, height), (360, 360)), at=min(1.0, length / 2))
        image.save(os.path.join(projects.folder(pid), projects.THUMB))
        return length
    except Exception:  # noqa: BLE001 - no picture: the card shows an icon
        return None


def own_photos(msg, stop, saved):
    """Classic's photos {photos: [{path, about, show}]} as the writer takes them; what is in one that has no
    words is looked at first, when the photo model is there (5.7's "Analyse looks at them first")."""
    from vidgen import draft, photos, writer

    shots = [draft.Photo(p["path"], " ".join((p.get("about") or "").split()), bool(p.get("show", True)))
             for p in (msg.get("photos") or [])[:photos.MAX_PHOTOS] if os.path.isfile(p.get("path") or "")]
    blank = [p for p in shots if not p.about]
    if blank and photos.ready()[0]:
        send(msg, type="stage", text="Looking at your photos...")
        try:
            found = photos.describe([p.path for p in blank], stop.is_set, bool(saved.get("writer_gpu")))
            seen = dict(zip((p.path for p in blank), found))
            shots = [draft.Photo(p.path, p.about or seen.get(p.path, ""), p.show) for p in shots]
        except writer.Stopped:
            raise
        except writer.WriterError as exc:   # the script is written without them
            log(msg, f"⚠️ The photos couldn't be looked at: {exc}")
    return shots


def check_ready(saved, render=True):
    """Something to show the scenes with, and (``render``) a voice; else Refused, in plain words."""
    from vidgen import imagegen, localvoice

    has_key = bool((saved.get("api_key") or "").strip() or (saved.get("pixabay_key") or "").strip())
    if not has_key and not imagegen.installed():
        raise NoKey("There is nothing to show the scenes with yet. Add a free footage key first.")
    if render and not saved.get("voice_online") and not localvoice.installed():
        raise Refused("The voice isn't downloaded yet. Download it in Settings > Voice & music, "
                      "or turn on the online voice there.")


def writer_ready(saved, own=False):
    """(Whether the Smart writer writes this one, else why not). ``own``: My own story can't do without it."""
    from vidgen import writer

    ok, why = writer.ready() if saved.get("writer_mode") == "Smart writer" else (False, "It is turned off in Settings > Smart writer.")
    if own and not ok:
        raise Refused(f"My own story needs the Smart writer. {why}")
    return ok, why


def write_video(msg, stop, saved, upload=False):
    """The text as a script (Smart writer if it is ready, else Quick split), kept as a new project:
    (its id, its data, the script, the settings it is made with). What was picked on the page (``picks``)
    wins over the template and the writer, in the project as in the render."""
    from vidgen import draft, writer

    text = (msg.get("text") or "").strip()
    if not text:
        raise Refused("Paste or type some text first.")
    over = {}
    template = draft.TEMPLATES.get(msg.get("template") or "")
    if template:
        audience, length, cards = template.audience, template.length, template.cards
        over.update(of_template(template))
        story = (writer.REAL_LIFE if msg.get("real", saved.get("story_real")) else writer.ANYTHING_GOES) \
            if template.story else False
    else:
        audience = draft.Audience(saved["audience_content"], saved["audience_age"],
                                  saved["audience_platform"])
        length, cards, story = audience.length, bool(saved.get("auto_cards")), False
    slow, ai = storyboard.ai_slow(saved), ai_mode(saved)
    fewer = msg.get("fewer", saved.get("story_fewer"))
    fewer = bool(story) and (slow if fewer is None else bool(fewer))
    must, ending = msg.get("must") or "", msg.get("ending") or ""
    smart, _why = writer_ready(saved, own=bool(must or ending))
    send(msg, type="spinner", on=True)
    shots = own_photos(msg, stop, saved)
    send(msg, type="stage", text="Writing the script...")
    kept_upload = None
    if smart:
        idea = text
        seen = [p.about for p in shots if p.show and p.about] if story else []
        if seen:   # 5.7 never told a picture story about the photos
            idea += "\nAlso in the story: " + "; ".join(seen)
        with writer.Session(stop.is_set, gpu=bool(saved.get("writer_gpu"))) as session:
            result = session.write(idea, audience, length, saved["padding"], cards, ai,
                                   bool(saved.get("web_facts")), story=story, photos=shots, must=must, ending=ending,
                                   slower=fewer, progress=lambda m, f: send(msg, type="stage", text=m))
            if story and any(p.show for p in shots):   # nor showed them: each gets a scene of its own
                result.script = draft.to_script(draft.place_photos(result.scenes, shots), False,
                                                draft.AI_ALL if ai else draft.AI_NONE)
            if upload:
                try:   # while the model is loaded anyway
                    kept_upload = session.upload_text(result.script)
                except writer.Stopped:
                    raise
                except writer.WriterError:
                    pass
    else:
        result = draft.write(text, audience, length, padding=saved["padding"], cards=cards,
                             ai=draft.AI_ALL if story and ai else ai, photos=shots)
    if stop.is_set():
        raise writer.Stopped()
    over.update(msg.get("settings") or {})
    pid, data, script, over = keep_written(msg, saved, text, result, over, msg.get("picks"), fewer, ai, batch=upload,
                                           upload=kept_upload)
    return pid, data, script, over


def of_template(template):
    """What a template sets besides who it is for (5.7's make_from_text)."""
    over = {"caption_style": template.caption_style, "style": template.look, "audience_content": template.audience.content}
    if template.story:   # one big word in the middle, like story Shorts
        over["caption_position"] = "Center"
    return over


def keep_written(msg, saved, text, result, over, picks=None, fewer=False, ai="", batch=False, upload=None):
    """A written script as a new project: (its id, its data, the script, the settings it is made with)."""
    from vidgen import board, imagegen, projects, writer
    from vidgen.script import parse_script
    import gui.base as base

    script, drawn = result.script, bool(result.hero or result.look)
    slow, has_key = storyboard.ai_slow(saved), bool(saved.get("api_key") or saved.get("pixabay_key"))
    now = {"voice": result.voice, "aspect": result.aspect, "target_length": result.target, "ai_hero": result.hero}
    if result.look in imagegen.LOOKS:
        now["ai_images_look"] = result.look
    if drawn:
        now["ai_seed"] = imagegen.new_seed()
        if fewer:
            now["voice_speed"] = writer.SLOWER
            script = board.Board(two_lines_each(parse_script(script))).text()
            log(msg, "Fewer pictures is on: two lines share each picture and the voice reads a little slower. "
                     "The length stays the same.")
    elif slow and ai and has_key and not batch:   # each picture takes minutes here: the first few, stock for the rest
        few = board.Board(board.limit_ai(parse_script(script), base.SLOW_AI_SCENES)).text()
        if few != script:
            log(msg, f"🎨 This PC makes AI pictures slowly, so only the first {base.SLOW_AI_SCENES} scenes get one. "
                     "The Storyboard can switch any other scene in one click.")
        script = few
    over = dict(over, **{k: v for k, v in now.items() if k not in (msg.get("settings") or {})})
    over.update({k: v for k, v in (picks or {}).items() if v})
    pid = projects.new_id()
    script = projects.keep_photos(projects.folder(pid), script)
    every = dict(saved, **over)
    kept = {"script": script, "source": text,   # "make it longer" can draw on the text later
            "settings": {k: every.get(k) for k in (*projects.KEYS, "ai_hero", "ai_seed")}}
    if batch:
        kept["upload"] = upload or writer.upload_fallback(script)
    data = projects.save(pid, kept)
    if batch and slow and ai and not drawn:   # nobody is asked on the way: a few pictures, used again
        over["ai_reuse"] = base.SLOW_AI_SCENES
    return pid, data, script, over


def two_lines_each(scenes):
    """Two lines to a picture (5.7's pair_scenes), but a scene with the user's own photo keeps it."""
    from vidgen import board

    out, run = [], []
    for scene in scenes:
        if scene.is_local:
            out += [*board.pair_scenes(run), scene]
            run = []
        else:
            run.append(scene)
    return out + board.pair_scenes(run)


class Asked(Exception):
    """The page has a question first; nothing was made."""


def answered(msg, stop, work):
    """Run ``work`` and tell the page if it was stopped, refused or couldn't be written."""
    from vidgen import draft, writer
    from vidgen.script import ScriptError

    try:
        return work()
    except (writer.Stopped, Asked):
        send(msg, type="cancelled")
    except Refused as exc:
        if isinstance(exc, NoKey):
            send(msg, type="open_page", page="welcome")
        send(msg, type="failed", title="Can't make it yet", text=str(exc))
    except (writer.WriterError, draft.DraftError, ScriptError) as exc:
        send(msg, type="failed", title="The script couldn't be written", text=str(exc))


def classic(msg):
    """Classic video and Picture story: the text becomes a script, is saved as a project and is made into a
    video at a free name in Videos. With ``straight`` off it stops there: the page opens it in the Storyboard."""
    import gui.base as base

    stop = _stops.setdefault(msg["id"], threading.Event())
    if msg["id"] in _cancelled:
        stop.set()
    # changed in place, not copied: the heavy line reads this message to know which video is being made
    msg.update(must=" ".join((msg.get("must") or "").split())[:400], ending=" ".join((msg.get("ending") or "").split())[:400])

    def work():
        saved = dict(base.load_settings(), **(msg.get("settings") or {}))   # this job's own choices win
        own = bool(msg["must"] or msg["ending"])
        straight = msg.get("straight", True) and not own
        if not (msg.get("text") or "").strip():
            raise Refused("Paste or type some text first.")
        check_ready(saved, render=straight)
        writer_ready(saved, own=own)   # said before any question is asked
        if story.ask_meaning(msg, stop, saved):
            raise Asked()
        pid, data, script, over = write_video(msg, stop, saved)
        if straight:
            from vidgen.script import parse_script
            quicker = asks.slow(msg, stop, dict(saved, **over), parse_script(script))
            if quicker is None:
                raise Asked()
            made_and_told(msg, stop, pid, data, script, dict(over, **quicker))
        else:
            send(msg, type="written", project=pid, title=data.get("title") or "")
    try:
        answered(msg, stop, work)
    finally:
        _stops.pop(msg["id"], None)


def several(msg):
    """Several at once: one video for each text, each in the line on its own, so work in other tabs gets its
    turn in between. One that fails is skipped; Stop ends them all. Each video's messages carry its ``n``."""
    from vidgen import draft, writer
    import gui.base as base

    jid = msg["id"]
    stop = _stops.setdefault(jid, threading.Event())
    texts = draft.batch_texts(msg.get("text") or "")[:base.MAX_BATCH]
    saved = dict(base.load_settings(), **(msg.get("settings") or {}))

    def one(m):
        def work():
            pid, data, script, over = write_video(m, stop, saved, upload=True)
            made = render_project(m, stop, pid, data, script, over)
            for video in made or []:   # the text to post, beside the video
                beside, text = os.path.splitext(video)[0], data["upload"]
                try:
                    if os.path.isfile(beside + ".chapters.txt"):   # a long video: its chapter times go under the description
                        with open(beside + ".chapters.txt", encoding="utf-8") as fh:
                            text = writer.with_chapters(text, fh.read().split("\n")[:-1])
                    with open(beside + ".upload.txt", "w", encoding="utf-8") as fh:
                        fh.write(writer.upload_file_text(text))
                except OSError as exc:
                    log(m, f"⚠️ The text to post couldn't be saved: {exc}")
        answered(m, stop, work)
    try:
        if not texts:
            raise Refused("Paste some text first.")
        check_ready(saved)
        for n, text in enumerate(texts):
            if stop.is_set():
                break
            run_heavy(dict(msg, text=text, _n=n), one)
        send(msg, type="done", title="", text="", paths=[], stopped=stop.is_set())
    except Refused as exc:
        send(msg, type="failed", title="Can't make them yet", text=str(exc))
    finally:
        _stops.pop(jid, None)
        with _heavy:
            _cancelled.discard(jid)


def made_and_told(msg, stop, pid, data, script, settings):
    """Make the video, then (its page is up by then) write the title, description and tags to post it with."""
    results.expect(pid)
    try:
        made = render_project(msg, stop, pid, data, script, settings)
        if made:
            msg["_after"] = True   # made: My videos may delete it now
            results.write_post(msg, stop, pid, script, made)
    finally:
        results.expect(pid, False)


def free_out(msg, name):
    """A free place for a video that has no project (promo, 3D, tutorial): Settings' folder and ``name``, or the
    folder and name chosen for it ("Ask where to save"); never over another file."""
    import re
    import gui.base as base
    from vidgen import paths

    folder = msg.get("save_to") or prefs.output_folder(base.load_settings())
    clean = lambda s: re.sub(r'[<>:"/\\|?*]+', "", s).strip(" .")  # noqa: E731
    chosen = clean(msg.get("save_name") or "")
    chosen = chosen[:-4] if chosen.lower().endswith(".mp4") else chosen
    out, moved = paths.usable_output(os.path.join(folder, (chosen or clean(name)[:90] or "Video") + ".mp4"), paths.safe_folders())
    if moved:
        log(msg, f"⚠️ Couldn't save to {folder}, so the video goes to {os.path.dirname(out)}.")
    return paths.next_free_path(out)


def render_project(msg, stop, pid, data, script, settings):
    """Make a project's video at a free name in Videos; when it is made, the project keeps it.
    With "both shapes" on, the other shape is made after it and saved beside it. The files made."""
    import re
    import gui.base as base
    from vidgen import paths, projects
    from vidgen.render import render_worker

    msg["_project"] = pid   # what this job makes: My videos doesn't delete it now
    title = (projects.load(pid) or data).get("title") or projects.default_title(script)
    # the folder and name chosen for this video ("Ask where to save"), else Settings' folder and its title
    name = re.sub(r'[<>:"/\\|?*]+', "", msg.get("save_name") or title).strip(" .")
    name = name[:-4] if name.lower().endswith(".mp4") else name
    folder = msg.get("save_to") or prefs.output_folder(base.load_settings())
    out, moved = paths.usable_output(os.path.join(folder, (name or "video")[:60] + ".mp4"), paths.safe_folders())
    if moved:
        log(msg, f"⚠️ Couldn't save to {folder}, so the video goes to {os.path.dirname(out)}.")
    out = paths.next_free_path(out)
    send(msg, type="project", project=pid, title=title, output=out)
    began, made_all = time.time(), []

    def finished(p):
        made = [v for v in p["paths"] if v and os.path.isfile(v)]
        if not made:
            return
        made_all.extend(made)
        length = project_thumb(pid, made_all[0])

        def change(now):   # read again and written in one step: edits made meanwhile stay
            now.update(videos=list(made_all), took=round(time.time() - began), **({"length": length} if length else {}))
        storyboard.update_project(pid, change)
        storyboard.post(storyboard.refresh_data, pid)

    job = dict(msg, script=script, output_path=out, project=pid, settings=settings)
    send(msg, type="spinner", on=True)   # the render only turns it off: until its first numbers, the bar moves
    if not settings.get("both_shapes"):
        render_worker(render_cfg(job, stop), bridge(msg, finished))
        return made_all
    first, ends = settings.get("aspect") or "9:16", []
    other = "16:9" if first == "9:16" else "9:16"
    log(msg, "Making both shapes: this one first, then the other.")
    render_worker(render_cfg(job, stop), bridge(msg, finished, ends))
    if ends and ends[0]["ok"] and not stop.is_set():
        base_path = os.path.splitext(out)[0]
        second = paths.next_free_path(f"{base_path} ({other.replace(':', 'x')}).mp4")
        send(msg, type="stage", text="Now the other shape...")
        send(msg, type="spinner", on=True)
        render_worker(render_cfg(dict(job, output_path=second, settings=dict(settings, aspect=other)), stop),
                      bridge(msg, finished, ends))
    if not made_all:
        if ends:
            send(msg, type="failed", title=ends[0]["title"], text=ends[0]["message"], paths=[])
        else:
            send(msg, type="cancelled")
        return made_all
    if len(ends) == 2 and ends[1]["ok"]:
        text = "Saved in both shapes."
    elif len(ends) == 2:
        text = f"The first shape is saved. The other one couldn't be made: {ends[1]['message']}"
    else:
        text = "The first shape is saved. The other one was stopped."
    send(msg, type="done", title="Render complete", text=text, paths=made_all)
    return made_all


# --- Storyboard (storyboard.py holds each tab's open video) ---------------------------------------
def board_make(msg):
    """Make video from this tab's Storyboard, as it was when the button was pressed (storyboard.make)."""
    from vidgen import projects

    stop = _stops.setdefault(msg["id"], threading.Event())
    if msg["id"] in _cancelled:
        stop.set()
    try:
        pid, script, snap = msg.get("project"), msg.get("script"), msg.get("snap")
        data = projects.load(pid) if pid else None
        if data is None or not script or not snap:
            raise Refused("Open a video in the Storyboard first.")
        # its own hero and seed, as it was opened (none: 0), never today's: the kept pictures are used again
        made_and_told(msg, stop, pid, data, script, dict(snap["own"], **(msg.get("quicker") or {})))
    except Refused as exc:
        send(msg, type="failed", title="Can't make it yet", text=str(exc))
    finally:
        _stops.pop(msg["id"], None)


# --- Home ---------------------------------------------------------------------------------------
def home(msg):
    from vidgen import projects, started
    import gui.base as base

    every = projects.all_projects()
    now = time.time()
    numbers = started.summary(every, now)
    data = {"greeting": started.greeting(time.localtime(now).tm_hour),
            "status": started.status_line(numbers, now)}
    if every:
        p = every[0]
        when = started.ago(p.get("updated") or now, now)
        thumb = os.path.join(projects.folder(p["id"]), projects.THUMB)
        data["continue"] = {
            "project": p["id"], "title": p.get("title") or "Untitled video",
            "when": f"Draft, changed {when}" if projects.is_draft(p) else f"Made {when}",
            "picture": thumb if os.path.isfile(thumb) else "",
            "tall": (p.get("settings") or {}).get("aspect", "9:16") == "9:16"}
    try:
        with open(base.SETTINGS_FILE, encoding="utf-8") as fh:
            since = json.load(fh).get("version_since")
    except (OSError, ValueError):
        since = None
    if started.whats_new_due(since, base.APP_VERSION, now):
        data["news"] = {"version": base.APP_VERSION, "line": base.WHATS_NEW[0]}
    send(msg, type="result", data=data)


def _real_pixels():
    """Windows gives a program that doesn't say it knows about screen scaling made-up sizes (at 125 % everything is
    off by a quarter). A recording and its clicks need the real ones: said before anything looks at the screen."""
    import ctypes

    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # per monitor, v2
    except (AttributeError, OSError):
        ctypes.windll.user32.SetProcessDPIAware()


def main():
    global IN, OUT
    if "--bench" in sys.argv:   # developer tool: timed sample renders, the report on the Desktop
        import gui.base as base
        from vidgen import bench, paths
        report = os.path.join(paths.known_folder(paths.CSIDL_DESKTOP, "Desktop"), f"AIVideoStudio-bench-{time.strftime('%Y%m%d-%H%M')}.txt")
        bench.main(sys.argv[1:], base.APP_VERSION, base.load_settings(), report)
        os.startfile(report)
        return
    if FROZEN and (sys.stdin is None or sys.stdin.isatty()):   # opened by hand: this is only the engine, the app is beside it
        import subprocess
        subprocess.Popen([os.path.join(os.path.dirname(sys.executable), "AIVideoStudio.exe")])
        return
    _real_pixels()
    # The message pipes get their own copies; the standard ones (0 and 1) are taken away from them, so
    # nothing else can touch the stream: not a print(), not a C library, not a program a job starts
    # (ffmpeg...), which would inherit them.
    IN = os.fdopen(os.dup(0), "r", encoding="utf-8")
    OUT = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)                                   # anything written to "stdout" goes to the log
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)    # and nothing can read the app's messages
    sys.stdout = sys.stderr
    sys.stdin = open(os.devnull, encoding="utf-8")
    # imported here, before stdin is read: an import in a job thread hung while the main thread
    # sat in sys.stdin's read (gui.base touches the standard streams on import)
    import gui.base  # noqa: F401
    import gui.place_picker, gui.texture_picker, gui.tutorial_window, gui.whatif_window  # noqa: E401,F401 - their words and lists
    import webbrowser  # noqa: F401
    if os.environ.get("AVS_TEST_VAULT"):   # tests: their keys never touch the real ones in Windows
        from vidgen import keyvault
        keyvault.PREFIX = os.environ["AVS_TEST_VAULT"] + "/"
    from vidgen import (animate, cache, myvoice, paths, updates, voicepack)  # noqa: F401
    from vidgen import (board, captions, draft, drawn, footage, imagegen, localvoice, mastering,  # noqa: F401
                        pacing, preview, projects, render, scenes, started, thumbedit, voice, voices, writer)
    if igpu.ON:
        _only_built_in(gui.base)
    _old_stills(gui.base.THUMB_DIR)
    send({}, type="ready")
    for raw in IN:
        try:
            msg = json.loads(raw)
        except ValueError:
            continue
        cmd = msg.get("cmd")
        if cmd == "cancel":
            cancel(msg.get("id"))
        elif cmd in ("classic", "story"):
            threading.Thread(target=run_heavy, args=(msg, classic), daemon=True).start()
        elif cmd == "several":
            _stops[msg["id"]] = threading.Event()   # here, so a Stop right after it is never missed
            threading.Thread(target=several, args=(msg,), daemon=True).start()
        elif cmd == "render":
            threading.Thread(target=run_heavy, args=(msg, make_video), daemon=True).start()
        elif cmd == "test_job":
            threading.Thread(target=run_heavy, args=(msg, test_job), daemon=True).start()
        elif cmd == "noise":           # test only: what a careless library or program would do
            threading.Thread(target=_noise, args=(msg,), daemon=True).start()
        elif cmd in storyboard.COMMANDS:   # one at a time, in the order they came
            storyboard.post(storyboard.COMMANDS[cmd], msg)
        elif cmd == "home":
            threading.Thread(target=lambda m=msg: _safe(home, m), daemon=True).start()
        else:
            send(msg, type="failed", text=f"unknown cmd {cmd!r}")
    _closing()


def _only_built_in(base):
    """The built-in graphics test version (vidgen.igpu): its own settings, keys and videos folder, no update checks."""
    from vidgen import keyvault, paths

    keyvault.PREFIX = os.environ.get("AVS_TEST_VAULT", "AIVideoStudioIGPU") + "/"
    if not os.path.isfile(base.SETTINGS_FILE):
        videos = os.path.join(paths.known_folder(paths.CSIDL_VIDEOS, "Videos"), "AI Video Studio iGPU Test")
        os.makedirs(videos, exist_ok=True)
        os.makedirs(base.SETTINGS_DIR, exist_ok=True)
        with open(base.SETTINGS_FILE, "w", encoding="utf-8") as fh:
            json.dump(dict(base.default_settings(), output_path=os.path.join(videos, "final_video.mp4"), ask_save=False, check_updates=False,
                           gpu_looked=True, writer_gpu=True, check_clips=True), fh, indent=2)
    # the folders above are fixed by now: programs opened from here on get Windows' own settings folder again
    os.environ["APPDATA"] = os.environ.pop("AVS_REAL_APPDATA", os.environ.get("APPDATA", ""))
    igpu.prepare()


def _old_stills(folder, days=2):
    """The small preview pictures of earlier days go (they are made again when needed)."""
    try:
        with os.scandir(folder) as every:
            for item in every:
                if item.is_file() and time.time() - item.stat().st_mtime > days * 86400:
                    os.remove(item.path)
    except OSError:
        pass


def _closing():
    """The app closed: what was typed last is saved, running jobs are told to stop, then out."""
    from vidgen import writer

    tutorials.finish()   # first: a screen recording must never go on without the app
    tippage.finish()     # and a Windows setting that was changed for a recording is put back
    storyboard.post(myvoicepage.finish)
    storyboard.finish()
    for stop in list(_stops.values()):
        stop.set()
    with _heavy:
        _cancelled.update(_line)
        _heavy.notify_all()
    writer.close_all()
    results.finish()
    end = time.time() + 3
    while _line and time.time() < end:   # a render removes its half-made file when it stops
        time.sleep(0.05)
    os._exit(0)   # threads still waiting on the internet don't hold it back


def _noise(msg):
    import subprocess
    print("noise from print")
    os.write(1, b"noise from fd 1\n")
    subprocess.run(["cmd", "/c", "echo noise from a program"])
    send(msg, type="done")


def _safe(fn, msg):
    try:
        fn(msg)
    except Exception as exc:
        send(msg, type="failed", text=str(exc))


if __name__ == "__main__":
    main()
