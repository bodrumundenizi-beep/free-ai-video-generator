"""Picture story and Several at once on the engine's side: what their pages show when they open, the choices
that are remembered, and "What did you mean?" for a short line of My own story. Making them is engine.classic
and engine.several."""
import storyboard as sb

LINES = {"must": ("story_must", "Must happen"), "ending": ("story_ending", "Ending")}


def _notes(st):
    """What stands in the way of a real picture story on this PC: [text, the settings page that puts it right]."""
    from vidgen import draft, imagegen, writer

    notes = []
    ok, why = writer.ready()
    if st.get("writer_mode") != "Smart writer":
        ok, why = False, "The Smart writer is turned off."
    if not ok:
        notes.append([f"{why} Your text is used line by line, as you wrote it.", "writer"])
    if not imagegen.installed():
        notes.append(["AI pictures aren't downloaded yet, so the scenes show stock clips.", "images"])
    elif sb.core.ai_mode(st) == draft.AI_NONE:
        notes.append(["AI pictures are turned off, so the scenes show stock clips.", "images"])
    return notes


def open_(msg):
    """The page was opened: {type: story_page} with the saved choices, the looks and what is missing."""
    from vidgen import draft, imagegen
    import gui.base as base

    st = base.load_settings()
    fewer = st.get("story_fewer")
    platform = draft.Audience(st["audience_content"], st["audience_age"], st["audience_platform"])
    sb.core.send(msg, type="story_page", real=bool(st.get("story_real")), own=bool(st.get("story_own")),
                 must=st.get("story_must") or "", ending=st.get("story_ending") or "",
                 fewer=sb.ai_slow(st) if fewer is None else bool(fewer), notes=_notes(st), wide=platform.aspect == "16:9",
                 looks=[[name, base.asset_path(base.look_picture_name(name)) or ""] for name in imagegen.LOOKS])


def set_(msg):
    """A choice of the page, remembered for the next story: {key, value}."""
    import prefs

    key, value = msg.get("key"), msg.get("value")
    if key in ("story_real", "story_own", "story_fewer"):
        prefs._remember({key: bool(value)})
    elif key in ("story_must", "story_ending"):
        prefs._remember({key: " ".join(str(value or "").split())[:400]})


def merge(msg):
    """The three small boxes as one line: {key, who, whom, how}."""
    from vidgen import writer

    line = writer.merge_detail(msg.get("who"), msg.get("whom"), msg.get("how"))
    if line and msg.get("key") in LINES:
        sb.core.send(msg, type="story_line", key=msg["key"], line=line)


def ask_meaning(msg, stop, saved):
    """In the story's job, before it is written: a short line of My own story may be read wrong, so the page
    asks once what was meant (``ok``: the lines it asked about). True when it asked."""
    from vidgen import writer

    short = {key: line for key in LINES if (line := " ".join((msg.get(key) or "").split()))
             and writer.too_short(line) and line not in (msg.get("ok") or [])}
    if not short:
        return False
    found = {}
    if saved.get("writer_mode") == "Smart writer" and writer.ready()[0]:
        sb.core.send(msg, type="spinner", on=True)
        sb.core.send(msg, type="stage", text="Reading your short line...")
        try:
            with writer.Session(stop.is_set, gpu=bool(saved.get("writer_gpu"))) as session:
                for key, line in short.items():
                    found[key] = session.readings(msg.get("text") or "", LINES[key][1], line)
        except writer.Stopped:
            raise
        except writer.WriterError:
            pass   # the small boxes still help
    sb.core.send(msg, type="story_meaning", lines=[[key, line, found.get(key, [])] for key, line in short.items()])
    return True


sb.COMMANDS.update(story_page=open_, story_set=set_, story_merge=merge)
