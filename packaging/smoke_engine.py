"""Start the built engine the way the app does and check that it answers.

    python packaging/smoke_engine.py dist/AIVideoStudio

It gets an empty settings folder and a PATH with only Windows on it, so nothing of the build PC can stand in for a
file that is missing from the bundle. A page of each kind is asked for; every tool it opens must be inside the bundle.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time


def main(folder: str) -> int:
    exe = os.path.join(os.path.abspath(folder), "AIVideoStudioEngine.exe")
    windows = os.environ["SystemRoot"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "AVS_", "VIRTUAL_ENV"))}
        env.update(APPDATA=home, LOCALAPPDATA=os.path.join(home, "local"), AVS_OFFLINE="1", AVS_TEST_VAULT="AIVideoStudioSmoke",
                   PATH=f"{windows}\\system32;{windows}")
        errors = open(os.path.join(home, "errors.txt"), "w+", encoding="utf-8", errors="replace")   # noqa: SIM115
        began = time.monotonic()
        engine = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, env=env, cwd=home,
                                  encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        heard = []
        threading.Thread(target=lambda: heard.extend(iter(engine.stdout.readline, "")), daemon=True).start()

        def wait(kind, seconds=60):
            end = time.monotonic() + seconds
            while time.monotonic() < end and engine.poll() is None:
                for line in list(heard):
                    if json.loads(line).get("type") == kind:
                        return True
                time.sleep(0.05)
            return False

        ok = wait("ready")
        print(f"ready after {time.monotonic() - began:.1f} s" if ok else "never ready")
        for number, (cmd, answer) in enumerate((("home", "result"), ("start", ""), ("prefs_open", "prefs"))):
            if ok:
                engine.stdin.write(json.dumps({"id": f"s{number}", "tab": 1, "cmd": cmd, "page": "help"}) + "\n")
                engine.stdin.flush()
                ok = not answer or wait(answer)
                print(cmd, "answered" if ok else "did not answer")
        engine.stdin.close()
        try:
            engine.wait(15)
        except subprocess.TimeoutExpired:
            engine.kill()
            ok = False
            print("it did not end when the app closed")
        errors.seek(0)
        said = errors.read()
        errors.close()
        if "Traceback" in said or not ok:
            print(said[-3000:])
            return 1
    print("the engine works")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
