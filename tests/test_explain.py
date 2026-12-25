"""5.8: explainers of any topic: facts (Wikipedia + Wiktionary), steps with board lines, the calculator
check, and the lines written on the real classroom's whiteboard."""
import json

import pytest

from vidgen import webfacts, writer
from vidgen.explainer import ExplainerError, Plan, Scene, board, normalise, page_data, places, whatif
from vidgen.explainer.whatif import NotEnoughFacts
from test_writer import FakeModel, session, no_real_files  # noqa: F401 (fixture)


@pytest.mark.parametrize("line", ["1/3 = 0.333...", "3 × 0.333... = 0.999...", "0.999… = 1", "2² + 3² = 13",
                                  "½ + ¼ = ¾", "1,000 × 3 = 3,000", "1/7 = 0.142857142857...", "0.1666... = 1/6",
                                  "√16 + 1 = 5", "22/7 ≈ 3.14", "2^10 = 1024", "1492"])
def test_true_math_is_written(line):
    assert board.checked(line) == line


@pytest.mark.parametrize("line", ["2² + 3² = 12", "2 + 2 = 5", "1/3 = 0.33", "22/7 = 3.14", "10 ÷ 0 = 1",
                                  "1 = 1 = 2", "√2 = 1.41", "10^100 = 1", "1 + 1 = 2 = 2 + 2 + 2 + 2 + 2 + 2 + 2 + 2"])
def test_wrong_or_unreadable_math_is_not(line):
    assert board.checked(line) == ""


@pytest.mark.parametrize("line, kept", [("0.999... = 1 (exact equality)", True), ("half = 1/2 = 0.5", True),
                                        ("Archimedean property → 0.999... = 1", True), ("0.999... = infinite 9s", True),
                                        ("2 + 2 = 4 apples", True), ("2x = 4", True), ("10^n > 0", True),
                                        ("Archimedean property → 2 + 2 = 5", False), ("half = 1/2 = 0.6", False),
                                        ("x = 3 + 4 = 8", False), ("2 + 2 = 5 apples", False),
                                        ("0.999... ≤ 1 and 1 - 0.999... < 1/10^n →", False)])   # the last: cut off
def test_sums_among_words_are_worked_out_too(line, kept):
    assert board.checked(line) == (line if kept else "")


def test_the_reason_a_line_is_left_out_is_the_real_one():
    for line, why in (("Rayleigh scattering: small particles, small vs. wavelength", "too long for the board"), ("... < 1/10^n →", "it is cut off"),
                      ("2 + 2 = 5", "the calculator says it is wrong")):
        assert board.checked(line) == "" and board.why_not(line) == why


def test_words_are_written_as_they_are():
    assert board.checked("  hola   =  hello ") == "hola = hello"
    assert board.checked("x + 1 = 2") == "x + 1 = 2"   # algebra: nothing to work out
    assert board.checked("") == ""


def test_the_explainer_asks_the_plain_model_and_keeps_each_board_line():
    answer = json.dumps({"steps": [{"text": "A third is 0.333...", "because": [1], "board": " 1/3 =  0.333... "},
                                   {"text": "So it is 1.", "because": [2, 9], "board": ""}]})
    model = FakeModel([answer])
    with session(model) as s:
        steps = s.explain("Why does 0.999... equal 1?", ["fact one", "fact two"])
    assert steps == [{"text": "A third is 0.333...", "because": [1], "board": "1/3 = 0.333..."},
                     {"text": "So it is 1.", "because": [2], "board": ""}]
    body = model.bodies[0]
    assert body["messages"][0]["content"] == writer.EXPLAIN_PROMPT and body["temperature"] == 0.0
    assert not any(l.get("scale") for l in body.get("lora", []))   # never the what-if add-on
    with session(FakeModel()) as s, pytest.raises(writer.WriterError):
        s.explain("x", [])


def test_the_writer_names_pages_and_words_to_look_up():
    with session(FakeModel([json.dumps({"pages": ["Spanish language", ""], "words": ["hola", 3]})])) as s:
        assert s.explain_pages("hello in Spanish") == (["Spanish language"], ["hola"])
    with session(FakeModel(['{"pages": ['])) as s:
        assert s.explain_pages("hello in Spanish") == ([], [])


class Http:
    def __init__(self, answers):
        self.answers, self.urls = answers, []

    def get(self, url, **kw):
        self.urls.append(url)
        answer = self.answers.get(url.rsplit("/", 1)[-1])
        if answer is None:
            raise webfacts.requests.ConnectionError("offline")
        return type("R", (), {"json": lambda _self: answer})()


def test_a_word_means_what_wiktionary_says_the_named_language_first():
    http = Http({"hola": {"en": [{"language": "English", "partOfSpeech": "Interjection",
                                  "definitions": [{"definition": "<a href='/wiki/hello'>Hello</a>, hi."}]}],
                          "es": [{"language": "Spanish", "partOfSpeech": "Interjection",
                                  "definitions": [{"definition": "hello, hi"}, {"definition": "x"}]}]}})
    found = webfacts.word_facts(["hola", "nada"], "hello in Spanish", http)
    assert found == ['In Spanish, "hola" (interjection) means: hello, hi',
                     'In English, "hola" (interjection) means: Hello, hi.']   # "nada" couldn't be reached: left out
    assert webfacts.word_facts([], "x", http) == []


def test_an_explainer_gets_more_facts_than_a_what_if_with_a_word_first(monkeypatch):
    asked = {}

    def facts(topic, http=None, suggested=None, **kw):
        asked.update(kw, topic=topic)
        return [f"fact {i}" for i in range(30)][:kw["count"]], ["Page"]
    monkeypatch.setattr(webfacts, "whatif_facts", facts)
    monkeypatch.setattr(webfacts, "word_facts", lambda words, topic, http=None: [f"means {w}" for w in words])
    found, pages = webfacts.explain_facts("Why does 0.999... equal 1?", words=["hola"])
    assert asked["topic"] == "0.999... equal 1" and asked["explain"] and asked["count"] == webfacts.EXPLAIN_FACTS > webfacts.WHATIF_FACTS
    assert found[0] == "means hola" and len(found) == webfacts.EXPLAIN_FACTS and pages == ["Wiktionary", "Page"]


class FakeSession:
    writer_info = {"model": "Qwen3", "addon": False}

    def __init__(self, steps):
        self.steps = steps

    def explain_pages(self, topic):
        return ["0.999..."], []

    def explain(self, topic, facts):
        return self.steps


STEPS = [{"text": "One third is 0.333 repeating.", "because": [1], "board": "1/3 = 0.333..."},
         {"text": "Three thirds make one whole.", "because": [2], "board": "3 × 0.333... = 1.5"},   # wrong: not written
         {"text": "So 0.999 repeating is exactly 1.", "because": [2], "board": "0.999... = 1"},
         {"text": "The facts don't say who first noticed.", "because": [], "board": ""}]


def test_an_explainer_is_taught_in_the_real_classroom_with_checked_board_lines(monkeypatch):
    monkeypatch.setattr(webfacts, "explain_facts", lambda t, suggested=None, words=None: (["f1", "f2"], suggested))
    story = whatif.explain("  Why does 0.999... equal 1? ", FakeSession(STEPS))
    assert story.question == "Why does 0.999... equal 1?" and story.pages == ["0.999..."]
    assert story.set == whatif.real("classroom")
    plan = story.plan
    assert [s.board for s in plan.scenes] == ["", "1/3 = 0.333...", "", "0.999... = 1", ""]
    if "board" in places.shared(story.set):   # the camera turns to the board while a line is written
        assert [("board" in s.moments) for s in plan.scenes] == [False, True, False, True, False]


def test_an_explainer_with_no_facts_or_no_answer_is_refused(monkeypatch):
    monkeypatch.setattr(webfacts, "explain_facts", lambda t, suggested=None, words=None: ([], []))
    with pytest.raises(ExplainerError):
        whatif.explain("Why is the sky blue?", FakeSession(STEPS))
    monkeypatch.setattr(webfacts, "explain_facts", lambda t, suggested=None, words=None: (["f"], ["P"]))
    with pytest.raises(NotEnoughFacts):
        whatif.explain("Why is the sky blue?", FakeSession([{"text": "The facts don't say.", "because": [], "board": ""}]))
    with pytest.raises(ExplainerError):
        whatif.explain("   ", FakeSession(STEPS))


def test_only_a_place_with_a_whiteboard_turns_to_it_and_the_page_gets_the_lines(monkeypatch):
    monkeypatch.setattr(places, "library", lambda: {"lecture room": {"moments": ["bell"]}, "beach": {"moments": [], "outdoor": True}})
    assert "board" in places.shared("lecture room") and "board" not in places.shared("beach")
    plan = normalise(Plan("lecture room", [Scene("Topic"), Scene("A line", board="1 + 1 = 2"),
                                           Scene("Another", set="beach", board="2 + 2 = 4")]))
    assert [s.moments for s in plan.scenes] == [[], ["board"], []]
    data = page_data(plan, [(0, 1), (1, 2), (2, 3)], [[], [], []], 3)
    assert [s["board"] for s in data["scenes"]] == ["", "1 + 1 = 2", "2 + 2 = 4"]


def test_a_page_with_another_number_is_another_topic():
    assert webfacts._numbers("World War II") == {"2"} and webfacts._numbers("World War I") == {"1"}
    assert webfacts._numbers("what caused world war 1") == {"1"} and webfacts._numbers("I am here") == set()


def test_page_names_given_as_links_are_page_names():
    answer = json.dumps({"pages": ["https://en.wikipedia.org/wiki/World_War_I", "Japanese numerals - Wikipedia"],
                         "words": ["五", "五"]})
    with session(FakeModel([answer])) as s:
        assert s.explain_pages("what caused world war 1") == (["World War I", "Japanese numerals"], ["五"])


def test_a_line_a_little_over_the_forty_asked_for_is_still_written():
    """5 of 7 lines were left off the board on the HP, most of them by 1 to 6 characters (2026-12-24)."""
    for line in ("Light → oscillation → scattered light (dipole)", "Sky blue = sunlight + atmosphere + scattering"):
        assert 40 < len(line) <= board.MAX and board.checked(line) == line


def test_a_slash_between_words_is_read_as_or():
    steps = whatif.sayable([{"text": "This leaves red/yellow light."}, {"text": "At 90 km/h and/or 1/3 of it."}])
    assert [s["text"] for s in steps] == ["This leaves red or yellow light.", "At 90 km/h and/or 1/3 of it."]


def test_a_slash_before_a_unit_is_read_as_per():
    steps = whatif.sayable([{"text": "Sound moves at 343 metres/second, or 767 miles/hour."}, {"text": "5 litres/minute of day/night air."}])
    assert [s["text"] for s in steps] == ["Sound moves at 343 metres per second, or 767 miles per hour.", "5 litres per minute of day or night air."]
