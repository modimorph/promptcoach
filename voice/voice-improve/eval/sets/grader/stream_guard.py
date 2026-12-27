import re

import guard

FILL = {"um", "uh", "ah", "er", "erm", "eh", "hmm", "hm", "mm", "mhm", "uhm", "umm", "uhh", "ahh"}

NORM = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())

ORD = {"1st": "first", "2nd": "second", "3rd": "third", "4th": "fourth", "5th": "fifth"}

PRON_ONE = re.compile(r"\b(first|second|third|other|new|old|this|that|each|which|the same|another|last|next)\s+one\b", re.I)

_U = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
      "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
      "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
      "eighty": 80, "ninety": 90}

_M = {"hundred": 100, "thousand": 1000, "million": 1000000, "billion": 1000000000}

_SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}

def _scaled_digits(s):
    def f(m_):
        v = float(m_.group(1)) * _SCALE[m_.group(2).lower()]
        return str(int(round(v)))
    return re.sub(r"\b(\d+(?:\.\d+)?)\s+(thousand|million|billion|trillion)\b", f, s, flags=re.I)

def _words2num(s):
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)
    out, cur, tot, inn = [], 0, 0, False
    for w in s.split() + ["#"]:
        k = w.lower().strip(",.?!")
        if k in _U and not (k == "one" and not inn and False):
            cur += _U[k]; inn = True
        elif k in _M and inn:
            cur = max(cur, 1) * _M[k]
            if _M[k] >= 1000:
                tot += cur; cur = 0
        else:
            if inn:
                out.append(str(tot + cur))
                tot = cur = 0; inn = False
            if w != "#":
                out.append(w)
    return " ".join(out)

def _gnorm(s):
    s = re.sub(r"\b(\d+(?:st|nd|rd|th))\b", lambda m: ORD.get(m.group(1).lower(), m.group(1)), s)
    s = PRON_ONE.sub(lambda m: m.group(1), s)
    s = re.sub(r"\bones?\b(?!\s+(?:hundred|thousand|million|billion|percent|dollars?|euros?|hours?|days?|weeks?|months?|years?|minutes?|times?|more))", "", s, flags=re.I)
    s = _words2num(s)
    s = _scaled_digits(s)
    return " ".join(w for w in s.split() if NORM(w) not in FILL)

def stream_guard(src, out, ratio):
    a, b = _gnorm(src), _gnorm(out)
    n = max(1, len(a.split()))
    return guard.check(a, b, dict(len_min=0.4, len_max=max(ratio + 0.3, (n + 3) / n), new_abs=99, new_frac=1.0, edit_max=1.0))

def drop_overlap(prev, out):
    pw, ow = [NORM(x) for x in prev.split()], out.split()
    on = [NORM(x) for x in ow]
    for n in range(min(len(pw), len(on) - 1), 0, -1):
        if pw[-n:] == on[:n] and n >= 2:
            return " ".join(ow[n:])
    return out
