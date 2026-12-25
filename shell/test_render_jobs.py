"""Real renders through the engine, one after another: silent scenes from local pictures, so no
voice, no stock footage, no network. Checks the line, progress, the saved files and Stop."""
import json
import os
import subprocess
import sys
import tempfile
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(prefix="avs-engine-test-")
rng = np.random.default_rng(3)
for name in ("a.png", "b.png"):
    Image.fromarray(rng.integers(0, 255, (180, 320, 3), dtype=np.uint8)).save(os.path.join(tmp, name))
script = (f"Visual: local:{os.path.join(tmp, 'a.png')}\nDuration: 0.6s\n\n"
          f"Visual: local:{os.path.join(tmp, 'b.png')}\nDuration: 0.6s")
long_script = "\n\n".join([f"Visual: local:{os.path.join(tmp, 'a.png')}\nDuration: 3s"] * 6)
quiet = dict(aspect="16:9", resolution="720p", versions=1, music_enabled=False, music_path="",
             intro_on=False, outro_on=False, sound_effects=False, gpu_encode=False, check_clips=False,
             animate="", api_key="", pixabay_key="", captions=True)

p = subprocess.Popen([sys.executable, os.path.join(HERE, "engine.py")], stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")


def put(**msg):
    p.stdin.write(json.dumps(msg) + "\n")
    p.stdin.flush()


assert json.loads(p.stdout.readline())["type"] == "ready"
out = lambda n: os.path.join(tmp, n)  # noqa: E731
put(id="r1", tab=1, cmd="render", script=script, output_path=out("one.mp4"), settings=quiet)
put(id="r2", tab=2, cmd="render", script=script, output_path=out("two.mp4"), settings=quiet)
put(id="r3", tab=3, cmd="render", script=long_script, output_path=out("three.mp4"), settings=quiet)
got, t0, stopped = [], time.time(), False
while time.time() - t0 < 240:
    m = json.loads(p.stdout.readline())
    got.append(m)
    if not stopped and m["id"] == "r3" and m["type"] == "progress" and m["share"] > 0.3:
        put(id="r3", cmd="cancel")   # Stop while it really renders
        stopped = True
    if sum(x["type"] in ("done", "failed", "cancelled") for x in got) == 3:
        break
p.stdin.close()
p.wait(10)

ends = {m["id"]: m for m in got if m["type"] in ("done", "failed", "cancelled")}
order = [m["id"] for m in got if m["type"] in ("done", "failed", "cancelled")]
assert ends["r1"]["type"] == "done" and ends["r2"]["type"] == "done", ends
assert ends["r1"]["paths"] == [out("one.mp4")] and os.path.getsize(out("one.mp4")) > 1000
assert os.path.getsize(out("two.mp4")) > 1000
assert ends["r3"]["type"] == "cancelled" and not os.path.exists(out("three.mp4")), ends["r3"]
assert order == ["r1", "r2", "r3"], order
first_r2 = next(i for i, m in enumerate(got) if m["id"] == "r2" and m["type"] == "progress")
assert got.index(ends["r1"]) < first_r2, "r2 started before r1 was done"
assert any(m["id"] == "r2" and m["type"] == "waiting" and m["place"] == 2 for m in got)
assert any(m["id"] == "r3" and m["type"] == "waiting" and m["place"] == 3 for m in got)
shares = [m["share"] for m in got if m["id"] == "r1" and m["type"] == "progress"]
assert shares == sorted(shares) and shares[-1] == 1.0
assert all({"id", "tab", "type"} <= m.keys() for m in got if m["id"])
print(f"render jobs ok: {len(got)} messages in {time.time() - t0:.0f} s; r1 {len(shares)} progress steps;",
      "stages:", sorted({m['text'] for m in got if m['type'] == 'stage'})[:4])
