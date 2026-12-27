import re
import unicodedata

FILLERS = {"um", "uh", "uhm", "erm", "hmm", "mm", "mhm", "ah", "eh"}
NUM = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                       "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_PUNCT = re.compile(r"[^\w\s']", re.UNICODE)


def norm_words(text: str, numbers: bool = True) -> list[str]:
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = t.replace("’", "'").replace("‘", "'").replace("`", "'")
    t = re.sub(r"[-_/\\.]+(?=\w)", " ", t)
    t = _PUNCT.sub(" ", t)
    out = []
    for w in t.split():
        w = w.strip("'")
        if not w or w in FILLERS:
            continue
        if numbers and w in NUM:
            w = NUM[w]
        out.append(w)
    return out


def norm(text: str) -> str:
    return " ".join(norm_words(text))
