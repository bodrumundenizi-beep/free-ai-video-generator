"""tools/whatif_eval.py: the recorder replays saved Wikipedia answers and counts what was read."""
import importlib.util
import json
import os

import pytest
import requests

PATH = os.path.join(os.path.dirname(__file__), "..", "tools", "whatif_eval.py")
spec = importlib.util.spec_from_file_location("whatif_eval", PATH)
whatif_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(whatif_eval)


def test_the_recorder_replays_counts_and_fails_like_the_network_on_a_missing_answer(tmp_path):
    params = {"action": "query", "prop": "extracts", "explaintext": 1, "titles": "Elevator"}
    text = "An elevator moves people between the floors of a building safely. " * 2
    saved = {json.dumps(params, sort_keys=True): {"query": {"pages": {"1": {"title": "Elevator", "extract": text}}}}}
    path = tmp_path / "elevator.json"
    path.write_text(json.dumps(saved), encoding="utf-8")
    rec = whatif_eval.Recorder(str(path), live=False)
    assert rec.get("api", params=params).json()["query"]["pages"]["1"]["title"] == "Elevator"
    assert (rec.requests, rec.read, rec.pool) == (1, ["Elevator"], 2)
    with pytest.raises(requests.RequestException):
        rec.get("api", params={"action": "query", "list": "search"})
    assert (rec.requests, rec.missing) == (2, 1)


def test_on_topic_counts_facts_sharing_two_idea_words():
    q = "What if an elevator stopped between floors?"
    assert whatif_eval.on_topic(q, ["Elevator cars stop at floors.", "An elevator is a machine."]) == 1


def test_slug_is_a_safe_file_name():
    assert whatif_eval.slug("What if?") == "what-if"
    assert whatif_eval.slug("???") == "empty"
