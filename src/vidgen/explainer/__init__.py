"""3D explainer videos (5.7 plan 1): a scene plan becomes a fully animated 3D video.

A plan is one set (a place from the kit) and one scene per narrated line. Each scene says what
the person does and feels, how the camera moves, an optional label and effects. Names that the
kit doesn't have are mapped to safe ones here, so a plan from the writer never breaks a render.

    plan = Plan("elevator", [Scene("What if...", action="stand", camera="push in"), ...])
    make(plan, "out.mp4", music=..., sfx_folder=...)

The page (page.html) draws the frames with three.js and the kit (kit/*.js); the promo browser
records it, the app's offline voice reads the lines, and the sound is mixed here.
"""
from __future__ import annotations

import json
import os
import re
import pathlib
import shutil
import sys
import tempfile
import zlib
from dataclasses import dataclass, field

import numpy as np

from .. import mastering, voice
from .. import footage
from . import board, places
from ..promo import browser
from ..promo import sound as promo_sound

# The page, kit and three.js: beside this file, or in the built app's bundle (like vidgen.promo.here()).
HERE = (os.path.join(getattr(sys, "_MEIPASS", ""), "vidgen", "explainer") if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.abspath(__file__)))
SIZE = (1080, 1920)   # 9:16, Shorts
WIDE = (1920, 1080)   # 16:9, normal YouTube videos (long what-ifs)
FPS = 30

# Mirrors of the kit's lists (tests check they match the .js files).
SETS = ["home", "elevator", "street", "outdoors", "space", "lab", "inside body", "underwater", "classroom",
        "airplane", "arctic", "desert", "castle", "hospital"]
ACTIONS = ["stand", "look up", "look down", "look around", "jolt", "breathe", "press", "point",
           "walk", "shrug", "cheer", "cover"]
# Places where nobody can be: no person is shown there (kit/sets.js NOBODY).
NOBODY = ["space", "inside body", "underwater"]
MOODS = ["calm", "worried", "happy", "scared"]
MOVES = ["wide", "push in", "pull back", "medium", "close", "orbit", "low", "high", "crane up"]
EFFECTS = ["shake", "flicker", "alarm", "particles"]
# What each set can show happening (kit/sets.js MOMENTS): moving parts with their own camera shot.
MOMENTS = {
    "home": ["lights out", "tv", "fire", "smoke alarm", "door open", "walk out", "flood"],
    "elevator": ["ride", "stop", "cables", "brakes", "air", "alarm", "lower", "doors open", "walk out"],
    "street": ["night", "power out", "traffic", "car brakes", "traffic light", "crowd", "rain", "snow", "lightning", "flood"],
    "outdoors": ["sunset", "night", "campfire", "tree falls", "plants grow", "rain", "snow", "lightning", "flood", "lava"],
    "space": ["asteroid", "drift", "orbit", "satellite", "sun grows", "rocket"],
    "lab": ["bubbling", "boom", "screen", "sparks"],
    "inside body": ["blood flow", "heartbeat", "germs", "defenders", "signal"],
    "underwater": ["go deep", "fish", "shark", "bubbles", "submarine"],
    "classroom": ["bell", "board", "students", "hands up", "paper plane", "clock"],
    "airplane": ["turbulence", "oxygen masks", "seatbelt sign", "clouds", "landing"],
    "arctic": ["aurora", "ice cracks", "iceberg", "polar bear", "breath", "snow"],
    "desert": ["heat", "sandstorm", "mirage", "vultures", "night"],
    "castle": ["gate", "torches", "catapult", "soldiers", "rain", "snow", "lightning"],
    "hospital": ["heart monitor", "doctor", "x-ray", "drip", "siren"],
}

# A moment is shown only when its line talks about it (word starts, any of them): a picture the
# line doesn't mention distracts from the story or contradicts it (TV news in a power cut).
_SAYS = {
    "home": {"lights out": ["dark", "light", "power", "blackout", "electric", "night", "sleep"],
             "tv": ["tv", "television", "news", "broadcast"],
             "fire": ["fire", "flame", "burn", "blaze", "candle"],
             "smoke alarm": ["alarm", "smoke detector", "beep", "smoke"],
             "door open": ["open the door", "opens the door", "door open", "door swings", "front door", "way out", "exit"],
             "walk out": ["walk out", "leave", "get out", "gets out", "step out", "escape", "outside", "fresh air", "safe "]},
    "elevator": {"ride": ["ride", "elevator", "lift", "going up", "going down", "moving", "climb"],
                 "stop": ["stop", "stuck", "halt", "jam", "freeze"],
                 "cables": ["cable", "rope", "wire"],
                 "brakes": ["brake", "clamp", "safety"],
                 "air": ["air", "breath", "oxygen", "vent"],
                 "alarm": ["alarm", "button", "bell", "call for help"],
                 "lower": ["lower", "nearest floor", "down to", "winch"],
                 "doors open": ["door", "open"],
                 "walk out": ["walk out", "leave", "get out", "step out", "escape", "safe ", "free "]},
    "street": {"night": ["night", "dark", "evening", "dusk"],
               "power out": ["power", "blackout", "electric", "outage", "lights go", "lights die"],
               "traffic": ["traffic", "car", "driver", "vehicle", "jam"],
               "car brakes": ["brake", "crash", "slam", "collide", "skid", "accident"],
               "traffic light": ["traffic light", "signal", "stoplight", "red light", "green light"],
               "crowd": ["people", "crowd", "pedestrian", "cross"]},
    "outdoors": {"sunset": ["sunset", "sun goes down", "sun sets", "evening", "dusk"],
                 "night": ["night", "dark", "star ", "stars ", "starry", "moon"],   # not "starts"
                 "campfire": ["fire", "campfire", "flame", "warm"],
                 "tree falls": ["tree fall", "tree crash", "tree topple", "falling tree", "fallen tree", "timber"],
                 "plants grow": ["plant", "grow", "flower", "seed", "sprout"]},
    "space": {"asteroid": ["asteroid", "meteor", "comet", "impact"],
              "drift": ["drift", "float", "spin", "tumbl"],
              "orbit": ["orbit", "moon", "circl"],
              "satellite": ["satellite", "space station"],
              "sun grows": ["sun swell", "sun grow", "red giant", "sun expand"],
              "rocket": ["rocket", "launch", "spaceship", "spacecraft"]},
    "lab": {"bubbling": ["bubbl", "boil", "fizz", "steam", "react", "mix", "liquid", "chemical"],
            "boom": ["explo", "boom", "blast", "bang"],
            "screen": ["screen", "reading", "temperature", "graph", "meter", "gauge"],
            "sparks": ["spark", "electric", "shock", "lightning", "current"]},
    "inside body": {"blood flow": ["blood", "vessel", "vein", "arter"],
                    "heartbeat": ["heart", "beat", "pulse", "pump"],
                    "germs": ["germ", "virus", "bacteri", "infect", "invader"],
                    "defenders": ["white blood", "white cell", "immune", "defend", "antibod"],
                    "signal": ["nerve", "signal", "brain", "message"]},
    "underwater": {"go deep": ["deep", "sink", "dive", "pressure", "descend", "dark"],
                   "fish": ["fish"],
                   "shark": ["shark", "predator"],
                   "bubbles": ["bubble", "breath", "air", "oxygen"],
                   "submarine": ["submarine", "sub "]},
    "classroom": {"bell": ["bell", "ring"],
                  "board": ["board", "chalk", "writes", "wrote", "equation", "lesson"],
                  "students": ["student", "class ", "classmate", "pupil", "kids", "children"],
                  "hands up": ["hand up", "hands up", "raise", "answer"],
                  "paper plane": ["paper plane", "paper airplane", "throw"],
                  "clock": ["clock", "minute", "hour", "tick", "time passes", "all day"]},
    "airplane": {"turbulence": ["turbulen", "shake", "shaking", "bump", "jolt"],
                 "oxygen masks": ["oxygen", "mask", "cabin pressure"],
                 "seatbelt sign": ["seatbelt", "seat belt", "buckle", "fasten"],
                 "clouds": ["cloud", "window", "altitude", "flying", "cruis"],
                 "landing": ["land", "runway", "touch down", "touchdown", "descen"]},
    "arctic": {"aurora": ["aurora", "northern lights", "southern lights", "polar night", "night", "dark"],
               "ice cracks": ["crack", "thin ice", "ice breaks"],
               "iceberg": ["iceberg", "glacier", "calv", "chunk of ice"],
               "polar bear": ["polar bear", "bear"],
               "breath": ["breath", "freez", "cold", "frost", "shiver"]},
    "desert": {"heat": ["heat", "hot ", "hotter", "sun ", "sunlight", "degrees", "sweat", "scorch"],
               "sandstorm": ["sandstorm", "sand storm", "dust storm", "dust", "wind"],
               "mirage": ["mirage", "illusion", "oasis"],
               "vultures": ["vulture", "bird", "circling"],
               "night": ["night", "dark", "star ", "stars ", "starry", "cold"]},
    "castle": {"gate": ["gate", "portcullis", "drawbridge"],
               "torches": ["torch", "night", "dark", "candle"],
               "catapult": ["catapult", "siege", "boulder", "trebuchet", "attack"],
               "soldiers": ["soldier", "knight", "army", "guard", "march", "troops"]},
    "hospital": {"heart monitor": ["heart", "pulse", "monitor", "beat", "beep"],
                 "doctor": ["doctor", "nurse", "surgeon"],
                 "x-ray": ["x ray", "xray", "bone", "scan", "skeleton"],
                 "drip": ["drip", "iv ", "fluid", "medicine", "antibiotic", "injection"],
                 "siren": ["ambulance", "siren", "emergency"]},
}
# Weather (B4), the same words in every set that has it.
_WEATHER = {"rain": ["rain", "storm", "downpour", "shower"], "snow": ["snow", "blizzard"],
            "lightning": ["lightning", "thunder", "storm"], "flood": ["flood", "tsunami", "rising water", "water rise", "inundat"],
            "lava": ["lava", "magma", "volcan", "erupt"]}
for _set, _ms in MOMENTS.items():
    _SAYS[_set].update({m: _WEATHER[m] for m in _ms if m in _WEATHER})

# The real street (5.8): the hand-made one's words, and a crash of its own.
_SAYS["busy street"] = {**_WEATHER, **{m: _SAYS["street"][m] for m in ("night", "traffic", "crowd")},
                        "car brakes": ["brake", "slam", "skid", "swerve"], "car crash": ["crash", "collide", "collision", "accident"]}

# The real classroom (5.8): the hand-made one's words for what it can show.
_SAYS["lecture room"] = {m: _SAYS["classroom"][m] for m in ("bell", "paper plane")}

# The moments every photo place of a kind shares (places.shared): the hand-made places' words.
_SHARED = {"sunset": _SAYS["outdoors"]["sunset"], "night": _SAYS["outdoors"]["night"],
           # only words that mean a power cut: an explainer's "scattering of light" must not leave the room dark
           "lights out": ["lights go", "lights went", "lights out", "lights die", "light goes out", "blackout", "outage",
                          "power goes", "power went", "power out", "power cut", "power fail", "power is gone", "no power",
                          "without power", "no electric", "without electric", "goes dark", "went dark", "pitch dark", "pitch black"],
           "smoke alarm": _SAYS["home"]["smoke alarm"],
           "crowd": _SAYS["street"]["crowd"],
           "earthquake": ["earthquake", "quake", "tremor", "seismic", "ground shak", "ground shook", "shaking ground"]}

# The story can't undo itself: a moment that contradicts an earlier one is dropped...
_AFTER_NOT = {("home", "tv"): "lights out",              # no news on a dead TV
              ("street", "traffic light"): "power out",  # dead signals don't change colour
              ("outdoors", "sunset"): "night"}           # no sunset after nightfall
# ...and one that needs an earlier one (or one in the same scene) waits for it.
_NEEDS = {("home", "smoke alarm"): "fire", ("inside body", "defenders"): "germs",
          ("classroom", "hands up"): "students"}
_AFTER_NOT_SHARED = {"sunset": "night"}   # the same rule in every photo place


def known_set(name: str) -> bool:
    """One of the hand-made places, or a photo place (places.json)."""
    return name in SETS or name in places.library()


def nobody_in(name: str) -> bool:
    return name in NOBODY or bool(places.library().get(name, {}).get("nobody"))


def moments_of(name: str) -> list[str]:
    """What a place can show happening: a photo place has its own moments, the ones its kind shares
    (places.shared), then weather if it's outdoors; the order decides which 2 a scene keeps."""
    if name in MOMENTS:
        return MOMENTS[name]
    own = places.library().get(name, {}).get("moments", [])
    return [m for m in own if m not in _WEATHER] + places.shared(name) + [m for m in own if m in _WEATHER]


def says(set_name: str, moment: str, line: str) -> bool:
    """Does the line talk about this moment? Word starts: 'explo' matches 'explodes'; a word
    ending in a space must end there ('safe ' is not 'safety')."""
    text = " " + re.sub(r"[^a-z]+", " ", line.lower()) + " "
    words = _SAYS[set_name] if set_name in SETS else {**_WEATHER, **_SHARED, **_SAYS.get(set_name, {})}
    return any(" " + w in text for w in words.get(moment, []))


def story_moments(scenes: list[tuple[str, str, list[str]]]) -> list[list[str]]:
    """The moments each (set, line, chosen moments) may show: only ones its line talks about,
    none that contradict an earlier moment, none whose cause hasn't happened yet; at most 2."""
    seen, out = set(), []
    for set_name, line, ms in scenes:
        keep = [m for m in ms if says(set_name, m, line)
                and (set_name, _AFTER_NOT.get((set_name, m), _AFTER_NOT_SHARED.get(m))) not in seen]
        keep = [m for m in keep if _NEEDS.get((set_name, m)) in (None, *(k for n, k in seen if n == set_name), *keep)][:2]
        seen.update((set_name, m) for m in keep)
        out.append(keep)
    return out


_SCARY = re.compile(r"\b(danger\w*|deadly|die|dies|death|kill\w*|burn\w*|toxic|poison\w*|explo\w*|"
                    r"crash\w*|panic\w*|fire|pain\w*|injur\w*|choke\w*|suffocat\w*)\b", re.I)


# What the person does while saying a step, from its words (first match wins), so a story isn't
# one long "stand": time passing -> walks on, the sky -> looks up, people -> looks around, a cause -> points.
_DOING = [
    ("walk", re.compile(r"\b(years? later|over time|eventually|decades?|centur(y|ies)|in the long run|long[- ]term|"
                        r"generations?)\b", re.I)),
    ("look up", re.compile(r"\b(sky|skies|atmosphere|air|clouds?|sun|sunlight|space|orbit|stars?|above)\b", re.I)),
    ("look around", re.compile(r"\b(everyone|everybody|people|students|crowds?|population|countr(y|ies)|"
                               r"world|millions?|cit(y|ies)|towns?)\b", re.I)),
    ("point", re.compile(r"\b(because|cause[sd]?|lead(s)? to|led to|result(s|ed|ing)?|so|which means|means)\b", re.I)),
]
_IDLE = ["point", "stand", "look around"]   # when no words match: still not the same pose every time


def doing(line: str, before: str, i: int) -> str:
    """The person's action for a step's line, never the same as the step before."""
    picks = [a for a, words in _DOING if words.search(line)] + [_IDLE[(i + k) % len(_IDLE)] for k in range(len(_IDLE))]
    return next(a for a in picks if a != before)


def plan_from_chain(set_name: str, question: str, chain: list[dict]) -> Plan:
    """A what-if chain (writer.what_if) as a scene plan: the question, then one scene per step.
    Each scene shows the set's moments its line talks about; normalise then drops the ones that
    would contradict the story. Danger words make the person worried. A step with no fact behind
    it ("the facts don't say...") shows nothing happening: the person shrugs. Other steps get an
    action from their words (``doing``)."""
    scenes = [Scene(line=question, moments=[m for m in moments_of(set_name) if says(set_name, m, question)])]
    for i, step in enumerate(chain):
        line = str(step.get("text") or "")
        if not step.get("because"):
            scenes.append(Scene(line=line, action="shrug"))
        else:
            scenes.append(Scene(line=line, moments=[m for m in moments_of(set_name) if says(set_name, m, line)],
                                mood="worried" if _SCARY.search(line) else "calm",
                                action=doing(line, scenes[-1].action, i), board=board.checked(step.get("board", ""))))
    return Plan(set_name, scenes)


# Words a writer may use for the same thing.
_ALIASES = {
    "idle": "stand", "wait": "stand", "think": "stand", "gasp": "jolt", "fall": "jolt",
    "stumble": "jolt", "relax": "breathe", "calm down": "breathe", "push": "press",
    "button": "press", "show": "point", "explain": "point", "leave": "walk", "run": "walk",
    "celebrate": "cheer", "hide": "cover", "duck": "cover", "nobody knows": "shrug",
    "zoom in": "push in", "zoom out": "pull back", "establishing": "wide", "close up": "close",
    "close-up": "close", "cut-away": "wide", "fly in": "push in", "crane": "crane up",
    "scared": "scared", "afraid": "scared", "nervous": "worried", "sad": "worried",
    "excited": "happy", "relieved": "happy", "neutral": "calm",
    "plane": "airplane", "airplane cabin": "airplane", "aircraft": "airplane", "school": "classroom",
    "hospital room": "hospital", "medieval": "castle", "ancient": "castle", "polar": "arctic", "antarctica": "arctic",
}
# The camera when the plan leaves it out: open wide, vary the middle, end pulling back.
_MIDDLE_MOVES = ["medium", "close", "low", "orbit", "high", "medium", "close"]
# Seconds before and after each line, and extra room for actions that take time.
LEAD, TAIL = 0.35, 0.45
_EXTRA = {"walk": 1.2, "jolt": 0.4}
# Sound effects: (file, when as a fraction of the scene, level).
_SFX = {"jolt": ("impactSoft_medium_001.ogg", 0.0, 1.4), "press": ("click_003.ogg", 0.3, 1.2),
        "alarm": ("impactBell_heavy_000.ogg", 0.15, 0.8), "smoke alarm": ("impactBell_heavy_000.ogg", 0.15, 0.8),
        "bell": ("impactBell_heavy_000.ogg", 0.1, 1.0), "lights out": ("click_003.ogg", 0.34, 1.4)}


class ExplainerError(Exception):
    pass


@dataclass
class Scene:
    line: str
    action: str = "stand"
    mood: str = "calm"
    camera: str = ""
    label: str = ""
    warn: bool = False
    effects: list[str] = field(default_factory=list)
    set: str = ""
    moments: list[str] = field(default_factory=list)   # from MOMENTS[set]; at most 2 per scene
    board: str = ""   # an explainer's line for the whiteboard (board.checked), written where the place has one


@dataclass
class Plan:
    set: str
    scenes: list[Scene]


def _pick(value: str, allowed: list[str], fallback: str) -> str:
    v = " ".join(str(value or "").lower().replace("_", " ").split())
    v = _ALIASES.get(v, v)
    return v if v in allowed else fallback


def normalise(plan: Plan) -> Plan:
    """The plan with every name the kit knows: unknown sets, actions, moods, cameras and
    effects become safe ones, empty lines go, labels are cut to 4 words, and missing camera
    moves are chosen so neighbouring scenes don't repeat."""
    sets = [*SETS, *places.library()]
    base = _pick(plan.set, sets, "outdoors")
    scenes = [s for s in plan.scenes if str(s.line or "").strip()]
    if not scenes:
        raise ExplainerError("The plan has no lines to say.")
    out = []
    for i, s in enumerate(scenes):
        action = _pick(s.action, ACTIONS, "stand")
        effects = [e for e in (_pick(e, EFFECTS, "") for e in s.effects or []) if e]
        if action == "jolt" and "shake" not in effects:
            effects.append("shake")   # the floor jumps: the camera feels it too
        last = i == len(scenes) - 1
        default = "push in" if i == 0 else "pull back" if last else _MIDDLE_MOVES[(i - 1) % len(_MIDDLE_MOVES)]
        camera = _pick(s.camera, MOVES, default)
        if out and camera == out[-1].camera and camera != "wide":
            camera = default if default != camera else "medium"
        set_name = _pick(s.set, sets, base) if s.set else base
        known = moments_of(set_name)
        moments = [m for m in dict.fromkeys(_pick(m, known, "") for m in s.moments or []) if m]
        label = " ".join(str(s.label or "").split()[:4])
        out.append(Scene(line=" ".join(str(s.line).split()), action=action,
                         mood=_pick(s.mood, MOODS, "calm"), camera=camera, label=label,
                         warn=bool(s.warn) and bool(label), effects=list(dict.fromkeys(effects)),
                         set=set_name, moments=moments, board=str(s.board or "")))
    for s, kept in zip(out, story_moments([(s.set, s.line, s.moments) for s in out])):
        s.moments = kept
        if "walk out" in kept:
            s.action = "walk"   # and the scene gets a walk's extra time
        if "earthquake" in kept:
            s.action = "jolt"   # the ground jumps under the person: they stumble, the camera shakes
            s.effects = list(dict.fromkeys([*s.effects, "shake"]))
        if s.board and "board" in places.shared(s.set):   # the camera turns to the board as it is written
            s.moments = ["board", *s.moments][:2]
    return Plan(base, out)


def timeline(durations: list[float], actions: list[str]) -> tuple[list[tuple[float, float]], float]:
    """Each scene's (start, end) from its line's length: a short lead before the voice, a tail
    after it, and extra room for actions that take time (walking out, a jolt)."""
    spans, t = [], 0.0
    for d, a in zip(durations, actions):
        start = t
        t = start + LEAD + max(0.0, d) + TAIL + _EXTRA.get(a, 0.0)
        spans.append((round(start, 3), round(t, 3)))
    return spans, round(t, 3)


_MARS = re.compile(r"\bmars\b|\bmartian", re.I)
_EARTH = re.compile(r"\bearth\b", re.I)


def page_data(plan: Plan, spans, words_per_line, total: float, quality: int = 1024,
              size: tuple[int, int] = SIZE) -> dict:
    """What the page draws: every scene's timing and choices, and the caption words with their
    times in the video (each line's words move by where its scene starts, plus the lead)."""
    lines = []
    for (start, _end), words in zip(spans, words_per_line):
        lines.append({"words": [{"t": round(start + LEAD + w0, 3), "d": round(d, 3), "w": w}
                                for w0, d, w in words]})
    # the space set's planet is Earth unless the story is about Mars: the question decides (a line may use
    # Mars only as an example), else whichever the lines name more
    question = plan.scenes[0].line if plan.scenes else ""
    if _MARS.search(question) or _EARTH.search(question):
        mars = bool(_MARS.search(question))
    else:
        mars = sum(bool(_MARS.search(s.line)) for s in plan.scenes) > sum(bool(_EARTH.search(s.line)) for s in plan.scenes)
    return {"quality": quality, "total": total, "w": size[0], "h": size[1], "lines": lines,
            "planet": "mars" if mars else "earth",
            "scenes": [{"start": a, "end": b, "set": s.set, "action": s.action, "mood": s.mood,
                        "camera": s.camera, "label": s.label, "warn": s.warn, "effects": s.effects,
                        "moments": s.moments, "board": s.board}
                       for s, (a, b) in zip(plan.scenes, spans)]}


def build_page(data: dict, folder: str) -> str:
    """Write the page into ``folder``; it loads three.js and the kit from the app's own files."""
    with open(os.path.join(HERE, "page.html"), encoding="utf-8") as fh:
        html = fh.read()
    html = (html.replace("EXPLAINER_DATA", json.dumps(data, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\u0021--"))
                .replace("KIT_URL", pathlib.Path(HERE).as_uri()))
    page = os.path.join(folder, "explainer.html")
    with open(page, "w", encoding="utf-8") as fh:
        fh.write(html)
    return page


# The 3D drawing choice (Settings): Auto = the strong graphics chip, light mode by itself on built-in
# graphics or software drawing; "strong" = the strong chip, full detail; "light" = the power-saving chip, light.
DRAWING = ("auto", "strong", "light")
last_drawn = ""   # what drew the last video, for the window: "NVIDIA GeForce RTX 4060" or "... (light)"


# The realistic presenters (people/*.glb, Microsoft Rocketbox, MIT) and whose motions each uses.
PEOPLE = {"male_adult_01": "m", "business_male_01": "m", "female_adult_01": "f", "business_female_01": "f",
          "male_adult_12": "m", "male_adult_03": "m", "male_adult_10": "m",
          "female_adult_08": "f", "female_adult_05": "f", "female_adult_06": "f",
          "female_child_01": "f", "female_child_02": "f", "male_child_01": "m", "male_child_02": "m",
          "medical_female_02": "f", "medical_male_03": "m", "police_male_03": "m", "construction_male_08": "m", "chef_female_01": "f"}
EVERYDAY = list(PEOPLE)[:10]   # who may present any idea
# An idea about someone's work gets that person (word starts, like says()).
JOBS = {"medical_female_02": ["doctor", "surgeon", "surgery", "hospital", "medicine ", "nurse"],
        "police_male_03": ["police", "cops ", "crime", "criminal", "prison", "robber"],
        "construction_male_08": ["skyscraper", "bridge", "construction", "builder", "building", "tunnel"],
        "chef_female_01": ["chef", "cook", "kitchen", "restaurant", "recipe"]}
# Who else is in a place: passers-by, pupils, passengers, the doctor who comes in.
CROWDS = {"street": [*EVERYDAY, "police_male_03", "construction_male_08"],
          "classroom": ["female_child_01", "female_child_02", "male_child_01", "male_child_02"],
          "airplane": EVERYDAY, "hospital": ["medical_female_02", "medical_male_03"]}


def presenter_for(question: str) -> str:
    """A video's person when the user didn't choose one: a different idea, maybe a different person, but the
    same idea always gets the same one, so making a video again doesn't swap them."""
    text = " " + re.sub(r"[^a-z]+", " ", question.lower()) + " "
    for name, words in JOBS.items():
        if any(" " + w in text for w in words):
            return name
    return EVERYDAY[zlib.crc32(" ".join(question.lower().split()).encode()) % len(EVERYDAY)]


def crowd_files(names, presenter: str, photo_places: dict | None = None) -> dict:
    """The files of the realistic people around the presenter (never the presenter's own double), per place."""
    crowds = dict(CROWDS)
    for p, spec in (photo_places or {}).items():   # only where people walk or stand, and no more files than people
        n = sum(len(spec.get(k) or []) for k in ("walkers", "standers", "sitters", "passers"))
        n += 6 if "crowd" in spec.get("shared", []) else 0   # the shared crowd (kit/places.js common)
        crowds[p] = [w for w in spec.get("crowd") or EVERYDAY if w != presenter][:n]
    found = {p: [f for n in crowds.get(p, []) if n != presenter and (f := person_files(n))] for p in names}
    return {p: files for p, files in found.items() if files}


def person_files(name: str) -> dict | None:
    """A presenter's body and motion files for the page; None (= the drawn person) if unknown or not there."""
    if name not in PEOPLE:
        return None
    files = {"body": os.path.join(HERE, "people", f"{name}.glb"),
             "motions": os.path.join(HERE, "people", f"motions_{PEOPLE[name]}.glb")}
    if not all(os.path.exists(f) for f in files.values()):
        return None
    return {key: pathlib.Path(f).as_uri() for key, f in files.items()}


def check_page(page: str, gpu: bool = False, browser_path: str | None = None, size: tuple[int, int] = SIZE,
               strong: bool = True) -> None:
    """Open the page once before recording, so a broken scene says why instead of timing out."""
    global last_drawn
    with browser.Browser(*size, path=browser_path, gpu=gpu, strong=strong) as b:
        try:
            b.open(page)
            last_drawn = str(b.evaluate("(window.GPU_NAME || '') + (window.LIGHT ? ' (light)' : '')") or "")
        except browser.BrowserError as exc:
            why = ""
            try:
                why = b.evaluate("String(window.__err || '')") or ""
            except browser.BrowserError:
                pass
            raise ExplainerError(f"The 3D scene could not be drawn: {why.splitlines()[0] if why else exc}") from exc


def _sound_events(plan: Plan, spans) -> list[tuple[str, float, float]]:
    found = []
    for s, (a, b) in zip(plan.scenes, spans):
        for key in dict.fromkeys([s.action] + s.effects + s.moments):
            if key in _SFX:
                name, at, level = _SFX[key]
                found.append((name, a + (b - a) * at, level))
    return found


def mix_sound(voices: list[tuple[str, float]], total: float, out_wav: str, music: str | None,
              sfx: list[tuple[str, float, float]], sfx_folder: str | None) -> str:
    """Voices at their times, the music looped and kept low under them, the effects, then the
    whole soundtrack brought to the app's normal loudness with a limiter."""
    rate = promo_sound.RATE
    n = int(total * rate)
    track = np.zeros((n, 2), dtype=np.float32)
    if music:
        bed = promo_sound._stereo(music)
        if len(bed):
            bed = np.tile(bed, (int(np.ceil(n / len(bed))), 1))[:n]
            ramp = np.ones(n, dtype=np.float32)
            fade_in, fade_out = min(n, int(0.4 * rate)), min(n, int(1.6 * rate))
            ramp[:fade_in] = np.linspace(0, 1, fade_in)
            ramp[-fade_out:] = np.minimum(ramp[-fade_out:], np.linspace(1, 0, fade_out))
            track += bed * (ramp * promo_sound.VOICE_DUCK)[:, None]
    for path, at in voices:
        spoken, start = promo_sound._stereo(path), int(at * rate)
        if 0 <= start < n:
            part = spoken[: n - start]
            track[start:start + len(part)] += part
    if sfx_folder:
        for name, at, level in sfx:
            path, start = os.path.join(sfx_folder, name), int(at * rate)
            if os.path.exists(path) and 0 <= start < n:
                part = promo_sound._stereo(path)[: n - start]
                track[start:start + len(part)] += part * level
    raw = out_wav + ".raw.wav"
    promo_sound._write(raw, track)
    try:
        measured, _peak = mastering.loudness(raw)
        gain_db = mastering.TARGET_LUFS - measured if np.isfinite(measured) else 0.0
    except (ValueError, AttributeError, RuntimeError):
        gain_db = 0.0
    mastering.run_ffmpeg(["-y", "-i", raw, "-af",
                          f"volume={gain_db:.2f}dB,alimiter=limit=0.84:attack=5:release=50:level=disabled",
                          "-ar", str(rate), "-c:a", "pcm_s16le", out_wav])
    os.remove(raw)
    return out_wav


def make(plan: Plan, out_path: str, voice_choice=None, music: str | None = None,
         sfx_folder: str | None = None, should_stop=None, progress=None, gpu: bool = False,
         quality: int = 1024, browser_path: str | None = None, log=lambda message: None,
         size: tuple[int, int] = SIZE, looks: dict | None = None, drawing: str = "auto", presenter: str = "") -> Plan:
    """Voice every line, time the scenes to it, draw the 3D page into a video and lay the sound
    under it. Returns the plan as it was drawn (after normalise). Raises ExplainerError.
    ``looks``: the user's texture picks {place: {material: texture id}}; places without picks
    get their Auto look (textures.AUTO), and anything that can't be downloaded stays code-drawn.
    ``presenter``: one of PEOPLE, or "" for the drawn person."""
    from . import textures   # noqa: PLC0415 - kept out of the package's import time
    plan = normalise(plan)
    folder = tempfile.mkdtemp(prefix="aivs-explainer-")
    try:
        voiced = []
        for i, s in enumerate(plan.scenes):
            if should_stop is not None and should_stop():
                raise browser.Stopped()
            path, words = voice.generate_voiceover_timed(
                s.line, os.path.join(folder, f"line{i}.wav"), log, voice_choice, online=False)
            seconds = len(promo_sound._stereo(path)) / promo_sound.RATE
            voiced.append((path, seconds, [tuple(w) for w in words]))
        # the photo places, downloaded if needed; one that can't be had becomes the closest hand-made one
        photo_places = places.prepare(dict.fromkeys(s.set for s in plan.scenes), log=log)
        for s in plan.scenes:
            if s.set not in SETS and s.set not in photo_places:
                s.set = places.library()[s.set]["nearest"]
                s.moments = [m for m in s.moments if m in MOMENTS[s.set]]
        spans, total = timeline([v[1] for v in voiced], [s.action for s in plan.scenes])
        data = page_data(plan, spans, [v[2] for v in voiced], total, quality, size)
        wanted = textures.look_for(dict.fromkeys(s.set for s in plan.scenes), looks)
        data["looks"] = textures.prepare(wanted, log=log) if wanted else {}
        data["places"] = photo_places
        if drawing in ("strong", "light"):
            data["light"] = drawing == "light"   # Auto: the page decides from the graphics chip
        if person := person_files(presenter):
            data["person"] = person
            data["crowds"] = crowd_files(dict.fromkeys(s.set for s in plan.scenes), presenter, photo_places)
        page = build_page(data, folder)
        check_page(page, gpu, browser_path, size, strong=drawing != "light")
        silent = os.path.join(folder, "picture.mp4")
        browser.record(page, size, total, silent, FPS, gpu, should_stop, progress, browser_path, strong=drawing != "light")
        wav = mix_sound([(v[0], a + LEAD) for v, (a, _b) in zip(voiced, spans)], total,
                        os.path.join(folder, "sound.wav"), music, _sound_events(plan, spans), sfx_folder)
        promo_sound.mux(silent, wav, out_path)
        # CC-BY models must be credited with the video
        credits = [p["credit"] for p in photo_places.values() if p.get("credit")]   # a photo that isn't CC0
        credits += [f"3D model: {c['credit']}" for p in photo_places.values() for c in p.get("cars", []) if "BY" in c["credit"]]
        if credits:
            log(f"Credits saved to {os.path.basename(footage.write_credits(out_path, credits, set()))}: paste them in the video's description.")
        return plan
    finally:
        shutil.rmtree(folder, ignore_errors=True)
