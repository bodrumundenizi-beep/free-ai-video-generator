"""The photo places of the 3D explainers (5.8): real places from Poly Haven's 360 photos (CC0), with the
light of the photo, 3D models in front and realistic people (kit/places.js draws them).

The app bundles the list (places.json) and small previews; a place itself (a few MB) comes from our GitHub
release ``places-v1`` the first time a video needs it, into %LOCALAPPDATA%\\AIVideoStudio\\places, keeping at
most CAP bytes (least recently used go first). A place that can't be had (offline) becomes the closest
hand-made one, so a video is always made.
"""
from __future__ import annotations

import functools
import hashlib
import io
import json
import os
import pathlib
import shutil
import zipfile

import requests

from . import textures

HERE = os.path.dirname(os.path.abspath(__file__))
RELEASE = textures.RELEASE.replace("textures-v1", "places-v1")
CAP = 400 * 1024 * 1024
CREDIT = "Places: photos from Poly Haven (CC0)"


def folder() -> str:
    return os.path.join(os.path.dirname(textures.folder()), "places")


@functools.lru_cache(maxsize=1)
def library() -> dict[str, dict]:
    """Every photo place: name -> {words, moments, nobody, outdoor, nearest, zip, bytes, sha256, files}."""
    try:
        with open(os.path.join(HERE, "places.json"), encoding="utf-8") as fh:
            return {p["name"]: p for p in json.load(fh)["places"]}
    except (OSError, ValueError, KeyError):
        return {}


# Moments every place of a kind can show (kit/places.js draws them), on top of its own and the weather.
_ROOFED = {"tunnel", "parking garage"}          # outdoors in Poly Haven's list, but under a roof
_DAYLIT = {"greenhouse", "barn"}                # indoors, but lit by the sun: no lights to go out
CROWDED = {"city square", "downtown", "colourful street", "venice", "night square", "old street at night",
           "city at night", "harbour", "skate park", "stadium", "arena", "suburb"}


# Whiteboards in the photos: the writing surface's corners in back.webp's pixels (top left, top right,
# bottom right, bottom left), measured by eye. An explainer's board lines are written there (kit/places.js).
BOARDS = {"lecture room": [[2912, 1868], [3480, 1766], [3480, 2278], [2912, 2190]]}


def shared(name: str) -> list[str]:
    entry = library().get(name)
    if not entry or entry.get("nobody"):
        return []
    own, out = entry.get("moments", []), []
    if "lightning" in own and "night" not in name:   # an open sky, taken by day
        out += ["sunset"] + ([] if "night" in own else ["night"])
    if (not entry.get("outdoor") or name in _ROOFED) and name not in _DAYLIT:
        out += ["lights out", "smoke alarm"]
    if name in CROWDED and "crowd" not in own:
        out.append("crowd")
    return out + ["earthquake"] + (["board"] if name in BOARDS else [])


def _dir(name: str) -> str:
    return os.path.join(folder(), library()[name]["zip"].removesuffix(".zip"))


def have(name: str) -> bool:
    return all(os.path.isfile(os.path.join(_dir(name), f)) for f in library()[name]["files"])


def fetch(name: str, session=None) -> str:
    """The place's folder, downloading and checking it first if needed. Raises OSError, ValueError
    (wrong SHA-256) or requests.RequestException."""
    entry, dest = library()[name], _dir(name)
    if not have(name):
        r = (session or requests).get(RELEASE + entry["zip"], timeout=textures.TIMEOUT, headers={"User-Agent": textures.USER_AGENT})
        r.raise_for_status()
        if hashlib.sha256(r.content).hexdigest() != entry["sha256"]:
            raise ValueError(f"the place {name} did not arrive intact")
        part = dest + ".part"
        shutil.rmtree(part, ignore_errors=True)
        os.makedirs(part)
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            for f in entry["files"]:   # only the listed files, by name: nothing else in a zip is written
                with open(os.path.join(part, f), "wb") as fh:
                    fh.write(z.read(f))
        shutil.rmtree(dest, ignore_errors=True)
        os.replace(part, dest)
    os.utime(dest)   # last used: the cap removes the least recently used
    return dest


def prepare(names, session=None, log=lambda m: None) -> dict[str, dict]:
    """Download what's needed and describe each place for the page. One that can't be had is left out."""
    out = {}
    for name in names:
        if name not in library():
            continue
        try:
            here = pathlib.Path(fetch(name, session))
            place = json.loads((here / "place.json").read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, requests.RequestException) as exc:
            log(f"Place {name} not used: {exc}")
            continue
        uri = lambda f, here=here: (here / f).as_uri()  # noqa: E731
        out[name] = {**place, "shared": shared(name), "board": BOARDS.get(name), "back": uri("back.webp"), "light": uri("light.hdr"),
                     "props": [{**p, "file": uri(p["file"])} if "file" in p else p for p in place["props"]],
                     "cars": [{**c, "file": uri(c["file"])} for c in place.get("cars", [])]}
    textures.trim(keep={os.path.basename(_dir(n)) for n in out}, cap=CAP, root=folder())
    return out


def thumb(name: str) -> str:
    """A place's small picture (bundled)."""
    return os.path.join(HERE, "place_thumbs", library()[name]["zip"].replace(".zip", ".webp"))
