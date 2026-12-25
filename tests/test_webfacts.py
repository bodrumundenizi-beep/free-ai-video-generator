import requests

from vidgen import webfacts


def test_which_ideas_are_looked_up():
    assert webfacts.wants_facts("top 5 AMD GPUs") and webfacts.wants_facts("fastest cars in 2025")
    assert not webfacts.wants_facts("write a scary story about being followed at night")
    assert not webfacts.wants_facts("why cats sleep so much")
    assert webfacts.search_words("make a video about the top 5 AMD GPUs") == "AMD GPUs"
    assert webfacts.wants_recent("newest iPhone") and not webfacts.wants_recent("tallest buildings")


def test_tables_become_text_and_the_newest_rows_are_chosen():
    page = ("<p>Intro about cars.</p><style>.x{}</style><h2>Records</h2><table>"
            "<tr><td>Old car</td><td>1990</td></tr><tr><td>New car</td><td>2025</td></tr></table>")
    parts = webfacts.sections(page)
    assert parts[0] == "Intro about cars." and "Old car | 1990" in parts[1]
    assert ".x{}" not in "".join(parts)
    picked = webfacts.choose(parts, 34, recent=True)
    assert "New car" in picked and "Old car" not in picked


class Http:
    def __init__(self, fail=False):
        self.fail = fail

    def get(self, url, params=None, headers=None, timeout=None):
        assert timeout and "AIVideoStudio" in headers["User-Agent"]
        if self.fail:
            raise requests.ConnectionError()
        answer = ({"query": {"search": [{"title": "List of cars"}]}} if params.get("list")
                  else {"parse": {"text": {"*": "<p>Fast car | 500 km/h</p>"}}})
        return type("R", (), {"json": lambda self: answer})()


def test_a_year_stays_and_the_idea_s_first_part_is_searched_too():
    idea = "the conquest of Istanbul in 1453, when Sultan Mehmed II took Constantinople"
    assert webfacts.queries(idea) == [
        "conquest of Istanbul in 1453",
        "conquest of Istanbul in 1453, when Sultan Mehmed II took Constantinople"]
    assert webfacts.queries("top 5 AMD GPUs") == ["AMD GPUs"]


class TwoSearches(object):
    def get(self, url, params=None, headers=None, timeout=None):
        if params.get("list"):
            top = "Fall of Constantinople" if "when" not in params["srsearch"] else "Mehmed II"
            answer = {"query": {"search": [{"title": top}, {"title": "Fetih 1453"}]}}
        else:   # a plain-text extract: no infobox, no tables
            answer = {"query": {"pages": {"1": {"extract": (
                f"About {params['titles']}, in 1453.\n\n\n== Siege ==\nThe siege took 53 "
                "days.\n\n\n== References ==\nA book.")}}}}
        return type("R", (), {"json": lambda self: answer})()


def test_the_top_page_of_each_search_comes_first_as_plain_sentences():
    text, titles = webfacts.facts("the conquest of Istanbul in 1453, when Sultan Mehmed II "
                                  "took Constantinople", TwoSearches())
    assert titles == ["Fall of Constantinople", "Mehmed II"]
    assert "About Fall of Constantinople, in 1453." in text and "Siege: The siege took 53" in text
    assert "A book" not in text   # reference lists left out


def test_facts_come_back_with_their_page_or_nothing_offline():
    text, titles = webfacts.facts("fastest cars", Http())
    assert titles == ["List of cars"] and "Fast car" in text
    assert webfacts.facts("fastest cars", Http(fail=True)) == ("", [])


class Wiki:
    """Page names that exist (some via a redirect), a disambiguation page, and full-text search
    hits that are a video game and an unrelated album."""
    PAGES = {"Lightning": "Lightning causes thunder because the air heats up fast. " * 1
             + "It strikes the ground about 8 million times a day, which starts many fires.",
             "Wildfire": "Many wildfires are started when lightning hits dry trees.",
             "Lightning strike": "A lightning strike can stop a heart, because the current is so strong."}

    def __init__(self):
        self.asked = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.asked.append(dict(params))
        if params.get("list"):
            answer = {"query": {"search": [{"title": "Lightning (video game)"}, {"title": "Axis: Bold as Love"},
                                           {"title": "Thunder"}, {"title": "Lightning strike"}]}}
        elif params.get("prop") == "pageprops":
            names = params["titles"].split("|")
            pages, redirects = {}, []
            for i, n in enumerate(names):
                if n == "Wild fire":
                    redirects.append({"from": n, "to": "Wildfire"}); n = "Wildfire"
                pages[str(i)] = ({"title": n} if n in self.PAGES else
                                 {"title": n, "pageprops": {"disambiguation": ""}} if n == "Never" else
                                 {"title": n, "missing": ""})
            answer = {"query": {"pages": pages, "redirects": redirects}}
        elif params.get("exintro"):   # 5.8: all the introductions in one request
            answer = {"query": {"pages": {str(i): {"title": t, "extract": self.PAGES.get(t, "")}
                                          for i, t in enumerate(params["titles"].split("|"))}}}
        else:
            answer = {"query": {"pages": {"1": {"extract": self.PAGES.get(params["titles"], "")}}}}
        return type("R", (), {"json": lambda self: answer})()


def test_what_if_facts_come_from_the_suggested_and_named_pages_not_from_games():
    facts, pages = webfacts.whatif_facts("What if lightning never existed?", Wiki(), suggested=["Wild fire", "Made up page"])
    # the suggestion (redirected), the idea's noun, then a search hit that shares a word with the idea
    assert pages == ["Wildfire", "Lightning", "Lightning strike"]
    assert "Many wildfires are started when lightning hits dry trees." in facts
    assert len(facts) == 4 and all(40 <= len(f) <= 260 for f in facts)
    assert webfacts.whatif_facts("What if lightning never existed?", Http(fail=True)) == ([], [])


def test_what_if_topics_are_the_idea_s_nouns():
    assert webfacts._topics("every traffic light in a city broke")[:3] == ["traffic light", "traffic", "light"]


class GrimWiki(Wiki):
    PAGES = dict(Wiki.PAGES, **{
        "Columbine High School massacre": "The school shooting left many students dead, because the gunmen planned it.",
        "Anxiety": "Anxiety can cause depression, self-harm or suicide when it lasts a long time. "
                   "Anxiety makes the heart beat faster because the body prepares to run."})


def test_a_what_if_leaves_out_killings_and_self_harm_unless_it_is_about_them():
    facts, pages = webfacts.whatif_facts("What if lightning made everyone anxious?", GrimWiki(),
                                         suggested=["Anxiety", "Columbine High School massacre", "Lightning"])
    assert "Columbine High School massacre" not in pages
    assert not any("suicide" in f for f in facts) and any("heart beat faster" in f for f in facts)
    facts, pages = webfacts.whatif_facts("What if nobody talked about suicide?", GrimWiki(), suggested=["Anxiety"])
    assert any("suicide" in f for f in facts)   # the idea itself is about it


def test_the_facts_a_long_what_if_already_used_are_not_given_again():
    first, _ = webfacts.whatif_facts("What if lightning never existed?", Wiki(), suggested=["Lightning"])
    again, _ = webfacts.whatif_facts("What if lightning never existed?", Wiki(), suggested=["Lightning"], skip=first[:1])
    assert again == first[1:]


class ElevatorWiki:
    """The school PC's case: the writer named "Elevator" and "Elevator Game" (a ritual)."""
    PAGES = {
        "Elevator": "An elevator is a machine that moves people between floors of a building. "
                    + " ".join(f"Elevator fact {n} says the cable holds the car between floors safely." for n in range(10)),
        "Elevator Game": "The Elevator Game is a ritual and urban legend about riding an elevator between floors. "
                         "Players press the floor buttons in order because the game says so.",
        "Floor": "A floor is the bottom surface of a room or vehicle.",
        "Elevator emergency brake": "An elevator emergency brake stops the car between floors when the cable fails. "
                                    "Trapped riders can die if they climb out, because the car may move.",
    }

    def __init__(self, fail=()):
        self.asked, self.fail = [], fail

    def get(self, url, params=None, headers=None, timeout=None):
        kind = ("search" if params.get("list") else "named" if params.get("prop") == "pageprops"
                else "intro" if params.get("exintro") else "extract")
        self.asked.append((kind, params.get("srsearch") or params.get("titles")))
        if kind in self.fail:
            raise requests.ConnectionError()
        if kind == "search":
            answer = {"query": {"search": [{"title": "Elevator emergency brake"}, {"title": "Elevator (film)"}]}}
        elif kind == "named":
            answer = {"query": {"pages": {str(i): ({"title": n} if n in self.PAGES else {"title": n, "missing": ""})
                                          for i, n in enumerate(params["titles"].split("|"))}}}
        elif kind == "intro":
            answer = {"query": {"pages": {str(i): {"title": t, "extract": self.PAGES.get(t, "")}
                                          for i, t in enumerate(params["titles"].split("|"))}}}
        else:
            answer = {"query": {"pages": {"1": {"extract": self.PAGES.get(params["titles"], "")}}}}
        return type("R", (), {"json": lambda self: answer})()


Q = "What if an elevator stopped between 2 floors?"


def test_the_elevator_game_is_left_out_and_a_safety_page_is_read():
    wiki = ElevatorWiki()
    facts, pages = webfacts.whatif_facts(Q, wiki, suggested=["Elevator", "Elevator Game"])
    read = [t for kind, t in wiki.asked if kind == "extract"]
    assert "Elevator emergency brake" in read and "Elevator Game" not in read and "Elevator (film)" not in read
    assert "Elevator emergency brake" in pages and not any("ritual" in f for f in facts)
    assert isinstance(facts, list) and isinstance(pages, list) and len(facts) <= webfacts.WHATIF_FACTS
    assert len(wiki.asked) <= 10
    # the search always runs, and the introductions are checked in one request before any page is read
    assert [k for k, _ in wiki.asked][:3] == ["named", "search", "intro"]


def test_a_page_named_after_one_of_the_idea_s_nouns_needs_more_of_the_idea_than_its_name():
    wiki = ElevatorWiki()
    webfacts.whatif_facts(Q, wiki)   # "Floor" is a real page, but about floors, not this idea
    read = [t for kind, t in wiki.asked if kind == "extract"]
    assert "Elevator" in read and "Floor" not in read


def test_a_failed_extra_request_keeps_what_already_worked():
    for fail in (("search",), ("intro",), ("named",)):
        facts, pages = webfacts.whatif_facts(Q, ElevatorWiki(fail=fail), suggested=["Elevator"])
        assert facts and pages, fail
    assert webfacts.whatif_facts(Q, ElevatorWiki(fail=("extract",)), suggested=["Elevator"]) == ([], [])


def test_the_second_search_uses_the_idea_s_nouns_when_few_pages_fit():
    wiki = ElevatorWiki(fail=("named",))   # only the search is left: one page, so a second search
    webfacts.whatif_facts(Q, wiki)
    searches = [t for kind, t in wiki.asked if kind == "search"]
    assert len(searches) == 2 and searches[1] == "elevator OR floors"
