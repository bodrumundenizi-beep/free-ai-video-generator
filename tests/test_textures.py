"""Poly Haven textures for the 3D explainers (5.7): download, check, cap, looks, offline."""
import hashlib
import io
import os
import re
import zipfile

import pytest
import requests

from vidgen.explainer import HERE, textures


def _zip(colour=b"c"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in (("color.webp", colour), ("normal.webp", b"n"), ("rough.webp", b"r"), ("evil.exe", b"x")):
            z.writestr(name, data)
    return buf.getvalue()


class _Http:
    def __init__(self, files, fail=False):
        self.files, self.fail, self.asked = files, fail, []

    def get(self, url, timeout=None, headers=None):
        self.asked.append(url)
        if self.fail:
            raise requests.ConnectionError("offline")
        return type("R", (), {"content": self.files[url.rsplit("/", 1)[1]], "raise_for_status": lambda self: None})()


@pytest.fixture
def lib(tmp_path, monkeypatch):
    zips = {f"tex-{t}.zip": _zip(t.encode()) for t in ("oak", "brick", "tiles")}
    entries = {t: {"id": t, "zip": f"tex-{t}.zip", "sha256": hashlib.sha256(zips[f"tex-{t}.zip"]).hexdigest(),
                   "metres": [2, 2]} for t in ("oak", "brick", "tiles")}
    monkeypatch.setattr(textures, "folder", lambda: str(tmp_path / "textures"))
    monkeypatch.setattr(textures, "library", lambda: entries)
    return zips, entries


def test_a_texture_is_downloaded_once_checked_and_only_its_maps_are_unpacked(lib):
    zips, _ = lib
    http = _Http(zips)
    d = textures.fetch("oak", http)
    assert sorted(os.listdir(d)) == ["color.webp", "normal.webp", "rough.webp"]   # not evil.exe
    assert textures.fetch("oak", http) == d and len(http.asked) == 1                # never twice


def test_a_texture_that_does_not_arrive_intact_is_refused(lib):
    zips, _ = lib
    with pytest.raises(ValueError):
        textures.fetch("oak", _Http({**zips, "tex-oak.zip": _zip(b"tampered")}))
    assert not textures.have("oak")


def test_the_cap_removes_the_least_recently_used_but_never_the_ones_in_use(lib, monkeypatch):
    zips, _ = lib
    http = _Http(zips)
    for i, t in enumerate(("oak", "brick", "tiles")):
        os.utime(textures.fetch(t, http), (1000 + i, 1000 + i))
    one = sum(os.path.getsize(os.path.join(textures.folder(), "oak", m)) for m in textures.MAPS)
    monkeypatch.setattr(textures, "CAP", one)          # read when trim runs, not when it was defined
    textures.trim(keep={"oak"})
    assert sorted(os.listdir(textures.folder())) == ["oak"]


def test_looks_swap_only_surfaces_and_picks_beat_auto(monkeypatch):
    monkeypatch.setattr(textures, "AUTO", {"home": {"painted wall": "brick", "wood planks": "oak"}})
    looks = textures.look_for(["home", "space"], {"home": {"wood planks": "tiles"}, "space": {"earth": "oak"}})
    assert looks == {"home": {"painted wall": "brick", "wood planks": "tiles"}}   # the planet stays drawn


def test_offline_the_video_keeps_its_code_drawn_materials(lib):
    zips, _ = lib
    said = []
    out = textures.prepare({"home": {"painted wall": "brick"}}, session=_Http(zips, fail=True), log=said.append)
    assert out == {} and said


def test_prepare_tells_the_page_where_each_texture_is(lib):
    zips, _ = lib
    out = textures.prepare({"home": {"painted wall": "brick"}}, session=_Http(zips))
    assert out["home"]["painted wall"]["dir"].startswith("file:") and out["home"]["painted wall"]["metres"] == [2, 2]


def test_every_surface_is_a_material_the_kit_draws():
    js = open(os.path.join(HERE, "kit", "textures.js"), encoding="utf-8").read()
    recipes = set(re.findall(r'^  "?([a-z ]+)"?\(\) \{', js, re.M))
    assert set(textures.SURFACES) <= recipes


def test_the_picker_knows_each_place_s_surfaces_and_drawn_beats_auto(monkeypatch):
    assert {"painted wall", "wood planks"} <= set(textures.surfaces("home"))
    assert "earth" not in textures.surfaces("space") and textures.surfaces("nowhere") == []
    monkeypatch.setattr(textures, "AUTO", {"home": {"painted wall": "brick"}})
    assert textures.look_for(["home"], {"home": {"painted wall": ""}}) == {}   # "" = drawn by the app


def test_search_puts_textures_for_the_surface_first(monkeypatch):
    monkeypatch.setattr(textures, "library", lambda: {
        "a": {"id": "a", "name": "Oak wall", "tags": ["wood"], "categories": ["wall"], "surface": "wall"},
        "b": {"id": "b", "name": "Oak floor", "tags": ["wood"], "categories": ["floor"], "surface": "floor"},
        "c": {"id": "c", "name": "Red brick", "tags": [], "categories": ["brick"], "surface": "wall"}})
    assert [t["id"] for t in textures.find("oak", "floor")] == ["b", "a"]
    assert [t["id"] for t in textures.find("", "wall")] == ["a", "c", "b"]


def test_the_bundled_list_has_what_the_app_needs_for_every_texture():
    lib = textures.library()
    assert len(lib) > 800
    for tid, t in lib.items():
        assert t["zip"] == f"tex-{tid}.zip" and len(t["sha256"]) == 64 and t["bytes"] > 0, tid
        assert len(t["metres"]) == 2 and t["thumb"].startswith("https://"), tid
    for look in textures.AUTO.values():
        assert set(look.values()) <= set(lib)
