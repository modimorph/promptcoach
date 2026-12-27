import argparse, http.client, json, pathlib, statistics as st, sys, time, urllib.parse
HOME = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "live"))
import stream as S
import rw_guard

OUT = HOME / "stream/runs/rw_eval"
JUDGE = """You grade a live English correction for a non-native speaker. SOURCE is what he said (speech recognition text, may be broken). OUTPUT is what the user's voice will say.
Answer with one JSON object, no other text:
{"meaning": 1 if OUTPUT says what SOURCE says (no added or lost facts, names, numbers, negation, question kept), else 0,
 "register": 1 if OUTPUT keeps his own plain words and tone (no fancier or more formal synonyms), else 0,
 "fluent": 1-5, how correct and natural OUTPUT is as spoken English (5 = fully correct; a fragment that is grammatical as far as it goes can be 5)}"""


def post(conn, path, body, timeout):
    conn.timeout = timeout
    conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
    r = conn.getresponse()
    data = r.read()
    if r.status != 200:
        raise RuntimeError(f"HTTP {r.status} {data[:120]!r}")
    return json.loads(data)


def endpoint(url):
    u = urllib.parse.urlsplit(url.rstrip("/") + "/chat/completions")
    return u.hostname, u.port or 80, u.path


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]) if xs else None


def run(a):
    prompt = S.STREAM_PROMPT_C1 if a.prompt == "c1" and hasattr(S, "STREAM_PROMPT_C1") else (
        (HOME / "stream/prompts/c1_v3.txt").read_text() if a.prompt == "c1_v3" else
        S.STREAM_PROMPT if a.prompt == "builtin" else
        (HOME / "live/prompts" / f"stream_{a.prompt}.txt").read_text() if not a.prompt.endswith(".txt") else
        pathlib.Path(a.prompt).read_text()).strip()
    host, port, path = endpoint(a.url)
    conn = http.client.HTTPConnection(host, port, timeout=a.timeout)
    items = [json.loads(l) for l in open(HOME / "stream/rw_evalset.jsonl")]
    if a.limit:
        items = items[: a.limit]
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for _ in range(2):
        try:
            post(conn, path, dict(model=a.model, max_tokens=4, messages=[{"role": "system", "content": prompt},
                 {"role": "user", "content": "Source so far: (start)\nYour interpretation so far: (start)\nNEW source words: Hello."}],
                 chat_template_kwargs={"enable_thinking": False}), 30)
        except Exception:
            conn = http.client.HTTPConnection(host, port, timeout=a.timeout)
    for it in items:
        src = it["src"]
        if a.ctx == "short":
            user = f"Before: {' '.join(it['prev'].split()[-12:]) or '(start)'}\nNEW: {src}"
        else:
            user = f"Source so far: {it['prev'] or '(start)'}\nYour interpretation so far: {it['prev'] or '(start)'}\nNEW source words: {src}"
        n = len(src.split())
        body = dict(model=a.model, temperature=0.1, max_tokens=int(n * 2 * a.max_ratio) + 10, stream=False,
                    chat_template_kwargs={"enable_thinking": False},
                    messages=[{"role": "system", "content": prompt}, {"role": "user", "content": user}])
        t0 = time.perf_counter()
        try:
            try:
                j = post(conn, path, body, a.timeout)
            except Exception:
                conn = http.client.HTTPConnection(host, port, timeout=a.timeout)
                j = post(conn, path, body, a.timeout)
            out = j["choices"][0]["message"]["content"].strip().strip('"').strip().split("\n")[0].strip()
            for pre in ("Output:", "NEW:"):
                if out.startswith(pre):
                    out = out[len(pre):].strip()
            tm = j.get("timings") or {}
            err = ""
        except Exception as e:
            out, tm, err = None, {}, type(e).__name__ + str(e)[:60]
            conn = http.client.HTTPConnection(host, port, timeout=a.timeout)
        wall = (time.perf_counter() - t0) * 1e3
        fb, m = "", {}
        if out is None:
            fb = "error " + err
        else:
            ok, why = S.stream_guard(src, out, a.max_ratio)
            if not ok:
                fb = "guard: " + why
            if not a.no_rw_guard:
                ok2, why2, m = rw_guard.check(src, out)
                if not ok2 and not fb:
                    fb = "rw_guard: " + why2
            else:
                m = rw_guard.metrics(src, out)
        spoken = src if fb else out
        rows.append(dict(id=it["id"], kind=it["kind"], screenshot=it["screenshot"], src=src, out=out, spoken=spoken,
                         fallback=fb, wall_ms=round(wall), comp_ms=round(tm.get("prompt_ms", 0) + tm.get("predicted_ms", 0)),
                         prompt_ms=round(tm.get("prompt_ms", 0)), pred_ms=round(tm.get("predicted_ms", 0)),
                         n_pred=tm.get("predicted_n"), n_prompt=tm.get("prompt_n"), draft_n=tm.get("draft_n"),
                         draft_acc=tm.get("draft_n_accepted"), **{k: m.get(k) for k in ("edit", "swaps", "new", "formal")}))
        if a.verbose:
            print(f"{rows[-1]['wall_ms']:5d} {rows[-1]['comp_ms']:5d} {fb[:22]:22s} | {src} => {out}", flush=True)
    path_out = OUT / f"{a.tag}.jsonl"
    with open(path_out, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    summarize(a.tag, rows, dict(prompt=a.prompt, url=a.url, model=a.model, rw_guard=not a.no_rw_guard, ctx=a.ctx))
    return path_out


def summarize(tag, rows, extra):
    raw = [r for r in rows if r["out"] is not None]
    wall = [r["wall_ms"] for r in rows if r["out"] is not None]
    comp = [r["comp_ms"] for r in raw if r["comp_ms"]]
    sent = [r for r in raw if r["kind"] == "sentence"]
    comp_s = [r["comp_ms"] for r in sent if r["comp_ms"]]
    s = dict(tag=tag, n=len(rows), errors=len(rows) - len(raw),
             wall_p50=pct(wall, .5), wall_p90=pct(wall, .9), comp_p50=pct(comp, .5), comp_p90=pct(comp, .9),
             comp_sent_p50=pct(comp_s, .5), comp_sent_p90=pct(comp_s, .9),
             raw_formal=sum(bool(r["formal"]) for r in raw), raw_swaps=sum(bool(r["swaps"]) for r in raw),
             raw_edit_p50=round(st.median([r["edit"] for r in raw]), 3) if raw else None,
             changed=sum(r["spoken"] != r["src"] for r in rows),
             fallback=sum(bool(r["fallback"]) for r in rows),
             screenshot={r["src"][:30]: r["spoken"] for r in rows if r["screenshot"]}, **extra)
    for k in ("meaning", "register", "fluent"):
        v = [r[k] for r in rows if r.get(k) is not None]
        if v:
            s[k] = round(sum(v) / len(v), 3)
    v = [r["fluent_src"] for r in rows if r.get("fluent_src") is not None]
    if v:
        s["fluent_src"] = round(sum(v) / len(v), 3)
    with open(OUT / "summary.jsonl", "a") as f:
        f.write(json.dumps(s) + "\n")
    print(json.dumps(s, indent=None))


def judge(a):
    rows = [json.loads(l) for l in open(a.judge_only)]
    host, port, path = endpoint(a.judge_url)
    conn = http.client.HTTPConnection(host, port, timeout=60)
    cache = {}

    def ask(src, out):
        key = (src, out)
        if key in cache:
            return cache[key]
        body = dict(model="judge", temperature=0, max_tokens=60, chat_template_kwargs={"enable_thinking": False},
                    messages=[{"role": "system", "content": JUDGE}, {"role": "user", "content": f"SOURCE: {src}\nOUTPUT: {out}"}])
        nonlocal conn
        for _ in range(2):
            try:
                txt = post(conn, path, body, 60)["choices"][0]["message"]["content"]
                j = json.loads(txt[txt.index("{"): txt.rindex("}") + 1])
                cache[key] = (int(j["meaning"]), int(j["register"]), int(j["fluent"]))
                return cache[key]
            except Exception:
                conn = http.client.HTTPConnection(host, port, timeout=60)
        return None, None, None

    for r in rows:
        r["meaning"], r["register"], r["fluent"] = ask(r["src"], r["spoken"])
        r["fluent_src"] = ask(r["src"], r["src"])[2]
    p = pathlib.Path(a.judge_only)
    with open(p, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    summarize(p.stem + "+judge", rows, dict(judge_url=a.judge_url))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", default="light_v1", help="c1 (old builtin) | c1_v3 | builtin | light_v1 | path.txt")
    ap.add_argument("--url", default="http://100.100.0.10:8097/v1")
    ap.add_argument("--model", default="coach")
    ap.add_argument("--tag", default="run")
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--max-ratio", type=float, default=1.1)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ctx", default="full", choices=["full", "short"])
    ap.add_argument("--no-rw-guard", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--judge-only")
    ap.add_argument("--judge-url", default="http://100.100.0.10:8098/v1")
    a = ap.parse_args()
    judge(a) if a.judge_only else run(a)
