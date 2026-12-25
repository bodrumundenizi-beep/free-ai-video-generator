"""A few questions and Your script behind the app (5.8): 5.7's "New from text" window as two pages. The answers
are picked from the text by rules at once, then by the Smart writer when it is there; an answer the user changed
is never changed back. The script is kept as a video only when it is opened in the Storyboard."""
import os
import threading

import storyboard as sb

pages = {}    # tab -> what its two pages hold
KEYS = ("content", "age", "platform", "length", "aspect", "mode")


def _saved():
    import gui.base as base

    return base.load_settings()


def _audience(p):
    from vidgen import draft

    return draft.Audience(p["content"], p["age"], p["platform"], p["style"])


def _smart(p):
    return p["mode"] == "Smart writer"


def _needs_download(p):
    """The writer isn't there, or there are photos and its photo part isn't."""
    from vidgen import writer

    return _smart(p) and writer.runtime_path() is not None and (
        not writer.installed() or (bool(p["photos"]) and not writer.sees()))


# --- what the app shows ------------------------------------------------------------------------------------
def _hint(p):
    """(What the chosen writer does, the button's words)."""
    from vidgen import writer
    import gui.base as base

    if _needs_download(p):
        size = base.writer_size()
        if writer.installed():
            return (f"To look at your photos the Smart writer needs its photo part, a one-time download of {size} "
                    f"({writer.VISION.name}, {writer.VISION.licence} licence). Your photos are never sent anywhere."), f"Download ({size})"
        model = writer.current()
        return (f"The Smart writer is a one-time download of {size} ({model.name}, {model.licence} licence). After that it "
                "runs on this PC: your text is never sent anywhere."), f"Download ({size})"
    if _smart(p):
        return ("Rewrites your text to fit the length and picks what to show. Takes 10 to 60 seconds; a long video a "
                "minute or two."), "Write the script"
    return "Keeps your words exactly as written and splits them into scenes. It is instant.", "Write the script"


def _count(p):
    from vidgen import draft

    found = draft.analyse(p["text"], padding=_saved()["padding"])
    parts = [f"{found.words} words", f"{found.sentences} sentence{'' if found.sentences == 1 else 's'}",
             f"about {round(found.seconds)} s read in full"]
    if found.topics:
        parts.append("about: " + ", ".join(found.topics[:4]))
    return "  ·  ".join(parts)


def _shows(scene):
    """What a scene of the script shows, in a few words."""
    if scene.is_local:
        text = "Your photo"
    elif scene.is_ai:
        text = "AI picture: " + " ".join(scene.ai_prompt.replace("{hero}", "the hero").split())
    else:
        text = "Clip: " + scene.visual
    return text + (f"  ·  Card: {scene.card}" if scene.card else "")


def _script(p):
    from vidgen import draft, voices
    from vidgen.script import parse_script

    result = p["result"]
    if result is None:
        return None
    count, longer = len(result.dropped), result.longer
    return {"by": f"Written by the {result.source} from your text." if result.source == "Smart writer"
            else "Your own words, split into scenes by Quick split.",
            "smart": result.source == "Smart writer",
            "line": f"{len(result.scenes)} scene{'' if len(result.scenes) == 1 else 's'}  ·  about {round(result.seconds)} s  ·  "
                    f"{voices.persona(result.voice).short}  ·  {'Tall' if p['aspect'] == '9:16' else 'Wide'}",
            "note": f"{p['note']} This script was made with Quick split instead." if p["note"] else "",
            "scenes": [[s.voice or "(no words)", _shows(s)] for s in parse_script(result.script)],
            "left": f"Left out to fit {result.length}: {count} sentence{'' if count == 1 else 's'}" if count else "",
            "longer": "" if not count else "Keep everything" if longer == draft.KEEP_ALL else f"Use {longer} and keep everything",
            "dropped": [[index, sentence] for index, sentence in result.dropped]}


def push(p):
    from vidgen import draft

    if pages.get(p["tab"]) is not p:
        return
    hint, button = _hint(p)
    sb.core.send({"tab": p["tab"]}, type="draft", view=p["view"], gen=p["gen"], reason=p["reason"], count=p["count"],
                 kinds=list(draft.CONTENT), ages=list(draft.AGES), platforms=list(draft.PLATFORMS), lengths=list(draft.LENGTHS),
                 **{k: p[k] for k in KEYS}, hint=hint, button=button, busy=p["busy"], share=p["share"], doing=p["doing"],
                 error=p["error"], bad=p["bad"], script=_script(p))


def _busy(p, text, share=None):
    p.update(busy=text, share=share)
    push(p)


# --- the questions --------------------------------------------------------------------------------------------
def open_(msg):
    """Classic's button without "Make it straight away": {text, photos, template, style}."""
    from vidgen import draft

    text, st = (msg.get("text") or "").strip(), _saved()
    if not text:
        sb.core.send(msg, type="draft_refused", text="Paste or type some text first.")
        return
    try:
        sb.core.check_ready(st, render=False)
    except sb.core.NoKey as exc:
        sb.core.send(msg, type="draft_refused", text=str(exc))
        sb.core.send(msg, type="open_page", page="welcome")
        return
    close(msg)
    name = msg.get("template") or ""
    template = draft.TEMPLATES.get(name)
    last = draft.Audience(st["audience_content"], st["audience_age"], st["audience_platform"])
    p = pages[msg["tab"]] = {
        "tab": msg["tab"], "gen": next(sb._names), "text": text, "photos": msg.get("photos") or [], "template": template,
        "style": template.audience.style if template else "", "picks": {"style": msg.get("style") or ""},
        "content": last.content, "age": last.age, "platform": last.platform, "length": last.length, "aspect": last.aspect,
        "mode": st.get("writer_mode") or "Smart writer", "reason": "", "count": "", "view": "questions", "own": set(),
        "busy": "", "share": None, "doing": "", "error": "", "bad": False, "job": "", "result": None, "keep": set(),
        "note": "", "project": "", "looked": set()}
    p["count"] = _count(p)
    if template:   # it answers the questions itself; they are shown, to change
        a = template.audience
        p.update(content=a.content, age=a.age, platform=a.platform, length=template.length, aspect=a.aspect,
                 reason=f"These answers come with the {name} template. Change any of them, then the script is written.")
    else:
        _answers(p, draft.suggest(text, last, st["padding"]))
    push(p)
    ready = _smart(p) and _writer_ready()[0]
    if not template and (ready or _blank_photos(p)):
        _start(msg, p, "suggest")


def _writer_ready():
    from vidgen import writer

    return writer.ready()


def _answers(p, found):
    """The answers picked from the text; what the user picked meanwhile stays."""
    for key, value in (("content", found.audience.content), ("age", found.audience.age), ("length", found.length)):
        if key not in p["own"]:
            p[key] = value
    p["reason"] = "These answers were picked from your text. Change any of them, then the script is written."


def set_(msg):
    """An answer was changed: {key, value}. Where it goes suggests a length and a shape (5.7)."""
    p, key, value = pages.get(msg.get("tab")), msg.get("key"), msg.get("value")
    from vidgen import draft

    given = {"content": draft.CONTENT, "age": draft.AGES, "platform": draft.PLATFORMS, "length": draft.LENGTHS,
             "aspect": ("9:16", "16:9"), "mode": ("Smart writer", "Quick split")}
    if not p or value not in given.get(key, ()) or p["doing"] == "write":
        return
    p[key] = value
    p["own"].add(key)
    p["error"] = ""
    if key == "platform":
        p.update(length=_audience(p).length, aspect=_audience(p).aspect)
        p["own"] |= {"length", "aspect"}
    push(p)


def view(msg):
    """Back from the script to the questions, or forward again."""
    p = pages.get(msg.get("tab"))
    if p and msg.get("view") in ("questions", "script"):
        p["view"] = msg["view"]


# --- the Smart writer, in the line with the other heavy work --------------------------------------------------
def _blank_photos(p):
    from vidgen import photos

    return [s for s in p["photos"] if not (s.get("about") or "").strip() and s["path"] not in p["looked"]] \
        if p["photos"] and photos.ready()[0] else []


def _start(msg, p, what):
    """``what``: "suggest" (answers from the text) or "write" (the script)."""
    from vidgen import draft, writer
    from vidgen.script import ScriptError

    st, jid, result = _saved(), msg["id"], {}
    first = "Looking at your photos..." if _blank_photos(p) else ""
    then = "The Smart writer is reading your text..." if what == "suggest" else \
        "The Smart writer is writing your script. This takes 10 to 60 seconds..."
    p.update(job=jid, doing=what, error="", bad=False)
    _busy(p, "Waiting for its turn..." if sb.core._line else first or then)
    args = (p["text"], _audience(p), p["length"], st["padding"])
    cards, smart = p["template"].cards if p["template"] else bool(st.get("auto_cards")), _smart(p)
    shots = [dict(s) for s in p["photos"]]

    def tell(text, share=None):
        sb.post(lambda: p["job"] == jid and _busy(p, text, share))

    def work(m):
        stop = sb.core._stops.setdefault(jid, threading.Event())
        if jid in sb.core._cancelled:
            stop.set()
        try:
            tell(first or then)
            seen = sb.core.own_photos(dict(m, photos=shots), stop, st)
            result["about"] = {s.path: s.about for s in seen if s.about}
            if not smart or not writer.ready()[0]:
                return
            tell(then)
            with writer.Session(stop.is_set, gpu=bool(st.get("writer_gpu"))) as session:
                if what == "suggest":
                    result["found"] = session.suggest(args[0], args[1], args[3])
                else:
                    result["script"] = session.write(*args, cards, sb.core.ai_mode(st), bool(st.get("web_facts")), photos=seen,
                                                     progress=lambda text, share: tell(text, share))
                if getattr(session, "gpu_failed", False):
                    sb.core.log(m, "⚠️ The graphics card could not be used for the Smart writer, so it ran on the processor.")
        except writer.Stopped:
            result["stopped"] = True
        except (writer.WriterError, draft.DraftError, ScriptError) as exc:
            result["error"] = str(exc)
        except Exception as exc:  # noqa: BLE001 - the user's own words still make a script
            import traceback
            traceback.print_exc()
            result["error"] = f"The Smart writer hit an unexpected problem ({type(exc).__name__})."
        finally:
            sb.core._stops.pop(jid, None)

    def run():
        sb.core.run_heavy(dict(msg), work, quiet=True)
        sb.post(_done, p, jid, what, result)
    threading.Thread(target=run, daemon=True).start()


def _done(p, jid, what, result):
    if pages.get(p["tab"]) is not p or p["job"] != jid:
        return
    p.update(job="", doing="", busy="", share=None)
    if result.get("about"):   # what is in the photos: beside them on the Classic page too, if nothing was typed there
        for shot in p["photos"]:
            shot["about"] = shot.get("about") or result["about"].get(shot["path"], "")
        sb.core.send({"tab": p["tab"]}, type="photos_about", found=[[k, v] for k, v in result["about"].items()])
    p["looked"] |= {s["path"] for s in p["photos"]}
    if "found" in result:
        _answers(p, result["found"])
    elif "script" in result:
        p.update(result=result["script"], note="", view="script", project="")
    elif what == "write" and not result.get("stopped") and "error" in result:
        _quick(p, result["error"])
        return
    push(p)


# --- writing --------------------------------------------------------------------------------------------------
def write(msg):
    p = pages.get(msg.get("tab"))
    if not p or p["doing"] == "write" or p["doing"] == "download":
        return
    if p["doing"]:   # still reading the text: the answers are the user's now
        sb.core.cancel(p["job"])
        p["job"] = p["doing"] = ""
    p["keep"] = set()
    if not _smart(p):
        if _blank_photos(p):
            _start_quick(msg, p)
        else:
            _quick(p)
    elif _needs_download(p):
        _download(msg, p)
    else:
        ok, why = _writer_ready()
        if ok:
            _start(msg, p, "write")
        else:
            _quick(p, why)


def _start_quick(msg, p):
    """Photos with no words are looked at first; Quick split then places them."""
    jid, st, result = msg["id"], _saved(), {}
    p.update(job=jid, doing="write", error="", bad=False)
    _busy(p, "Looking at your photos...")

    def work(m):
        from vidgen import writer

        stop = sb.core._stops.setdefault(jid, threading.Event())
        try:
            result["about"] = {s.path: s.about for s in sb.core.own_photos(dict(m, photos=[dict(s) for s in p["photos"]]), stop, st) if s.about}
        except writer.Stopped:
            result["stopped"] = True
        finally:
            sb.core._stops.pop(jid, None)

    def after():
        _done(p, jid, "photos", result)
        if pages.get(p["tab"]) is p and not p["doing"] and not result.get("stopped"):
            _quick(p)

    def run():
        sb.core.run_heavy(dict(msg), work, quiet=True)
        sb.post(after)
    threading.Thread(target=run, daemon=True).start()


def _quick(p, because=""):
    """With the user's own words. ``because``: why the Smart writer wasn't used."""
    from vidgen import draft
    from vidgen.script import ScriptError

    st = _saved()
    shots = [draft.Photo(s["path"], " ".join((s.get("about") or "").split()), bool(s.get("show", True)))
             for s in p["photos"] if os.path.isfile(s["path"])]
    try:
        result = draft.write(p["text"], _audience(p), p["length"], keep=p["keep"], padding=st["padding"],
                             cards=p["template"].cards if p["template"] else bool(st.get("auto_cards")),
                             ai=sb.core.ai_mode(st), photos=shots)
    except (draft.DraftError, ScriptError) as exc:
        p.update(error=str(exc), bad=True)
        push(p)
        return
    p.update(result=result, note=because, view="script", project="", error="", bad=False)
    push(p)


def put_back(msg):
    """A sentence that was left out comes back: {index}."""
    p = pages.get(msg.get("tab"))
    if p and p["result"] and not p["doing"]:
        p["keep"].add(int(msg.get("index", -1)))
        _quick(p, p["note"])


def longer(msg):
    """The length that holds every sentence."""
    p = pages.get(msg.get("tab"))
    if p and p["result"] and p["result"].longer and not p["doing"]:
        p["length"] = p["result"].longer
        _quick(p, p["note"])


# --- the one-time download -------------------------------------------------------------------------------------
def _download(msg, p):
    import prefs

    p.update(doing="download", error="", bad=False)
    if "writer" not in prefs._doing:
        prefs.download("writer")
    _watch(msg, p)


def _watch(msg, p):
    """The download may also have been started in Settings: its numbers are read, not owned."""
    import gui.base as base
    import prefs

    if pages.get(p["tab"]) is not p or p["doing"] != "download":
        return
    going = prefs._doing.get("writer")
    if going:
        done, total = going["done"], going["total"]
        _busy(p, f"Downloading the Smart writer: {done / 1e9:.2f} of {total / 1e9:.2f} GB. You can stop and carry on later." if total
              else f"Downloading the Smart writer ({base.writer_size()})...", done / total if total else 0)
        sb.later(0.5, _watch, msg, p)
        return
    p.update(doing="", busy="", share=None)
    if not _needs_download(p):
        write(dict(msg, id=f"{msg['id']}w"))
        return
    said, _tone = prefs._told.get("writer", ("", ""))
    paused = not said or said.startswith("Paused")
    p.update(error="Download paused. It carries on from here next time." if paused else said, bad=not paused)
    push(p)


def stop(msg):
    """Reading stopped: the answers stay. Writing stopped: back to the questions. The download waits for next time."""
    import prefs

    p = pages.get(msg.get("tab"))
    if not p:
        return
    if p["doing"] == "download":
        going = prefs._doing.get("writer")
        if going:
            going["stop"].set()
        _busy(p, "Stopping...")
    elif p["job"]:
        _busy(p, "Stopping...")
        sb.core.cancel(p["job"])


# --- Open in Storyboard ------------------------------------------------------------------------------------------
def use(msg):
    """The script becomes a video of its own, once: pressed again, the same one is opened."""
    from vidgen import projects

    p = pages.get(msg.get("tab"))
    if not p or p["result"] is None or p["doing"]:
        return
    if not p["project"] or projects.load(p["project"]) is None:
        import prefs

        st = _saved()
        over = sb.core.of_template(p["template"]) if p["template"] else {}
        over["audience_content"] = p["content"]
        p["result"].aspect = p["aspect"]
        pid, _data, _script_, _over = sb.core.keep_written(msg, st, p["text"], p["result"], over, p["picks"], ai=sb.core.ai_mode(st))
        p["project"] = pid
        try:   # the next text starts from these answers
            prefs._remember({"audience_content": p["content"], "audience_age": p["age"], "audience_platform": p["platform"],
                             "writer_mode": p["mode"]})
        except Exception as exc:  # noqa: BLE001 - the video is kept either way
            print("answers not remembered:", repr(exc))
    sb.core.send(msg, type="draft_saved", project=p["project"])


def close(msg):
    p = pages.pop(msg.get("tab"), None)
    if p and p["job"]:
        sb.core.cancel(p["job"])


sb.COMMANDS.update(draft_open=open_, draft_set=set_, draft_view=view, draft_write=write, draft_back=put_back,
                   draft_longer=longer, draft_stop=stop, draft_use=use)
