"""5.7: the Smart writer's what-if chain, written only from numbered facts, with its add-on."""
import json

import pytest

from vidgen import writer
from vidgen.writer import WriterError
from test_writer import FakeModel, session, no_real_files  # noqa: F401 (fixture)

FACTS = ["Quicksand is sand and water.", "People can't sink all the way.", "Panic makes it worse."]


def chain(*steps):
    return json.dumps({"steps": [{"text": t, "because": b} for t, b in steps]})


def test_the_question_and_numbered_facts_go_in_exactly_as_trained():
    model = FakeModel([chain(("It holds you up.", [2]))])
    with session(model) as s:
        s.what_if("What if you got stuck in quicksand?", FACTS)
    body = model.bodies[0]
    assert body["messages"][0]["content"] == writer.WHATIF_PROMPT and body["temperature"] == 0.0
    assert body["messages"][1]["content"] == ("What if you got stuck in quicksand?\n\nFacts:\n"
                                              "[1] Quicksand is sand and water.\n"
                                              "[2] People can't sink all the way.\n"
                                              "[3] Panic makes it worse.")


def test_made_up_fact_numbers_are_dropped_and_honest_steps_kept():
    steps = writer.parse_whatif(chain(("A", [1, 9, 0, 2, 2]), ("B", []), ("", [1])), 3)
    assert steps == [{"text": "A", "because": [1, 2]}, {"text": "B", "because": []}]
    with pytest.raises(WriterError):
        writer.parse_whatif("not json", 3)
    with pytest.raises(WriterError):
        writer.parse_whatif(chain(("", [1])), 3)


def test_no_facts_no_chain():
    with session(FakeModel()) as s, pytest.raises(WriterError):
        s.what_if("What if?", [])


def test_the_add_on_is_on_for_the_what_if_only(monkeypatch):
    monkeypatch.setattr(writer, "whatif_lora", lambda _stop=None: "whatif-lora.gguf")
    model = FakeModel([chain(("It holds you up.", [2])), json.dumps({"hook": "Watch this."})])
    with session(model) as s:
        s.what_if("What if you got stuck in quicksand?", FACTS)
        s.hook("a tip")   # anything else asked in the same session
    assert model.loras == ["whatif-lora.gguf"]
    assert [b["lora"][0]["scale"] for b in model.bodies] == [1.0, 0.0]


def test_without_the_add_on_the_plain_model_writes_it(monkeypatch):
    model = FakeModel([chain(("It holds you up.", [2]))])
    with session(model) as s:   # no Qwen3-VL 4B here: whatif_lora() is None
        assert s.what_if("What if?", FACTS) == [{"text": "It holds you up.", "because": [2]}]
    assert model.loras == [None] and "lora" not in model.bodies[0]
    monkeypatch.setattr(writer, "whatif_lora", lambda _stop=None: "whatif-lora.gguf")
    model = FakeModel([chain(("It holds you up.", [2]))])
    model.lora_broken = True   # llama.cpp won't load it: the writer still answers, without it
    with session(model) as s:
        s.what_if("What if?", FACTS)
    assert model.loras == ["whatif-lora.gguf", None] and "lora" not in model.bodies[0]


def test_a_story_after_a_what_if_never_uses_the_what_if_add_on(monkeypatch):
    monkeypatch.setattr(writer, "whatif_lora", lambda _stop=None: "whatif-lora.gguf")
    monkeypatch.setattr(writer, "story_lora", lambda _stop=None: None)   # story add-on missing
    model = FakeModel([chain(("It holds you up.", [2]))])
    with session(model) as s:
        s.what_if("What if?", FACTS)
        assert s._lora == "whatif-lora.gguf"
        monkeypatch.setattr(s, "_ask", lambda *a, **k: (_ for _ in ()).throw(WriterError("stop")))
        with pytest.raises(WriterError):
            s._write_story("idea", None, "60 s", 100, 100, None, 0, None)
        assert s._lora is None


def test_a_failed_fetch_is_not_tried_again(monkeypatch):
    tries = []

    def fail(**_kw):
        tries.append(1)
        raise WriterError("offline")
    monkeypatch.setattr(writer, "upgraded", lambda: True)
    monkeypatch.setattr(writer, "download", fail)
    monkeypatch.setattr(writer, "_whatif_failed", False)
    assert writer.whatif_lora() is None and writer.whatif_lora() is None and tries == [1]


def test_the_writer_names_wikipedia_pages_for_a_what_if():
    model = FakeModel([json.dumps({"pages": ["Power outage", " ", "Candle", 7]})])
    with session(model) as s:
        assert s.wiki_pages("What if the power went out?") == ["Power outage", "Candle"]
    assert model.bodies[0]["messages"][0]["content"] == writer.WIKI_PAGES_PROMPT
    assert model.bodies[0]["temperature"] == 0.0


def test_an_unreadable_page_list_is_no_hint_not_an_error():
    with session(FakeModel(['{"pages": ["Power out'])) as s:
        assert s.wiki_pages("What if the power went out?") == []


def test_a_long_what_if_is_split_into_the_real_things_it_affects():
    model = FakeModel([json.dumps({"parts": ["Teacher workload.", "teacher workload", " ", "School  budget?"]})])
    with session(model) as s:
        assert s.whatif_outline("What if a whole country went to one school?", 10) == ["Teacher workload", "School budget"]
    assert model.bodies[0]["messages"][0]["content"] == writer.WHATIF_OUTLINE_PROMPT.format(n=10)
    assert model.bodies[0]["temperature"] == 0.0 and "lora" not in model.bodies[0]   # the plain model
    with session(FakeModel(['{"parts": ["Teach'])) as s, pytest.raises(WriterError):
        s.whatif_outline("What if a whole country went to one school?")


def test_an_add_on_that_will_not_load_costs_one_extra_start_not_one_per_what_if(monkeypatch):
    monkeypatch.setattr(writer, "whatif_lora", lambda _stop=None: "whatif-lora.gguf")
    monkeypatch.setattr(writer, "upgraded", lambda: True)
    model = FakeModel([chain(("It holds you up.", [2]))] * 3)
    model.lora_broken = True
    with session(model) as s:
        s.what_if("What if?", FACTS)
        s.what_if("What if?", FACTS)
        assert s.writer_info["addon"] == "failed to load"
    with session(model) as s:   # a new session in the same app run doesn't try it again
        s.what_if("What if?", FACTS)
    assert model.loras == ["whatif-lora.gguf", None, None]


def test_writer_info_says_which_writer_and_add_on_wrote_it(monkeypatch):
    def info(found, upgraded):
        monkeypatch.setattr(writer, "whatif_lora", lambda _stop=None: found)
        monkeypatch.setattr(writer, "upgraded", lambda: upgraded)
        with session(FakeModel([chain(("A.", [1]))]), gpu=True) as s:
            s.what_if("What if?", FACTS)
            return s.writer_info
    assert info("whatif-lora.gguf", True) == {"model": writer.current().name, "gpu": True, "addon": True}
    assert info(None, True)["addon"] == "not downloaded"   # missing, or the fetch failed
    assert info(None, False)["addon"] is False              # Qwen3 4B: it has no add-on
