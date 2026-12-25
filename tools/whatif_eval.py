"""How good are a what-if's Wikipedia facts? One row per idea in tools/whatif_ideas.txt.

Dev-only: not shipped, not imported by the app.

    python tools/whatif_eval.py                      offline: replays tools/whatif_fixtures/*.json
    python tools/whatif_eval.py --record             live Wikipedia, saves the answers as fixtures
    python tools/whatif_eval.py --write              also runs the real writer (pages + add-on chain)
    python tools/whatif_eval.py --pages-from F.json  the writer's pages per idea, from a file
    python tools/whatif_eval.py --first 2            only the first 2 writer pages (like the school PC)

--write saves the pages this PC's writer named to tools/whatif_pages_gpu.json (or _cpu), so the
offline runs can use them with --pages-from.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

import requests  # noqa: E402

from vidgen import webfacts  # noqa: E402

FIXTURES = os.path.join(HERE, "whatif_fixtures")
COLUMNS = ["idea", "pages asked", "pages read", "pages used", "requests", "missing", "pool",
           "facts", "on topic", "steps", "with source", "honest"]


def slug(idea: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", idea.lower()).strip("-")[:60] or "empty"


class Response:
    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data


class Recorder:
    """A stand-in for ``requests`` that counts calls and replays (or records) the answers."""

    def __init__(self, path: str, live: bool):
        self.path, self.live = path, live
        self.saved = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.saved = json.load(f)
        self.requests = self.missing = self.pool = 0
        self.read = []   # pages whose whole text was fetched

    def get(self, url, params=None, **kw):
        self.requests += 1
        key = json.dumps(params, sort_keys=True)
        if self.live:
            r = requests.get(url, params=params, **kw)
            r.raise_for_status()
            self.saved[key] = r.json()
        elif key not in self.saved:
            self.missing += 1
            raise requests.ConnectionError("not recorded: " + key)
        data = self.saved[key]
        if params.get("prop") == "extracts" and not params.get("exintro"):
            for page in data.get("query", {}).get("pages", {}).values():
                self.read.append(page.get("title", params.get("titles")))
                self.pool += len(webfacts._sentences(page.get("extract", "")))
        return Response(data)

    def save(self):
        if self.live:
            os.makedirs(FIXTURES, exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.saved, f, ensure_ascii=False, indent=0, sort_keys=True)


def on_topic(question: str, facts: list[str]) -> int:
    """Facts sharing at least 2 of the idea's words (the same words webfacts compares)."""
    words = webfacts._words(webfacts._WHATIF.sub("", question).strip() or question)
    return sum(len(webfacts._words(f) & words) >= 2 for f in facts)


def run(idea: str, asked: list[str], live: bool, session=None) -> dict:
    question = " ".join(idea.split())
    if not question.endswith("?"):
        question += "?"   # as whatif.write() does
    rec = Recorder(os.path.join(FIXTURES, slug(idea) + ".json"), live)
    if session is not None:
        asked = session.wiki_pages(question)
    facts, pages = webfacts.whatif_facts(question, http=rec, suggested=asked)
    rec.save()
    row = {"idea": idea, "pages asked": " | ".join(asked), "pages read": " | ".join(rec.read),
           "pages used": " | ".join(pages), "requests": rec.requests, "missing": rec.missing,
           "pool": rec.pool, "facts": len(facts), "on topic": on_topic(question, facts),
           "steps": "", "with source": "", "honest": ""}
    if session is not None and facts:
        chain = session.what_if(question, facts)
        sourced = sum(1 for s in chain if s.get("because"))
        row.update({"steps": len(chain), "with source": sourced, "honest": len(chain) - sourced})
    return row


def table(rows: list[dict]) -> str:
    short = [{k: (str(r[k])[:44] if k == "idea" else str(len(r[k].split(" | ")) if r[k] else 0)
                  if k.startswith("pages") else str(r[k])) for k in COLUMNS} for r in rows]
    width = {k: max(len(k), *(len(r[k]) for r in short)) for k in COLUMNS}
    lines = [" | ".join(k.ljust(width[k]) for k in COLUMNS), "-+-".join("-" * width[k] for k in COLUMNS)]
    lines += [" | ".join(r[k].ljust(width[k]) for k in COLUMNS) for r in short]
    total = lambda k: sum(int(r[k]) for r in rows if str(r[k]).isdigit())
    lines.append(f"totals: pages read {sum(len(r['pages read'].split(' | ')) for r in rows if r['pages read'])}, "
                 f"facts {total('facts')}, on topic {total('on topic')}, requests {total('requests')}, "
                 f"steps {total('steps')}, with source {total('with source')}, honest {total('honest')}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--record", action="store_true", help="live Wikipedia; save the answers")
    ap.add_argument("--write", action="store_true", help="also run the real writer (needs the models)")
    ap.add_argument("--pages-from", help="JSON file: {idea: [pages the writer named]}")
    ap.add_argument("--first", type=int, help="use only the first N writer pages")
    ap.add_argument("--ideas", default=os.path.join(HERE, "whatif_ideas.txt"))
    ap.add_argument("--csv", default=os.path.join(HERE, "whatif_eval.csv"))
    ap.add_argument("--gpu", action="store_true", help="--write: use the graphics card")
    args = ap.parse_args(argv)

    with open(args.ideas, encoding="utf-8") as f:
        ideas = [l.strip() for l in f if l.strip() and not l.startswith("#")]
    pages = {}
    if args.pages_from:
        with open(args.pages_from, encoding="utf-8") as f:
            pages = json.load(f)

    session = None
    if args.write:
        from vidgen import writer
        if not writer.installed():
            print("--write: the Smart writer isn't downloaded on this PC; running without it.")
        else:
            session = writer.Session(gpu=args.gpu)
    named = {}
    rows = []
    try:
        for idea in ideas:
            asked = list(pages.get(idea, []))
            if session is not None:
                row = run(idea, asked, args.record, _First(session, args.first))
                named[idea] = row["pages asked"].split(" | ") if row["pages asked"] else []
            else:
                row = run(idea, asked[:args.first] if args.first else asked, args.record)
            rows.append(row)
            print(f"{len(rows)}/{len(ideas)} {idea}", file=sys.stderr)
    finally:
        if session is not None:
            session.close()
    if named:
        out = os.path.join(HERE, f"whatif_pages_{'gpu' if args.gpu else 'cpu'}.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(named, f, ensure_ascii=False, indent=1)
        print("writer pages saved to", out, file=sys.stderr)
    with open(args.csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(table(rows))
    print("csv:", args.csv)


class _First:
    """The session, with wiki_pages cut to the first N (to mimic a PC whose writer named fewer)."""

    def __init__(self, session, n):
        self._s, self._n = session, n

    def wiki_pages(self, q):
        got = self._s.wiki_pages(q)
        return got[:self._n] if self._n else got

    def __getattr__(self, name):
        return getattr(self._s, name)


if __name__ == "__main__":
    main()
