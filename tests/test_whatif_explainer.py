"""5.7 step C: a what-if becomes a 3D explainer: facts, chain, place, scenes, video."""
import pytest

from vidgen import webfacts
from vidgen.explainer import ExplainerError, whatif


class FakeSession:
    def __init__(self, chain):
        self.chain, self.asked = chain, []

    def wiki_pages(self, question):
        self.asked.append(("pages", question))
        return ["Decompression sickness"]

    def what_if(self, question, facts):
        self.asked.append(("chain", question, facts))
        return self.chain


DIVE = [{"text": "The deeper you go, the more gas dissolves into your body.", "because": [1]},
        {"text": "If you come up too fast, those gases form bubbles.", "because": [2]},
        {"text": "The facts don't say how deep is too deep.", "because": []}]


def test_a_what_if_is_written_from_facts_and_put_in_the_right_place(monkeypatch):
    monkeypatch.setattr(webfacts, "whatif_facts", lambda q, suggested=None: (["fact one", "fact two"], suggested))
    s = FakeSession(DIVE)
    story = whatif.write("  What if you dived   too deep ", s)
    assert story.question == "What if you dived too deep?"   # tidied, with its question mark
    assert (story.set, story.pages, story.facts) == ("underwater", ["Decompression sickness"], ["fact one", "fact two"])
    assert s.asked[1] == ("chain", "What if you dived too deep?", ["fact one", "fact two"])
    scenes = story.plan.scenes
    assert [sc.line for sc in scenes][0] == "What if you dived too deep?" and len(scenes) == 4
    assert scenes[1].moments == ["go deep"] and scenes[2].moments == ["bubbles"]
    assert scenes[3].action == "shrug" and scenes[3].moments == []   # the honest step stays, and shows nothing
    assert whatif.write("What if you dived too deep?", FakeSession(DIVE), set_name="lab").set == "lab"   # the user's choice wins


def test_no_facts_or_no_answer_is_said_plainly(monkeypatch):
    monkeypatch.setattr(webfacts, "whatif_facts", lambda q, suggested=None: ([], []))
    with pytest.raises(ExplainerError, match="Wikipedia"):
        whatif.write("What if the Moon was cheese?", FakeSession(DIVE))
    monkeypatch.setattr(webfacts, "whatif_facts", lambda q, suggested=None: (["The Moon is rock."], ["Moon"]))
    honest = [{"text": "The facts don't say.", "because": []}]
    with pytest.raises(whatif.NotEnoughFacts):
        whatif.write("What if the Moon was cheese?", FakeSession(honest))
    with pytest.raises(ExplainerError, match="Type a what-if"):
        whatif.write("   ", FakeSession(DIVE))


def test_the_place_follows_the_words_not_the_elevator_s_everyday_ones():
    pick = whatif.pick_set
    assert pick("What if you missed the last train home?", [{"text": "You would have to stop and wait.", "because": [1]}]) == "street"
    assert pick("What if a shark swam toward you?", []) == "underwater"
    assert pick("What if your school day lasted five minutes?", []) == "classroom"
    assert pick("What if everyone stopped to open a door safely?", []) == whatif.DEFAULT_SET   # nothing points anywhere
    # "magnetic field" is not a field outdoors
    shield = [{"text": "The magnetic field shields the planet from the solar wind.", "because": [1]}]
    assert pick("What about Earth's magnetic field?", shield) == "space"
    outdoors = whatif.SET_WORDS["outdoors"]
    assert whatif._hits(outdoors, "lost in a field at night") == 1 and whatif._hits(outdoors, "Earth's magnetic field") == 0


def test_the_graphics_card_first_then_the_browser_s_own_drawing(monkeypatch):
    tried = []

    def fake_make(plan, out, gpu, **kw):
        tried.append(gpu)
        if gpu:
            raise ExplainerError("The 3D scene could not be drawn: no WebGL")
        return plan

    monkeypatch.setattr(whatif, "make", fake_make)
    story = whatif.Story("What if you dived too deep?", "underwater", DIVE)
    whatif.make_video(story, "out.mp4")
    assert tried == [True, False]
    monkeypatch.setattr(whatif, "make", lambda plan, out, gpu, **kw: (_ for _ in ()).throw(ExplainerError("no voice")))
    with pytest.raises(ExplainerError, match="no voice"):   # other problems are not retried
        whatif.make_video(story, "out.mp4")


class FakeLongSession(FakeSession):
    def __init__(self, parts, chains):
        super().__init__(None)
        self.parts, self.chains = parts, list(chains)

    def whatif_outline(self, question, parts):
        self.asked.append(("outline", question, parts))
        return self.parts

    def what_if(self, question, facts):
        self.asked.append(("chain", question, facts))
        return self.chains.pop(0)


def test_a_long_what_if_is_written_part_by_part_without_repeating_facts(monkeypatch):
    given = []

    def facts(q, suggested=None, skip=()):
        given.append(set(skip))
        return ([] if "nothing" in q else [f"{q} fact", "shared fact"]), ["Page " + q[-12:]]
    monkeypatch.setattr(webfacts, "whatif_facts", facts)
    things = ["Decompression", "nothing on Wikipedia", "Classroom exams", "years later"]
    honest = [{"text": "The facts don't say.", "because": []}]
    story = whatif.write_long("  What if you dived   too deep", FakeLongSession(things, [DIVE, DIVE, honest]))
    q = "What if you dived too deep?"
    assert story.question == q
    assert [p.question for p in story.parts] == [f"{q} What would happen to Decompression?",
                                                 f"{q} What would happen to Classroom exams?"]   # no facts / no answer: left out
    assert [p.title for p in story.parts] == ["What about decompression?", "What about classroom exams?"]
    assert given[1] == {story.parts[0].question + " fact", "shared fact"}   # later parts don't get the same facts
    assert [p.set for p in story.parts] == ["underwater", "classroom"]   # each part in its own place
    scenes = story.plan.scenes
    assert [s.line for s in scenes[:2]] == [q, "What about decompression?"]   # the narrator says the short title
    assert [s.set for s in scenes] == ["underwater"] * 5 + ["classroom"] * 4
    story.set = "lab"   # the user's one place for the whole video
    assert {s.set for s in story.plan.scenes} == {"lab"}


def test_a_long_what_if_with_under_two_parts_is_refused(monkeypatch):
    monkeypatch.setattr(webfacts, "whatif_facts", lambda q, suggested=None, skip=(): (["a fact"], ["Page"]))
    with pytest.raises(ExplainerError, match="split"):
        whatif.write_long("What if you dived too deep?", FakeLongSession(["pressure"], [DIVE]))
    with pytest.raises(whatif.NotEnoughFacts):
        whatif.write_long("What if you dived too deep?",
                          FakeLongSession(["a", "b"], [DIVE, [{"text": "x", "because": []}]]))
    assert whatif.title("NASA budget") == "What about NASA budget?"


def test_long_videos_default_to_wide_and_the_size_reaches_the_page():
    from gui import whatif_window
    from vidgen import explainer
    short = whatif.Story("What if?", "home", [{"text": "A.", "because": [1]}])
    assert whatif_window.default_shape(short) == whatif_window.TALL
    assert whatif_window.default_shape(whatif.LongStory("What if?", [short])) == whatif_window.WIDE_SHAPE
    plan = explainer.Plan("home", [explainer.Scene(line="Hello.")])
    spans, total = explainer.timeline([1.0], ["stand"])
    assert (explainer.page_data(plan, spans, [[]], total)["w"], explainer.page_data(plan, spans, [[]], total)["h"]) == explainer.SIZE
    data = explainer.page_data(plan, spans, [[]], total, size=explainer.WIDE)
    assert (data["w"], data["h"]) == (1920, 1080)


def test_the_person_acts_out_the_words_and_never_twice_the_same_in_a_row():
    from vidgen import explainer
    chain = [{"text": t, "because": [1]} for t in (
        "Years later the crater would fill with water.", "Dust would block the sun in the sky.",
        "Millions of people would need food.", "That leads to famine.", "It is a big rock.", "It is a big rock.")]
    acts = [s.action for s in explainer.plan_from_chain("space", "What if?", chain).scenes[1:]]
    assert acts[:4] == ["walk", "look up", "look around", "point"]
    assert all(a != b for a, b in zip(acts, acts[1:]))
    honest = explainer.plan_from_chain("space", "What if?", [{"text": "The facts don't say.", "because": []}])
    assert honest.scenes[1].action == "shrug"


def test_long_videos_get_chapter_shots_and_harmless_background_moments():
    from vidgen import explainer
    for place, names in whatif.BACKGROUND.items():
        assert set(names) <= set(explainer.MOMENTS[place]), place
    step = lambda t: {"text": t, "because": [1]}   # noqa: E731
    part = whatif.Story("What if?", "underwater", [step("It is a rock."), step("It is a rock too."), step("It is a stone."),
                                                   {"text": "The facts don't say.", "because": []}], title="What about rocks?")
    plan = whatif.LongStory("What if?", [part, part]).plan
    titles = [s for s in plan.scenes if s.line == "What about rocks?"]
    assert [s.camera for s in titles] == whatif.CHAPTER_SHOTS
    assert not any(s.moments for s in titles) and not plan.scenes[0].moments
    assert not any(s.moments for s in plan.scenes if s.action == "shrug")
    shown = [s.moments for s in plan.scenes if s.moments]
    assert shown and all(m in (["fish"], ["bubbles"]) for m in shown)


def test_the_space_planet_is_earth_unless_the_story_names_mars():
    from vidgen import explainer
    spans, total = explainer.timeline([1.0], ["stand"])
    data = lambda line: explainer.page_data(explainer.Plan("space", [explainer.Scene(line=line)]), spans, [[]], total)  # noqa: E731
    assert data("What if an asteroid hit the Earth?")["planet"] == "earth"
    assert data("What if people lived on Mars?")["planet"] == "mars"
    assert data("What if the Marshall Islands sank?")["planet"] == "earth"
    # a line that uses Mars as an example doesn't turn an Earth story red
    story = explainer.Plan("space", [explainer.Scene(line="What if an asteroid hit the Earth?"),
                                     explainer.Scene(line="Mars lost its magnetic field.")])
    spans2, total2 = explainer.timeline([1.0, 1.0], ["stand", "stand"])
    assert explainer.page_data(story, spans2, [[], []], total2)["planet"] == "earth"


def test_the_user_can_have_honest_steps_said_short(monkeypatch):
    said = []
    monkeypatch.setattr(whatif, "make", lambda plan, out, gpu, **kw: said.append([s.line for s in plan.scenes]) or plan)
    story = whatif.Story("What if?", "home", [{"text": "It gets dark.", "because": [1]},
                                             {"text": "The facts don't say what the cat would do.", "because": []}])
    assert whatif.honest_steps(story) == 1
    whatif.make_video(story, "x.mp4")
    whatif.make_video(story, "x.mp4", short_honest=True)
    assert said[0][2] == "The facts don't say what the cat would do."
    assert said[1][1:] == ["It gets dark.", whatif.SHORT_HONEST]
