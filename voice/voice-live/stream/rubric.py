import json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "live"))
from stream import stream_guard, NORM, FILL
import guard
_V = json.load(open(pathlib.Path.home() / "cluster/models/mlx/Qwen3-0.6B-4bit/tokenizer.json"))["model"]["vocab"]
CONNECT = {"whereas", "although", "consequently", "therefore", "nevertheless", "regarding", "given", "approximately",
           "whereby", "subsequently", "furthermore", "moreover", "however", "despite", "whilst", "thereby", "notably"}
BASIC_OK = {"talked", "tried", "wanted", "needed", "finished", "started"}


def rank(w):
    w = w.lower()
    r = _V.get("Ġ" + w)
    return r if r is not None else 99999


def grade(src, out):
    s = " ".join(x for x in src.split() if NORM(x) not in FILL)
    o = " ".join(x for x in out.split() if NORM(x) not in FILL)
    sw = {guard.stem(w) for w in guard.words(s)}
    new = [w for w in guard.words(o) if guard.stem(w) not in sw and w not in guard.STOP and not w[0].isdigit()]
    rare = [w for w in new if rank(w) >= 9000 and w not in BASIC_OK]
    conn = [w for w in new if w in CONNECT]
    ok, why = stream_guard(s, o, 1.4)
    ratio = len(o.split()) / max(1, len(s.split()))
    upgraded = bool(rare or conn)
    return {"upgraded": upgraded, "meaning_ok": ok, "why": why, "ratio": round(ratio, 2), "rare": rare[:4], "conn": conn,
            "b2plus": upgraded and ok and ratio <= 1.4}


if __name__ == "__main__":
    for a, b in [("the page is very slow", "the page is experiencing significant latency"),
                 ("okay so the plan is we compared three tools, the oldest was too slow, the newer one looked fine but cost a lot, so in the end we picked the open tool", "okay so the plan is we compared three tools, the oldest was too slow, the newer one looked fine but cost a lot, so in the end we picked the open tool"),
                 ("Yesterday I talked with the client", "Yesterday I spoke with the client"),
                 ("but it was expensive", "but it proved costly")]:
        print(a, "=>", b, grade(a, b))
