"""A what-if becomes a 3D explainer video (5.7 step C).

    story = write("What if you dived too deep?", session)        # facts -> chain -> place -> scenes
    make_video(story, "out.mp4", music=..., sfx_folder=...)       # voice, 3D, sound

The Smart writer names the Wikipedia pages, webfacts picks 12 sentences from them, and the
what-if add-on writes the chain from those facts only. A step the facts don't back stays in,
honestly ("the facts don't say..."): Deniz would rather the video admit a gap than invent.
Only a chain that answers nothing at all is refused (NotEnoughFacts).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .. import factcheck, webfacts
from . import SETS, ExplainerError, Plan, Scene, make, normalise, plan_from_chain, presenter_for, says, MOMENTS, known_set, nobody_in, places

# Words that put a what-if in a place (the set), besides the set's own moment words.
SET_WORDS = {
    "home": ["house", "at home", "your home", "room", "sofa", "couch", "kitchen", "bedroom", "apartment", "candle",
             "power cut", "phone", "coffee", "fridge"],
    "elevator": ["elevator", "lift ", "lifts"],
    "street": ["city", "street", "traffic", "car ", "cars", "road", "town", "driver", "pedestrian", "bus ", "buses", "train ", "trains",
               "station", "bike", "bicycle", "cycling", "power line", "power plant", "electric"],
    "outdoors": ["forest", "woods", "camping", "camp ", "camps", "park", "tree", "mountain", "nature", "a field", "open field", "meadow",
                 "hike", "volcano", "lightning", "roller coaster", "wasp", "bee ", "bees", "insect", "sting"],
    "space": ["space", "planet", "moon", "asteroid", "astronaut", "orbit", "rocket", "galaxy", "mars", "satellite", "red giant", "star ", "stars"],
    "lab": ["chemical", "experiment", "lab ", "labs", "acid", "reaction", "bleach", "ammonia", "flask", "scientist", "reactor", "nuclear", "radiation",
            "van de graaff", "static"],
    "inside body": ["blood", "heart", "germ ", "germs", "virus", "body", "cell ", "cells", "immune", "brain", "nerve", "infection", "shrink"],
    "underwater": ["ocean", "sea ", "underwater", "dive ", "dives", "dived", "diver ", "divers ", "diving", "shark", "fish", "swim", "submarine", "coral"],
    "classroom": ["school", "class ", "classroom", "teacher", "student", "exam", "test ", "homework", "lesson"],
    "airplane": ["plane ", "planes", "flight", "airplane", "pilot", "airport", "aircraft", "turbulence"],
    "arctic": ["arctic", "antarctic", "polar", "glacier", "iceberg", "north pole", "south pole", "penguin", "avalanche",
               "ski ", "skiing", "snow"],
    "desert": ["desert", "sahara", "camel", "cactus", "dune", "sandstorm", "oasis"],
    "castle": ["castle", "medieval", "knight", "king", "queen", "siege", "kingdom", "middle ages"],
    "hospital": ["hospital", "doctor", "surgery", "broken", "injury", "ambulance", "nurse", "sick", "x ray"],
}
DEFAULT_SET = "outdoors"
# The hand-made places any everyday idea falls into: a photo place the question names wins over these, but
# never over a place with its own things happening (the elevator's brakes, the classroom's hands up).
# The 5.7 place whose real version is the default now (Deniz, 2026-12-12); the drawn one stays in the place list.
REAL = {"street": "busy street", "classroom": "lecture room"}
GENERAL = ("home", "street", "outdoors", "lab", "arctic")


class NotEnoughFacts(ExplainerError):
    """Every step says the facts don't cover it: there is no story to show."""


@dataclass
class Story:
    question: str
    set: str
    chain: list[dict]                       # [{"text", "because": [fact numbers]}]
    facts: list[str] = field(default_factory=list)
    pages: list[str] = field(default_factory=list)
    doubts: list[bool] = field(default_factory=list)   # per step: the fact checker isn't sure of it
    title: str = ""   # a long what-if's part: what the narrator says instead of the whole question
    writer: dict = field(default_factory=dict)   # writer.Session.writer_info: model, add-on, gpu

    @property
    def plan(self) -> Plan:
        plan = normalise(plan_from_chain(self.set, self.question, self.chain))
        return background_moments(plan) if nobody_in(self.set) else plan   # nobody to watch there: the place itself moves


def _hits(words: list[str], text: str) -> int:
    t = " " + re.sub(r"[^a-z]+", " ", text.lower()) + " "
    return sum(t.count(" " + w) for w in words)


def pick_set(question: str, chain: list[dict], default: str = DEFAULT_SET) -> str:
    """The place that fits best: its words in the question count three times, in the steps
    once, and each of its moments a step would show counts once more, but only for a place
    the words already point to (the elevator's "stop", "safe", "open" are in every story).
    Ties: the earlier set."""
    steps = " ".join(str(s.get("text") or "") for s in chain)
    def score(name):
        place = 3 * _hits(SET_WORDS.get(name, []), question) + _hits(SET_WORDS.get(name, []), steps)
        if not place:
            return 0
        return place + sum(says(name, m, line) for m in MOMENTS.get(name, []) for line in [question, *steps.split(". ")])
    best = max(SETS, key=score)
    asked = {name: _hits(p["words"], question) for name, p in places.library().items()}
    # as many words each: the one the question names first ("a pirate found your ship")
    text = " " + re.sub(r"[^a-z]+", " ", question.lower())
    first = {name: min((text.find(" " + w.rstrip()) % 10000 for w in places.library()[name]["words"]), default=0) for name in asked}
    photo = max(asked, key=lambda name: (asked[name], -first[name]), default="")
    if photo and asked[photo] and (best in GENERAL or not score(best) or asked[photo] > _hits(SET_WORDS.get(best, []), question)):
        return photo
    return real(best) if score(best) > 0 else default


def real(name: str) -> str:
    return REAL[name] if REAL.get(name) in places.library() else name


def find_set(question: str, chain: list[dict], session) -> str:
    """The place for an idea: from its words, else the Smart writer picks one from the list."""
    found = pick_set(question, chain, default="")
    if found:
        return found
    named = getattr(session, "place", None)   # absent on old sessions and in tests
    found = named(question, [*SETS, *places.library()]) if named else ""
    return real(found) if known_set(found) else DEFAULT_SET


_PER = re.compile(r"(?:(?:milli|micro|nano|kilo|centi)?(?:second|metre|meter|gram|litre|liter)|minute|hour|day|week|month|year|"
                  r"decade|century|mile|person|square|cubic)s?\b", re.I)


def sayable(chain: list[dict]) -> list[dict]:
    """The steps as they are read out: "red/yellow light" was said as "red slash yellow", and "metres/second" is
    "metres per second". Not "km/h" or "and/or"."""
    for step in chain:
        step["text"] = re.sub(r"(?<=[a-z]{3})/(?=[a-z]{3})",
                              lambda m: " per " if _PER.match(m.string, m.end()) else " or ", step["text"])
    return chain


def answers_nothing(chain: list[dict]) -> bool:
    return not any(s.get("because") for s in chain)


def write(question: str, session, set_name: str | None = None) -> Story:
    """The facts, the chain and the place for a what-if. ``session``: an open writer.Session.
    Raises ExplainerError when the web can't be reached or has nothing, NotEnoughFacts when
    the facts answer nothing."""
    question = " ".join(question.split())
    if not question:
        raise ExplainerError("Type a what-if first.")
    if not question.endswith("?"):
        question += "?"
    facts, pages = webfacts.whatif_facts(question, suggested=session.wiki_pages(question))
    if not facts:
        raise ExplainerError("Wikipedia couldn't be reached, or it has nothing on this idea. "
                             "Check the internet connection, or try another what-if.")
    chain = sayable(session.what_if(question, facts))
    if answers_nothing(chain):
        raise NotEnoughFacts("Not enough facts for this idea: Wikipedia doesn't say what would "
                             "happen. Try another what-if, or say it differently.")
    return Story(question, set_name if known_set(set_name or "") else find_set(question, chain, session), chain, facts, pages,
                 writer=dict(getattr(session, "writer_info", {})))


# 5.8: an explainer is a what-if with another question: any topic ("Why does 0.999... equal 1?", "hello in
# Spanish") taught step by step from facts, each step with a line for the board, in the real classroom.
EXPLAIN_SET = "classroom"


def explain(topic: str, session, set_name: str | None = None) -> Story:
    """The facts and the steps for an explainer. Raises ExplainerError like write(), NotEnoughFacts when the
    facts explain nothing. Board lines with numbers are worked out before they are shown (board.checked)."""
    topic = " ".join(topic.split())
    if not topic:
        raise ExplainerError("Type a topic first.")
    pages, words = session.explain_pages(topic)
    facts, found = webfacts.explain_facts(topic, suggested=pages, words=words)
    if not facts:
        raise ExplainerError("Wikipedia couldn't be reached, or it has nothing on this topic. "
                             "Check the internet connection, or try another topic.")
    chain = sayable(session.explain(topic, facts))
    if answers_nothing(chain):
        raise NotEnoughFacts("Not enough facts to explain this: Wikipedia doesn't cover it. "
                             "Try another topic, or say it differently.")
    return Story(topic, set_name if known_set(set_name or "") else real(EXPLAIN_SET), chain, facts, found,
                 writer=dict(getattr(session, "writer_info", {})))


PHOTO_PLACES = 3   # in one long video: each is a big picture in the graphics card's memory, and hopping about confuses
LONG_PARTS = 12   # ~3-4 steps a part, ~5 s a line: 10 parts made 3.6 min (2026-12-05), 12 aim for ~4.5


def title(thing: str) -> str:
    """A part's spoken title: "What about teacher workload?" (an acronym keeps its capitals)."""
    first = thing[:1].lower() if thing[1:2].islower() or len(thing) == 1 else thing[:1]
    return f"What about {first}{thing[1:]}?"


CHAPTER_SHOTS = ["crane up", "wide"]
# Moments a place can show without changing what the story says (no time passing, nobody leaving,
# nobody cheering at bad news): long videos use them where nothing else happens.
BACKGROUND = {"classroom": ["students"], "space": ["orbit"], "underwater": ["fish", "bubbles"],
              "inside body": ["blood flow"], "airplane": ["clouds"], "arctic": ["aurora", "breath"],
              "castle": ["torches"], "hospital": ["heart monitor", "drip"], "lab": ["bubbling", "screen"],
              "street": ["traffic", "crowd"], "busy street": ["traffic", "crowd"], "desert": ["heat"]}


def background_moments(plan: Plan, skip=()) -> Plan:
    """Every other scene with nothing happening gets one of its place's background moments,
    taking turns. Not the opening question, the part titles (``skip``) or "the facts don't say"
    steps, where showing something would look like an answer."""
    turn = 0
    for i, sc in enumerate(plan.scenes):
        options = BACKGROUND.get(sc.set, [])
        if i == 0 or i in skip or sc.moments or sc.action == "shrug" or not options:
            continue
        if turn % 2 == 0:
            sc.moments = [options[(turn // 2) % len(options)]]
        turn += 1
    return plan


@dataclass
class LongStory:
    """A long what-if (~5 min): the question, then parts that follow each other in time, each a
    what-if of its own with its own facts and chain. One video: each part in its own place."""
    question: str
    parts: list[Story]

    @property
    def writer(self) -> dict:   # the last part's: a failed add-on stays failed for the rest
        return self.parts[-1].writer

    @property
    def set(self) -> str:
        return self.parts[0].set

    @set.setter
    def set(self, name: str) -> None:   # the user chose one place for the whole video
        for part in self.parts:
            part.set = name

    @property
    def pages(self) -> list[str]:
        return list(dict.fromkeys(p for part in self.parts for p in part.pages))

    @property
    def plan(self) -> Plan:
        scenes, titles = [Scene(line=self.question, set=self.set)], set()
        for n, part in enumerate(self.parts):
            for k, sc in enumerate(plan_from_chain(part.set, part.title or part.question, part.chain).scenes):
                sc.set = part.set
                if k == 0:   # the part's title: a chapter shot
                    sc.camera = CHAPTER_SHOTS[n % len(CHAPTER_SHOTS)]
                    titles.add(len(scenes))
                scenes.append(sc)
        plan = normalise(Plan(self.set, scenes))
        return background_moments(plan, skip=titles)


def write_long(question: str, session, set_name: str | None = None, parts: int = LONG_PARTS,
               status=lambda text: None) -> LongStory:
    """A long what-if: the writer splits it into parts (writer.Session.whatif_outline), then each part is
    written like a short one, from its own facts; a sentence an earlier part used isn't given
    again, so parts don't repeat each other. A part Wikipedia has nothing on is left out.
    Raises ExplainerError / NotEnoughFacts like write() when fewer than 2 parts are left."""
    question = " ".join(question.split())
    if not question:
        raise ExplainerError("Type a what-if first.")
    if not question.endswith("?"):
        question += "?"
    status("Splitting the idea into parts...")
    asked = session.whatif_outline(question, parts)
    if len(asked) < 2:
        raise ExplainerError("The Smart writer couldn't split this idea into parts. Try a short video, "
                             "or say the idea differently.")
    used: set[str] = set()
    done: list[Story] = []
    whole = None   # the place the whole idea points to, for parts that point nowhere
    for n, thing in enumerate(asked, 1):
        status(f"Writing part {n} of {len(asked)}: {thing}")
        sub = f"{question} What would happen to {thing}?"
        facts, pages = webfacts.whatif_facts(sub, suggested=session.wiki_pages(sub), skip=used)
        if not facts:
            continue
        chain = sayable(session.what_if(sub, facts))
        if answers_nothing(chain):
            continue
        used.update(facts)
        if whole is None:
            whole = find_set(question, chain, session)
        # a part moves to another place only when its own name points there ("classroom exams"):
        # its steps alone ("...into your body") would hop between places for no reason
        names_place = any(_hits(words, thing) for words in [*SET_WORDS.values(), *(p["words"] for p in places.library().values())])
        place = set_name if known_set(set_name or "") else pick_set(thing, chain, default=whole) if names_place else whole
        used_photos = {p.set for p in done if p.set in places.library()}
        if place in places.library() and place not in used_photos and len(used_photos) >= PHOTO_PLACES:
            place = whole if whole not in places.library() or whole in used_photos else done[-1].set
        done.append(Story(sub, place, chain, facts, pages, title=title(thing),
                          writer=dict(getattr(session, "writer_info", {}))))
    if len(done) < 2:
        raise NotEnoughFacts("Not enough facts for a long video on this idea: Wikipedia doesn't say "
                             "enough about what would happen. Try a short video, or another what-if.")
    return LongStory(question, done)


def check(story: Story | LongStory, should_stop=None, status=lambda text: None) -> None:
    """Mark the steps whose words aren't clearly in the facts (factcheck, LettuceDetect). They
    stay in the story; the window shows them yellow. Steps that already say the facts don't
    cover them aren't checked. Without the checker (offline), nothing is marked."""
    if isinstance(story, LongStory):
        for part in story.parts:
            check(part, should_stop, status)
        return
    story.doubts = [False] * len(story.chain)
    try:
        if not factcheck.ready(should_stop, status):   # Stop during the first fetch keeps the story too
            return
        status("Checking each step against the facts...")
        for i, step in enumerate(story.chain):
            if step.get("because"):
                story.doubts[i] = factcheck.doubtful(story.question, story.facts, str(step.get("text") or ""))
    except Exception:  # noqa: BLE001 - Stopped, a bad file, onnxruntime: none may lose the written story
        story.doubts = [False] * len(story.chain)


SHORT_HONEST = "The facts don't say."


def honest_steps(story: Story | LongStory) -> int:
    """How many steps say the facts don't cover something."""
    parts = story.parts if isinstance(story, LongStory) else [story]
    return sum(1 for p in parts for step in p.chain if not step.get("because"))


# Below these, the window says Wikipedia had little. Tuned on tools/whatif_eval.py (2026-12-08): the plan's
# 3 pages / 4 steps would have flagged 23 of 26 ideas; these flag 11.
THIN_PAGES = 2
THIN_STEPS = 3


def thin(story: Story | LongStory) -> bool:
    """The facts behind the story are thin: few pages gave facts, or few steps have a source."""
    parts = story.parts if isinstance(story, LongStory) else [story]
    sourced = sum(len(p.chain) for p in parts) - honest_steps(story)
    return len(story.pages) < THIN_PAGES or sourced < THIN_STEPS


def make_video(story: Story | LongStory, out_path: str, short_honest: bool = False, **kw) -> Plan:
    """Draw the story. The graphics card first (fast); if its WebGL can't draw the page,
    the browser's own software drawing (slower, but it works on every PC). ``short_honest``:
    the narrator says each "the facts don't say ..." step as just "The facts don't say."
    (the user's choice; the window still shows them in full). ``presenter``: one of PEOPLE,
    left out = picked from the question."""
    kw["presenter"] = kw.get("presenter") or presenter_for(story.question)
    plan = story.plan
    if short_honest:
        for sc in plan.scenes:
            if sc.action == "shrug":   # only honest steps shrug
                sc.line = SHORT_HONEST
    try:
        return make(plan, out_path, gpu=True, **kw)
    except ExplainerError as exc:
        if "could not be drawn" not in str(exc):
            raise
        return make(plan, out_path, gpu=False, **kw)
