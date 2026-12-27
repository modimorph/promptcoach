from __future__ import annotations

import http.client
import json
import time
import urllib.parse
from pathlib import Path

from rw import common as C

PROD_PORTS = {8087, 8097, 8790, 8098}
SCALES = (0.25, 0.5, 1.0, 1.5)
PROMPT_LINE = "Keep the speaker's own plain words; never swap a plain word for a formal one."
SEEDS = {"lora": 11, "aa": 22}
ARMS = (["lora", "aa"] + [f"v{s}" for s in SCALES] + ["prompt"])


def free_port(candidates=range(8187, 8197), taken: set[int] | None = None, probe=None) -> int:
    import socket

    def listens(p):
        with socket.socket() as s:
            s.settimeout(0.3)
            return s.connect_ex(("127.0.0.1", p)) == 0

    probe = probe or listens
    for p in candidates:
        if p in PROD_PORTS or p in (taken or set()):
            continue
        if not probe(p):
            return p
    raise RuntimeError("no free port")


def server_cmd(binary: str, base: str, lora: str, port: int, vector: str | None = None, scale: float = 0.0,
               extra: list[str] | None = None) -> list[str]:
    if port in PROD_PORTS:
        raise ValueError(f"port {port} is production")
    cmd = [binary, "-m", base, "--lora", lora, "--port", str(port), "--host", "127.0.0.1", "-ngl", "99", "-c", "4096"]
    if vector:
        cmd += ["--control-vector-scaled", vector, str(scale)]
    return cmd + (extra or [])


def make_call(port: int, seed: int, model: str = "rw", temp: float = 0.1, timeout: float = 30.0, log: list | None = None):
    def call(system: str, user: str, max_tokens: int):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        body = {"model": model, "temperature": temp, "seed": seed, "max_tokens": max_tokens, "stream": False,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        t = time.perf_counter()
        c.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
        j = json.loads(c.getresponse().read())
        wall = (time.perf_counter() - t) * 1e3
        c.close()
        tm = j.get("timings") or {}
        if log is not None and tm.get("predicted_n"):
            log.append((tm.get("predicted_ms") or 0.0, tm["predicted_n"]))
        return j["choices"][0]["message"]["content"].strip(), ((tm.get("prompt_ms") or 0) + (tm.get("predicted_ms") or 0)) or wall, wall
    return call


def per_token_ms(log: list) -> float | None:
    ms = sum(a for a, _ in log)
    n = sum(b for _, b in log)
    return ms / n if n else None


def latency_change(base_ms: float | None, arm_ms: float | None) -> float | None:
    return None if not base_ms or arm_ms is None else (arm_ms - base_ms) / base_ms


def compare_outputs(lora_only: list[str | None], with_vec: list[str | None]) -> dict:
    n = min(len(lora_only), len(with_vec))
    served = sum(1 for o in with_vec[:n] if o)
    diff = sum(1 for a, b in zip(lora_only, with_vec) if b and a != b)
    return {"n": n, "served": served, "n_diff": diff, "ok": served == n and n > 0 and diff > 0}


def system_for(arm: str, base_prompt: str) -> str:
    return base_prompt + "\n" + PROMPT_LINE if arm == "prompt" else base_prompt


def run_arm(arm: str, items: list[dict], port: int, out: Path, base_prompt: str, gen=None) -> dict:
    C.add_paths()
    from eval import baseline as B
    gen = gen or B.rw_generate
    log: list = []
    call = make_call(port, SEEDS.get(arm, SEEDS["lora"]), log=log)
    outs, errors = {}, 0
    with open(Path(out) / f"outputs_{arm}.jsonl", "w", encoding="utf-8") as f:
        for it in items:
            r = gen(it, call=call, system=system_for(arm, base_prompt))
            outs[it["id"]] = r["out"]
            errors += r["out"] is None
            f.write(json.dumps({"id": it["id"], "out": r["out"]}, ensure_ascii=False) + "\n")
    return {"outs": outs, "ms_per_token": per_token_ms(log), "errors": errors}


def plan(binary: str, base: str, lora: str, vector: str, port: int) -> list[dict]:
    out = [{"arm": "lora+aa+prompt", "cmd": server_cmd(binary, base, lora, port)}]
    out += [{"arm": f"v{s}", "cmd": server_cmd(binary, base, lora, port, vector, s)} for s in SCALES]
    return out


def candidates_on_gate(n_prior: int = 0) -> int:
    return n_prior + 5
