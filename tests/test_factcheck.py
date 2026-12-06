"""5.7 step C: LettuceDetect marks what-if steps the facts don't clearly back (it never removes them)."""
import pytest

from vidgen import factcheck, writer
from vidgen.explainer import whatif

FACTS = ["Decompression sickness is caused by dissolved gases coming out of solution into bubbles "
         "inside the body when a diver surfaces too quickly.",
         "Divers breathing compressed air at depth absorb more nitrogen into their tissues."]
Q = "What if you dived too deep?"


@pytest.mark.skipif(not factcheck.installed(), reason="the fact checker's 300 MB model isn't downloaded")
def test_a_made_up_step_is_marked_and_a_backed_one_is_not():
    assert not factcheck.doubtful(Q, FACTS, "If you come up too quickly, the gases form bubbles inside your body.")
    assert factcheck.doubtful(Q, FACTS, "Below 40 metres your lungs turn into glass and you can hear colours.")


def _story():
    chain = [{"text": "backed", "because": [1]}, {"text": "made up", "because": [2]},
             {"text": "The facts don't say.", "because": []}]
    return whatif.Story(Q, "underwater", chain, FACTS, ["Decompression sickness"])


def test_check_marks_only_doubtful_backed_steps(monkeypatch):
    monkeypatch.setattr(factcheck, "ready", lambda stop=None, status=None: True)
    asked = []
    monkeypatch.setattr(factcheck, "doubtful", lambda q, f, step: asked.append(step) or step == "made up")
    story = _story()
    whatif.check(story)
    assert story.doubts == [False, True, False]
    assert asked == ["backed", "made up"]   # the honest "facts don't say" step isn't checked


def test_without_the_checker_or_when_it_breaks_nothing_is_marked_and_the_story_stays(monkeypatch):
    monkeypatch.setattr(factcheck, "ready", lambda stop=None, status=None: False)
    story = _story()
    whatif.check(story)
    assert story.doubts == [False, False, False]
    monkeypatch.setattr(factcheck, "ready", lambda stop=None, status=None: True)
    monkeypatch.setattr(factcheck, "doubtful", lambda *a: 1 / 0)
    whatif.check(story)
    assert story.doubts == [False, False, False] and len(story.chain) == 3

    def stopped(stop=None, status=None):   # Stop pressed during the first 300 MB fetch
        raise writer.Stopped("Stopped.")
    monkeypatch.setattr(factcheck, "ready", stopped)
    whatif.check(story)
    assert story.doubts == [False, False, False]
