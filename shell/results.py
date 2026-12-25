"""Your video is ready, Make a copy and Translate behind the app (5.8). The video plays inside the window: the app
reads ffmpeg's frames itself, this only gets the sound and the sizes ready."""
import os
import threading

import storyboard as sb

_writing = set()     # projects whose title, description and tags are still being written
_sounds = {}         # video -> its sound as a WAV, for as long as the app is open
_busy = {}           # tab -> the translation that runs there


def _thread(fn, *args):
    def run():
        try:
            fn(*args)
        except Exception:  # noqa: BLE001 - in the engine log
            import traceback
            traceback.print_exc()
    threading.Thread(target=run, daemon=True).start()


# --- the text to post it with ---------------------------------------------------------------------------------
def expect(pid, on=True):
    """A video of this project is being made: its text comes after it (the page says "Writing them...")."""
    (_writing.add if on else _writing.discard)(pid)


def write_post(msg, stop, pid, script, videos):
    """Title, description and tags, by the Smart writer or from the first line; kept beside the video and in the
    project (5.7's make_upload_text)."""
    import gui.base as base
    from vidgen import writer
    from vidgen.script import ScriptError

    st, upload = base.load_settings(), None
    if st.get("writer_mode") == "Smart writer" and writer.ready()[0]:
        try:
            with writer.Session(stop.is_set, gpu=bool(st.get("writer_gpu"))) as session:
                upload = session.upload_text(script)
        except Exception as exc:  # noqa: BLE001 - the plain version is still useful
            print("upload text:", repr(exc))
    try:
        upload = upload or writer.upload_fallback(script)
    except ScriptError:
        expect(pid, False)
        sb.core.send(msg, type="post_text", project=pid, post=None)
        return
    try:   # a long video's chapters
        with open(os.path.splitext(videos[0])[0] + ".chapters.txt", encoding="utf-8") as fh:
            upload = writer.with_chapters(upload, fh.read().split("\n")[:-1])
    except OSError:
        pass
    for video in videos:
        try:
            with open(os.path.splitext(video)[0] + ".upload.txt", "w", encoding="utf-8") as fh:
                fh.write(writer.upload_file_text(upload))
        except OSError as exc:
            sb.core.log(msg, f"⚠️ The text to post couldn't be saved: {exc}")
    sb.update_project(pid, lambda data: data.update(upload=upload), touch=False)
    expect(pid, False)
    sb.core.send(msg, type="post_text", project=pid, post=_post(upload))


def _post(upload):
    if not isinstance(upload, dict):
        return None
    return [str(upload.get("title") or ""), str(upload.get("description") or ""), ", ".join(upload.get("tags") or [])]


# --- the page ---------------------------------------------------------------------------------------------------
def _clock(seconds):
    seconds = int(round(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def _poster(path, size, length):
    """A still of the video, big enough to stay sharp on the page; made once per file."""
    import hashlib
    import gui.base as base
    from vidgen import preview

    name = hashlib.sha1(f"{path}|{os.path.getmtime(path)}".encode(), usedforsecurity=False).hexdigest()[:16]
    out = os.path.join(base.THUMB_DIR, f"made_{name}.jpg")
    if not os.path.isfile(out):
        os.makedirs(base.THUMB_DIR, exist_ok=True)
        preview.poster(path, preview.fit(size, (960, 960)), at=min(1.0, length / 2)).convert("RGB").save(out, "JPEG", quality=90)
    return out


def open_(msg):
    """{project}: its videos, what to post with them, and the tip about a free key."""
    _thread(_open, msg)


def _open(msg):
    import gui.base as base
    from vidgen import preview, projects

    pid = msg.get("project") or ""
    data = projects.load(pid)
    if data is None:
        sb.core.send(msg, type="made_gone", project=pid)
        return
    found = []
    for path in data.get("videos") or []:
        if not os.path.isfile(path):
            continue
        item = {"path": path, "file": os.path.basename(path), "length": "", "wide": False, "poster": "", "folder": _folder(path),
                "thumb": os.path.isfile(os.path.splitext(path)[0] + ".thumbnail.jpg")}
        try:
            width, height, length = preview.probe(path)
            item.update(length=_clock(length), wide=width > height, w=width, h=height, poster=_poster(path, (width, height), length))
        except Exception as exc:  # noqa: BLE001 - the video is there either way: no picture, no Play in the page
            print("result picture:", repr(exc))
        found.append(item)
    if not found:
        sb.core.send(msg, type="made_gone", project=pid)
        return
    both = len(found) == 2 and found[0]["wide"] != found[1]["wide"]
    st = base.load_settings()
    sb.core.send(msg, type="made", project=pid, title=data.get("title") or "Untitled video", videos=found,
                 names=[("Wide" if v["wide"] else "Tall") for v in found] if both else [f"Version {n}" for n in range(1, len(found) + 1)],
                 both=both, writing=pid in _writing, post=_post(data.get("upload")), language=data.get("language") or "",
                 tip=bool(st.get("key_tip")) and not (st.get("api_key") or st.get("pixabay_key")))


def _folder(path):
    return os.path.basename(os.path.dirname(path)) or os.path.dirname(path)


def sound(msg):
    """Play: {path}. The sound as a WAV, then the app starts sound and pictures together."""
    _thread(_sound, msg)


def _sound(msg):
    import gui.base as base
    from vidgen import mastering, preview

    path = msg.get("path") or ""
    if not os.path.isfile(path):
        sb.core.send(msg, type="made_play", path=path, error="This video can't be found any more.")
        return
    wav = _sounds.get(path) or ""
    if not wav or not os.path.isfile(wav):
        os.makedirs(base.PREVIEW_DIR, exist_ok=True)
        wav = os.path.join(base.PREVIEW_DIR, f"result_{os.getpid()}_{next(sb._names)}.wav")
        try:
            preview.extract_audio(path, wav)
            _sounds[path] = wav
        except Exception:  # noqa: BLE001 - a silent video still plays
            wav = ""
    try:
        width, height, length = preview.probe(path)
    except Exception as exc:  # noqa: BLE001 - a broken file: said on the page, or its Play would wait for ever
        print("result play:", repr(exc))
        sb.core.send(msg, type="made_play", path=path, error="This video can't be played here. Try Open in player.")
        return
    w, h = preview.fit((width, height), (960, 960))
    sb.core.send(msg, type="made_play", path=path, sound=wav, ffmpeg=mastering.ffmpeg_exe(), w=w, h=h, fps=preview.FPS, seconds=length)


def thumbnail(msg):
    """Its thumbnail, in the PC's own picture viewer: {path} of the video."""
    path = os.path.splitext(msg.get("path") or "")[0] + ".thumbnail.jpg"
    if os.path.isfile(path):
        os.startfile(path)


def no_tip(_msg):
    import prefs

    prefs._remember({"key_tip": False})


# --- Make a copy ---------------------------------------------------------------------------------------------------
def _project(msg):
    """The video as it is now, with what was typed last in an open Storyboard."""
    from vidgen import projects

    pid = msg.get("project") or ""
    for entry in list(sb.boards_.values()):
        if entry["project"] == pid:
            sb.flush(entry)
    return projects.load(pid)


def _voices(language=None):
    from vidgen import voices

    labels = set(voices.labels())
    return [[p.id, p.label] for p in voices.CATALOG if p.label in labels and (language is None or p.language == language)]


def copy_page(msg):
    """{project}: the shape and the voice it has, and what another shape costs."""
    import asks
    import gui.base as base
    from vidgen import voices
    from vidgen.script import ScriptError, parse_script

    data = _project(msg)
    if data is None:
        sb.core.send(msg, type="copy_page", project=msg.get("project") or "", gone=True)
        return
    st = dict(base.load_settings(), **{k: v for k, v in (data.get("settings") or {}).items() if v is not None})
    try:
        pictures = sum(s.is_ai for s in parse_script(data["script"]))
    except ScriptError:
        pictures = 0
    wait = asks.minutes(asks.seconds_each(st) * pictures)
    who = voices.persona(st.get("voice") or voices.DEFAULT_ID)
    sb.core.send(msg, type="copy_page", project=data["id"], title=data.get("title") or "Untitled video", gone=False,
                 wide=st.get("aspect") == "16:9", voice=who.id, voices=_voices(),
                 same="The original is kept as it is." + (" Its AI pictures are used again, so the copy is quick to make." if pictures else ""),
                 other=(f"A new shape needs new AI pictures: {pictures} to make, {wait}. Stock clips are searched again."
                        if pictures else "The original is kept as it is. Stock clips are searched again."))


def copy_make(msg):
    """{project, wide, voice, make}: the copy, opened in the Storyboard (and made, with ``make``)."""
    from vidgen import projects, voices

    if _project(msg) is None:
        sb.core.send(msg, type="copy_page", project=msg.get("project") or "", gone=True)
        return
    try:
        new = projects.copy(msg["project"])
    except OSError as exc:
        sb.core.send(msg, type="copy_failed", text=f"The copy couldn't be made: {exc.strerror or exc}.")
        return
    changes = {"aspect": "16:9" if msg.get("wide") else "9:16", "voice": voices.persona(msg.get("voice")).id}
    sb.update_project(new, lambda data: data.update(settings=dict(data.get("settings") or {}, **changes)))
    sb.core.send(msg, type="copy_made", project=new, make=bool(msg.get("make")))


# --- Translate -------------------------------------------------------------------------------------------------------
def translate_page(msg):
    import gui.base as base
    from vidgen import voices, writer

    data = _project(msg)
    if data is None:
        sb.core.send(msg, type="translate_page", project=msg.get("project") or "", gone=True)
        return
    was = voices.persona((data.get("settings") or {}).get("voice") or base.load_settings().get("voice"))
    ok, why = writer.ready()
    sb.core.send(msg, type="translate_page", project=data["id"], title=data.get("title") or "Untitled video", gone=False,
                 languages=[[lang, voices.for_language(lang, was).short, _voices(lang)] for lang in voices.LANGUAGES],
                 note="" if ok else f"Translating needs the Smart writer. {why}")


def translate(msg):
    """{project, language, voice}: a copy with its lines in the language, opened in the Storyboard to be read first."""
    from vidgen import voices, writer
    from vidgen.script import ScriptError, parse_script
    import gui.base as base

    tab, language, data = msg.get("tab"), msg.get("language"), _project(msg)

    def say(text, tone="", busy=False):
        sb.core.send(msg, type="translate_say", project=msg.get("project") or "", text=text, tone=tone, busy=busy)
    if tab in _busy:
        return
    if data is None:
        sb.core.send(msg, type="translate_page", project=msg.get("project") or "", gone=True)
        return
    ok, why = writer.ready()
    if not ok or language not in voices.LANGUAGES:
        say(f"Translating needs the Smart writer. {why}" if not ok else "Pick a language first.", "bad")
        return
    try:
        lines = [scene.voice for scene in parse_script(data["script"]) if scene.voice]
    except ScriptError as exc:
        say(str(exc), "bad")
        return
    if not lines:
        say("This video has no spoken lines to translate.", "bad")
        return
    st, jid, result = base.load_settings(), msg["id"], {}
    _busy[tab] = jid
    doing = f"The Smart writer is translating {len(lines)} line{'' if len(lines) == 1 else 's'} into {language}..."
    say("Waiting for its turn..." if sb.core._line else doing, busy=True)

    def work(m):
        stop = sb.core._stops.setdefault(jid, threading.Event())
        if jid in sb.core._cancelled:
            stop.set()
        say(doing, busy=True)
        try:
            with writer.Session(stop.is_set, gpu=bool(st.get("writer_gpu"))) as session:
                result["lines"] = session.translate(lines, language)
        except writer.Stopped:
            pass
        except Exception as exc:  # noqa: BLE001 - said on the page
            result["error"] = str(exc)
        finally:
            sb.core._stops.pop(jid, None)

    def run():
        sb.core.run_heavy(dict(msg), work, quiet=True)
        sb.post(_translated, msg, language, lines, result, say)
    threading.Thread(target=run, daemon=True).start()


def _translated(msg, language, lines, result, say):
    import gui.base as base
    from vidgen import board as boards, projects, voices
    from vidgen.script import ScriptError, parse_script

    if _busy.get(msg.get("tab")) != msg["id"]:   # the tab was closed
        return
    del _busy[msg["tab"]]
    if "lines" not in result:
        say(result.get("error") or "Stopped. Nothing was changed.", "bad" if "error" in result else "")
        return
    data = _project(msg)   # read again: it may have been deleted or changed meanwhile
    try:
        if data is None:
            raise ScriptError("This video can't be found any more.")
        if [s.voice for s in parse_script(data["script"]) if s.voice] != lines:
            raise ScriptError("The script changed while it was translated. Press Translate again.")
        script = boards.with_lines(data["script"], result["lines"])
        new = projects.copy(data["id"])
    except (ScriptError, OSError, ValueError) as exc:
        say(str(exc), "bad")
        return
    was = voices.persona((data.get("settings") or {}).get("voice") or base.load_settings().get("voice"))
    chosen = msg.get("voice")
    voice = chosen if chosen in [v[0] for v in _voices(language)] else voices.for_language(language, was).id

    def change(now):
        now.pop("upload", None)   # it was in the other language
        now.update(script=script, language=language, title=f"{data.get('title') or 'Untitled video'} ({language})",
                   settings=dict(now.get("settings") or {}, voice=voice))
    sb.update_project(new, change)
    say("", busy=False)
    sb.core.send(msg, type="translated", project=new)


def translated_note(msg):
    """The copy is open in the Storyboard: what to do first is said there."""
    entry = sb.here(msg)
    language = entry["data"].get("language") if entry else ""
    if language:
        sb.say(msg, f"Translated into {language} by the Smart writer. Read the lines and fix any mistakes, then press Make video.", "warn")


def translate_stop(msg):
    if msg.get("tab") in _busy:
        sb.core.cancel(_busy[msg["tab"]])


def close(msg):
    jid = _busy.pop(msg.get("tab"), None)
    if jid:
        sb.core.cancel(jid)


def finish():
    """The app closes: the sounds made for playing here go."""
    for wav in _sounds.values():
        try:
            os.remove(wav)
        except OSError:
            pass


sb.COMMANDS.update(made_open=open_, made_sound=sound, made_thumb=thumbnail, made_no_tip=no_tip, copy_page=copy_page,
                   copy_make=copy_make, translate_page=translate_page, translate=translate, translate_stop=translate_stop,
                   translated_note=translated_note)
