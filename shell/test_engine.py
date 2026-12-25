"""Self-check of engine.py: home data, two heavy jobs (second waits), cancel of a waiting job,
unknown commands, and quitting when input closes. No network."""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
p = subprocess.Popen([sys.executable, os.path.join(HERE, "engine.py")], stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")


def put(**msg):
    p.stdin.write(json.dumps(msg) + "\n")
    p.stdin.flush()


got = []
assert json.loads(p.stdout.readline())["type"] == "ready"
put(id="h1", tab=1, cmd="home")
put(id="a", tab=1, cmd="test_job", seconds=0.6)
time.sleep(0.1)
put(id="b", tab=2, cmd="test_job", seconds=0.6)
put(id="c", tab=3, cmd="test_job", seconds=0.6)
time.sleep(0.1)
put(id="c", cmd="cancel")
put(id="x", tab=4, cmd="nope")
put(id="n", tab=5, cmd="noise")
t0 = time.time()
while time.time() - t0 < 10:
    msg = json.loads(p.stdout.readline())   # a line that isn't a message fails here
    got.append(msg)
    if sum(m["type"] in ("done", "cancelled") for m in got) == 4 and any(m["id"] == "h1" for m in got):
        break
p.stdin.close()
p.wait(5)

kinds = [(m["id"], m["type"]) for m in got]
home = next(m for m in got if m["id"] == "h1")
assert home["type"] == "result" and home["tab"] == 1 and home["data"]["greeting"].startswith("Good"), home
assert ("b", "waiting") in kinds and ("c", "cancelled") in kinds, kinds
assert kinds.index(("a", "done")) < next(i for i, k in enumerate(kinds) if k == ("b", "progress")), kinds
assert not any(k == ("c", "progress") for k in kinds), kinds
assert ("x", "failed") in kinds
assert ("n", "done") in kinds, kinds
assert all("tab" in m and "id" in m for m in got)
assert p.returncode == 0
print("engine ok:", len(got), "messages; home:", home["data"]["greeting"], "|", home["data"]["status"],
      "| continue:", home["data"].get("continue", {}).get("title"), "| news:", "news" in home["data"])
