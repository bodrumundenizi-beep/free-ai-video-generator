"""Updating from inside the app, and counting an install or update: no internet, no installer is run.
Run: python test_update.py"""
import os
import shutil
import sys
import tempfile
import threading
import time

home = tempfile.mkdtemp(prefix="avs-update-test-")
os.environ.update(APPDATA=home, LOCALAPPDATA=os.path.join(home, "local"), AVS_OFFLINE="1")
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
import engine  # noqa: E402
import gui.base as base  # noqa: E402
import prefs  # noqa: E402
import storyboard as sb  # noqa: E402
import tutorials  # noqa: E402
from vidgen import footage, keyvault, updates  # noqa: E402

keyvault.PREFIX = "AIVideoStudioTest_update/"
sent = []
engine.send = lambda msg, **more: sent.append(more)
checks = 0


def ok(true, why=""):
    global checks
    checks += 1
    assert true, why


def wait(what, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        if what():
            return
        time.sleep(0.01)
    raise AssertionError(f"waited in vain; last: {sent[-3:]}")


def act(what):
    sb.post(prefs.do, {"id": "j", "tab": 1, "what": what})


def last():
    return next((m for m in reversed(sent) if m.get("type") == "update"), {})


app, temp = os.path.join(home, "app folder"), os.path.join(home, "temp")
os.makedirs(app)
prefs._app_dir = lambda: app
base.TEMP_ROOT = temp
new = updates.Release("v99.1.0", "https://github.com/x", "i", "AIVideoStudio-99.1.0-setup.exe", "s", "p", "AIVideoStudio-99.1.0-portable.zip")
updates.latest = lambda _now: new

# from source it can't replace itself: the release page
act("check_updates")
wait(lambda: last().get("act") == "update_page")
ok(last()["button"] == "Download" and "99.1.0" in last()["text"])
act("update_now")
time.sleep(0.2)
ok(not [m for m in sent if m.get("type") == "update_run"])

# an installed copy: downloads, says how far, then hands the installer over
base.IS_FROZEN = True
open(os.path.join(app, updates.UNINSTALLER), "w").close()
go = threading.Event()


def download(found, folder, progress, stop):
    os.makedirs(folder, exist_ok=True)
    progress(40e6, 100e6)
    while not go.wait(0.01):
        if stop():
            raise footage.Stopped()
    progress(100e6, 100e6)
    path = os.path.join(folder, found.installer_name)
    open(path, "w").close()
    return path


updates.download_installer = download
act("check_updates")
wait(lambda: last().get("act") == "update_now")
ok(last()["button"] == "Update now")
act("update_now")
wait(lambda: last().get("busy"))
act("update_now")                       # pressed twice: one download
act("check_updates")                    # a check meanwhile leaves the bar alone
time.sleep(0.2)
ok(last()["busy"] and last()["act"] == "update_stop", last())
act("update_stop")
wait(lambda: not last()["busy"])
ok(last()["act"] == "update_now" and "available" in last()["text"], last())

# a video that is being made is never cut off: not at the start, not when the download ends
engine._line.append("j1")
act("update_now")
wait(lambda: "Wait until your video is done" in last()["text"])
engine._line.clear()
tutorials._runs[1] = object()
sent.clear()
act("update_now")
wait(lambda: "Wait until your video is done" in last().get("text", ""))
tutorials._runs.clear()
act("update_now")
wait(lambda: last()["busy"])
engine._line.append("j1")
go.set()
wait(lambda: "The update is ready" in last()["text"])
ok(not [m for m in sent if m.get("type") == "update_run"] and last()["act"] == "update_now")
engine._line.clear()
updates.download_installer = lambda *a: ok(False, "downloaded again")
act("update_now")
wait(lambda: any(m.get("type") == "update_run" for m in sent))
command = next(m for m in sent if m.get("type") == "update_run")["command"]
ok(command == updates.installer_command(os.path.join(temp, "update", new.installer_name), app), command)
ok("/SILENT" in command and "/RELAUNCH=1" in command and command[-1] == f"/DIR={app}")


# a download that fails says why and offers the page
def broken(*_a):
    raise updates.UpdateError("The downloaded update did not match the release's checksum, so it was not used.")


updates.download_installer, prefs._new["ready"] = broken, ""
sent.clear()
act("update_now")
wait(lambda: "checksum" in last().get("text", ""))
ok(last()["act"] == "update_page" and not last()["busy"])

# a portable copy: the script waits for the app's window, not for this engine
os.remove(os.path.join(app, updates.UNINSTALLER))
updates.download_portable = lambda *a: (os.makedirs(os.path.join(temp, "update"), exist_ok=True), open(os.path.join(temp, "update", "x.zip"), "w").close(), os.path.join(temp, "update", "x.zip"))[-1]
updates.unpack_portable = lambda archive, folder: (os.makedirs(folder, exist_ok=True), folder)[-1]
sent.clear()
act("update_now")
wait(lambda: any(m.get("type") == "update_run" for m in sent))
command = next(m for m in sent if m.get("type") == "update_run")["command"]
ok(command[:2] == ["cmd", "/c"] and command[2].endswith("update.cmd"))
with open(command[2], encoding="utf-8") as fh:
    script = fh.read()
ok(f"-Id {os.getppid()} " in script and f"-Id {os.getpid()} " not in script and "robocopy" in script and app in script, script)

# counted once per version: an install or an update, never offline, in a test build or with the checks off
counted = []
updates.count = lambda kind, version: counted.append((kind, version))
settings = lambda **more: dict(base.default_settings(), check_updates=True, **more)   # noqa: E731
os.environ.pop("AVS_OFFLINE")
prefs.remember = lambda **changes: sent.append(changes)
prefs._count_start(settings(tour_seen=False))
wait(lambda: counted == [("install", base.APP_VERSION)])
ok(sent[-1]["version_since"] == {"version": base.APP_VERSION, "at": 0})       # a first install has no What's new line
prefs._count_start(settings(tour_seen=True, version_since={"version": "5.6.0", "at": 1}))
wait(lambda: counted[1:] == [("update", base.APP_VERSION)])
ok(sent[-1]["version_since"]["at"] > 1)
for state in (settings(version_since={"version": base.APP_VERSION, "at": 1}), dict(settings(), check_updates=False)):
    prefs._count_start(state)
open(os.path.join(app, "test-build.txt"), "w").close()
prefs._count_start(settings())
os.remove(os.path.join(app, "test-build.txt"))
os.environ["AVS_OFFLINE"] = "1"
prefs._count_start(settings())
os.environ.pop("AVS_OFFLINE")
base.IS_FROZEN = False
prefs._count_start(settings())
time.sleep(0.3)
ok(len(counted) == 2, counted)
print(f"updates ok: {checks} checks", flush=True)
shutil.rmtree(home, ignore_errors=True)
os._exit(0)
