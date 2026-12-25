"""The render worker: script in, MP4 out, on a background thread.

The worker never touches a widget. Everything it reports goes through UiBridge,
a queue the window drains on its own thread.

Order of work, cheapest check first so mistakes surface before any download:

    1. parse the script; check every local: file exists
    2. voiceovers  - each voice decides its scene's length
    3. footage     - search, download, credit
    4. timeline    - where every shot sits, with crossfades centred on cuts
    5. pictures    - framed, zoomed, faded, composited, captions on top
    6. soundtrack  - voices at their scene starts, music ducked beneath them
    7. encode      - into the temp folder, then moved into place (see paths.py)

Steps 3 to 7 run once per version when two are asked for; the voices are made
once and shared. Cancel is checked between steps and on every encoded frame.
"""

from __future__ import annotations

import dataclasses
import functools
import os
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field

from . import footage, igpu, paths, voices
from .formats import BITRATE_MAP, DRAFT, resolve_target
from .stages import Stages
from .paths import next_free_path  # noqa: F401 - re-exported for the window and tests
from .script import Scene, parse_script
from .timeline import boundaries, shot_spans
from .voice import generate_voiceover_timed

LONG_SCENE = 6.0  # a voice longer than this gets two clips, cut at the middle
MIN_SCENE = 0.5
# Long videos (4.9.2): the picture is made CHUNK_SCENES scenes at a time, each chunk its own
# silent file with only its shots open, then joined; the sound is mixed once for the whole.
LONG_RENDER = 90.0   # seconds: longer videos are made in chunks
CHUNK_SCENES = 20
# Parts built side by side (5.5): the frames are made in Python, mostly on one core, so a
# 2-minute story's encode went from 155 s to 61 s with 4 at once, frames identical, memory
# 0.6 -> 1.4 GB (2026-11-17, style-test/parallel_test.py).
MAX_AT_ONCE = 4
PART_MEMORY = 0.5 * 1024 ** 3   # bytes of free memory each part may need, with room to spare


def parts_at_once(free: int | None = None, cores: int | None = None) -> int:
    """How many parts this PC builds at once: by its cores and free memory, at most 4."""
    from . import writer

    free = writer.free_memory() if free is None else free
    cores = (os.cpu_count() or 2) if cores is None else cores
    by_memory = int(free // PART_MEMORY) if free else 1
    return max(1, min(MAX_AT_ONCE, cores // 2, by_memory))
FPS = 30
DEFAULT_PADDING = 0.25
SPARE_CANDIDATES = 2  # extra search results to fall back on if a download fails
RANKED = 6  # search results compared by description (measured 2026-10-16: 6 of 7 bad fixed)

# Scratch space for a render.  Never the working directory: once installed, that
# is the (possibly read-only) install folder, not somewhere we may write.
TEMP_ROOT = os.path.join(tempfile.gettempdir(), "AIVideoStudio")


def new_work_dir() -> str:
    """A private directory for one render's intermediate files."""
    os.makedirs(TEMP_ROOT, exist_ok=True)
    return tempfile.mkdtemp(prefix="run_", dir=TEMP_ROOT)


def sweep_old_work_dirs(max_age_hours: int = 24) -> None:
    """Remove scratch dirs a crashed render left behind."""
    cutoff = time.time() - max_age_hours * 3600
    try:
        names = os.listdir(TEMP_ROOT)
    except OSError:
        return
    for name in names:
        path = os.path.join(TEMP_ROOT, name)
        try:
            if name.startswith("run_") and os.path.getmtime(path) < cutoff:
                shutil.rmtree(path, ignore_errors=True)
        except OSError:
            pass


class UiBridge:
    """Thread-safe hand-off from the worker thread to the Tk main loop."""

    def __init__(self, q):
        self._q = q

    def _post(self, kind, **payload):
        self._q.put((kind, payload))

    def log(self, msg):
        self._post("log", msg=msg)

    def status(self, msg):
        self._post("status", msg=msg)

    def progress(self, value):
        self._post("progress", value=value)

    def spinner(self, on):
        self._post("spinner", on=on)

    def busy(self, on):
        self._post("busy", on=on)

    def ai_backend(self, backend):
        """What AI pictures turned out to need on this PC, for the window to remember."""
        self._post("ai_backend", backend=backend)

    def ai_speed(self, seconds, speed):
        """How long a picture just took at ``speed``: the window's estimates learn from it."""
        self._post("ai_speed", seconds=seconds, speed=speed)

    def finished(self, ok, title, message, path=None, paths=None):
        """``paths`` are the saved videos (one per version), so the window can
        show them; ``path`` is the first."""
        self._post("finished", ok=ok, title=title, message=message, path=path,
                   paths=list(paths or ([path] if path else [])))

    def cancelled(self):
        self._post("cancelled")

    def timings(self, stages):
        """The finished render's Stages; the window has the ⏱️ line, the benchmark wants more."""


@dataclass
class _Source:
    path: str
    kind: str  # "video" or "image"
    # A stock clip already cut to the frame (clips.py): the download itself, and the
    # motion and focus framed_shot should use with the cut clip.
    original: str = ""
    movement: float | None = None
    focus: tuple | None = None
    cut: bool = False


@dataclass
class _ScenePlan:
    scene: object
    voice: object = None  # AudioFileClip, or None for a silent scene
    voice_path: str = ""  # the file behind ``voice``
    trim: tuple = (0.0, 0.0)  # (start, end) of the speech inside that file
    voice_len: float = 0.0
    words: list = field(default_factory=list)  # (start, duration, text) within the voice
    duration: float = 0.0
    parts: int = 1
    sources: list = field(default_factory=list)
    # What the scene shows, for the Log's line per scene: a name ("stock clip", "still AI
    # picture"...) and, after a fallback, why ("moving picture failed: ...").
    kind: str = ""
    note: str = ""

    @property
    def flexible(self) -> bool:
        """Whether a target length may change this scene's pause and voice speed."""
        return self.scene.duration is None and self.scene.padding is None and self.voice is not None


class _Render:
    """Every file-backed clip one render opens, so all of them get closed.

    MoviePy readers hold their files open. On Windows an open file can't be
    deleted (WinError 32), so a clip left open - say, by a render that failed
    halfway - would stop the temp folder being cleaned up.
    """

    def __init__(self):
        self.resources = []

    def keep(self, clip):
        self.resources.append(clip)
        return clip

    def close_audio(self):
        """Close the sound readers (one ffmpeg each, a voice per scene): a long video's
        sound is written to a file first, and its 150 readers aren't needed after that."""
        from moviepy import AudioClip

        for clip in [c for c in self.resources if isinstance(c, AudioClip)]:
            try:
                clip.close()
            except Exception:
                pass
            self.resources.remove(clip)

    def close_all(self):
        for clip in reversed(self.resources):
            try:
                clip.close()
            except Exception:
                pass
        self.resources.clear()


def _as_float(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class RenderError(Exception):
    """A failure with a plain message for the user and the raw cause for the Log."""

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.detail = detail


class RenderCancelled(Exception):
    """The user pressed Cancel. Not a failure: nothing is reported as one."""


def _one_line(error, limit: int = 600) -> str:
    text = " ".join(str(error).split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _stopper(cfg):
    """A function that says whether Cancel was pressed (``cfg["cancel"]`` is a
    threading.Event, or absent)."""
    event = cfg.get("cancel")
    return event.is_set if event is not None else (lambda: False)


def _check(stop):
    if stop():
        raise RenderCancelled()


def render_worker(cfg: dict, ui: UiBridge):
    """Render ``cfg["script"]`` to ``cfg["output_path"]``, reporting through ``ui``."""
    # Allocated before the try so the finally can always clean it up.
    work_dir = new_work_dir()
    job = _Render()
    try:
        _render(cfg, ui, work_dir, job)
    except (RenderCancelled, footage.Stopped):
        ui.spinner(False)
        ui.progress(0.0)
        ui.log("⏹️ Render cancelled.")
        ui.cancelled()
    except Exception as e:  # noqa: BLE001 - surfaced to the user
        ui.spinner(False)
        ui.progress(0.0)
        ui.log(f"❌ ERROR: {str(e)}")
        detail = getattr(e, "detail", "")
        if detail:
            # The raw tool output helps a bug report; it doesn't belong in the popup.
            ui.log(f"🎞️ Technical details: {detail}")
        ui.finished(False, "Render failed", str(e))
    finally:
        ahead = cfg.pop("_ahead", None)
        if ahead is not None:   # it may still be drawing into work_dir
            ahead.close()
        from . import imagegen

        imagegen.serve(False)
        # Close before deleting: an open reader would keep its file locked.
        job.close_all()
        from . import myvoice

        myvoice.close_speaker()   # My voice's speaker holds ~5 GB of graphics memory
        shutil.rmtree(work_dir, ignore_errors=True)
        ui.busy(False)


BOOKEND = 2.0  # seconds of the channel-name card before the video, and the end card after


def with_bookends(scenes, cfg, work_dir, size):
    """The scenes with the intro and end cards from Settings added, if they are on.

    They are scenes of their own, on a plain dark background, so they need no search
    and no AI picture, and the script is left as the user wrote it. Choices made in the
    Storyboard are by scene number, so they move up one when an intro comes first.
    """
    intro = (cfg.get("intro_text") or "").strip() if cfg.get("intro_on") else ""
    outro = (cfg.get("outro_text") or "").strip() if cfg.get("outro_on") else ""
    if not (intro or outro):
        return scenes, cfg
    from PIL import Image

    background = os.path.join(work_dir, "bookend.png")
    shade = Image.linear_gradient("L").resize(size).point(lambda v: 14 + v * 30 // 255)
    Image.merge("RGB", (shade, shade, shade.point(lambda v: v + 12))).save(background)

    def card(text):
        return Scene(visual=f'local: "{background}"', duration=BOOKEND, card=text)

    scenes = ([card(intro)] if intro else []) + list(scenes) + ([card(outro)] if outro else [])
    if intro:
        cfg = dict(cfg, **{key: {i + 1: v for i, v in (cfg.get(key) or {}).items()}
                           for key in ("ai_pictures", "clip_choices")})
    return scenes, cfg


def _render(cfg, ui, work_dir, job):
    save_path = (cfg.get("output_path") or "").strip()
    script_text = (cfg.get("script") or "").strip()
    if not save_path:
        raise Exception("Save location cannot be blank.")
    if not script_text:
        raise Exception("Script cannot be blank.")

    stop = _stopper(cfg)
    versions = 2 if str(cfg.get("versions", 1)) == "2" else 1
    ratio = cfg.get("aspect", "9:16")
    quality = cfg.get("resolution", "1080p")
    target_w, target_h, orientation, bitrate = resolve_target(ratio, quality)
    default_padding = _as_float(cfg.get("padding"), DEFAULT_PADDING)

    # 1. Script, and every local file, before anything slow happens.
    warnings = []
    scenes = parse_script(script_text, warnings)
    for warning in warnings:
        ui.log(f"⚠️ {warning}")
    scenes, cfg = with_bookends(scenes, cfg, work_dir, resolve_target(ratio, quality)[:2])

    save_path = paths.as_video(os.path.abspath(save_path))
    # Relative local: files are looked up beside where the user asked to save,
    # even if the video itself ends up somewhere else.
    out_dir = os.path.dirname(save_path)

    # Find out now, not after ten minutes of rendering, whether the folder
    # takes files. Raises a plain SaveError if nowhere does.
    fallbacks = paths.safe_folders()
    usable, moved = paths.usable_output(save_path, fallbacks)
    if moved:
        ui.log(f"⚠️ Couldn't save to {out_dir} - using {os.path.dirname(usable)} instead.")
        save_path = usable
    if moved or not cfg.get("overwrite"):
        free_path = next_free_path(save_path)
        if free_path != save_path:
            ui.log(f"💾 {os.path.basename(save_path)} already exists - saving as "
                   f"{os.path.basename(free_path)}")
            save_path = free_path

    plans = [_ScenePlan(scene) for scene in scenes]
    for plan in plans:
        if plan.scene.is_local:
            try:
                path, kind = footage.resolve_local(plan.scene.local_path, out_dir)
            except (ValueError, OSError) as exc:
                raise Exception(f"Scene at line {plan.scene.line}: {exc}") from exc
            plan.sources = [_Source(path, kind)]

    search = footage.FootageSearch(
        cfg.get("api_key"), cfg.get("pixabay_key"), target_w, target_h,
        orientation, quality, cfg.get("cache_dir"), ui.log,
        order=cfg.get("footage_order") or "Both",
    )
    if len(plans) > 40:   # 100+ scenes: more results per search, so fewer repeats
        search.per_page = 2
    # No stock key, but AI images are here: draw every scene. The app then needs no key.
    if not search.providers:
        from . import imagegen

        if imagegen.ready()[0]:
            for plan in plans:
                if not plan.scene.is_local and not plan.scene.is_ai:
                    plan.scene = _ai_instead(plan.scene)

    # AI pictures are optional. Without them those scenes use stock footage instead.
    wants_ai = [p for p in plans if p.scene.is_ai]
    if wants_ai:
        from . import imagegen

        ok, why = imagegen.ready()
        if not ok:
            if not search.providers:
                raise Exception(f"The scene at line {wants_ai[0].scene.line} asks for an AI "
                                f"picture. {why}")
            ui.log(f"⚠️ {why} Using stock footage for those scenes.")
            for plan in wants_ai:
                plan.scene = _stock_instead(plan.scene)

    ready = cfg.get("ai_pictures") or {}
    cfg["_ai_total"] = sum(1 for i, p in enumerate(plans) if p.scene.is_ai and i not in ready)
    if cfg.get("ai_reuse"):
        cfg["_ai_total"] = min(cfg["_ai_total"], cfg["ai_reuse"])
    needs_stock = [p.scene for p in plans if not p.scene.is_local and not p.scene.is_ai]
    if needs_stock and not search.providers:
        raise Exception(
            "Add a stock footage key (Pexels or Pixabay) in Settings > Footage keys "
            f"- the scene at line {needs_stock[0].line} needs stock footage."
        )
    _check_clips(cfg, ui, plans, search, work_dir, stop)

    # MoviePy only now, so a script error is reported instantly.
    from moviepy import AudioFileClip

    from . import audio

    ui.log(
        f"🚀 Starting {ratio} render at {target_w}x{target_h} "
        f"({quality}, {bitrate})..."
    )
    from . import stages, writer

    hint = stages.load_hint(writer.free_memory(), stages.cpu_busy())
    if hint:   # a hint, never a stop: the render goes ahead either way
        ui.log(hint)
    ui.status(f"Rendering {target_w}x{target_h}...")
    total_scenes = len(plans)
    spent = Stages()

    _start_pictures_ahead(plans, cfg, ratio, work_dir, ui, stop)

    # 2. Voiceovers. Each one decides its scene's length.
    ui.status("Step 1 of 4: Voices...")
    voices_began = spent.clock(), spent.cpu()
    for i, plan in enumerate(plans):
        _check(stop)
        scene = plan.scene
        ui.log(f"🎬 Scene {i + 1} of {total_scenes}")
        if scene.voice:
            voice_path, words = _voice(scene.voice, os.path.join(work_dir, f"voice_{i}.mp3"),
                                       cfg, ui)
            # The file is registered for closing; the trimmed copy shares its reader.
            raw = audio.readable(job.keep(AudioFileClip(voice_path)))
            lead, tail = audio.speech_window(raw)
            plan.voice = raw if (lead, tail) == (0.0, raw.duration) else raw.subclipped(lead, tail)
            plan.voice_path, plan.trim = voice_path, (lead, tail)
            plan.voice_len = float(plan.voice.duration)
            # Word timings follow the trim, so captions stay on the words.
            plan.words = [(max(start - lead, 0.0), length, text)
                          for start, length, text in words]
        ui.progress(VOICE_SHARE * (i + 1) / total_scenes)
    spent.add("voices", spent.clock() - voices_began[0], spent.cpu() - voices_began[1])

    with spent.time("pacing"):
        paddings = _pace(plans, cfg.get("target_length"), default_padding, work_dir, job, ui)

    for plan in plans:
        scene = plan.scene
        if scene.duration is None:
            plan.duration = plan.voice_len + paddings[id(plan)]
        else:
            plan.duration = scene.duration
            if scene.padding is not None:
                ui.log(f"⚠️ Line {scene.line}: Padding: is ignored when Duration: is set.")
            if plan.voice_len > plan.duration + 0.05:
                ui.log(
                    f"⚠️ Line {scene.line}: the voice runs {plan.voice_len:.1f}s but "
                    f"Duration: is {plan.duration:g}s, so it will be cut short."
                )
        plan.duration = max(plan.duration, MIN_SCENE)

    # 3-7. Once per version: footage, timeline, pictures, sound, encode.
    choices = cfg.get("clip_choices") or {}
    saved = []
    for version in range(1, versions + 1):
        _check(stop)
        if versions > 1:
            ui.log(f"🎞️ Version {version} of {versions}")
        wanted = paths.version_path(save_path, version)
        if version > 1:
            wanted = next_free_path(wanted)
        share = (VOICE_SHARE + (1 - VOICE_SHARE) * (version - 1) / versions,
                 (1 - VOICE_SHARE) / versions)
        saved.append(_make_version(
            cfg, ui, work_dir, job, plans, search, choices, version, wanted, fallbacks,
            (target_w, target_h, ratio, bitrate), share, spent, stop))

    # Where the time went: the first thing asked when a render "feels slow".
    total_time = spent.total()
    ui.log(spent.line(total_time))
    ui.timings(spent)
    ui.log("🧹 Releasing memory and deleting temp files...")
    ui.progress(1.0)
    listing = "\n".join(saved)
    ui.log(f"✅ DONE! {target_w}x{target_h} video saved to:\n{listing}")
    made = "video" if len(saved) == 1 else f"{len(saved)} versions"
    ui.finished(
        True,
        "Render complete",
        f"{target_w}x{target_h} {made} rendered successfully.\n\nSaved at:\n{listing}",
        path=saved[0], paths=saved,
    )


VOICE_SHARE = 0.25  # of the progress bar; the rest is split between the versions


def _voice(text, path, cfg, ui):
    """(file, word timings) for one spoken line: kept from an earlier render, or made now.

    Kept by everything that changes the sound: the words, the speaker, offline or online,
    and the app version (a new version may change the voice engine or its mastering).
    """
    from . import cache

    store = cache.Cache(cfg.get("cache_root"), "voices")
    online = bool(cfg.get("voice_online"))
    mine = ""
    if voices.persona(cfg.get("voice")).id == voices.MY_VOICE:
        from . import myvoice

        mine = myvoice.voice_key()   # My voice made again from a new recording: new lines
    # How the words are read (RAM as "ram"): a corrected reading makes the line again.
    from .localvoice import _pieces
    said = " ".join(piece.spoken for piece in _pieces(text))
    speed = cfg.get("voice_speed") or voices.DEFAULT_SPEED
    name = cache.key("voice", text, said, cfg.get("voice"), speed, online,
                     cfg.get("app_version"), mine)
    kept = store.get_json(name + ".json")
    if kept:
        audio_file = store.get(name + kept["ext"])
        if audio_file:
            ui.log("🗣️ Same line and voice as before: reusing it")
            return audio_file, [tuple(word) for word in kept["words"]]
    # Studio voices come back as a mastered .wav, classic ones as the .mp3.
    made, words = generate_voiceover_timed(text, path, ui.log, cfg.get("voice"), online, speed)
    ext = os.path.splitext(made)[1]
    if store.put(name + ext, made):
        store.put_json(name + ".json", {"ext": ext, "words": [list(w) for w in words]})
    return made, words


def _pace(plans, target, default_padding, work_dir, job, ui):
    """The pause after each scene, by plan id - fitting a target length if asked.

    With a target, the pauses of the flexible scenes are adjusted first; if
    that is not enough their voices are sped up or slowed down (pitch kept),
    and the word timings with them, so captions stay on the words.
    """
    paddings = {
        id(p): (p.scene.padding if p.scene.padding is not None else default_padding)
        for p in plans
    }
    target = _as_float(target, None)
    flexible = [p for p in plans if p.flexible]
    if not target or not flexible:
        return paddings

    from . import pacing

    def fixed_seconds():
        return sum(
            p.scene.duration if p.scene.duration is not None
            else p.voice_len + paddings[id(p)]
            for p in plans if not p.flexible)

    voice_seconds = sum(p.voice_len for p in flexible)
    plan_fit = pacing.fit(voice_seconds, len(flexible), fixed_seconds(), target)

    if abs(plan_fit.tempo - 1.0) > 0.005:
        try:
            for index, plan in enumerate(flexible):
                _retime(plan, plan_fit.tempo, os.path.join(work_dir, f"paced_{index}.wav"), job)
        except Exception as exc:  # noqa: BLE001 - the natural pace is a fine fallback
            ui.log(f"⚠️ Couldn't change the voice speed ({_one_line(exc, 120)}); "
                   "keeping the natural pace.")
        voice_seconds = sum(p.voice_len for p in flexible)

    padding = pacing.settle_padding(voice_seconds, len(flexible), fixed_seconds(), target)
    for plan in flexible:
        paddings[id(plan)] = padding
    achieved = fixed_seconds() + voice_seconds + len(flexible) * padding

    change = (plan_fit.tempo - 1.0) * 100
    speed = "" if abs(change) < 0.5 else f", voice speed {change:+.0f}%"
    if abs(achieved - target) <= pacing.CLOSE_ENOUGH:
        ui.log(f"🎯 Length: fitted to {target:g} s (pauses {padding:.2f} s{speed}).")
    else:
        words = sum(len(p.scene.voice.split()) for p in flexible)
        count = pacing.words_to_change(achieved, target, words, voice_seconds)
        advice = (f"cut about {count} words" if count > 0 else f"add about {-count} words")
        ui.log(f"⚠️ Closest to {target:g} s is {achieved:.0f} s - {advice} to reach it.")
    return paddings


def _retime(plan, tempo, dest, job):
    """Replace a scene's voice with one ``tempo`` times as fast, same pitch."""
    from moviepy import AudioFileClip

    from . import audio, mastering

    lead, tail = plan.trim
    mastering.run_ffmpeg([
        "-y", "-ss", f"{lead:.3f}", "-to", f"{tail:.3f}", "-i", plan.voice_path,
        "-filter:a", f"atempo={tempo:.4f}", "-ar", "44100", "-c:a", "pcm_s16le", dest,
    ])
    plan.voice = audio.readable(job.keep(AudioFileClip(dest)))
    plan.voice_path, plan.trim = dest, (0.0, float(plan.voice.duration))
    plan.voice_len = float(plan.voice.duration)
    plan.words = [(start / tempo, length / tempo, text) for start, length, text in plan.words]


def _make_version(cfg, ui, work_dir, job, plans, search, choices, version, save_path,
                  fallbacks, frame, share, spent, stop):
    """Footage to finished file for one version; returns where it was saved."""
    from moviepy import ImageClip, VideoFileClip, vfx

    from . import audio, motion

    target_w, target_h, ratio, bitrate = frame
    base_progress, span = share
    total_scenes = len(plans)

    # 3. Footage. FootageSearch remembers what it has handed out, so a second
    #    version gets different clips without being asked to. Stock clips are fetched and
    #    cut a few at a time in the background while AI pictures are made.
    from concurrent.futures import ThreadPoolExecutor

    from . import cache

    credits, providers_used = [], set()
    ai_seen = 0
    stock = _StockFetch(cache.Cache(cfg.get("cache_root"), "clips"), (target_w, target_h),
                        bool(cfg.get("smart_motion")), work_dir, stop,
                        ThreadPoolExecutor(DOWNLOADS, thread_name_prefix="clip"))
    ui.status("Step 2 of 4: Clips and pictures...")
    from . import imagegen

    imagegen.serve()   # one picture program for all of this step's AI pictures
    try:
        with spent.time("stock"):
            stock.start(plans, search, choices)
        for i, plan in enumerate(plans):
            _check(stop)
            with spent.time("stock"):
                stock.fill(i + AHEAD)   # keeps the downloads a chunk ahead of this scene
            if plan.scene.is_ai:
                with spent.time("AI pictures"):
                    made = _ai_picture(plan, i, cfg, ratio, work_dir, ui, version, search, stop)
                if not made:
                    plan.scene = _stock_instead(plan.scene)
            if plan.scene.is_ai:
                plan.kind = "still AI picture"
                with spent.time("moving pictures"):
                    _moving_picture(plan, i, cfg, ratio, work_dir, ui, version, ai_seen, stop)
                ai_seen += 1
            if plan.scene.is_local:
                plan.kind = "your file"
                ui.log(f"📁 Scene {i + 1}: {os.path.basename(plan.sources[0].path)}")
            elif plan.scene.is_ai:
                pass   # its picture was just made
            else:
                plan.parts = _parts(plan)
                previous, plan.sources = plan.sources, []
                try:
                    with spent.time("stock"):
                        _acquire_stock(plan, i, search, ui, credits, providers_used,
                                       choices.get(i), previous, stop, stock)
                except NoFootage as exc:
                    _stand_in(plan, i, plans[:i], cfg, ratio, work_dir, ui, version, search,
                              stop, exc)
            ui.progress(base_progress + span * 0.35 * (i + 1) / total_scenes)
    finally:
        imagegen.serve(False)
        stock.pool.shutdown(wait=True, cancel_futures=True)

    # 4. Timeline. With music, the cuts between scenes move onto its beats.
    timeline_began = spent.clock(), spent.cpu()
    music_file = (cfg.get("music_path") or "").strip()
    if cfg.get("smart_motion") and cfg.get("music_enabled") and os.path.isfile(music_file):
        try:
            hits = audio.beats(music_file, sum(p.duration for p in plans))
            snapped = audio.snap_cuts([p.duration for p in plans],
                                      [p.voice_len + 0.05 for p in plans], hits)
            moved = sum(abs(a - p.duration) > 0.01 for a, p in zip(snapped, plans))
            for plan, length in zip(plans, snapped):
                plan.duration = length
            ui.log(f"🥁 Cuts on the beat: {moved} of {max(len(plans) - 1, 0)}")
        except Exception as exc:  # noqa: BLE001 - the cuts just stay where they were
            ui.log(f"⚠️ Couldn't find the music's beats ({exc}).")
    durations = [p.duration for p in plans]
    starts = boundaries(durations)
    total = starts[-1]
    shots = shot_spans(durations, [p.parts for p in plans])
    spent.add("timeline", spent.clock() - timeline_began[0], spent.cpu() - timeline_began[1])

    # 5. Pictures.
    _check(stop)
    layers_began = spent.clock(), spent.cpu()
    for line in scene_lines(plans):
        ui.log(line)
    ui.log(f"✂️ Stitching {ratio} scenes at {target_w}x{target_h}...")
    ui.status("Step 3 of 4: Putting the scenes together...")
    from PIL import Image

    from . import compose, drawn

    style = cfg.get("style") if cfg.get("style") in drawn.STYLES else drawn.NORMAL
    if style != drawn.NORMAL:
        ui.log(f"✏️ {style} style: every scene is drawn on screen")

    def shot_layer(index, shot, keep, offset=0.0):
        """One shot as a clip on the timeline, ``offset`` seconds earlier (a chunk's start).
        ``keep`` registers the file readers it opens, so they are closed with their chunk."""
        plan = plans[shot.scene]
        source = plan.sources[shot.part]
        if style != drawn.NORMAL:   # drawn on screen from one still, instead of the footage
            if source.kind == "image":
                still = Image.open(source.path)
            else:   # the whole download, as before: drawing has its own centre crop
                footage_clip = keep(VideoFileClip(source.original or source.path, audio=False))
                still = Image.fromarray(footage_clip.get_frame((footage_clip.duration or 0) / 2))
            return (drawn.clip(still, shot.length, (target_w, target_h), style)
                    .with_start(shot.start - offset))
        if source.kind == "image":
            still = motion.load_image(source.path, target_w, target_h)
            base, movement = ImageClip(still), None
        else:
            base = keep(VideoFileClip(source.path, audio=False))
            movement = source.movement if source.cut else motion.measure_motion(base)
        # Every other shot zooms the other way (it used to be a flag flipped per shot).
        zoom = motion.zoom_range(plan.scene.zoom, source.kind, movement, index % 2 == 1)
        focus = source.focus   # measured on the download, moved onto the cut clip
        if cfg.get("smart_motion") and not source.cut:
            try:   # a few frames of the clip say where its detail is
                length = base.duration or 0.0
                focus = motion.busiest_point(
                    [base.get_frame(length * k) for k in (0.2, 0.5, 0.8)] if length
                    else [base.get_frame(0)])
            except Exception:  # noqa: BLE001 - the middle, as before
                focus = None
        pan = (1 if index % 2 == 0 else -1) if plan.scene.zoom == "pan" else 0
        clip = motion.framed_shot(base, shot.length, (target_w, target_h), zoom,
                                  None if pan else focus, pan)
        if shot.fade_in > 0:
            clip = clip.with_effects([vfx.CrossFadeIn(shot.fade_in)])
        return clip.with_start(shot.start - offset)

    # Long videos are made in chunks (chunk_ranges): their shots are opened per chunk.
    every = int(cfg.get("chunk_scenes") or 0)
    at_once = int(cfg.get("parts_at_once") or 0) or parts_at_once()
    scenes = len(starts) - 1
    if not every and at_once > 1 and scenes >= 2 * at_once:
        every = min(CHUNK_SCENES, -(-scenes // at_once))   # as many parts as at once
    elif not every and total > LONG_RENDER:
        every = CHUNK_SCENES
    chunks = chunk_ranges(starts, every) if every else []
    layers = []
    if not chunks:
        # Each shot opens its clip only while it shows (compose.Lazy): an open 1080p reader
        # holds ~370 MB, so 14 shots open at once took ~5 GB for a 60 s video.
        layers = [compose.Lazy(lambda keep, i=i, shot=shot: shot_layer(i, shot, keep),
                               shot.start, shot.end) for i, shot in enumerate(shots)]
    spent.add("layers", spent.clock() - layers_began[0], spent.cpu() - layers_began[1])

    # Cards go over the footage and under the captions. They never sink a render either.
    overlays = []
    marks = chapter_marks(plans, starts)
    carded = [(i, plan.scene.card or (plan.scene.chapter if len(marks) > 1 else None))
              for i, plan in enumerate(plans)]
    carded = [(i, text) for i, text in carded if text]   # a long video's chapter titles too
    with spent.time("cards"):
        _add_cards(cfg, ui, carded, overlays, (target_w, target_h), starts, durations)

    # Captions sit on top of everything. Like music, they never sink a render.
    with spent.time("captions"):
        cues = _add_captions(cfg, ui, plans, starts, overlays, (target_w, target_h), total)

    # 6. Soundtrack.
    with spent.time("sound"):
        soundtrack = _soundtrack(cfg, ui, job, plans, starts, total)
        speech = [(start, start + min(plan.voice_len, plan.duration))
                  for plan, start in zip(plans, starts) if plan.voice is not None]
    if soundtrack is not None:
        job.keep(soundtrack)

    # 7. Encode.
    _check(stop)
    ui.status("Step 4 of 4: Encoding...")
    # Encoded here, in the temp folder, then moved: ffmpeg is a separate
    # program, and folder protection may refuse it where it allows this app.
    encoded = os.path.join(work_dir, f"output_{version}.mp4")
    encode_from, encode_span = base_progress + span * 0.35, span * 0.6

    encode_began, shown = time.perf_counter(), [0.0]

    def encoding(fraction, label=""):
        ui.progress(encode_from + encode_span * fraction)
        now = time.perf_counter()
        if fraction > 0.02 and now - shown[0] > 1.0:   # once a second, not every frame
            shown[0] = now
            left = (now - encode_began) * (1 - fraction) / fraction
            ui.status(f"Step 4 of 4: Encoding{label}, about {_minutes(left)} left")


    try:
        codec = encoder(cfg)
        if codec != X264:
            ui.log(f"⚡ Encoding on the graphics card ({codec})")
        with spent.time("encode"):
            if chunks:
                last = version >= (2 if str(cfg.get("versions", 1)) == "2" else 1)
                _encode_chunks(chunks, shots, shot_layer, overlays, soundtrack,
                               (target_w, target_h), encoded, bitrate, work_dir, version,
                               encoding, stop, codec, ui, job.close_audio if last else None,
                               at_once)
            else:
                video = job.keep(compose.layered(layers + overlays, (target_w, target_h),
                                                 total))
                if soundtrack is not None:
                    video = video.with_audio(soundtrack)
                try:
                    _encode(video, encoded, soundtrack is not None, bitrate, work_dir,
                            encoding, stop, codec, ui.log)
                finally:
                    for layer in layers:
                        layer.release()
    except RenderCancelled:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RenderError("Couldn't encode the video. The Log has the technical details.",
                          _one_line(exc)) from exc
    with spent.time("deliver"):
        save_path = paths.deliver(encoded, save_path, fallbacks, ui.log)
    ui.progress(base_progress + span)

    with spent.time("credits"):
        _write_side_files(ui, save_path, credits, providers_used, cues)
        _write_chapters(ui, save_path, marks)

    with spent.time("thumbnail"):
        _thumbnail(cfg, ui, save_path, speech, starts)
    return save_path


def _add_cards(cfg, ui, carded, layers, size, starts, durations):
    if not carded:
        return
    from . import captions, cards

    look = captions.CaptionOptions.from_cfg(cfg)
    accent = captions.COLORS[look.color].fill
    accent = captions.FILL if accent == captions.STROKE else accent  # black on a dark panel
    for i, text in carded:
        try:
            layers.append(cards.layer(text, size, starts[i], durations[i], accent, look.position))
        except Exception as exc:  # noqa: BLE001
            ui.log(f"⚠️ Couldn't draw the card for scene {i + 1} ({exc}); left out.")
    ui.log(f"🃏 Cards: {len(carded)}")


def _add_captions(cfg, ui, plans, starts, layers, size, total) -> list:
    """Adds the caption layer; returns the subtitle file's cues."""
    if not cfg.get("captions", True):
        return []
    try:
        from . import captions

        options = captions.CaptionOptions.from_cfg(cfg)
        words = _timeline_words(plans, starts)
        _shown, states = captions.plan(words, options)
        # The subtitle file reads better in phrases, whatever is on screen.
        cues = captions.group_words(words)
        layer = captions.caption_layer(states, size, options, total)
        if layer is not None:
            layers.append(layer)
            ui.log(f"💬 Captions: {len(words)} words, {options.style.lower()} style")
        return cues
    except Exception as exc:  # noqa: BLE001
        ui.log(f"⚠️ Couldn't add captions ({exc}); rendering without them.")
        return []


def _soundtrack(cfg, ui, job, plans, starts, total):
    """Voices at their scene starts, music ducked beneath them, sound effects; or None."""
    from . import audio

    voices, speech = [], []
    for plan, start in zip(plans, starts):
        if plan.voice is None:
            continue
        voice = plan.voice
        if plan.voice_len > plan.duration:
            voice = audio.trim_voice(voice, plan.duration)
        voices.append((voice, start))
        speech.append((start, start + min(plan.voice_len, plan.duration)))

    music = None
    music_path = (cfg.get("music_path") or "").strip()
    if cfg.get("music_enabled") and music_path:
        try:
            music = audio.music_track(music_path, total, speech, job.keep)
            ui.log(f"🎵 Background music: {os.path.basename(music_path)}, ducked under the voice")
        except Exception as exc:  # noqa: BLE001 - a bad track shouldn't sink the render
            ui.log(f"⚠️ Couldn't use the music file ({exc}); rendering without music.")
            music = None
    elif cfg.get("music_enabled"):
        ui.log("⚠️ Background music is on but no track is chosen; rendering without music.")

    if cfg.get("sound_effects"):
        from . import cards

        try:
            effects = audio.sound_effects(
                [starts[i] + cards.MARGIN for i, p in enumerate(plans) if p.scene.card], total)
            voices += effects
            ui.log(f"🔊 Sound effects: {len(effects)}")
        except Exception as exc:  # noqa: BLE001 - like music, never sinks a render
            ui.log(f"⚠️ Couldn't add the sound effects ({exc}).")
    return audio.mix_audio(voices, music, total)


def chapter_marks(plans, starts) -> list[tuple[float, str]]:
    """(time, title) of each ``Chapter:`` in the video (4.9.2)."""
    return [(starts[i], plan.scene.chapter) for i, plan in enumerate(plans)
            if getattr(plan.scene, "chapter", None)]


def youtube_chapters(marks) -> list[str]:
    """YouTube's chapter lines ("0:00 Title"): the first at 0:00, each at least 10 s, and at
    least three of them, or none (YouTube ignores a list that breaks its rules)."""
    lines, last = [], None
    for at, (seconds, title) in enumerate(marks):
        seconds = 0.0 if at == 0 else seconds
        if last is not None and seconds - last < 10:
            continue
        last = seconds
        lines.append(f"{int(seconds // 60)}:{int(seconds % 60):02d} {title}")
    return lines if len(lines) >= 3 else []


def _write_chapters(ui, save_path, marks):
    lines = youtube_chapters(marks)
    if not lines:
        return
    try:
        with open(os.path.splitext(save_path)[0] + ".chapters.txt", "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        ui.log(f"📑 Chapters: {len(lines)}, added to the upload text")
    except OSError as exc:
        ui.log(f"⚠️ Couldn't save the chapters ({exc}).")


def _write_side_files(ui, save_path, credits, providers_used, cues):
    if credits:
        try:
            credits_path = footage.write_credits(save_path, credits, providers_used)
            ui.log(f"🎞️ Footage credits saved to {os.path.basename(credits_path)}")
        except OSError as exc:
            ui.log(f"⚠️ Couldn't save the footage credits file ({exc}).")

    if cues:
        from . import captions

        try:
            srt_path = captions.write_srt(save_path, cues)
            ui.log(f"💬 Subtitles saved to {os.path.basename(srt_path)}")
        except OSError as exc:
            ui.log(f"⚠️ Couldn't save the subtitle file ({exc}).")


def thumbnail_moment(cfg, starts):
    """The middle of the scene chosen in the Storyboard, in the video's time, or None.

    The channel-name card, when on, comes first and moves every scene up one.
    """
    scene = cfg.get("thumbnail_scene")
    if scene is None:
        return None
    first = 1 if cfg.get("intro_on") and (cfg.get("intro_text") or "").strip() else 0
    at = scene + first
    return (starts[at] + starts[at + 1]) / 2 if at + 1 < len(starts) else None


def _thumbnail(cfg, ui, save_path, speech, starts=()):
    try:
        from . import projects, thumbedit, thumbnail

        thumb = os.path.splitext(save_path)[0] + ".thumbnail.jpg"
        edited = thumbedit.edited(cfg.get("project_dir"), cfg.get("aspect", "9:16") == "9:16")
        if edited:   # made in the thumbnail editor: used as it is
            from PIL import Image

            with Image.open(edited) as picture:
                picture.convert("RGB").save(thumb, quality=92)
            ui.log(f"🖼️ Thumbnail (your edit) saved to {os.path.basename(thumb)}")
            lines = thumbedit.credits(thumbedit.load(os.path.dirname(edited))[0])
            if lines:   # stock photos on it are credited with the clips
                with open(os.path.splitext(save_path)[0] + ".credits.txt", "a",
                          encoding="utf-8") as fh:
                    fh.write("\nThumbnail photos:\n" + "\n".join(lines) + "\n")
            return
        # Between two spoken lines no caption is on screen: the cleanest frames.
        pauses = [(a_end + b_start) / 2 for (_a, a_end), (b_start, _b) in zip(speech, speech[1:])
                  if b_start - a_end > 0.12]
        title = cfg.get("thumbnail_title") or projects.default_title(cfg.get("script") or "", 60)
        thumbnail.make(save_path, title, thumb, pauses, at=thumbnail_moment(cfg, starts))
        ui.log(f"🖼️ Thumbnail saved to {os.path.basename(thumb)}")
    except Exception as exc:  # noqa: BLE001 - the video is saved either way
        ui.log(f"⚠️ Couldn't make the thumbnail ({exc}).")


def _encode_logger(on_progress, stop):
    """A MoviePy progress logger that reports to the window and obeys Cancel.

    MoviePy's default logger draws a bar on stderr, which does not exist in the
    installed app and used to kill the render. This one writes nowhere. It is
    called for every audio chunk and video frame, which is also the only place
    a running encode can be interrupted.
    """
    from proglog import ProgressBarLogger

    class EncodeLogger(ProgressBarLogger):
        def bars_callback(self, bar, attr, value, old_value=None):
            if stop():
                raise RenderCancelled()
            if attr != "index":
                return
            total = self.bars[bar].get("total") or 0
            if total:
                done = min(value / total, 1.0)
                # The sound is written first and is quick; the frames are the wait.
                on_progress(0.08 * done if bar == "chunk" else 0.08 + 0.92 * done)

    return EncodeLogger()


X264 = "libx264"
NVENC, QSV, AMF = "h264_nvenc", "h264_qsv", "h264_amf"
# The graphics card's own video encoder, first that works: NVIDIA, Intel, AMD. NVENC took a
# 2-minute story's encode from 201 s to 155 s on an RTX 4060 (2026-11-17); the rest of the
# encode is the frames being made in Python, which no encoder changes.
GPU_ENCODERS = (NVENC, QSV, AMF)


@functools.lru_cache(maxsize=None)
def hardware_works(codec: str) -> bool:
    """Whether this PC's ffmpeg can encode with ``codec`` (checked once).

    The bundled ffmpeg always lists all three; only a real test frame shows whether the
    chip and its driver are there. 1080x1920: some chips refuse sizes they can't do.
    """
    from . import mastering

    try:
        mastering.run_ffmpeg(["-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=0.2",
                              "-frames:v", "2", "-c:v", codec, "-f", "null", "-"])
        return True
    except Exception:  # noqa: BLE001 - no chip, no driver, or a locked-down PC
        return False


def encoder(cfg) -> str:
    """The video encoder for this render: the graphics card's if allowed and it works, else
    x264 on the processor."""
    if cfg.get("gpu_encode", True):
        for codec in GPU_ENCODERS:
            if igpu.ON and codec == NVENC:   # the built-in graphics test version
                continue
            if hardware_works(codec):
                if igpu.ON:
                    igpu.note("saving the video", codec)
                return codec
    if igpu.ON:
        igpu.note("saving the video", "the processor (x264), not the built-in graphics")
    return X264


def _encode(video, path, with_audio, bitrate, work_dir, on_progress=lambda f: None,
            stop=lambda: False, codec=X264, log=lambda m: None):
    """Write the video; a graphics card encode that fails part-way is made again with x264."""
    try:
        _write(video, path, with_audio, bitrate, work_dir, on_progress, stop, codec)
    except RenderCancelled:
        raise
    except Exception as exc:  # noqa: BLE001
        if codec == X264:
            raise
        log(f"⚠️ The graphics card couldn't encode ({_one_line(exc, 120)}); "
            "using the normal encoder.")
        _write(video, path, with_audio, bitrate, work_dir, on_progress, stop, X264)


def _write(video, path, with_audio, bitrate, work_dir, on_progress, stop, codec):
    preset = "ultrafast" if bitrate == BITRATE_MAP[DRAFT] else "fast"   # a draft is for checking
    video.write_videofile(
        path,
        codec=codec,
        audio_codec="aac",
        audio=with_audio,
        audio_fps=44100,
        fps=30,
        preset=preset,
        bitrate=bitrate,
        # Without this MoviePy drops TEMP_MPY_wvf_snd.mp3 beside the output.
        temp_audiofile_path=work_dir,
        logger=_encode_logger(on_progress, stop),
    )


def chunk_ranges(starts, every: int, fps: int = FPS) -> list[tuple[float, float]]:
    """(start, end) of each chunk: ``every`` scenes, cut where a scene starts and on a frame,
    so the joined chunks are exactly as long as the video. ``starts`` ends with the total."""
    total = round(starts[-1] * fps) / fps
    cuts = sorted({round(starts[i] * fps) / fps for i in range(every, len(starts) - 1, every)}
                  - {0.0, total})
    edges = [0.0] + [c for c in cuts if 0.0 < c < total] + [total]
    return list(zip(edges, edges[1:]))


def concat_list(paths) -> str:
    """ffmpeg's concat list for ``paths`` (single quotes in a path escaped its way)."""
    return "".join("file '" + path.replace("\\", "/").replace("'", "'\\''") + "'\n"
                   for path in paths)


def _clock(seconds: float) -> str:
    """0:00 style, for the parts of a long video."""
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def _encode_chunks(chunks, shots, shot_layer, overlays, soundtrack, size, encoded, bitrate,
                   work_dir, version, encoding, stop, codec, ui, done_with_sound=None,
                   at_once: int = 1):
    """A video in parts: the sound written once, then each chunk encoded on its own with every
    shot opened only while it shows (compose.Lazy), ``at_once`` parts side by side, then
    ffmpeg joins them without encoding the picture again. ``done_with_sound`` closes the
    voices once the sound is written."""
    import concurrent.futures
    import threading

    from . import compose, mastering

    total = chunks[-1][1]
    args = []
    if soundtrack is not None:
        ui.status("Step 4 of 4: Mixing the sound...")
        sound = os.path.join(work_dir, f"sound_{version}.wav")
        soundtrack.write_audiofile(sound, fps=44100, nbytes=2, codec="pcm_s16le", logger=None)
        args = ["-i", sound, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k",
                "-shortest"]
        if done_with_sound:
            done_with_sound()
    at_once = max(1, min(at_once, len(chunks)))
    done = [0.0] * len(chunks)   # each part's share of the picture made so far
    lock = threading.Lock()

    def progress(at, fraction):
        with lock:
            done[at] = (chunks[at][1] - chunks[at][0]) * fraction
            encoding(sum(done) / total, f" {at_once} parts at once" if at_once > 1 else "")

    def part(at):
        start, end = chunks[at]
        _check(stop)
        ui.log(f"🧩 Part {at + 1} of {len(chunks)}: {_clock(start)} to {_clock(end)}")
        lazy = [compose.Lazy(lambda keep, i=i, shot=shot: shot_layer(i, shot, keep, start),
                             shot.start - start, shot.end - start)
                for i, shot in enumerate(shots) if shot.start < end and shot.end > start]
        try:
            layers = lazy + [o.with_start(o.start - start) for o in overlays
                             if o.start < end and (o.end is None or o.end > start)]
            video = compose.layered(layers, size, end - start)
            path = os.path.join(work_dir, f"part_{version}_{at:03d}.mp4")
            _encode(video, path, False, bitrate, work_dir,
                    lambda f, a=at: progress(a, f), stop, codec, ui.log)
            return path
        finally:
            for layer in lazy:   # a shot that runs on into the next chunk is opened again there
                layer.release()

    with concurrent.futures.ThreadPoolExecutor(at_once) as pool:
        running = [pool.submit(part, at) for at in range(len(chunks))]
        try:
            parts = [job.result() for job in running]   # in order; the first error is raised
        except BaseException:
            for job in running:
                job.cancel()   # parts not started yet never start
            raise
    _check(stop)
    ui.status("Step 4 of 4: Joining the parts...")
    listing = os.path.join(work_dir, f"parts_{version}.txt")
    with open(listing, "w", encoding="utf-8") as fh:
        fh.write(concat_list(parts))
    args = ["-y", "-f", "concat", "-safe", "0", "-i", listing] + args
    mastering.run_ffmpeg(args + ["-c:v", "copy", "-movflags", "+faststart", encoded])
    for path in parts:   # gigabytes for a long video: gone before the next version
        try:
            os.remove(path)
        except OSError:
            pass
    encoding(1.0)


def _timeline_words(plans, starts):
    """Every spoken word as (start, duration, text) on the video's timeline.

    Words a forced Duration: cuts off are dropped, and one straddling the cut
    is shortened, so no caption outlives its voice.
    """
    words = []
    for plan, scene_start in zip(plans, starts):
        limit = min(plan.voice_len, plan.duration)
        for start, length, text in plan.words:
            if start >= limit:
                break
            words.append((scene_start + start, min(length, limit - start), text))
    return words


def _minutes(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min"


def _check_clips(cfg, ui, plans, search, work_dir, stop, check=None):
    """Before anything is made: the Smart writer and the photo model look at each stock
    scene's clips (vidgen.clipcheck), so a clip that shows something else is swapped before
    anyone sees it. Changes ``cfg["clip_choices"]`` and turns scenes into AI pictures.

    Scenes picked in the Storyboard, your files and AI scenes are left alone. Without the
    two models, or with the setting off, nothing happens. ``check``: clipcheck.run (tests).
    """
    if not cfg.get("check_clips"):
        return
    from . import clipcheck, imagegen, photos, scenes as previews, writer

    if check is None:
        if not (writer.installed() and writer.sees()):
            return
        ok, why = writer.ready()
        if not ok or not photos.ready()[0]:
            ui.log(f"⚠️ Stock clips not checked: {why or 'the photo model cannot run'}")
            return
        check = clipcheck.run
    chosen = cfg.get("clip_choices") or {}
    todo = [i for i, p in enumerate(plans)
            if not p.scene.is_local and not p.scene.is_ai and i not in chosen]
    if not todo:
        return
    ui.status("Checking stock clips...")
    began = time.monotonic()
    found = []
    for n, i in enumerate(todo, 1):
        _check(stop)
        ui.status(f"Finding clips... {n} of {len(todo)}")
        found.append(clipcheck.Scene(i, plans[i].scene.visual,
                                     _candidates(plans[i], search, None, 2),
                                     clipcheck.clips_for(plans[i].scene.voice)))

    def tell(what, done, total):
        _check(stop)
        ui.status(f"{what}... {done} of {total}")

    folder = os.path.join(work_dir, "stills")
    ai_ready = imagegen.ready()[0]
    try:
        picked = check(found, folder, ai_ready, should_stop=stop,
                       gpu=bool(cfg.get("writer_gpu")), tell=tell)
    except (writer.Stopped, footage.Stopped, RenderCancelled):
        raise RenderCancelled() from None
    except Exception as exc:  # noqa: BLE001 - a failed check must never stop the video
        ui.log(f"⚠️ Stock clips not checked ({_one_line(exc, 200)}); using the usual picks.")
        return
    if "Pexels" in search.disabled:
        ui.log("⚠️ Pexels stopped answering during the check; Pixabay's clips are used.")

    asked = [s for s in found if picked.get(s.index) and picked[s.index].ask]
    answers = {}
    if asked and cfg.get("ask_clips"):
        items = [{"index": s.index, "visual": s.visual, "voice": plans[s.index].scene.voice,
                  "still": previews.fetch_thumb(picked[s.index].clips[0], folder)
                  if picked[s.index].clips else None} for s in asked]
        answers = cfg["ask_clips"](items)
        if answers is None:
            raise RenderCancelled()
    new = {}
    swapped = made_ai = 0
    for scene in found:
        result = picked.get(scene.index)
        if result is None or not result.clips and not result.ai:
            continue
        if result.ai:
            plans[scene.index].scene = _ai_instead(plans[scene.index].scene)
            made_ai += 1
            continue
        clips = result.clips
        if answers.get(scene.index) == "next" and len(clips) > 1:
            clips = clips[1:] + clips[:1]
        if scene.candidates and clips[0] is not scene.candidates[0]:
            swapped += 1
        new[scene.index] = clips
    cfg["clip_choices"] = {**new, **chosen}   # the Storyboard's picks win
    if made_ai:
        cfg["_ai_total"] = (cfg.get("_ai_total") or 0) + made_ai
        if cfg.get("ai_reuse"):
            cfg["_ai_total"] = min(cfg["_ai_total"], cfg["ai_reuse"])
    ui.log(f"🔎 Checked the clips of {len(found)} scenes in {time.monotonic() - began:.0f} s: "
           f"{swapped} swapped, {made_ai} AI picture{'' if made_ai == 1 else 's'}"
           + (f", {len(asked)} asked about" if asked else ""))


def _stand_in(plan, index, before, cfg, ratio, work_dir, ui, version, search, stop, why):
    """A scene with no stock clip left still gets a picture, rather than sinking the render
    (issue #6): an AI picture if they are installed, else a clip from an earlier scene."""
    from . import imagegen

    ui.log(f"⚠️ Scene {index + 1}: {why}.")
    if imagegen.ready()[0]:
        scene = plan.scene
        plan.scene = _ai_instead(scene)
        if _ai_picture(plan, index, cfg, ratio, work_dir, ui, version, search, stop):
            plan.kind = "still AI picture (no stock clip left)"
            return
        plan.scene = scene
    earlier = [p for p in before if p.sources and p.sources[0].kind == "video"]
    if not earlier:
        raise Exception(str(why))
    if len(earlier) > 1 and before and before[-1] is earlier[-1]:
        earlier = earlier[:-1]   # never the clip the scene just before shows
    plan.parts, plan.sources = 1, list(earlier[index % len(earlier)].sources[:1])
    plan.kind = "stock clip (used again: no other left)"
    ui.log(f"🔁 Scene {index + 1}: using a clip from an earlier scene again.")


def _ai_instead(scene):
    """``scene`` asking for an AI picture in place of stock footage: its Picture: line if it
    has one, else its search words and what is said over them."""
    described = scene.picture or ", ".join(filter(None, [scene.visual, scene.voice]))
    return dataclasses.replace(scene, visual="ai: " + described.replace(":", " "))


def _stock_instead(scene):
    """``scene`` with search words in place of its AI picture, for when none can be made."""
    words = [w for w in re.findall(r"[a-z]+", scene.ai_prompt.lower())
             if len(w) > 2 and w not in footage.STOPWORDS]
    return dataclasses.replace(scene, visual=" ".join(words[:3]) or "abstract background")


def scene_lines(plans) -> list[str]:
    """One Log line per scene: what it shows, and what replaced what when something failed."""
    return [f"🧩 Scene {i + 1}: {plan.kind or 'stock clip'}"
            + (f" ({plan.note})" if plan.note else "") for i, plan in enumerate(plans)]


def _moving_picture(plan, index, cfg, ratio, work_dir, ui, version, ai_before, stop) -> None:
    """Turn the scene's AI picture into a short moving clip, if Moving pictures asks for it.

    Like the picture itself, never sinks a render: on any failure the still stays.
    """
    from . import animate

    choice = cfg.get("animate") or ""
    if cfg.get("style") in ("Blackboard", "Drawing"):
        return   # the scene is drawn from the still picture anyway
    if not animate.wanted(choice, index, ai_before) or plan.sources[0].kind != "image":
        return
    if not animate.installed():
        ui.log("🎞️ Moving pictures are on but not downloaded; the scene keeps its still picture.")
        return
    if cfg.get("ai_images_backend") == "cpu":   # minutes per picture there: hours per clip
        ui.log("🎞️ Moving pictures need the graphics card; the scene keeps its still picture.")
        return
    if cfg.get("resolution") == DRAFT:
        return   # a draft keeps the still: quick, and the timing is the same
    if cfg.get("ai_gpu") == "integrated":
        # Built-in graphics lost the device after 80 s on a laptop (issue #6): the still
        # stays, without the wait.
        if not cfg.get("_moving_said"):
            cfg["_moving_said"] = True
            ui.log("🎞️ Moving pictures need a separate graphics card; built-in graphics "
                   "keep the still picture.")
        return
    if cfg.get("_moving_failed"):
        # It failed earlier in this render: the same settings on the same card would again.
        plan.note = "moving picture skipped: it failed earlier in this video"
        return
    import hashlib

    from . import cache

    # Kept by the picture itself, the prompt and everything that changes the clip.
    store = cache.Cache(cfg.get("cache_root"), "clips")
    try:
        with open(plan.sources[0].path, "rb") as fh:
            still = hashlib.sha1(fh.read(), usedforsecurity=False).hexdigest()
    except OSError:
        still = plan.sources[0].path
    name = cache.key("moving", still, plan.scene.ai_prompt or "", ratio,
                     cfg.get("ai_gpu") == "integrated", animate.FRAMES, animate.GOOD_FRAMES,
                     cfg.get("app_version")) + ".mp4"
    kept = store.get(name)
    if kept:
        ui.log(f"🎞️ Scene {index + 1}: the same picture moved before: reusing that clip")
        plan.parts, plan.sources = 1, [_Source(kept, "video")]
        plan.kind = "moving AI picture"
        return
    clip = os.path.join(work_dir, f"moving_{version}_{index}.avi")
    from . import imagegen

    imagegen.close_server()   # the video model needs the graphics memory it holds
    try:
        moved = animate.make(plan.sources[0].path, plan.scene.ai_prompt or "", ratio, clip,
                             should_stop=stop, log=ui.log,
                             shared=cfg.get("ai_gpu") == "integrated")
        looped = animate.ping_pong(clip, os.path.join(work_dir, f"moving_{version}_{index}.mp4"),
                                   moved.frames - (animate.FRAMES - animate.GOOD_FRAMES))
    except animate.Stopped as exc:
        raise RenderCancelled() from exc
    except Exception as exc:  # noqa: BLE001 - the still picture is a fine scene too
        cfg["_moving_failed"] = True
        ui.log(f"⚠️ Scene {index + 1}: {exc}")
        plan.note = "moving picture failed, the still is used"
        return
    ui.log(f"🎞️ Scene {index + 1}: the picture moves (made in {moved.seconds:.0f} s)")
    plan.parts, plan.sources = 1, [_Source(store.put(name, looped) or looped, "video")]
    plan.kind = "moving AI picture"


def _picture_path(work_dir, version, index) -> str:
    return os.path.join(work_dir, f"ai_{version}_{index}.png")


def _draw(prompt, path, cfg, ratio, ui, stop):
    """One AI picture at ``path`` with this render's settings; imagegen.make's errors."""
    from . import imagegen

    return imagegen.make(prompt, imagegen.size_for(ratio), path,
                         cfg.get("ai_images_look") or imagegen.DEFAULT_LOOK,
                         should_stop=stop, backend=cfg.get("ai_images_backend") or "",
                         log=ui.log, speed=cfg.get("ai_images_speed") or imagegen.BEST,
                         threads=tuple(cfg.get("ai_threads") or (0, 0)),
                         seed=cfg.get("ai_seed") or None, hero=cfg.get("ai_hero") or "")


class _PicturesAhead:
    """The AI pictures drawn on a thread while the voices are made: the graphics card draws
    while the processor speaks. Version 1 only; _ai_picture picks each one up, in order."""

    def __init__(self, indexes, draw, stop):
        import threading

        self.wanted, self.done = set(indexes), {}
        self._quit = threading.Event()
        self._ready = threading.Condition()
        self._thread = threading.Thread(target=self._run, args=(list(indexes), draw, stop),
                                        daemon=True, name="pictures-ahead")
        self._thread.start()

    def _run(self, indexes, draw, stop):
        def stopping():
            return self._quit.is_set() or stop()

        for index in indexes:
            try:
                out = draw(index, stopping)
            except BaseException as exc:  # noqa: BLE001 - handed to _ai_picture
                out = exc
            with self._ready:
                self.done[index] = out
                self._ready.notify_all()
            if stopping():
                break

    def result(self, index, stop):
        """The scene's Made, once drawn; its ImageError or Stopped raised here instead."""
        with self._ready:
            while index not in self.done:
                if stop() or not self._thread.is_alive() and index not in self.done:
                    from . import imagegen

                    raise imagegen.Stopped()
                self._ready.wait(0.2)
            out = self.done[index]
        if isinstance(out, BaseException):
            raise out
        return out

    def close(self):
        self._quit.set()
        self._thread.join(timeout=60)


def _start_pictures_ahead(plans, cfg, ratio, work_dir, ui, stop):
    """Start drawing the render's AI pictures now, before the voices, where that is safe:
    a graphics card (on the processor both would fight for the same cores), no My voice
    (it uses the card too), no moving pictures (their model needs the card's memory)."""
    from . import imagegen

    ready = cfg.get("ai_pictures") or {}
    indexes = [i for i, p in enumerate(plans) if p.scene.is_ai and i not in ready]
    if cfg.get("ai_reuse"):
        indexes = indexes[:cfg["ai_reuse"]]   # the rest reuse these (_ai_picture)
    if (not indexes or cfg.get("resolution") == DRAFT or cfg.get("animate")
            or cfg.get("ai_images_backend") == imagegen.CPU
            or voices.persona(cfg.get("voice")).id == voices.MY_VOICE
            or not imagegen.ready()[0]):
        return
    imagegen.serve()
    by_index = {i: plans[i].scene.ai_prompt for i in indexes}

    def draw(index, stopping):
        ui.log(f"🎨 Scene {index + 1}: drawing its AI picture while the voices are made...")
        return _draw(by_index[index], _picture_path(work_dir, 1, index), cfg, ratio, ui,
                     stopping)

    cfg["_ahead"] = _PicturesAhead(indexes, draw, stop)


def _ai_picture(plan, index, cfg, ratio, work_dir, ui, version, search, stop) -> bool:
    """Make the scene's AI picture and use it as the scene's footage.

    False when it could not be made and stock footage should be used instead:
    like captions and music, an AI picture never sinks a render.
    """
    from . import imagegen

    # A picture already made in the Storyboard is the one the user looked at: use it.
    ready_made = (cfg.get("ai_pictures") or {}).get(index)
    if version == 1 and ready_made and os.path.isfile(ready_made):
        ui.log(f"🎨 Scene {index + 1}: using the AI picture from the Storyboard")
        plan.parts, plan.sources = 1, [_Source(ready_made, "image")]
        return True
    if cfg.get("resolution") == DRAFT and search.providers:
        plan.note = "draft: a stock clip stands in for the AI picture"
        return False   # minutes per picture would defeat a quick check
    # On a slow PC the user may have chosen to make a few pictures and use them again.
    made_here = cfg.setdefault("_ai_made", [])
    reuse = cfg.get("ai_reuse") or 0
    if reuse and len(made_here) >= reuse:
        again = made_here[cfg.setdefault("_ai_reused", 0) % reuse]
        cfg["_ai_reused"] += 1
        ui.log(f"🎨 Scene {index + 1}: using an AI picture made for an earlier scene")
        plan.parts, plan.sources = 1, [_Source(again, "image")]
        return True
    path = _picture_path(work_dir, version, index)
    speed = cfg.get("ai_images_speed") or imagegen.BEST
    ahead = cfg.get("_ahead") if version == 1 else None
    try:
        if ahead is not None and index in ahead.wanted:
            made = ahead.result(index, stop)   # drawn while the voices were made
        else:
            ui.log(f"🎨 Scene {index + 1}: making an AI picture of '{plan.scene.ai_prompt}'...")
            made = _draw(plan.scene.ai_prompt, path, cfg, ratio, ui, stop)
    except imagegen.Stopped as exc:
        raise RenderCancelled() from exc
    except imagegen.ImageError as exc:
        if not search.providers:
            raise Exception(f"Scene {index + 1}: {exc}") from exc
        ui.log(f"⚠️ {exc} Using stock footage for scene {index + 1}.")
        plan.note = "AI picture failed, a stock clip is used"
        return False
    made_here.append(path)
    if cfg.get("project_dir"):
        # The work dir is deleted after the render; the project keeps the picture.
        from . import projects

        look = cfg.get("ai_images_look") or imagegen.DEFAULT_LOOK
        keep = projects.picture_file(cfg["project_dir"], imagegen.picture_key(
            plan.scene.ai_prompt, look, ratio, cfg.get("ai_hero"), cfg.get("ai_seed")))
        try:
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            shutil.copyfile(path, keep)
        except OSError as exc:
            ui.log(f"⚠️ Couldn't keep the picture in the project ({exc}).")
    ui.ai_speed(made.seconds, speed)
    left = max((cfg.get("_ai_total") or 0) - len(made_here), 0)
    ui.log(f"🎨 Picture made in {made.seconds:.0f} s"
           + (f" · {left} more to make, about {_minutes(made.seconds * left)} left" if left else ""))
    if made.backend == imagegen.CPU and cfg.get("ai_images_backend") != imagegen.CPU:
        # The card failed and the processor worked: don't pay for that failure again,
        # in this video's other scenes or the next video.
        cfg["ai_images_backend"] = imagegen.CPU
        ui.ai_backend(imagegen.CPU)
    plan.parts, plan.sources = 1, [_Source(path, "image")]
    return True


DOWNLOADS = 3   # stock clips fetched and cut at the same time
AHEAD = 20      # stock scenes searched and queued ahead of the one being made (4.9.2)


def _parts(plan) -> int:
    """How many clips a stock scene uses: two for a long line, cut at the middle."""
    return 2 if (plan.scene.duration is None and plan.voice_len > LONG_SCENE) else 1


def _candidates(plan, search, preferred, wanted):
    """The clips to try for a stock scene, in order: the user's picks, then the best matches."""
    query = plan.scene.visual
    picked = [c for c in (preferred or []) if c.key not in search.used]
    seen = {c.key for c in picked}
    # The top results, the one whose description fits the scene best first.
    found = footage.rank(search.find(query, max(RANKED, wanted + SPARE_CANDIDATES)), query,
                         plan.scene.voice or "")
    return picked + [c for c in found if c.key not in seen]


class _StockFetch:
    """Stock clips downloaded and cut in the background, ``pool`` workers at a time.

    ``start`` queues each stock scene's first choices in scene order, skipping a clip an
    earlier scene will take, as the scene loop would. ``get`` then hands over a queued
    clip (waiting for it if needed) or fetches one that wasn't queued, such as a spare
    after a failed download.
    """

    def __init__(self, store, frame, smart, work_dir, stop, pool):
        self.store, self.frame, self.smart = store, frame, smart
        self.work_dir, self.stop, self.pool = work_dir, stop, pool
        self.queued = {}

    def _ready(self, url):
        from . import cache, clips

        return clips.ready(url, self.frame, self.smart, self.store, self.work_dir,
                           cache.key(url)[:12], self.stop)

    def start(self, plans, search, choices, ahead=None):
        """Queue the first ``ahead`` scenes (AHEAD); the scene loop calls fill() for more, so a
        10 minute video doesn't search all 150 scenes at once (the sites' rate limits)."""
        self.plans, self.search, self.choices = plans, search, choices
        self.taken, self.next = set(), 0
        self.fill(AHEAD if ahead is None else ahead)

    def fill(self, upto):
        """Search and queue the scenes before ``upto`` that aren't queued yet."""
        while self.next < min(upto, len(self.plans)):
            i, plan = self.next, self.plans[self.next]
            self.next += 1
            if plan.scene.is_local or plan.scene.is_ai:
                continue
            wanted = _parts(plan)
            try:
                candidates = _candidates(plan, self.search, self.choices.get(i), wanted)
            except Exception:  # noqa: BLE001 - the scene loop searches again and reports it
                continue
            for candidate in [c for c in candidates if c.key not in self.taken][:wanted]:
                self.taken.add(candidate.key)
                self.queued[candidate.url] = self.pool.submit(self._ready, candidate.url)

    def get(self, url) -> dict:
        future = self.queued.pop(url, None)
        return future.result() if future else self._ready(url)


class NoFootage(Exception):
    """No stock clip is left for a scene (issue #6: "tiramisu")."""


def _acquire_stock(plan, index, search, ui, credits, providers_used, preferred, previous,
                   stop, stock):
    """Search and download the clip(s) for one stock scene.

    ``preferred`` are clips the user picked in the scene preview, best first;
    they are tried before the search's own results. ``previous`` are this
    scene's clips from an earlier version, reused if nothing new can be found.
    ``stock`` (a _StockFetch) has usually started the download already.
    """
    query = plan.scene.visual
    wanted = plan.parts
    candidates = _candidates(plan, search, preferred, wanted)
    for candidate in candidates:
        if len(plan.sources) == wanted:
            break
        _check(stop)
        ui.log(
            f"⬇️ Downloading {candidate.provider} clip "
            f"({candidate.width}x{candidate.height})..."
        )
        try:
            got = stock.get(candidate.url)
        except footage.Stopped:
            raise
        except Exception as exc:  # noqa: BLE001 - try the next result instead
            ui.log(f"⚠️ That download failed ({exc.__class__.__name__}); trying another clip.")
            continue
        search.mark_used(candidate)
        plan.sources.append(_Source(got["path"], "video", got["original"], got["motion"],
                                    tuple(got["focus"]) if got.get("focus") else None, True))
        providers_used.add(candidate.provider)
        credits.append(f"Scene {index + 1}: {candidate.credit()}")
        plan.kind = plan.kind or f"stock clip ({candidate.provider})"
        ui.log(f"🎞️ {candidate.credit()}")

    if not plan.sources and previous:
        plan.sources = list(previous)
        ui.log(f"⚠️ No other clip found for '{query}'; this version reuses the same one.")
    if not plan.sources:
        raise NoFootage(search.explain_failure(query))
    if len(plan.sources) < wanted:
        ui.log(f"⚠️ Only one clip found for '{query}'; the scene uses it throughout.")
        plan.parts = len(plan.sources)
    elif wanted == 2:
        ui.log(f"✂️ Long line - cutting between two clips of '{query}'.")
