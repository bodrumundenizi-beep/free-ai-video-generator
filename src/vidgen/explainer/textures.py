"""Poly Haven textures for the 3D explainers (5.7).

The whole Poly Haven texture library (CC0, https://polyhaven.com) sits on our own GitHub release
``textures-v1``, one small zip per texture (colour, normal and roughness maps as WebP). The app
bundles only the list (textures.json) and downloads a texture the first time a video needs it,
into %LOCALAPPDATA%\\AIVideoStudio\\textures, keeping at most CAP bytes (least recently used go first).

A "look" swaps a place's code-drawn materials ("painted wall", "wood planks"...) for textures:
{place: {material: texture id}}. Anything not swapped, or not downloadable (offline), stays
code-drawn, so a video is always made.
"""
from __future__ import annotations

import functools
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import zipfile

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
RELEASE = "https://github.com/bodrumundenizi-beep/free-ai-video-generator/releases/download/textures-v1/"
CAP = 200 * 1024 * 1024
MAPS = ("color.webp", "normal.webp", "rough.webp")
CREDIT = "Textures: Poly Haven (CC0)"
USER_AGENT = "AIVideoStudio/5.7"   # Poly Haven asks apps to name themselves
TIMEOUT = (10, 60)

# Hand-checked looks (step 11.5): place -> {material the place uses -> Poly Haven texture id}.
AUTO: dict[str, dict[str, str]] = {
    "home": {"painted wall": "painted_plaster_wall", "wood planks": "wood_floor", "raw wood": "white_oak_veneer"},
    "classroom": {"painted wall": "painted_plaster_wall", "wood planks": "rectangular_parquet", "raw wood": "white_oak_veneer"},
    "street": {"asphalt": "asphalt_02", "concrete": "concrete_pavement", "brick": "red_brick_03", "painted wall": "painted_plaster_wall"},
    "elevator": {"wood planks": "walnut_veneer", "rubber floor": "rubber_tiles"},
    # hospital: none on purpose. Every texture look made it grey and dirty (2026-12-06 sheets); it stays clean, code-drawn.
}
# The code-drawn materials a texture may replace: surfaces (floors, walls, wood, metal, ground...).
# Not objects drawn on a sphere or with their own look: the planet, leaves (tree tops became wooden
# balls in the stress test), water, lava, body tissue, paper, skin.
SURFACES = ("concrete", "plaster", "painted wall", "brushed steel", "painted metal", "rusty metal", "wood planks",
            "raw wood", "rubber floor", "marble tiles", "brick", "asphalt", "grass", "soil", "rock", "sand", "snow",
            "fabric", "leather", "plastic", "bark", "ice")
# what each surface is, in Poly Haven's words: the picker shows matching textures first
KIND = {"concrete": "wall", "plaster": "wall", "painted wall": "wall", "brick": "wall", "wood planks": "floor",
        "rubber floor": "floor", "marble tiles": "floor", "asphalt": "floor", "grass": "floor", "soil": "floor",
        "sand": "floor", "snow": "floor", "rock": "rock", "raw wood": "wood", "bark": "bark", "fabric": "fabric",
        "leather": "leather", "brushed steel": "metal", "painted metal": "metal", "rusty metal": "metal"}


def folder() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "AIVideoStudio", "textures")


@functools.lru_cache(maxsize=1)
def library() -> dict[str, dict]:
    """Every texture on the release: id -> {name, categories, surface, metres, zip, bytes, sha256, thumb}."""
    try:
        with open(os.path.join(HERE, "textures.json"), encoding="utf-8") as fh:
            return {t["id"]: t for t in json.load(fh)["textures"]}
    except (OSError, ValueError, KeyError):
        return {}


def have(tid: str) -> bool:
    return all(os.path.isfile(os.path.join(folder(), tid, m)) for m in MAPS)


def fetch(tid: str, session=None) -> str:
    """The texture's folder, downloading and checking it first if needed. Raises OSError,
    ValueError (wrong SHA-256 or unknown texture) or requests.RequestException."""
    entry = library().get(tid)
    if entry is None:
        raise ValueError(f"unknown texture {tid}")
    dest = os.path.join(folder(), tid)
    if not have(tid):
        r = (session or requests).get(RELEASE + entry["zip"], timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
        data = r.content
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"texture {tid} did not arrive intact")
        part = dest + ".part"
        shutil.rmtree(part, ignore_errors=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for m in MAPS:   # only the three maps, by name: nothing else in a zip is written
                os.makedirs(part, exist_ok=True)
                with open(os.path.join(part, m), "wb") as fh:
                    fh.write(z.read(m))
        shutil.rmtree(dest, ignore_errors=True)
        os.replace(part, dest)
    os.utime(dest)   # last used: the cap removes the least recently used
    return dest


def trim(keep=(), cap: int | None = None, root: str | None = None) -> None:
    """Delete the least recently used textures until the folder fits in ``cap`` (default CAP, read
    when called), never the ones in ``keep``."""
    cap = CAP if cap is None else cap
    root = root or folder()
    if not os.path.isdir(root):
        return
    dirs = [os.path.join(root, d) for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)) and d != "thumbs"]
    size = {d: sum(f.stat().st_size for f in pathlib.Path(d).iterdir()) for d in dirs}
    total = sum(size.values())
    for d in sorted(dirs, key=os.path.getmtime):
        if total <= cap:
            break
        if os.path.basename(d) in keep:
            continue
        shutil.rmtree(d, ignore_errors=True)
        total -= size[d]


def remove_all() -> None:
    shutil.rmtree(folder(), ignore_errors=True)


@functools.lru_cache(maxsize=None)
def surfaces(place: str) -> list[str]:
    """The swappable materials a place uses, read from the kit (kit/sets.js), in SURFACES order."""
    try:
        js = open(os.path.join(HERE, "kit", "sets.js"), encoding="utf-8").read()
    except OSError:
        return []
    starts = [(m.start(), m.group(1)) for m in re.finditer(r'^  "?([a-z ]+)"?\(\{THREE', js, re.M)]
    for i, (pos, name) in enumerate(starts):
        if name == place:
            body = js[pos: starts[i + 1][0] if i + 1 < len(starts) else len(js)]
            return [s for s in SURFACES if f'"{s}"' in body]
    return []


def thumb(tid: str, session=None) -> bytes | None:
    """A texture's small preview (WebP), cached on disk: from Poly Haven, else None."""
    entry = library().get(tid)
    if not entry:
        return None
    path = os.path.join(folder(), "thumbs", f"{tid}.webp")
    if os.path.isfile(path):
        with open(path, "rb") as fh:
            return fh.read()
    try:
        r = (session or requests).get(entry["thumb"], timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
    except (requests.RequestException, KeyError):
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(r.content)
    return r.content


def find(text: str = "", surface: str = "", limit: int = 60) -> list[dict]:
    """Textures whose name, tags or categories match ``text``; those made for ``surface`` first."""
    words = text.lower().split()
    hits = [t for t in library().values()
            if all(any(w in s.lower() for s in [t.get("name", ""), *t.get("tags", []), *t.get("categories", [])]) for w in words)]
    hits.sort(key=lambda t: (surface not in (t.get("surface") or "", *t.get("categories", [])), t.get("name", "")))
    return hits[:limit]


def look_for(places, chosen: dict | None = None) -> dict[str, dict[str, str]]:
    """The look of each place in ``places``: the user's picks, else the hand-checked Auto look."""
    chosen = chosen or {}
    out = {}
    for p in places:
        look = {m: t for m, t in {**AUTO.get(p, {}), **chosen.get(p, {})}.items() if m in SURFACES and t}   # "" = drawn by the app
        if look:
            out[p] = look
    return out


def prepare(looks: dict[str, dict[str, str]], progress=None, session=None, log=lambda m: None) -> dict:
    """Download what the looks need and say where each texture is, for the page:
    {place: {material: {"dir": file URL, "metres": [w, h]}}}. A texture that can't be had
    (offline, removed) is left out, so that surface stays code-drawn."""
    ids = list(dict.fromkeys(t for look in looks.values() for t in look.values()))
    got = {}
    for n, tid in enumerate(ids, 1):
        if progress is not None:
            progress(n, len(ids))
        try:
            got[tid] = fetch(tid, session)
        except (OSError, ValueError, requests.RequestException) as exc:
            log(f"Texture {tid} not used: {exc}")
    trim(keep=set(got))
    out = {}
    for place, look in looks.items():
        mats = {m: {"dir": pathlib.Path(got[t]).as_uri(), "metres": library()[t].get("metres") or [2, 2]}
                for m, t in look.items() if t in got}
        if mats:
            out[place] = mats
    return out
