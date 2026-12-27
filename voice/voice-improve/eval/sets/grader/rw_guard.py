import difflib
import math
import re

import guard

FILL = {"um", "uh", "erm", "er", "ah", "eh", "hmm", "hmmm", "mm", "uhm", "umm", "uhh", "ahh", "mhm"}
STOP = (guard.STOP - {"get", "got", "go", "going", "very", "really", "much", "many"}) | {"don", "dont", "gonna", "wanna", "gotta", "kinda", "sorta", "not", "no", "yes", "like",
                     "something", "anything", "everything", "nothing", "now", "then", "still",
                     "even", "again", "here", "there", "ever", "never", "always", "because", "while", "although",
                     "since", "until", "both", "each", "every", "other", "another", "such", "own", "same", "able",
                     "isn", "aren", "wasn", "doesn", "didn", "won", "can", "cannot", "hey", "hi", "hello", "oh", "ah"}
FORMAL = set("""query queries regarding concerning subsequently consequently furthermore moreover nevertheless
nonetheless whereas thereby hence thus utilise utilize utilised utilized utilising utilizing commence commenced
commencing endeavour endeavor endeavours endeavors adhere adhering adhered adherence ascertain facilitate facilitated
facilitating possess possesses possessed comprise comprises comprised encompass encompasses sluggish elaborate
elaborated accomplish accomplished attain attained obtain obtained procure procured inquire enquire inquiring
enquiring assist assisted assisting indicate indicated demonstrate demonstrated implement implemented ensure ensuring
prior approximately numerous sufficient insufficient additionally pertaining pertain pertains assessment evaluate
evaluated evaluating subsequent outstanding satisfactory unsatisfactory proceed proceeded proceeding regarding
cost-prohibitive prohibitive optimal optimally acknowledge acknowledging verify verified verifying commence
undertake undertaken undertook alleviate mitigate mitigated expedite expedited significantly considerably
substantially particularly currently entirely brief variant solely wish""".split())
CONTR = {"won't": "will not", "can't": "can not", "cannot": "can not", "shan't": "shall not", "gonna": "going to",
         "wanna": "want to", "gotta": "got to", "let's": "let us", "i'm": "i am", "it's": "it is",
         "that's": "that is", "there's": "there is", "what's": "what is", "he's": "he is", "she's": "she is",
         "don": "do not", "dont": "do not"}
IRR = {}
for base, forms in {"go": "went gone goes going", "do": "did does done doing", "have": "has had having",
                    "be": "is am are was were been being", "say": "said says saying", "make": "made makes making",
                    "get": "got gotten gets getting", "think": "thought thinks thinking", "buy": "bought",
                    "take": "took taken", "come": "came", "see": "saw seen", "tell": "told", "give": "gave given",
                    "find": "found", "leave": "left", "feel": "felt", "mean": "meant", "keep": "kept",
                    "begin": "began begun", "run": "ran", "write": "wrote written", "speak": "spoke spoken",
                    "send": "sent", "build": "built", "pay": "paid", "know": "knew known", "good": "better best",
                    "bad": "worse worst", "child": "children", "man": "men", "woman": "women", "bring": "brought",
                    "teach": "taught", "catch": "caught", "fight": "fought", "lose": "lost", "win": "won",
                    "hear": "heard", "hold": "held", "stand": "stood", "understand": "understood", "meet": "met",
                    "sell": "sold", "spend": "spent", "lead": "led", "choose": "chose chosen", "drive": "drove driven",
                    "eat": "ate eaten", "fall": "fell fallen", "forget": "forgot forgotten", "grow": "grew grown",
                    "rise": "rose risen", "show": "shown", "throw": "threw thrown", "wear": "wore worn"}.items():
    for f in forms.split():
        IRR[f] = base
WORD = re.compile(r"[A-Za-z][A-Za-z']*|\d+(?:[.,:]\d+)*(?:st|nd|rd|th)?%?")
ORD = {"1st": "first", "2nd": "second", "3rd": "third", "4th": "fourth", "5th": "fifth"}


def toks(s):
    out = []
    for w in WORD.findall(s):
        w = w.lower().strip("'")
        w = ORD.get(w, w)
        if not w or w in FILL:
            continue
        if w in CONTR:
            out += CONTR[w].split()
        elif w.endswith("n't"):
            out += [w[:-3] or "do", "not"]
        elif re.search(r"'(re|ve|ll|d|s|m)$", w):
            a, b = w.rsplit("'", 1)
            out += [a, {"re": "are", "ve": "have", "ll": "will", "d": "would", "s": "is", "m": "am"}[b]]
        else:
            out.append(w)
    return out


def root(w):
    w = IRR.get(w, w)
    for suf in ("ing", "ed", "es", "s", "ly", "er", "est"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            break
    if w.endswith("i"):
        w = w[:-1] + "y"
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":
        w = w[:-1]
    return w.rstrip("e") if len(w) > 3 else w


def _lev(a, b):
    if abs(len(a) - len(b)) > 2:
        return 9
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def same(a, b):
    if a == b or root(a) == root(b):
        return True
    if min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)) and not (a in IRR or b in IRR):
        return True
    n = min(len(a), len(b))
    return (n >= 5 and _lev(a, b) <= 1) or (n >= 7 and _lev(a, b) <= 2)


def garbled(w):
    return bool(guard.COMMON) and w not in guard.COMMON and root(w) not in guard.COMMON and len(w) > 3


def content(ws):
    return [w for w in ws if w not in STOP and w not in FILL and not w[0].isdigit() and len(w) > 1]


DEFAULT = dict(edit_max=0.5, new_max=1, len_ratio=1.3, swap=True, formal=True)


def metrics(src, out):
    a, b = toks(src), toks(out)
    er = 1.0 - difflib.SequenceMatcher(None, a, b).ratio() if a else 1.0
    ca, cb = content(a), content(b)
    new = [w for w in cb if not any(same(w, x) for x in a)]
    gone = [w for w in ca if not any(same(w, x) for x in b)]
    swaps = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if op != "replace":
            continue
        n = [w for w in content(b[j1:j2]) if w in new]
        g = [w for w in content(a[i1:i2]) if w in gone and not (garbled(w) and any(x[:4] == w[:4] for x in b[j1:j2]))]
        if g and n:
            swaps.append(f"{'+'.join(g)}->{'+'.join(n)}")
    if not swaps:
        g = [w for w in gone if not (garbled(w) and any(x[:4] == w[:4] for x in b))]
        if g and new:
            swaps.append(f"{'+'.join(g)}->{'+'.join(new)}")
    formal = [w for w in b if w in FORMAL and w not in a]
    n_src = len([w for w in WORD.findall(src) if w.lower() not in FILL])
    n_out = len([w for w in WORD.findall(out) if w.lower() not in FILL])
    return dict(edit=round(er, 3), new=new, gone=gone, swaps=swaps, formal=formal, n_src=n_src, n_out=n_out)


def check(src, out, cfg=None):
    c = dict(DEFAULT, **(cfg or {}))
    m = metrics(src, out)
    if c["formal"] and m["formal"]:
        return False, "formal: " + ",".join(m["formal"][:3]), m
    if c["swap"] and m["swaps"]:
        return False, "swap: " + ",".join(m["swaps"][:3]), m
    if len(m["new"]) > c["new_max"]:
        return False, "new words: " + ",".join(m["new"][:4]), m
    if m["n_out"] > max(math.ceil(c["len_ratio"] * m["n_src"]), m["n_src"] + 1):
        return False, f"length {m['n_out']}/{m['n_src']}", m
    if m["edit"] > c["edit_max"]:
        return False, f"edit {m['edit']:.2f}", m
    return True, "", m
