#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime
import http.client
import json
import sys
import time
import urllib.parse
from pathlib import Path

SYSTEM = ("Rewrite the user's text as a clearer, tighter prompt. Keep the meaning. Keep the language. "
          "Output only the rewrite.")
WARM = ("pls look at the log file and tell me why the server not start, i think port is busy but "
        "not sure, check it and fix if you can and say me what you changed")
TIMED = ("can you make the script faster, it read all files every time and this take long time, "
         "i want it only read new files since last run and keep the old result in cache if possible")


def post(url: str, body: dict, stream: bool, timeout: float) -> dict:
    u = urllib.parse.urlsplit(url)
    conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
    data = json.dumps(body).encode()
    t0 = time.perf_counter()
    conn.request("POST", "/v1/chat/completions", body=data, headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    t_fb = None
    t_tok = None
    text, timings, usage = [], None, None
    if resp.status != 200:
        raise RuntimeError(f"HTTP {resp.status}: {resp.read()[:300]!r}")
    if not stream:
        raw = resp.read()
        t_fb = time.perf_counter()
        j = json.loads(raw)
        text.append(j["choices"][0]["message"].get("content") or "")
        timings, usage = j.get("timings"), j.get("usage")
        t_tok = t_fb
    else:
        while True:
            line = resp.readline()
            if not line:
                break
            if t_fb is None:
                t_fb = time.perf_counter()
            line = line.strip()
            if not line.startswith(b"data:"):
                continue
            payload = line[5:].strip()
            if payload == b"[DONE]":
                break
            j = json.loads(payload)
            if j.get("timings"):
                timings = j["timings"]
            if j.get("usage"):
                usage = j["usage"]
            for ch in j.get("choices") or []:
                c = (ch.get("delta") or {}).get("content")
                if c:
                    if t_tok is None:
                        t_tok = time.perf_counter()
                    text.append(c)
    t_end = time.perf_counter()
    conn.close()
    ms = lambda t: None if t is None else round((t - t0) * 1e3, 2)  # noqa: E731
    return dict(ttfb_ms=ms(t_fb), ttft_ms=ms(t_tok), total_ms=ms(t_end), text="".join(text),
                timings=timings, usage=usage)


def health_ms(url: str, timeout: float) -> float | None:
    u = urllib.parse.urlsplit(url)
    try:
        conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=timeout)
        t0 = time.perf_counter()
        conn.request("GET", "/health")
        conn.getresponse().read()
        conn.close()
        return round((time.perf_counter() - t0) * 1e3, 2)
    except OSError:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://100.100.0.10:8083")
    ap.add_argument("--arm", required=True)
    ap.add_argument("--mode", choices=["stream", "plain"], default="stream")
    ap.add_argument("--max-tokens", type=int, default=96)
    ap.add_argument("--lora", help="JSON list for llama-server per-request adapters")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "results" / "latency.jsonl")
    ap.add_argument("--note", default="")
    a = ap.parse_args()

    def body(text: str) -> dict:
        b = {"model": "coach", "temperature": 0, "seed": 7, "max_tokens": a.max_tokens,
             "stream": a.mode == "stream", "cache_prompt": not a.no_cache,
             "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}],
             "chat_template_kwargs": {"enable_thinking": False}}
        if a.mode == "stream":
            b["stream_options"] = {"include_usage": True}
        if a.lora:
            b["lora"] = json.loads(a.lora)
        return b

    rtt_warm = health_ms(a.url, a.timeout)
    if rtt_warm is None:
        print(f"FAIL {a.arm}: {a.url}/health unreachable", file=sys.stderr)
        return 2
    warm = post(a.url, body(WARM), a.mode == "stream", a.timeout)
    rtt = health_ms(a.url, a.timeout)
    r = post(a.url, body(TIMED), a.mode == "stream", a.timeout)
    t = r["timings"] or {}
    dn, da = t.get("draft_n"), t.get("draft_n_accepted")
    row = dict(ts=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), arm=a.arm, mode=a.mode,
               url=a.url, lora=a.lora, cache_prompt=not a.no_cache, health_rtt_ms=rtt,
               ttfb_ms=r["ttfb_ms"], ttft_ms=r["ttft_ms"], total_ms=r["total_ms"],
               prompt_n=t.get("prompt_n"), prompt_ms=t.get("prompt_ms"), predicted_n=t.get("predicted_n"),
               predicted_ms=t.get("predicted_ms"), tok_s=t.get("predicted_per_second"),
               ms_per_tok=(t["predicted_ms"] / t["predicted_n"]) if t.get("predicted_n") else None,
               draft_n=dn, draft_accepted=da, accept_rate=(da / dn) if dn else None,
               warm_total_ms=warm["total_ms"], warm_prompt_n=(warm["timings"] or {}).get("prompt_n"),
               out_chars=len(r["text"]), out_text=r["text"][:400], note=a.note)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("a") as f:
        f.write(json.dumps(row) + "\n")
    show = {k: row[k] for k in ("arm", "health_rtt_ms", "ttft_ms", "total_ms", "prompt_n", "prompt_ms",
                                "predicted_n", "ms_per_tok", "tok_s", "accept_rate")}
    print(json.dumps(show))
    return 0


if __name__ == "__main__":
    sys.exit(main())
