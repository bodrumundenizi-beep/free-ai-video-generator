"""The photo places (5.8): the list, picking one from an idea, download and check, and offline."""
import hashlib
import io
import json
import os
import zipfile

import pytest
import requests

from gui import place_picker
from vidgen import explainer
from vidgen.explainer import places, textures, whatif


def test_every_listed_place_is_complete_and_no_name_is_taken():
    lib = places.library()
    assert len(lib) >= 80 and not set(lib) & set(explainer.SETS)
    for name, p in lib.items():
        assert p["words"] and len(p["sha256"]) == 64 and {"back.webp", "light.hdr", "place.json"} <= set(p["files"]), name
        assert all(os.path.basename(f) == f for f in p["files"]) and os.path.isfile(places.thumb(name)), name
        assert set(p["moments"]) <= set(explainer._SAYS.get(name, explainer._WEATHER)) and p["nearest"] in explainer.SETS, name


@pytest.mark.parametrize("question, place", [
    ("What if the beach disappeared?", "beach"), ("What if pyramids were built today?", "egypt"),
    ("What if a volcano erupted next to your town?", "volcano"), ("What if you worked only 4 days a week?", "office"),
    ("What if a pirate found your ship?", "pirate beach"),          # the first one named
    ("What if every police officer ate pizza?", "restaurant"),      # an officer is not an office
    # the hand-made places keep the ideas they act out better
    ("What if the elevator cable snapped?", "elevator"), ("What if your school day lasted five minutes?", "lecture room"),
    ("What if a driver ran a red light?", "busy street"), ("What if your heart beat twice as fast?", "inside body")])
def test_an_idea_gets_its_place(question, place):
    assert whatif.pick_set(question, []) == place


@pytest.mark.parametrize("question", ["What if a strong earthquake hit Tokyo?", "What if you were running out of oxygen?",
                                      "What if there were 10 billion people?", "What if you travelled faster than light?",
                                      "What if your phone was dead for a week?", "What if firefighters stopped fighting fires?"])
def test_everyday_words_do_not_name_a_place(question):
    assert whatif.pick_set(question, []) not in ("gym", "race track", "market", "graveyard", "boxing ring")


def test_a_long_video_uses_only_a_few_photo_places(monkeypatch):
    parts = ["beach crowds", "stadium seats", "cinema tickets", "egypt trips", "casino nights"]
    monkeypatch.setattr(whatif.webfacts, "whatif_facts", lambda q, suggested=(), skip=(): ([q], ["Page"]))

    class Session:
        whatif_outline = lambda self, q, n: parts  # noqa: E731
        wiki_pages = lambda self, q: []  # noqa: E731
        what_if = lambda self, q, facts: [{"text": "Something changes.", "because": [1]}]  # noqa: E731
        place = lambda self, q, names: "home"  # noqa: E731
    sets = [p.set for p in whatif.write_long("What if tourism stopped?", Session()).parts]
    assert sets[:3] == ["beach", "stadium", "cinema"] and len(set(sets) & set(places.library())) == whatif.PHOTO_PLACES


def test_the_writer_picks_when_no_word_points_anywhere():
    class Session:
        def place(self, question, names):
            assert "beach" in names and "elevator" in names
            return "gym"
    assert whatif.find_set("What if you held a plank for a week?", [], Session()) == "gym"
    assert whatif.find_set("What if you held a plank for a week?", [], object()) == whatif.DEFAULT_SET
    Session.place = lambda self, q, n: "the moon's kitchen"
    assert whatif.find_set("What if you held a plank for a week?", [], Session()) == whatif.DEFAULT_SET


def test_a_plan_keeps_a_photo_place_and_only_its_weather():
    plan = explainer.normalise(explainer.Plan("Beach", [explainer.Scene("Rain falls on the traffic.", moments=["rain", "traffic"])]))
    assert plan.scenes[0].set == "beach" and plan.scenes[0].moments == ["rain"]
    assert explainer.nobody_in("volcano") and explainer.nobody_in("space") and not explainer.nobody_in("beach")


@pytest.fixture
def shed(tmp_path, monkeypatch):
    spec = {"name": "shed", "props": [{"file": "box.glb", "x": 0}, {"made": "towel", "x": 1}], "walkers": [[-5, 1]], "outdoor": False}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in (("back.webp", b"b"), ("light.hdr", b"l"), ("box.glb", b"g"), ("place.json", json.dumps(spec)), ("../evil.exe", b"x")):
            z.writestr(name, data)
    entry = {"name": "shed", "zip": "old_shed.zip", "sha256": hashlib.sha256(buf.getvalue()).hexdigest(), "outdoor": False, "words": ["shed"],
             "moments": [], "nobody": False, "files": ["back.webp", "box.glb", "light.hdr", "place.json"]}
    monkeypatch.setattr(textures, "folder", lambda: str(tmp_path / "textures"))
    monkeypatch.setattr(places, "library", lambda: {"shed": entry})

    class Http:
        asked, data, offline = 0, buf.getvalue(), False

        def get(self, url, timeout=None, headers=None):
            assert url.endswith("/places-v1/old_shed.zip")
            self.asked += 1
            if self.offline:
                raise requests.ConnectionError("offline")
            return type("R", (), {"content": self.data, "raise_for_status": lambda s: None})()
    return Http(), tmp_path


def test_a_place_is_downloaded_once_and_described_for_the_page(shed):
    http, tmp = shed
    for _ in range(2):
        got = places.prepare(["home", "shed"], http)
    assert http.asked == 1 and list(got) == ["shed"]
    assert sorted(os.listdir(tmp / "places" / "old_shed")) == ["back.webp", "box.glb", "light.hdr", "place.json"]
    assert not (tmp / "places" / "evil.exe").exists()
    assert got["shed"]["back"].startswith("file:") and got["shed"]["props"][0]["file"].endswith("box.glb") and "file" not in got["shed"]["props"][1]
    assert len(explainer.crowd_files(["shed"], "male_adult_01", got)["shed"]) == 1   # one walker: one person's files


def test_a_damaged_or_missing_place_is_left_out(shed):
    http, _tmp = shed
    said = []
    http.offline = True
    assert places.prepare(["shed"], http, said.append) == {} and "shed" in said[0]
    http.offline, http.data = False, b"tampered"
    assert places.prepare(["shed"], http, said.append) == {} and not places.have("shed")


def test_the_picker_finds_places_by_name_or_word():
    assert place_picker.find("")[:2] == explainer.SETS[:2] and len(place_picker.find("")) == len(explainer.SETS) + len(places.library())
    assert "stadium" in place_picker.find("soccer") and place_picker.find("zzz") == []


def test_the_real_street_is_the_default_and_the_drawn_one_can_still_be_chosen(monkeypatch):
    assert whatif.pick_set("What if all traffic stopped?", []) == "busy street" and "street" in place_picker.find("street")
    monkeypatch.setattr(places, "library", lambda: {})
    assert whatif.pick_set("What if all traffic stopped?", []) == "street"


def test_the_real_street_tells_braking_from_crashing():
    plan = explainer.plan_from_chain("busy street", "What if brakes failed?", [
        {"text": "A driver brakes hard.", "because": [1]}, {"text": "Two cars collide.", "because": [1]}])
    assert "car brakes" in plan.scenes[1].moments and "car crash" not in plan.scenes[1].moments and "car crash" in plan.scenes[2].moments
    both = explainer.plan_from_chain("busy street", "What if?", [{"text": "Cars would brake hard and crash more often.", "because": [1]}])
    assert "car crash" in explainer.normalise(both).scenes[1].moments   # only two are shown: the crash is one of them


def test_every_car_of_a_place_comes_with_its_credit():
    import pathlib
    recipe = pathlib.Path(places.folder()) / "busy_street" / "place.json"
    if not recipe.is_file():
        pytest.skip("the place is not on this PC")
    cars = json.loads(recipe.read_text(encoding="utf-8"))["cars"]
    assert len(cars) >= 4 and all(" by " in c["credit"] and "CC" in c["credit"] and "https://" in c["credit"] for c in cars)


def test_every_place_where_people_can_be_shares_some_moments():
    lib = places.library()
    for name, p in lib.items():
        shared = places.shared(name)
        assert shared == [] if p["nobody"] else "earthquake" in shared, name
        # "board" has no words: an explainer's board lines start it (places.BOARDS)
        assert set(shared) - {"board"} <= set(explainer._SHARED) and not set(shared) & set(p["moments"]), name
        assert ("board" in shared) == (name in places.BOARDS), name
    assert places.shared("beach")[:2] == ["sunset", "night"] and "lights out" in places.shared("office")
    for line in ("Rayleigh scattering is the deflection of light by tiny particles.", "The electric field of a light wave moves them.",
                 "At night the power of the sun is gone from the sky."):
        assert not explainer.says("lecture room", "lights out", line), line
    for line in ("Then the lights go out.", "The power went out.", "A blackout hits the city.", "Without electricity, nothing works."):
        assert explainer.says("lecture room", "lights out", line), line
    assert "sunset" not in places.shared("city at night") and "lights out" not in places.shared("greenhouse")
    assert "crowd" in places.shared("city square") and "crowd" not in places.shared("busy street")   # it has its own
    assert set(places.CROWDED) <= set(lib)
    # their own moments first, then the shared ones, then the weather
    assert explainer.moments_of("busy street")[:6] == ["night", "car crash", "car brakes", "traffic", "crowd", "sunset"]
    assert explainer.moments_of("beach") == ["sunset", "night", "earthquake", "rain", "snow", "lightning"]


def test_a_shared_moment_shows_when_its_line_talks_about_it():
    plan = explainer.normalise(explainer.Plan("office", [
        explainer.Scene("An earthquake shakes the office.", moments=["earthquake"]),
        explainer.Scene("Then the lights go out and the smoke alarm rings.", moments=["lights out", "smoke alarm"]),
        explainer.Scene("Nothing else happens.", moments=["earthquake"])]))
    quake, dark, calm = plan.scenes
    assert quake.moments == ["earthquake"] and quake.action == "jolt" and "shake" in quake.effects
    assert dark.moments == ["lights out", "smoke alarm"] and calm.moments == []
    assert [e[0] for e in explainer._sound_events(plan, [(0, 1), (1, 2), (2, 3)])] == ["impactSoft_medium_001.ogg", "click_003.ogg", "impactBell_heavy_000.ogg"]
    # no sunset after nightfall, in any photo place
    late = explainer.normalise(explainer.Plan("beach", [explainer.Scene("Night falls.", moments=["night"]),
                                                        explainer.Scene("Then the sunset.", moments=["sunset"])]))
    assert late.scenes[1].moments == []


def test_the_real_classroom_is_the_default_and_its_photo_is_credited():
    assert whatif.real("classroom") == "lecture room" and explainer.known_set("classroom")   # the drawn one can still be chosen
    assert explainer.moments_of("lecture room")[:2] == ["bell", "paper plane"]
    plan = explainer.normalise(explainer.Plan("lecture room", [explainer.Scene("The bell rings and a paper plane flies.", moments=["bell", "paper plane"])]))
    assert plan.scenes[0].moments == ["bell", "paper plane"]
    assert [e[0] for e in explainer._sound_events(plan, [(0, 1)])] == ["impactBell_heavy_000.ogg"]
