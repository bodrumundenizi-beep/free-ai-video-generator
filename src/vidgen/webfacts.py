"""Facts from Wikipedia for the Smart writer, so a "top 5" video isn't the model's guess.

The Smart writer is a small model: asked for the top 5 AMD graphics cards it named an old,
low-end card (2026-10-17). For an idea that asks for facts, the app first reads the best
matching Wikipedia pages (its free API, no key) and the writer is told to use only those.

Only the search words leave the PC. DuckDuckGo was tried first and refuses automated searches
with a bot check, so it isn't used. Every failure returns no facts: the script is then written
as before, and the window says the web couldn't be reached.
"""

from __future__ import annotations

import html
import re

import requests

API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "AIVideoStudio (https://github.com/bodrumundenizi-beep/"
                         "free-ai-video-generator)"}
TIMEOUT = (5, 10)
PAGES = 2
BUDGET = 4500   # characters of facts: what fits beside the instructions and the answer

_FACTUAL = re.compile(
    r"\b(top\s*\d+|best|worst|latest|newest|fastest|slowest|biggest|largest|smallest|"
    r"tallest|richest|most|least|how many|history of|facts? about|list of|ranking|"
    r"compared?|vs\.?|versus|(19|20)\d\d)\b", re.I)
_STORY = re.compile(r"\b(story|stories|tale|horror|thriller|scary|creepy|poem)\b", re.I)
_FILLER = re.compile(r"\b(please|write|make|create|give|tell|me|a|an|the|video|short|script|"
                     # 1-2 digits only: "top 5" goes, a year like 1453 stays (without it the
                     # conquest of Istanbul found "Mehmed II" and "Turhan Sultan", 2026-11-16)
                     r"about|on|top|best|\d{1,2}|list|some|facts?|explain|what|are)\b", re.I)


def wants_facts(idea: str) -> bool:
    """An idea that asks about real things (rankings, records, recent models), not a story."""
    return bool(_FACTUAL.search(idea)) and not _STORY.search(idea)


def search_words(idea: str) -> str:
    """'top 5 AMD GPUs' -> 'AMD GPUs': the topic, without what the video should do with it."""
    return " ".join(_FILLER.sub(" ", idea).split()) or idea


_CLAUSE = re.compile(r",|;|\b(?:when|who|which|that|where|while)\b", re.I)


def queries(idea: str) -> list[str]:
    """The idea's first part, then all of it: "conquest of Istanbul in 1453, when Sultan
    Mehmed II took Constantinople" finds Fall of Constantinople by its first part, while the
    whole leans to Mehmed II."""
    words = search_words(idea)
    head = _CLAUSE.split(words)[0].strip()
    return [head, words] if head and head != words and len(head.split()) >= 2 else [words]


_RECENT = re.compile(r"\b(top|best|latest|newest|new|current|fastest|most powerful)\b", re.I)
_RANKED = re.compile(r"\b(history|tallest|biggest|largest|smallest|oldest|richest)\b", re.I)


def wants_recent(idea: str) -> bool:
    """'top 5 AMD GPUs' wants the newest models; 'tallest buildings' wants the ranking."""
    return bool(_RECENT.search(idea)) and not _RANKED.search(idea)


def page_text(html_text: str) -> str:
    """A page's readable text, tables included (a row per line, cells split by '|')."""
    text = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", " ", html_text)
    text = re.sub(r"(?is)<sup.*?</sup>", "", text)
    text = re.sub(r"(?i)\[edit\]", "", text)
    text = re.sub(r"(?i)</t[dh]>", " | ", text)
    text = re.sub(r"(?i)</(tr|p|li|h\d)>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    lines = [" ".join(line.split()).strip(" |") for line in text.split("\n")]
    return "\n".join(line for line in lines if len(line) > 2 and not line.startswith("^"))


def sections(html_text: str) -> list[str]:
    """The page cut at its headings: the introduction first, then each section's text."""
    parts = re.split(r"(?i)<h[23]\b", html_text)
    return [text for text in (page_text(("<h2" if i else "") + part)
                              for i, part in enumerate(parts)) if text]


def newest_year(text: str) -> int:
    years = [int(y) for y in re.findall(r"\b(19[5-9]\d|20\d\d)\b", text)]
    return max(years, default=0)


def choose(parts: list[str], room: int, recent: bool) -> str:
    """As much of the page as fits ``room``: from the top, or, for the newest things, the
    introduction and then the sections that mention the latest years. Kept in page order."""
    order = list(range(len(parts)))
    if recent and parts:
        order = [0] + sorted(order[1:], key=lambda i: -newest_year(parts[i]))
    picked, used = [], 0
    for i in order:
        if used >= room:
            break
        # Lists of models and records run oldest first: the newest rows are at the end.
        piece = parts[i][:room - used]
        if recent and i and len(parts[i]) > room - used:
            text = parts[i]
            start = text.find("\n", len(text) - (room - used) - 1)   # from a whole row
            piece = text[start + 1:] if start != -1 else ""
        picked.append((i, piece))
        used += len(piece)
    return "\n".join(piece for _i, piece in sorted(picked))


# The page as plain sentences, for everything but lists: the HTML's infobox gave the writer
# "Born | 30 March 1432Edirne, Ottoman Sultanate" and used up its room (2026-11-16).
_HEADING = re.compile(r"\n+=+ *([^=\n]+?) *=+\n+")
_SKIP = {"see also", "references", "notes", "further reading", "external links", "sources",
         "bibliography", "citations", "footnotes"}


def _extract(http, title: str) -> str:
    found = http.get(API, params={"action": "query", "prop": "extracts", "explaintext": 1,
                                  "titles": title, "redirects": 1, "format": "json"},
                     headers=HEADERS, timeout=TIMEOUT).json()
    return next(iter(found["query"]["pages"].values())).get("extract", "")


def plain_sections(extract: str) -> list[str]:
    """A plain-text extract cut at its headings, the introduction first; reference lists out."""
    pieces = _HEADING.split("\n" + extract)
    parts = [pieces[0].strip()]
    for heading, body in zip(pieces[1::2], pieces[2::2]):
        if heading.strip().lower() not in _SKIP and body.strip():
            parts.append(f"{heading.strip()}: {body.strip()}")
    return [p for p in parts if p]


def facts(idea: str, http=None) -> tuple[str, list[str]]:
    """(the facts, as text, and the page titles they came from); ("", []) if none."""
    http = http or requests
    try:
        hits = []
        for query in queries(idea):
            found = http.get(API, params={"action": "query", "list": "search", "format": "json",
                                          "srsearch": ("list of " if wants_recent(idea) else "")
                                          + query, "srlimit": PAGES},
                             headers=HEADERS, timeout=TIMEOUT).json()
            hits.append([hit["title"] for hit in found["query"]["search"]])
        # the top page of each search first, then the rest
        titles = []
        for title in [h[0] for h in hits if h] + [t for h in hits for t in h[1:]]:
            if title not in titles:
                titles.append(title)
        titles = titles[:PAGES]
        parts, room = [], BUDGET
        for title in titles:
            share = room // max(len(titles) - len(parts), 1)
            if wants_recent(idea) or title.lower().startswith("list of"):   # needs the tables
                page = http.get(API, params={"action": "parse", "page": title, "prop": "text",
                                             "format": "json", "redirects": 1},
                                headers=HEADERS, timeout=TIMEOUT).json()
                text = choose(sections(page["parse"]["text"]["*"]), share, wants_recent(idea))
            else:
                text = choose(plain_sections(_extract(http, title)), share, False)
            parts.append(f"From Wikipedia, \"{title}\":\n{text}")
            room -= len(text)
        return "\n\n".join(parts), titles
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return "", []


# ---- facts for a what-if (5.7): numbered sentences, as the what-if add-on was trained on ----
WHATIF_PAGES = 4     # pages read per what-if
WHATIF_FACTS = 12    # sentences given to the writer (training used 12)
# Pages about a film, game or song of the same name: "lightning" found a video game (2026-11-26).
_MEDIA = re.compile(r"\((?:[^)]*\b(?:film|video game|game|album|song|band|novel|tv series|series|"
                    r"magazine|company|comics|character|manga|book|disambiguation)\b[^)]*)\)", re.I)
_WHATIF = re.compile(r"^\s*(?:what\s+(?:would\s+happen\s+)?if|imagine\s+(?:if)?)\s+|\?+\s*$", re.I)
_STOP = set("what would happen your with when really does into from only that this they them their "
            "there about then just like have been more most much very also than some could even "
            "other these first where which while after before because people thing things make "
            "made being through until once each every many suddenly stopped".split())
# Sentences that say what happens are what a chain is built from; history and rules aren't
# ("In 1912, the first electric traffic light...", "Fire codes regulate...": 2026-12-04 test).
# Killings and self-harm: kept out of a what-if unless the idea is about them. The writer named
# two school shootings for "student behaviour", and "parental anxiety" brought "anxiety can cause
# self-harm or suicide" into a video about one big school (2026-12-05).
_GRIM = re.compile(r"\b(suicid\w*|self-harm\w*|massacre\w*|(?:school|mass|gun) shootings?|murder\w*|rape[ds]?|genocide\w*|"
                   r"terroris[mt]\w*|mass killing\w*)\b", re.I)
_CAUSE = re.compile(r"\b(because|caus\w*|lead\w* to|result\w*|without|prevent\w*|so that|if|when|"
                    r"unless|can|cannot|could|may|die\w*|death|kill\w*|injur\w*|damag\w*|burn\w*|"
                    r"explo\w*|danger\w*|risk\w*|toxic|harm\w*|fail\w*|collaps\w*|loss|lose|lost|"
                    r"suffocat\w*|unconscious\w*|freez\w*|melt\w*|spread\w*|trigger\w*)\b", re.I)
_HISTORY = re.compile(r"\b(1[0-9]{3}|20[0-2][0-9]|century|centuries|invent\w*|patent\w*|first introduced|"
                      r"founded|named after|regulat\w*|codes?|standards?|database)\b", re.I)


def _words(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in _STOP}


def _sentences(extract: str) -> list[tuple[str, bool]]:
    """(sentence, is it from the introduction) for every plain sentence of 40-260 characters."""
    out = []
    for n, part in enumerate(plain_sections(extract)):
        body = re.sub(r"\s+", " ", part.split(": ", 1)[-1] if n else part)
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", body):
            if 40 <= len(s) <= 260 and "=" not in s:
                out.append((s, n == 0))
    return out


_NOT_TOPIC = set("a an the my your our their his her its i you we they he she it me us them this that "
                 "these those every each all any some no none of in on at to for from by with into onto "
                 "over under and or but if then would could should will can was were is are be been "
                 "being had have has did do does what happen happens happened suddenly never always "
                 "just only still forever stopped stop broke went got get became become instead "
                 "city world day time life people person thing everyone everything someone year way "
                 "place country minute minutes hour hours second seconds exist exists existed existence "
                 "anymore longer turned turn own could".split())


def _topics(topic: str) -> list[str]:
    """Runs of 3, 2 and 1 words from the idea that could be page names, longest first:
    'every traffic light in a city broke' -> 'traffic light', 'traffic', 'light'."""
    ws = re.findall(r"[a-z][a-z'-]*", topic.lower())
    out = []
    for n in (3, 2, 1):
        for i in range(len(ws) - n + 1):
            run = ws[i:i + n]
            if not any(w in _NOT_TOPIC for w in run) and all(len(w) > 2 for w in run):
                out.append(" ".join(run))
    return list(dict.fromkeys(out))


def _pages_named(http, names: list[str]) -> list[str]:
    """The names that are real articles (after redirects, not disambiguation pages), in order."""
    if not names:
        return []
    found = http.get(API, params={"action": "query", "titles": "|".join(n[:1].upper() + n[1:] for n in names[:50]),
                                  "redirects": 1, "prop": "pageprops", "ppprop": "disambiguation",
                                  "format": "json"}, headers=HEADERS, timeout=TIMEOUT).json()["query"]
    to = {r["from"].lower(): r["to"] for r in found.get("normalized", []) + found.get("redirects", [])}
    for _ in range(2):   # normalized, then redirected
        to = {k: to.get(v.lower(), v) for k, v in to.items()}
    good = {p["title"] for p in found.get("pages", {}).values()
            if "missing" not in p and "invalid" not in p and "disambiguation" not in p.get("pageprops", {})}
    out = []
    for n in names:
        t = to.get(n.lower(), n[:1].upper() + n[1:])
        if t in good and t not in out:
            out.append(t)
    return out


def whatif_facts(question: str, http=None, suggested: list[str] | None = None,
                 skip=()) -> tuple[list[str], list[str]]:
    """(12 sentences for the what-if writer, in page order, and the pages they came from);
    ([], []) when the web can't be reached. The pages: ``suggested`` (the writer's wiki_pages)
    that exist, then the idea's own nouns when Wikipedia has
    an article of that name (full-text search found "Percy Jackson" for lightning and "Friends"
    for a sofa fire, 2026-12-04), then search hits that aren't a film, game or song. Sentences
    sharing the idea's words come first, then ones that say what causes what. ``skip``: sentences
    not to give again (a long what-if's earlier parts already used them)."""
    http = http or requests
    topic = _WHATIF.sub("", question).strip() or question
    words = _words(topic)
    try:
        named = _pages_named(http, list(suggested or []))
        if len(named) < 2:   # the idea's nouns only when the writer's pages are missing: they add "Miss", "Caught"
            named += _pages_named(http, _topics(topic))
        grim = bool(_GRIM.search(question))   # the idea itself is about it: then its facts are on topic
        titles = []
        for t in named:   # a word inside a page already picked adds little: "traffic" after "Traffic light"
            if not any(t.lower() in u.lower() for u in titles) and (grim or not _GRIM.search(t)):
                titles.append(t)
        if len(titles) < WHATIF_PAGES:
            found = http.get(API, params={"action": "query", "list": "search", "format": "json",
                                          "srsearch": search_words(topic), "srlimit": 6},
                             headers=HEADERS, timeout=TIMEOUT).json()
            titles += [h["title"] for h in found["query"]["search"] if h["title"] not in titles
                       and not _MEDIA.search(h["title"]) and not h["title"].lower().startswith("list of")
                       and (grim or not _GRIM.search(h["title"]))
                       and _words(h["title"]) & words]   # a hit must be about one of the idea's words
        titles = titles[:WHATIF_PAGES]
        pool = []
        for title in titles:
            pool += [(s, intro, title) for s, intro in _sentences(_extract(http, title))]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return [], []
    seen, unique = set(skip), []
    for item in pool:
        if item[0] not in seen and (grim or not _GRIM.search(item[0])):
            seen.add(item[0])
            unique.append(item)
    score = lambda i: (min(len(_words(unique[i][0]) & words), 2) * 1.5   # on topic (more shared words add little)
                       + min(len(_CAUSE.findall(unique[i][0])), 3)              # says what happens
                       - 2 * bool(_HISTORY.search(unique[i][0])) + unique[i][1] * .5)
    best = sorted(sorted(range(len(unique)), key=lambda i: -score(i))[:WHATIF_FACTS])
    used = [t for t in titles if any(unique[i][2] == t for i in best)]
    return [unique[i][0] for i in best], used
