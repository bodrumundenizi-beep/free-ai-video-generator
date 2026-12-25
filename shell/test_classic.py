"""Classic video's checks before anything is made, offline. Runs the job in this process with a
throw-away settings folder (APPDATA points to a temp folder, so Deniz's settings and projects are
never touched) and with AI pictures / the voice faked as missing."""
import os
import sys
import tempfile

home = tempfile.mkdtemp(prefix="avs-classic-test-")
os.environ["APPDATA"] = home          # before gui.base works out its folders
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine  # noqa: E402
from vidgen import imagegen, localvoice, paths, projects  # noqa: E402

said = []
engine.send = lambda msg, **more: said.append(more)


def run(text, **settings):
    said.clear()
    engine.classic({"id": "c", "tab": 1, "cmd": "classic", "text": text, "settings": settings})
    return said[-1]


imagegen.installed = lambda: False
localvoice.installed = lambda: False
a = run("   ")
assert a["type"] == "failed" and "Paste or type" in a["text"], a
b = run("Cats sleep a lot.", api_key="", pixabay_key="")
assert b["type"] == "failed" and "footage key" in b["text"], b
c = run("Cats sleep a lot.", api_key="x", voice_online=False)
assert c["type"] == "failed" and "voice" in c["text"], c
assert not (os.path.isdir(projects.ROOT) and os.listdir(projects.ROOT)), "a refused job must not save a project"

# a taken name gets " (2)", never overwritten (the path Classic uses)
taken = os.path.join(home, "Cats sleep a lot.mp4")
open(taken, "w").close()
assert paths.next_free_path(taken) == os.path.join(home, "Cats sleep a lot (2).mp4")
assert engine.render_cfg({"script": "", "output_path": taken}, None)["overwrite"] is False
print("classic checks ok:", a["text"], "|", b["text"][:60], "|", c["text"][:60])
