"""5.7: 3D explainer scene plans: names fixed to what the kit has, timing, and the page data."""
import json
import os
import re

import pytest

from vidgen import explainer
from vidgen.explainer import ExplainerError, Plan, Scene


def plan(*scenes, set_name="elevator"):
    return Plan(set_name, [Scene(**s) if isinstance(s, dict) else Scene(line=s) for s in scenes])


def _js_list(file, name):
    text = open(os.path.join(explainer.HERE, "kit", file), encoding="utf-8").read()
    return json.loads(re.search(rf"export const {name} = (\[.*?\]);", text, re.S).group(1))


def test_the_python_lists_match_the_kit():
    assert explainer.ACTIONS == _js_list("person.js", "ACTIONS")
    assert explainer.MOODS == _js_list("person.js", "MOODS")
    assert explainer.NOBODY == _js_list("sets.js", "NOBODY")
    assert explainer.MOVES == _js_list("camera.js", "MOVES")
    sets = open(os.path.join(explainer.HERE, "kit", "sets.js"), encoding="utf-8").read()
    assert explainer.SETS == re.findall(r'^  "?([a-z][a-z ]*)"?\(\{', sets, re.M)


def test_unknown_names_become_safe_ones_and_aliases_are_understood():
    p = explainer.normalise(plan(dict(line="a", action="Stumble", mood="nervous", camera="zoom_in"),
                                 dict(line="b", action="juggle", mood="bored", camera="dolly zoom",
                                      effects=["sparkles", "Alarm"]),
                                 set_name="moon base"))   # no such set: the safe default
    first, second = p.scenes
    assert p.set == "outdoors" and first.set == second.set == "outdoors"
    assert (first.action, first.mood, first.camera) == ("jolt", "worried", "push in")
    assert (second.action, second.mood, second.effects) == ("stand", "calm", ["alarm"])


def test_a_jolt_shakes_the_camera_and_effects_are_not_doubled():
    s = explainer.normalise(plan(dict(line="a", action="jolt", effects=["shake", "flicker", "shake"]))).scenes[0]
    assert s.effects == ["shake", "flicker"]
    assert explainer.normalise(plan(dict(line="a", action="jolt"))).scenes[0].effects == ["shake"]


def test_missing_cameras_open_wide_vary_and_end_pulling_back():
    moves = [s.camera for s in explainer.normalise(plan(*"abcdef")).scenes]
    assert moves[0] == "push in" and moves[-1] == "pull back"
    assert all(a != b for a, b in zip(moves, moves[1:]))


def test_the_same_move_twice_in_a_row_is_changed():
    moves = [s.camera for s in explainer.normalise(plan(dict(line="a", camera="close"),
                                                        dict(line="b", camera="close"))).scenes]
    assert moves[0] == "close" and moves[1] != "close"


def test_labels_are_cut_to_four_words_and_only_a_label_can_warn():
    a, b = explainer.normalise(plan(dict(line="a", label="  one two three four five ", warn=True),
                                    dict(line="b", warn=True))).scenes
    assert a.label == "one two three four" and a.warn
    assert b.label == "" and not b.warn


def test_empty_lines_are_dropped_and_a_plan_with_none_is_refused():
    assert [s.line for s in explainer.normalise(plan("a", "  ", "b  c")).scenes] == ["a", "b c"]
    with pytest.raises(ExplainerError):
        explainer.normalise(plan(" ", ""))


def test_each_scene_lasts_its_line_plus_room_and_walking_takes_longer():
    spans, total = explainer.timeline([2.0, 3.0], ["stand", "walk"])
    lead, tail = explainer.LEAD, explainer.TAIL
    assert spans[0] == (0.0, round(lead + 2 + tail, 3))
    assert spans[1][0] == spans[0][1] and total == spans[1][1]
    assert spans[1][1] - spans[1][0] == pytest.approx(lead + 3 + tail + 1.2)


def test_caption_words_move_to_their_scene():
    p = explainer.normalise(plan("hello there", "goodbye"))
    spans, total = explainer.timeline([1.0, 1.0], ["stand", "stand"])
    data = explainer.page_data(p, spans, [[(0.0, .4, "hello"), (.5, .4, "there")], [(0.1, .5, "goodbye")]],
                               total)
    assert data["lines"][0]["words"][1] == {"t": round(explainer.LEAD + .5, 3), "d": .4, "w": "there"}
    assert data["lines"][1]["words"][0]["t"] == round(spans[1][0] + explainer.LEAD + .1, 3)
    assert [s["start"] for s in data["scenes"]] == [a for a, _ in spans] and data["total"] == total


def test_the_page_loads_the_kit_from_the_app_and_text_cannot_end_the_script(tmp_path):
    p = explainer.normalise(plan(dict(line="a", label="</script><b>")))
    spans, total = explainer.timeline([1.0], ["stand"])
    page = explainer.build_page(explainer.page_data(p, spans, [[]], total), str(tmp_path))
    html = open(page, encoding="utf-8").read()
    assert "EXPLAINER_DATA" not in html and "KIT_URL" not in html
    assert "</script><b>" not in html and "<\\/script><b>" in html
    assert 'from "file:///' in html and "/kit/person.js" in html


def test_the_data_is_written_once_and_cannot_open_a_comment(tmp_path):
    p = explainer.normalise(plan(dict(line="a", label="<!-- x")))
    spans, total = explainer.timeline([1.0], ["stand"])
    html = open(explainer.build_page(explainer.page_data(p, spans, [[]], total), str(tmp_path)),
                encoding="utf-8").read()
    assert html.count('"total":') == 1 and "<!-- x" not in html


def test_sound_effects_follow_actions_and_effects():
    p = explainer.normalise(plan(dict(line="a", action="jolt"), dict(line="b", action="press"),
                                 dict(line="c", effects=["alarm"])))
    spans, _total = explainer.timeline([1.0, 1.0, 1.0], [s.action for s in p.scenes])
    names = [n for n, _at, _lvl in explainer._sound_events(p, spans)]
    assert names == ["impactSoft_medium_001.ogg", "click_003.ogg", "impactBell_heavy_000.ogg"]
    assert all(os.path.exists(os.path.join(os.path.dirname(explainer.HERE), "..", "..", "assets", "sfx", n))
               for n in names)



def test_the_moment_lists_match_the_kit():
    text = open(os.path.join(explainer.HERE, "kit", "sets.js"), encoding="utf-8").read()
    assert explainer.MOMENTS == json.loads(re.search(r"export const MOMENTS = (\{.*?\});", text, re.S).group(1))
    assert set(explainer.MOMENTS) <= set(explainer.SETS)


def test_moments_are_kept_only_where_the_set_has_them():
    a, b, c = explainer.normalise(plan(dict(line="Cables, brakes and air gaps keep you safe.", moments=["Cables", "brakes", "air"]),
                                       dict(line="You walk out.", moments=["Walk_Out", "volcano", "walk out"]),
                                       dict(line="The cables hold.", set="street", moments=["cables"]))).scenes
    assert a.moments == ["cables", "brakes"]          # two at most
    assert (b.moments, b.action) == (["walk out"], "walk")   # walking out takes a walk's time
    assert c.moments == []                            # the street has no cables
    spans, total = explainer.timeline([1.0], ["walk"])
    assert explainer.page_data(explainer.Plan("elevator", [a]), spans, [[]], total)["scenes"][0]["moments"] == ["cables", "brakes"]


def test_a_moment_shows_only_when_its_line_talks_about_it():
    a, b = explainer.normalise(plan(dict(line="The car stops dead.", moments=["stop", "cables"]),
                                    dict(line="Then it EXPLODES!", set="lab", moments=["boom", "screen"]))).scenes
    assert a.moments == ["stop"]       # the line says nothing about cables
    assert b.moments == ["boom"]       # word starts, any case: "explo" in "EXPLODES"
    assert not explainer.says("street", "traffic", "A scary story")   # "car" must start a word


def test_the_story_cannot_contradict_itself():
    home = explainer.normalise(plan(
        dict(line="The power goes out and the room goes dark.", moments=["lights out"]),
        dict(line="The TV news says the storm is coming.", moments=["tv"]),             # dead TV
        dict(line="The smoke alarm beeps.", moments=["smoke alarm"]),                   # no fire yet
        dict(line="A candle sets the sofa on fire, and the smoke alarm screams.", moments=["fire", "smoke alarm"]),
        set_name="home")).scenes
    assert [s.moments for s in home] == [["lights out"], [], [], ["fire", "smoke alarm"]]
    night = explainer.normalise(plan(dict(line="Night falls.", moments=["night"]),
                                     dict(line="The sunset glows orange in the evening.", moments=["sunset"]),
                                     set_name="outdoors")).scenes
    assert night[1].moments == []      # no sunset after nightfall
    tv_first = explainer.normalise(plan(dict(line="The TV news is on.", moments=["tv"]),
                                        dict(line="Then the power goes out.", moments=["lights out"]),
                                        set_name="home")).scenes
    assert [s.moments for s in tv_first] == [["tv"], ["lights out"]]   # the other order is fine


def test_a_what_if_chain_becomes_scenes_with_the_moments_its_lines_name():
    p = explainer.normalise(explainer.plan_from_chain("home", "What if a candle set your sofa on fire?", [
        {"text": "The flame spreads to the sofa and the fire grows.", "because": [1]},
        {"text": "Smoke reaches the smoke alarm, which beeps loudly.", "because": [2]},
        {"text": "You open the door and get out into the fresh air.", "because": [3]},
        {"text": "The facts don't say how fast people escape.", "because": []}]))
    assert [s.line for s in p.scenes][0] == "What if a candle set your sofa on fire?"
    assert [s.moments for s in p.scenes] == [["fire"], ["fire"], ["smoke alarm"], ["door open", "walk out"], []]
    assert [s.mood for s in p.scenes] == ["calm", "worried", "calm", "calm", "calm"]
    assert p.scenes[3].action == "walk" and p.scenes[4].action == "shrug"   # nothing to show: a shrug
    assert not explainer.says("home", "walk out", "Fire safety rules")      # 'safe ' is a whole word
    assert explainer.says("home", "walk out", "You are safe.")


def test_weather_and_the_new_sets_answer_to_their_words():
    assert explainer.says("street", "rain", "Heavy rain pours down.") and explainer.says("castle", "lightning", "A storm rolls in.")
    assert explainer.says("home", "flood", "Flood water rises.") and not explainer.says("home", "rain", "Heavy rain")   # no rain indoors
    assert explainer.says("outdoors", "lava", "The volcano erupts.") and not explainer.says("outdoors", "night", "Snow starts to fall.")
    assert explainer.says("hospital", "x-ray", "An X-ray shows the bone.") and explainer.says("airplane", "oxygen masks", "Oxygen masks drop.")
    s = explainer.normalise(explainer.Plan("classroom", [explainer.Scene("Everyone raises their hands.", moments=["hands up"])])).scenes[0]
    assert s.moments == []   # hands up needs the students first


def test_a_realistic_presenter_needs_its_files(tmp_path, monkeypatch):
    monkeypatch.setattr(explainer, "HERE", str(tmp_path))
    assert explainer.person_files("female_adult_01") is None   # not there: the drawn person
    (tmp_path / "people").mkdir()
    for name in ("female_adult_01.glb", "motions_f.glb"):
        (tmp_path / "people" / name).write_bytes(b"glTF")
    files = explainer.person_files("female_adult_01")
    assert files["body"].endswith("/people/female_adult_01.glb") and files["motions"].endswith("/people/motions_f.glb")
    assert explainer.person_files("") is None and explainer.person_files("../secret") is None


def test_the_realistic_presenter_knows_every_action():
    text = open(os.path.join(explainer.HERE, "kit", "people.js"), encoding="utf-8").read()
    poses = re.search(r"const POSES = \{(.*?)\n  \};", text, re.S).group(1)
    assert sorted(re.findall(r'^    "([a-z ]+)": \(', poses, re.M)) == sorted(explainer.ACTIONS)


def test_the_kit_loads_only_files_the_build_takes():
    """The spec bundles kit/*.js and lib/*.js: an import from a deeper folder would break the built app only."""
    for folder in ("kit", "lib"):
        for name in os.listdir(os.path.join(explainer.HERE, folder)):
            text = open(os.path.join(explainer.HERE, folder, name), encoding="utf-8").read()
            for path in re.findall(r"""from ['"](\.[^'"]+)['"]""", text):
                target = os.path.normpath(os.path.join(explainer.HERE, folder, path))
                assert os.path.exists(target) and os.path.basename(os.path.dirname(target)) in ("kit", "lib"), path


def test_the_same_idea_always_gets_the_same_person():
    who = explainer.presenter_for("What if your elevator stopped?")
    assert who == explainer.presenter_for("what if your  elevator stopped?") and who in explainer.PEOPLE
    assert {explainer.presenter_for(f"What if {n}?") for n in range(90)} == set(explainer.EVERYDAY)
    assert explainer.presenter_for("What if there were no doctors?") == "medical_female_02"
    assert explainer.crowd_files(["street", "home"], "police_male_03").keys() == {"street"}
    assert len(explainer.crowd_files(["street"], "police_male_03")["street"]) == len(explainer.CROWDS["street"]) - 1


def test_the_bundled_people_are_all_there():
    """A missing file would quietly bring the old drawn person back."""
    for name in explainer.PEOPLE:
        assert explainer.person_files(name), name
    assert os.path.exists(os.path.join(explainer.HERE, "people", "LICENSE.md"))
