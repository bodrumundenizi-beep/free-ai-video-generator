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


_ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9", "x": "10"}


def _numbers(text: str) -> set[str]:
    """The numbers in a name, Roman ones too: "World War II" -> {"2"}. A lone "I" counts only after "War"-like words
    would be guessing, so only II and up, and "I" at the very end ("World War I")."""
    found = set(re.findall(r"\b\d+\b", text))
    found |= {_ROMAN[w.lower()] for w in re.findall(r"\b(?:I{2,3}|IV|VI{0,3}|IX|X)\b", text)}
    if re.search(r"\bI\s*$", text.strip()):
        found.add("1")
    return found


def _words(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in _STOP}


def _sentences(extract: str) -> list[tuple[str, bool]]:
    """(sentence, is it from the introduction) for every plain sentence of 40-260 characters. None from a
    disambiguation page ("Hola ... may refer to:" then places and people of that name)."""
    if "may refer to" in extract[:400]:
        return []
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
                 "anymore longer turned turn own could between inside outside without behind across "
                 "during around near above below through".split())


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
    return list(dict.fromkeys(t for _n, t in _named(http, names)))


def _named(http, names: list[str]) -> list[tuple[str, str]]:
    """(name, its article) for each name that is a real article, in order."""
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
        if t in good:
            out.append((n, t))
    return out


WHATIF_SEARCH = 8     # hits asked of each full-text search
_FAILED = (requests.RequestException, ValueError, KeyError, TypeError, AttributeError)
# A page whose first sentence says it is a story, game or ritual is not about what would really
# happen: "Elevator Game" (an urban-legend ritual) gave half an elevator video's facts (2026-12-08).
_FICTION = re.compile(r"\b(fictional|fiction|folklore|legends?|myths?|mythology|mythological|rituals?|"
                      r"games?|novels?|films?|television|episodes?|songs?|albums?|bands?|creepypasta|manga|anime|"
                      r"hoax|characters?|musicals?|plays?|poems?)\b", re.I)


def _intros(http, titles: list[str]) -> dict[str, str]:
    """The introductions of up to 20 pages, in one request (full texts take one each)."""
    found = http.get(API, params={"action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1,
                                  "exlimit": "max", "titles": "|".join(titles[:20]), "redirects": 1,
                                  "format": "json"}, headers=HEADERS, timeout=TIMEOUT).json()["query"]
    return {p.get("title", ""): p.get("extract") or "" for p in found.get("pages", {}).values()}


def _search(http, text: str) -> list[str]:
    found = http.get(API, params={"action": "query", "list": "search", "format": "json",
                                  "srsearch": text, "srlimit": WHATIF_SEARCH},
                     headers=HEADERS, timeout=TIMEOUT).json()
    return [h["title"] for h in found["query"]["search"]]


def _second_search(topic: str) -> str:
    """Other words for a second search: the idea's own nouns, any of them
    ("elevator OR floors"), where the first search wanted all its words on one page."""
    nouns = [t for t in _topics(topic) if " " not in t]
    return " OR ".join(nouns[:4])


def whatif_facts(question: str, http=None, suggested: list[str] | None = None,
                 skip=(), pages: int = WHATIF_PAGES, count: int = WHATIF_FACTS,
                 explain: bool = False) -> tuple[list[str], list[str]]:
    """(12 sentences for the what-if writer, in page order, and the pages they came from);
    ([], []) when the web can't be reached.

    Candidate pages: ``suggested`` (the writer's wiki_pages, only a hint: it differs between PCs)
    and the idea's own nouns that are real articles (one request), plus a full-text search
    (another). Before any page is read, one request fetches all their introductions: a page is
    kept only when its title or first lines share the idea's words and its first sentence isn't
    about a story, game or ritual. A page named after only one of the idea's words (other than its first
    noun) also needs another of the idea's words in its first lines. Fewer than 3 left: a second, wider search. The up to 4 most
    relevant pages are read; ties keep the writer's pages first. At most ~9 requests; a failed
    extra request keeps what already worked.
    Sentences sharing 2+ of the idea's words or saying what causes what come first. ``skip``: sentences not to give again (a long what-if's earlier parts).
    An explainer asks for more ``pages`` and ``count``, and ``explain``: the most relevant page and every
    page's introduction count most, dates and inventions like any fact ("0.999..." has no words to share)."""
    http = http or requests
    topic = _WHATIF.sub("", question).strip() or question
    words = _words(topic)
    lowered = question.lower()
    grim = bool(_GRIM.search(question))   # the idea itself is about it: then its facts are on topic

    def usable(title: str) -> bool:
        return (not _MEDIA.search(title) and not title.lower().startswith("list of")
                and (grim or not _GRIM.search(title)))

    candidates: list[str] = []

    def add(titles):
        for t in titles:   # a word inside a page already picked adds little: "traffic" after "Traffic light"
            if usable(t) and t not in candidates and not any(t.lower() in u.lower() for u in candidates):
                candidates.append(t)

    hinted = list(suggested or [])[:4]
    try:
        named = _named(http, hinted + _topics(topic))
        add(t for _n, t in named)
        nouns = [t for n, t in named if n not in hinted]
        hinted = {t for n, t in named if n in hinted}
    except _FAILED:
        hinted, nouns = set(), []
    try:
        found = _search(http, search_words(topic))
        add(found)
        nouns = [t for t in nouns if t not in found]
    except _FAILED:
        pass
    intros: dict[str, str] = {}
    subject = next((t for t in _topics(topic) if " " not in t), "")

    def relevance(title: str) -> int:
        """Idea words in the title, plus ones its first lines add; 0: not about the idea."""
        intro = intros.get(title)
        if intro is None:   # its introduction couldn't be fetched: judged by its title only
            return max(len(_words(title) & words), title in hinted)
        # the first sentence, past a title that ends in "?" or "!" ("Does It Count If...?" (Japanese: ...) is a manga)
        first = intro.strip()[:60] + re.split(r"(?<=[.!?])\s", intro.strip()[60:], maxsplit=1)[0]
        if any(m.lower() not in lowered for m in _FICTION.findall(first)):
            return 0
        in_title = _words(title) & words
        added = (_words(intro[:400]) & words) - in_title
        # A page named after one of the idea's words says little about the idea ("Week" for "the power
        # went out for a week", "Floor"), unless that word is the idea's first noun ("Lightning").
        if (title in nouns and title not in hinted and len(in_title) < 2 and not added
                and not in_title & _words(subject)):
            return 0
        # the writer's page counts even when no word matches by its first 5 letters ("Anxiety" for "anxious")
        return max(len(in_title) + len(added), title in hinted)

    def check(titles):
        new = [t for t in titles if t not in intros]
        for k in range(0, len(new), 20):   # 20 a request: past that, pages were judged by their title alone
            try:
                intros.update(_intros(http, new[k:k + 20]))
            except _FAILED:
                pass

    check(candidates)
    if sum(relevance(t) > 0 for t in candidates) < 3 and _second_search(topic):
        try:
            more = len(candidates)
            add(_search(http, _second_search(topic)))
            check(candidates[more:])
        except _FAILED:
            pass
    ranked = sorted((t for t in candidates if relevance(t) > 0), key=lambda t: -relevance(t))
    if explain:   # the writer's own pages are the topic's: first, and a search hit must clearly match it
        # ("thank you in French" found a singer, "count to 5 in Japanese" a novel, ranked above "Japanese numerals"),
        # with the same number: "world war 1" isn't "World War II"
        nums = _numbers(topic)
        ranked = [t for t in ranked if t in hinted] + [t for t in ranked if t not in hinted and (not nums or _numbers(t) <= nums) and (
            relevance(t) >= 2 and _words(t) & words or _numbers(t) and not _words(t))]   # "0.999..." has only numbers
    titles, pool = [], []
    for title in ranked[:pages]:
        try:
            pool += [(s, intro, title) for s, intro in _sentences(_extract(http, title))]
            titles.append(title)
        except _FAILED:
            continue
    if not titles:
        return [], []
    seen, unique = set(skip), []
    for item in pool:
        if item[0] not in seen and (grim or not _GRIM.search(item[0])):
            seen.add(item[0])
            unique.append(item)

    def score(i):
        shared, causes = len(_words(unique[i][0]) & words), len(_CAUSE.findall(unique[i][0]))
        if explain:
            return min(shared, 2) * 1.5 + min(causes, 1) + unique[i][1] * 2 + 3 / (1 + titles.index(unique[i][2]))
        return (min(shared, 2) * 1.5            # on topic (more shared words add little)
                + min(causes, 3)                 # says what happens
                + (shared >= 2 or causes > 0)    # either one is what a chain is built from
                - 2 * bool(_HISTORY.search(unique[i][0])) + unique[i][1] * .5)
    best = sorted(sorted(range(len(unique)), key=lambda i: -score(i))[:count])
    used = [t for t in titles if any(unique[i][2] == t for i in best)]
    return [unique[i][0] for i in best], used


# ---- facts for an explainer (5.8): more of them, and a dictionary for words ----
EXPLAIN_PAGES = 6
# Not 30: the writer holds 4096 tokens, and 20 sentences of up to 260 characters, the instructions and
# an answer with board lines fill about two thirds of it.
EXPLAIN_FACTS = 20
WIKTIONARY = "https://en.wiktionary.org/api/rest_v1/page/definition/"
WORD_FACTS = 4   # meanings per word
LANGUAGES = ["English", "Spanish", "French", "German", "Italian", "Portuguese", "Hindi", "Turkish", "Japanese",
             "Chinese", "Mandarin", "Arabic", "Russian", "Korean", "Dutch", "Latin", "Greek"]


def word_facts(words: list[str], topic: str = "", http=None) -> list[str]:
    """What Wiktionary says each word means, as sentences: 'In Spanish, "hola" (interjection) means: hello, hi.'
    A language the topic names comes first, then English, then the rest. Nothing when it can't be reached."""
    http = http or requests
    named = [lang for lang in LANGUAGES if re.search(rf"\b{lang}\b", topic, re.I)]
    out = []
    for word in list(dict.fromkeys(w.strip() for w in words if w and w.strip()))[:4]:
        entries = []
        for asked in dict.fromkeys([word, word.lower()]):   # "Merci" is a name; "merci" the word
            try:
                found = http.get(WIKTIONARY + requests.utils.quote(asked.replace(" ", "_")), headers=HEADERS, timeout=TIMEOUT).json()
                entries += [e for es in found.values() if isinstance(es, list) for e in es if isinstance(e, dict)]
            except _FAILED:
                continue
        entries.sort(key=lambda e: (e.get("language") not in named, e.get("language") != "English"))
        for e in entries:
            meanings = [" ".join(html.unescape(re.sub(r"<[^>]+>", "", str(d.get("definition") or ""))).split())
                        for d in e.get("definitions") or [] if isinstance(d, dict)]
            meanings = [m for m in meanings if 2 < len(m) < 200][:2]
            if meanings:
                out.append(f'In {e.get("language", "English")}, "{word}" ({str(e.get("partOfSpeech", "word")).lower()}) '
                           f'means: {"; ".join(meanings)}')
            if sum(f'"{word}"' in o for o in out) >= WORD_FACTS:
                break
    return out


_EXPLAIN = re.compile(r"^\s*(?:(?:please\s+)?(?:explain|teach me|tell me about)\s+(?:why\s+|how\s+|what\s+)?|"
                      r"(?:why|how|what|when|where|who)\s+(?:is|are|does|do|did|was|were|can|can't|cannot|would|to)\s+)|\?+\s*$", re.I)

_MEANS = re.compile(r"\b(?:mean|means|meaning|in english|say|said)\b", re.I)


def explain_facts(question: str, http=None, suggested: list[str] | None = None,
                  words: list[str] | None = None) -> tuple[list[str], list[str]]:
    """(up to EXPLAIN_FACTS sentences for an explainer, and their sources): what Wiktionary says the ``words``
    mean ("Wiktionary" is then a source), then Wikipedia as for a what-if, from more pages."""
    topic = _MEANS.sub(" ", _EXPLAIN.sub("", question)).strip() or question
    found, pages = whatif_facts(topic, http, suggested, pages=EXPLAIN_PAGES, count=EXPLAIN_FACTS, explain=True)
    meant = word_facts(words or [], question, http)[:max(4, EXPLAIN_FACTS - len(found))]
    return meant + found[:EXPLAIN_FACTS - len(meant)], (["Wiktionary"] if meant else []) + pages   # a word's meaning first
