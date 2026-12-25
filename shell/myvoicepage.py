"""My voice behind the app (5.8): record six sentences, listen, make the voice. One recording for the whole app.
Windows' own recorder (MCI) belongs to the thread that opened it, so every call to it runs on storyboard's worker."""
import ctypes
import os
import threading
import time

import storyboard as sb

_rec = {"on": False, "tab": None, "since": 0.0, "tick": None}
_mic = {"at": -1}         # -1: Windows' default
_make = {"busy": False, "stop": None, "job": "", "share": None}
_said = {"text": "", "tone": ""}
LONGEST = 180             # a recording that was forgotten stops by itself


def mci(command):
    import gui.base as base

    return base.mci(command)


def microphones():
    """The names of the microphones, in Windows' order."""
    winmm = ctypes.windll.winmm

    class Caps(ctypes.Structure):
        _fields_ = [("mid", ctypes.c_ushort), ("pid", ctypes.c_ushort), ("version", ctypes.c_uint), ("name", ctypes.c_wchar * 32),
                    ("formats", ctypes.c_uint), ("channels", ctypes.c_ushort), ("reserved", ctypes.c_ushort)]
    names = []
    for n in range(winmm.waveInGetNumDevs()):
        caps = Caps()
        names.append(caps.name if winmm.waveInGetDevCapsW(n, ctypes.byref(caps), ctypes.sizeof(caps)) == 0 else f"Microphone {n + 1}")
    return names


def _path():
    from vidgen import myvoice

    return os.path.join(myvoice.MY_FOLDER, myvoice.RECORDING)


def _seconds():
    from vidgen import myvoice

    try:
        samples, rate = myvoice.read_wav(_path())
        return len(samples) / rate
    except Exception:  # noqa: BLE001 - none yet, or it can't be read
        return 0.0


def push(msg=None):
    from vidgen import myvoice

    names, there = microphones(), os.path.isfile(_path())
    if _mic["at"] >= len(names):
        _mic["at"] = -1
    ready = myvoice.ready() if not _rec["on"] else False
    sb.core.send(msg or {}, type="voice_page", sentences=list(myvoice.SENTENCES), mics=names, mic=_mic["at"], why=myvoice.available(),
                 recording=_rec["on"], seconds=int(time.time() - _rec["since"]) if _rec["on"] else int(round(_seconds())) if there else 0,
                 has=there, installed=myvoice.installed(), made=ready, busy=_make["busy"], share=_make["share"],
                 pack="" if myvoice.installed() else
                 f"The first time, the voice pack is installed: about {myvoice.SIZE / 1e9:.0f} GB, for your graphics card. It can be "
                 "stopped and carried on later.", said=_said["text"], tone=_said["tone"])


def say(text, tone=""):
    _said.update(text=text, tone=tone)


def open_(msg):
    """The page was opened. Looking for the graphics card takes a moment the first time: not on the worker."""
    def look():
        from vidgen import myvoice

        try:
            myvoice.available()
        except Exception as exc:  # noqa: BLE001
            print("my voice:", repr(exc))
        sb.post(push, msg)
    threading.Thread(target=look, daemon=True).start()


def mic(msg):
    _mic["at"] = int(msg.get("at", -1))
    push(msg)


# --- recording ----------------------------------------------------------------------------------------------
def record(msg):
    """Start, or stop and keep."""
    if _make["busy"]:
        return
    if _rec["on"]:
        _stop(msg)
        return
    from vidgen import myvoice

    quiet()
    try:
        os.makedirs(myvoice.MY_FOLDER, exist_ok=True)
        mci("open new type waveaudio alias myvoice")
        mci("set myvoice bitspersample 16 channels 1 samplespersec 22050 bytespersec 44100 alignment 2")
        if _mic["at"] >= 0:
            mci(f"set myvoice input {_mic['at']}")
        mci("record myvoice")
    except OSError as exc:
        _let_go()
        say(f"The microphone could not be used: {exc}", "bad")
        push(msg)
        return
    _rec.update(on=True, tab=msg.get("tab"), since=time.time())
    say("Recording. Read the six sentences.", "rec")
    _tick(msg, _rec["since"])


def _tick(msg, since):
    if not _rec["on"] or _rec["since"] != since:
        return
    if time.time() - since > LONGEST:
        _stop(msg)
        return
    push(msg)
    sb.later(1.0, _tick, msg, since)


def _stop(msg):
    from vidgen import myvoice
    import gui.base as base

    _rec["on"] = False
    try:
        mci("stop myvoice")
        saved = os.path.join(base.short_path(myvoice.MY_FOLDER), "rec.wav")
        mci(f'save myvoice "{saved}"')
        mci("close myvoice")
        os.replace(saved, _path())
        say("Recorded. Play it back if you like, then press Make my voice.")
    except OSError as exc:
        _let_go()
        say(f"The recording could not be kept: {exc}", "bad")
    push(msg)


def _let_go():
    _rec["on"] = False
    try:
        mci("close myvoice")
    except OSError:
        pass


def left(msg):
    """Another page or tab is in front: the microphone is never on where nobody sees it. What was read is kept."""
    if _rec["on"]:
        _stop(msg)
    quiet()


def quiet():
    import winsound

    try:
        winsound.PlaySound(None, winsound.SND_PURGE)
    except RuntimeError:
        pass


def hear(msg):
    """{what}: "mine" (the recording) or "sample" (the made voice's test line)."""
    from vidgen import myvoice

    path = _path() if msg.get("what") != "sample" else os.path.join(myvoice.MY_FOLDER, myvoice.SAMPLE)
    if os.path.isfile(path) and not _rec["on"]:
        sb.play(path)


# --- making it -------------------------------------------------------------------------------------------------
def make(msg):
    """The voice pack if it isn't there, then the voice, in the line with the other heavy work."""
    from vidgen import myvoice

    if _make["busy"] or _rec["on"] or not os.path.isfile(_path()) or myvoice.available():
        return
    stop, jid = threading.Event(), msg["id"]
    _make.update(busy=True, stop=stop, job=jid, share=None)
    say("Waiting for its turn..." if sb.core._line else "Learning your voice...")
    push(msg)
    result = {}

    def tell(text, share=None):
        def now():
            if _make["job"] == jid:
                _make["share"] = share
                say(text)
                push(msg)
        sb.post(now)

    def work(_m):
        sb.core._stops[jid] = stop
        try:
            if not myvoice.installed():
                last = [0.0]

                def progress(text, fraction):
                    if time.monotonic() - last[0] > 0.3 or fraction >= 1:
                        last[0] = time.monotonic()
                        tell(text, fraction)
                myvoice.download(progress, should_stop=stop.is_set)
            if stop.is_set():
                return
            tell("Learning your voice and saying a test line. This takes about a minute...")
            myvoice.make(_path())
            result["done"] = True
        except Exception as exc:  # noqa: BLE001 - said on the page
            result["error"] = str(exc)
        finally:
            sb.core._stops.pop(jid, None)

    def run():
        sb.core.run_heavy(dict(msg), work, quiet=True)
        sb.post(_made, msg, jid, result, stop)
    threading.Thread(target=run, daemon=True).start()


def _made(msg, jid, result, stop):
    import prefs
    from vidgen import myvoice, voices

    if _make["job"] != jid:
        return
    _make.update(busy=False, stop=None, job="", share=None)
    if result.get("done"):
        try:
            prefs.changed({"voice": voices.MY_VOICE})   # chosen for the next videos, as in 5.7
        except prefs.CantSave as exc:
            print("my voice not chosen:", exc)
        prefs._installed_changed()
        say("Done: this is how it sounds. \"My voice (beta)\" is in the voice list now, and chosen.", "good")
        sample = os.path.join(myvoice.MY_FOLDER, myvoice.SAMPLE)
        if os.path.isfile(sample):
            sb.play(sample)
    elif stop.is_set() or not result:
        say("Stopped. What was downloaded is kept, so it carries on from there next time." if not myvoice.installed() else "Stopped.")
    else:
        say(result["error"], "bad")
    push(msg)


def stop(msg):
    if _make["busy"]:
        say("Stopping...")
        if _make["stop"]:
            _make["stop"].set()
        sb.core.cancel(_make["job"])
        push(msg)


def remove(msg):
    """The voice pack goes (about 7 GB); the recording stays. Asked first."""
    import prefs
    import gui.base as base
    from vidgen import myvoice, voicepack, voices

    if not myvoice.installed() or _make["busy"]:
        return
    if prefs.busy_making():
        say(prefs.WAIT)
        push(msg)
        return
    if not msg.get("sure"):
        sb.core.send(msg, type="ask", title="Remove the voice pack?", yes="Remove", danger=True, cmd="voice_remove", args={"sure": True},
                     text=f"This frees about {myvoice.SIZE / 1e9:.0f} GB. Your recording is kept. To use My voice again, the pack is "
                          "downloaded again.")
        return
    myvoice.close_speaker()
    voicepack.remove()
    if base.load_settings().get("voice") == voices.MY_VOICE or not myvoice.ready():
        try:
            if _raw_voice() == voices.MY_VOICE:
                prefs.changed({"voice": voices.DEFAULT_ID})
        except prefs.CantSave as exc:
            print("voice not changed:", exc)
    prefs._installed_changed()
    say("The voice pack was removed. Your recording is kept.")
    push(msg)


def _raw_voice():
    """The voice in the settings file as it is written there (load_settings hides My voice when it can't speak)."""
    import json
    import gui.base as base

    try:
        with open(base.SETTINGS_FILE, encoding="utf-8") as fh:
            return json.load(fh).get("voice")
    except (OSError, ValueError):
        return ""


def close(msg):
    """The tab that records was closed: the microphone is let go, nothing is kept of that recording."""
    if _rec["on"] and _rec["tab"] == msg.get("tab"):
        _let_go()
        say("")


def finish():
    """The app closes (on the worker)."""
    if _rec["on"]:
        _let_go()
    if _make["stop"]:
        _make["stop"].set()


sb.COMMANDS.update(voice_page=open_, voice_mic=mic, voice_record=record, voice_left=left, voice_hear=hear, voice_make=make,
                   voice_stop=stop, voice_remove=remove)
