#!/usr/bin/env python3
'Prompt Coach glossary: seed from your own vocabulary table, add a term, check files, show the chips a text gets.'
import argparse
import json
import os
import re
import sys

GDIR = os.path.expanduser(os.environ.get("COACH_GLOSSARY_DIR", "~/cluster/prompt-coach/lab/glossary"))
STOP = set("""a an the and or but if then so to of in on at by for with from as is are was were be been being it its this that these
those i im i'm me my we our you your he she they them their us do does did doing done have has had not no yes can could would should
will just like also very really some any all each every more most much many such than too only own same other into out up down over
under again further once here there when where why how what which who whom whose because about between through during before after
above below off while until let lets let's make made get got go going want wanna need please pls bro idk etc one two three time
times thing things stuff way ok okay well even still now yet maybe something someone don't dont can't cant won't isn't it's that's
""".split())
GENERIC = {"make sure", "same time", "next step", "full flow", "main agent"}

CURATED = [
    ('Performance, GPU and inference', 'profiling', 'measure where time and memory go before changing code', ['faster', 'too slow', 'slow', 'speed up'], ['profile', 'profile-guided optimisation']),
    ('Performance, GPU and inference', 'caching', 'keep a result so the same work is not done twice', ['faster', 'slow'], ['cache']),
    ('Performance, GPU and inference', 'batching', 'group many small calls or writes into one', ['faster'], ['batch']),
    ('Performance, GPU and inference', 'I/O-bound vs CPU-bound', 'is the time spent waiting on disk or network, or computing', ['slow', 'faster'], []),
    ('Process, testing and debugging', 'root cause', 'the real reason a bug happens, not the symptom', ['fix the bug', 'not working'], ['root-cause fix']),
    ('Process, testing and debugging', 'regression test', 'a test that fails on the bug and passes after the fix, so it cannot return', ['fix the bug'], []),
    ('Process, testing and debugging', 'minimal repro', 'the shortest steps that always show the bug', ['bug', 'crash', 'not working'], ['minimal reproduction']),
    ('Design and UI', 'visual hierarchy', 'size, weight and space show what matters first', ['size weight', 'space show'], []),
    ('Design and UI', 'type scale', 'a fixed set of font sizes with a clear ratio', ['fixed set', 'font sizes', 'clear ratio'], []),
    ('Design and UI', 'spacing system', 'spacing from one grid, for example multiples of 8 px', ['example multiples'], ['8-pt grid']),
    ('Design and UI', 'responsive breakpoints', 'widths where the layout changes for phone, tablet and desktop', ['layout changes', 'phone tablet'], []),
    ('Agents and orchestration', 'acceptance criteria', 'acceptance criteria', ['acceptance', 'criteria'], []),
    ('Audio and speech', 'real-time speech-to-speech conversion (cascaded STT, LLM, TTS)', 'fluent voice output in near real time', ['fluent voice', 'voice output', 'near real'], []),
    ('Operations and reliability', 'NAT traversal, overlay network, relay', 'reach a home machine from outside', ['reach home', 'home machine'], []),
    ('Data and backend', 'idempotency key', 'a stored key, so doing the same thing twice has one effect', ['processed twice', 'charged twice', 'same request twice'], ['dedupe']),
    ('Agents and orchestration', 'bounded autonomy', 'agent may choose how, but each step has a checkable target', ['agent may', 'may choose', 'step has', 'has checkable', 'checkable target'], []),
    ('Agents and orchestration', 'slash commands (bot command menu)', 'registered commands with descriptions', ['registered commands'], []),
    ('Process, testing and debugging', 'rank positions', 'places on a leaderboard', ['places', 'leaderboard'], []),
    ('Process, testing and debugging', 'walking skeleton', 'thinnest end-to-end pipeline first, then harden', ['thinnest end-to-end', 'end-to-end pipeline'], ['tracer bullet']),
    ('Video, animation and 3D', 'parameter sweep, guidance scale range', 'try values across a range', ['try values', 'values across', 'across range'], []),
]


LEVERS = {"profiling", "caching", "batching", "I/O-bound vs CPU-bound", "root cause", "regression test", "minimal repro",
          "visual hierarchy", "type scale", "spacing system", "responsive breakpoints", "acceptance criteria", "bounded autonomy"}


def words(s):
    return [w for w in re.split(r"[^a-z0-9']+", s.lower()) if w]


def slug(d):
    return re.sub(r"[^a-z0-9]+", "-", d.lower()).strip("-")


def auto_triggers(his):
    quotes = re.findall(r'"([^"]+)"', his) or [his]
    out = []
    for q in quotes:
        w = [x for x in words(q.replace("[...]", " ")) if len(x) > 1]
        for a, b in zip(w, w[1:]):
            if a in STOP or b in STOP or a.isdigit() or b.isdigit():
                continue
            bg = f"{a} {b}"
            if bg not in GENERIC and bg not in out:
                out.append(bg)
    if not out:
        for q in quotes:
            w = [x for x in words(q.replace("[...]", " ")) if len(x) > 1]
            for a, b in zip(w, w[1:]):
                content = [x for x in (a, b) if x not in STOP and not x.isdigit()]
                glue = {"the", "a", "an", "of", "for", "to", "and", "or", "in", "on", "at", "is", "it", "my", "with", "as", "by"}
                if a in glue or b in glue:
                    continue
                if content and max(len(x) for x in content) >= 5 and f"{a} {b}" not in out:
                    out.append(f"{a} {b}")
    return out[:6]


def parse_vocab(path):
    terms = []
    domain = None
    for line in open(path, encoding="utf-8"):
        if line.startswith("## "):
            domain = line[3:].strip()
            continue
        if not line.startswith("| ") or line.startswith("| His words") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if len(cells) < 4:
            continue
        his, term, dom, meaning = cells[0], cells[1], cells[2], cells[3]
        names = [n.strip() for n in term.split(" / ") if n.strip()]
        terms.append({"domain": dom or domain, "term": names[0], "aliases": names[1:], "meaning": meaning,
                      "triggers": auto_triggers(his)})
    return terms


def load_all(gdir=GDIR):
    files = {}
    if os.path.isdir(gdir):
        for n in sorted(os.listdir(gdir)):
            if n.endswith(".json"):
                with open(os.path.join(gdir, n), encoding="utf-8") as f:
                    files[n] = json.load(f)
    return files


def save(files, gdir=GDIR):
    os.makedirs(gdir, exist_ok=True)
    for n, f in files.items():
        with open(os.path.join(gdir, n), "w", encoding="utf-8") as h:
            json.dump(f, h, ensure_ascii=False, indent=1)
            h.write("\n")


def merge(files, t):
    n = slug(t["domain"]) + ".json"
    f = files.setdefault(n, {"domain": t["domain"], "terms": []})
    for e in f["terms"]:
        if e["term"].lower() == t["term"].lower():
            e["triggers"] = list(dict.fromkeys(e["triggers"] + t["triggers"]))
            e["aliases"] = list(dict.fromkeys(e.get("aliases", []) + t.get("aliases", [])))
            if t.get("check"):
                e["check"] = t["check"]
            if t.get("kind"):
                e["kind"] = t["kind"]
            return "updated"
    entry = {k: t[k] for k in ("term", "meaning", "triggers")}
    if t.get("aliases"):
        entry["aliases"] = t["aliases"]
    if t.get("check"):
        entry["check"] = t["check"]
    if t.get("kind"):
        entry["kind"] = t["kind"]
    f["terms"].append(entry)
    return "added"


def hints(files, text, limit=2):
    w = words(text)
    def has(seq):
        n = len(seq)
        return n > 0 and any(w[i:i + n] == seq for i in range(len(w) - n + 1))
    scored = []
    order = 0
    for f in files.values():
        for t in f["terms"]:
            order += 1
            if t.get("kind") == "lever" or any(has(words(x)) for x in [t["term"]] + t.get("aliases", [])):
                continue
            s = sum(len(words(x)) ** 2 for x in t["triggers"] if has(words(x)))
            if s >= 4:
                scored.append((-s, order, t["term"], t["meaning"], f["domain"]))
    first, rest, per = [], [], {}
    for row in sorted(scored):
        d = row[4]
        (first if per.get(d, 0) < 2 else rest).append(row)
        per[d] = per.get(d, 0) + 1
    return [(r[2], r[3]) for r in (first + rest)[:limit]]


def check(files):
    bad = 0
    seen = {}
    for n, f in files.items():
        if not isinstance(f.get("domain"), str) or not isinstance(f.get("terms"), list):
            print(f"FAIL {n}: needs 'domain' and 'terms'"); bad += 1; continue
        for t in f["terms"]:
            for k in ("term", "meaning", "triggers"):
                if not t.get(k):
                    print(f"FAIL {n}: term {t.get('term')!r} lacks {k}"); bad += 1
            key = t.get("term", "").lower()
            if key in seen:
                print(f"WARN duplicate term {t.get('term')!r} in {n} and {seen[key]}")
            seen[key] = n
    count = sum(len(f.get("terms", [])) for f in files.values())
    print(f"{'OK' if not bad else 'FAIL'}: {len(files)} files, {count} terms, {bad} errors in {GDIR}")
    return bad == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("seed", help="build the files from a markdown vocabulary table (your words | term | domain | meaning) plus the curated vague-word list")
    s.add_argument("vocab")
    a = sp.add_parser("add", help="add a term, or add triggers to an existing one")
    a.add_argument("--domain", required=True)
    a.add_argument("--term", required=True)
    a.add_argument("--meaning", required=True)
    a.add_argument("--trigger", action="append", required=True, help="a vague phrase that should offer this term; repeat")
    a.add_argument("--alias", action="append", default=[])
    a.add_argument("--check-hint", dest="check_hint")
    a.add_argument("--lever", action="store_true", help="a technique, not a name: never sent to the model as a hint")
    sp.add_parser("check", help="validate every file")
    t = sp.add_parser("try", help="show the name hints the app would send for a text (local, no model)")
    t.add_argument("text")
    sp.add_parser("list", help="terms per domain")
    o = ap.parse_args()
    if o.cmd == "seed":
        files = load_all()
        n = 0
        for t in parse_vocab(o.vocab):
            merge(files, t); n += 1
        for dom, term, meaning, trig, aliases in CURATED:
            merge(files, {"domain": dom, "term": term, "meaning": meaning, "triggers": trig, "aliases": aliases,
                          "kind": "lever" if term in LEVERS else None})
        save(files)
        print(f"seeded {n} vocabulary rows + {len(CURATED)} curated terms")
        sys.exit(0 if check(files) else 1)
    if o.cmd == "add":
        files = load_all()
        r = merge(files, {"domain": o.domain, "term": o.term, "meaning": o.meaning, "triggers": o.trigger,
                          "aliases": o.alias, "check": o.check_hint, "kind": "lever" if o.lever else None})
        save(files)
        print(f"{r}: {o.term} ({o.domain}). Restart the app to load it: coach restart")
        sys.exit(0 if check(files) else 1)
    if o.cmd == "check":
        sys.exit(0 if check(load_all()) else 1)
    if o.cmd == "try":
        for term, meaning in hints(load_all(), o.text):
            print(f"{term} - {meaning}")
    if o.cmd == "list":
        for n, f in load_all().items():
            print(f"{f['domain']}: {len(f['terms'])}")


if __name__ == "__main__":
    main()
