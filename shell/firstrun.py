"""The first start, the free key, the tour, What's new, the old writer question and "Report a problem" (5.8). Also
what a recording left behind in Windows: a switch the app flipped and couldn't flip back is put back at the start."""
import collections
import os
import re
import threading
import time

import storyboard as sb

NEWS = "5.8"                               # the version whose What's new this is (the app holds the words)
_lines = collections.deque(maxlen=400)     # the last things the app said, for a report
_file = None
_report = {"error": ""}


def remember_line(text):
    """A line of a job's Log: kept for a report, and in the log file of Settings > Help."""
    _lines.append(f"[{time.strftime('%H:%M:%S')}] {text}")
    _write(text)


def _write(text):
    global _file
    try:
        import gui.base as base
        from vidgen import diagnostics

        if _file is None:
            _file = diagnostics.SessionLog(base.LOG_FILE)
        _file.write(text)
    except Exception as exc:  # noqa: BLE001 - a log never stops a job
        print("log:", repr(exc))


# --- at the start --------------------------------------------------------------------------------------------
def first(msg):
    """What opens by itself (5.7's order): the tour on a first start, else What's new once, else the free key,
    else the question about the old Smart writer. ``quiet``: only looked at (screenshots, tests)."""
    import gui.base as base
    import prefs

    st = base.load_settings()
    has_key = bool(st.get("api_key") or st.get("pixabay_key"))
    show = ""
    if not st.get("tour_seen"):
        show = "tour"
        if not msg.get("quiet"):
            _keep(whats_new_seen=NEWS)     # a first install: nothing is "new" yet
    elif not st.get("whats_new_off") and st.get("whats_new_seen") != NEWS:
        show = "news"
    elif not has_key and not st.get("welcome_seen"):
        show = "welcome"
    elif not st.get("old_writer_asked") and prefs._old_writer():
        show = "old_writer"
    if show and not msg.get("quiet"):
        if show == "old_writer":
            prefs.do(dict(msg, what="old_writer", first=True))
        else:
            sb.core.send(msg, type="first", show=show)
    left()
    return show


def _keep(**changes):
    import prefs

    try:
        prefs.changed(changes)
    except prefs.CantSave as exc:
        print("not remembered:", exc)


def seen(msg):
    """{what, off}: the tour, What's new or the key page was read. After the tour, the key page if there is nothing
    to show scenes with yet."""
    import gui.base as base
    from vidgen import imagegen

    what = msg.get("what")
    if what == "tour":
        _keep(tour_seen=True)
        st = base.load_settings()
        if msg.get("lead") and not (st.get("api_key") or st.get("pixabay_key")) and not st.get("welcome_seen") and not imagegen.installed():
            sb.core.send(msg, type="open_page", page="welcome")
    elif what == "news":
        _keep(whats_new_seen=NEWS, whats_new_off=bool(msg.get("off")))
    elif what == "welcome":
        _keep(welcome_seen=True)


# --- the free key ------------------------------------------------------------------------------------------------
def keys(msg):
    """The two services and the keys that are there (the page shows them as dots)."""
    import gui.base as base

    st = base.load_settings()
    sb.core.send(msg, type="keys", rows=[[name, info["hint"], st.get(key) or ""] for name, key, info in _services()])


def _services():
    import gui.base as base

    return [(name, "pixabay_key" if name == "Pixabay" else "api_key", base.KEY_PROVIDERS[name]) for name in base.KEY_PROVIDERS]


def key_page(msg):
    """The service's own page, in the browser: {at}."""
    import webbrowser

    webbrowser.open(_services()[int(msg.get("at") or 0)][2]["page"])


def key_test(msg):
    """{at, value}: does the key work? Nothing is saved."""
    from vidgen import footage

    at, value = int(msg.get("at") or 0), (msg.get("value") or "").strip()
    name = _services()[at][0]
    if not value:
        sb.core.send(msg, type="key_told", at=at, text="Paste a key first.", good=False, busy=False)
        return
    sb.core.send(msg, type="key_told", at=at, text="Testing...", good=True, busy=True)

    def run():
        try:
            ok, text = footage.check_key(name, value)
        except Exception as exc:  # noqa: BLE001 - shown beside the key
            ok, text = False, f"The test failed ({type(exc).__name__})."
        sb.core.send(msg, type="key_told", at=at, text="Works" if ok and text == "Key works." else text, good=bool(ok), busy=False)
    threading.Thread(target=run, daemon=True).start()


def key_save(msg):
    """{values}: the keys of both services. One is enough."""
    import gui.base as base
    import prefs

    st, changes = base.load_settings(), {}
    for (_name, key, _info), value in zip(_services(), msg.get("values") or []):
        if (value or "").strip() != (st.get(key) or ""):
            changes[key] = (value or "").strip()
    if not any((v or "").strip() for v in msg.get("values") or []):
        sb.core.send(msg, type="key_told", at=0, text="Paste a key first, or choose Skip for now.", good=False, busy=False)
        return
    try:
        prefs.changed(dict(changes, welcome_seen=True))
    except prefs.CantSave as exc:
        sb.core.send(msg, type="key_told", at=0, text=str(exc), good=False, busy=False)
        return
    prefs.show(full=True)
    sb.core.send(msg, type="keys_saved")


# --- Report a problem ------------------------------------------------------------------------------------------------
HEAD = "(Describe what you were doing. Anything you add here helps.)"


def _scrub(text):
    """Without the keys or the names this PC's user goes by."""
    import gui.base as base
    from vidgen import diagnostics

    st = base.load_settings()
    text = diagnostics.redact(text, [st.get("api_key"), st.get("pixabay_key")], os.environ.get("USERNAME", ""))
    return diagnostics.redact(text, user_name=os.path.basename(os.path.expanduser("~")))   # the folder can be named differently


def report(msg):
    """{error}: the text that would be shared, all of it, to read and change. Nothing is sent from here."""
    import gui.base as base
    from vidgen import diagnostics

    error = str(msg.get("error") or "")
    _report["error"] = error
    text = diagnostics.build_report(base.APP_VERSION, base.IS_FROZEN, base.load_settings(), list(_lines), error, os.environ.get("USERNAME", ""))
    text = re.sub(r"\A### What happened\n.*?\n\n", "", _scrub(text), count=1, flags=re.S)   # the box above it has that part
    sb.core.send(msg, type="report", text=text, error=error)


def _whole(msg):
    said = _scrub((msg.get("what") or "").strip()) or HEAD
    return f"### What happened\n{said}\n\n" + (msg.get("text") or "").strip()


def report_copy(msg):
    sb.core.send(msg, type="clip", text=_whole(msg), why="report")


def report_open(msg):
    """A new GitHub issue with the report filled in, in the browser. The user sends it there, or doesn't."""
    import webbrowser
    from vidgen import diagnostics

    lines = _report["error"].strip().splitlines()[:1]
    title = f"Render failed: {lines[0][:80]}" if lines else "Problem report"
    webbrowser.open(diagnostics.issue_url(_scrub(title), _whole(msg)))
    sb.core.send(msg, type="clip", text=_whole(msg), why="issue")


# --- what a recording left in Windows ----------------------------------------------------------------------------------
def left():
    """The app was closed or crashed while a switch it had flipped for a video was still flipped: put it back now."""
    import gui.base as base
    from vidgen import putback

    entry = putback.read(base.SETTINGS_DIR)
    if entry and not os.environ.get("AVS_NO_PUTBACK"):
        threading.Thread(target=put_back, args=(entry,), daemon=True).start()


def put_back(entry):
    """Open the page, switch it back and check (5.7's _put_back_left)."""
    import gui.base as base
    from vidgen import drive, putback, screen, winmap

    place, name, was, hwnd = winmap.BY_ID.get(entry["place"]), entry["switch"], entry["state"], 0
    if place is None:
        putback.clear(base.SETTINGS_DIR)
        return
    try:
        hwnd = screen.open_window(place.command())
    except OSError:
        hwnd = 0
    if hwnd and drive.flip(hwnd, name, was):
        putback.clear(base.SETTINGS_DIR)
        remember_line(f"{name} is back {was.lower()}: the app had changed it for a video and was closed before it could switch it back.")
        sb.core.send({}, type="strip", good=True, title=f"{name} is back {was.lower()}",
                     text="The app had changed it for a video and was closed before it could switch it back.")
    else:
        remember_line(f"A video recording left {name} changed.")
        sb.core.send({}, type="strip", good=False, title=f"A video recording left {name} changed",
                     text=f"Switch it back to {was.lower()} in {place.name}. The app tries again next time it starts.")


sb.COMMANDS.update(first=first, seen=seen, keys=keys, key_page=key_page, key_test=key_test, key_save=key_save, report=report,
                   report_copy=report_copy, report_open=report_open)
