from __future__ import annotations

import contextlib
import json
import re
import time
from pathlib import Path

from . import common as C

MAX_SECONDS = 10 * 60
OUTPUTS = "gate_outputs.jsonl"

SYSTEM = """You check a speech-to-text clean-up. You get an INPUT clause and an OUTPUT clause.
Decide whether the OUTPUT keeps the full meaning of the INPUT. Removing filler words, stutters, repeats and fixing punctuation or
casing keeps the meaning. Dropping a fact, a name, a number, a negation, a request, or adding or changing what is said changes it.
Think briefly step by step first. Then end with one final line that is exactly KEPT or CHANGED."""


def build_prompt(src: str, out: str) -> tuple[str, str]:
    return SYSTEM, f"INPUT: {src}\n\nOUTPUT: {out}"


def parse_verdict(txt: str) -> tuple[str, bool]:
    txt = re.sub(r"<think>.*?</think>", "", txt or "", flags=re.S).strip()
    lines = [l.strip() for l in txt.splitlines() if l.strip()]
    if lines:
        last = re.sub(r"[^A-Za-z]", "", lines[-1]).upper()
        if last in ("KEPT", "CHANGED"):
            return last, True
    return "CHANGED", False


class OutputRecorder:

    def __init__(self, call, path: Path):
        self.call, self.path = call, Path(path)

    def __call__(self, system, user, max_tokens):
        r = self.call(system, user, max_tokens)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"key": C.text_hash(user), "out": r[0]}, ensure_ascii=False) + "\n")
        return r


def load_outputs(path: Path, items: list[dict]) -> dict:
    from eval import baseline as B
    raw = {}
    if Path(path).exists():
        for ln in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
                raw[r["key"]] = r["out"]
            except (ValueError, KeyError):
                pass
    sg = B.grader()["sg"]
    out = {}
    for it in items:
        t = raw.get(C.text_hash(B.rw_user_message(it)))
        if t is not None:
            o = sg.drop_overlap(((it.get("prev") or "")[-120:]), t.split("\n")[0].strip().strip('"'))
            if o:
                out[it["id"]] = o
    return out


def run(steps: C.Steps, items: list[dict], outputs: dict, ask, session, deadline_ts: float | None = None,
        max_seconds: float = MAX_SECONDS, clock=time.time, stop=None) -> dict:
    todo = [it for it in items if it["id"] in outputs]
    res = {"status": "ok", "n_items": len(items), "n": len(todo), "k": 0, "k_parsed": 0, "kept": 0, "cut": None}
    if not todo:
        res["status"] = "SKIPPED: no challenger outputs"
        steps.put("judge", res)
        print("judge: no challenger outputs to judge")
        return res
    t0 = clock()
    with (session() if session else contextlib.nullcontext()):
        for it in todo:
            if deadline_ts and clock() >= deadline_ts:
                res["status"], res["cut"] = "SKIPPED: deadline", "deadline"
                break
            if stop and stop():
                res["status"], res["cut"] = "SKIPPED: live", "live"
                break
            if clock() - t0 >= max_seconds:
                res["cut"] = "time_cap"
                break
            system, user = build_prompt(it["src"], outputs[it["id"]])
            try:
                v, parsed = parse_verdict(ask(system, user))
            except Exception:
                if stop and stop():
                    res["status"], res["cut"] = "SKIPPED: live", "live"
                    break
                v, parsed = "CHANGED", False
            res["k"] += 1
            res["k_parsed"] += parsed
            res["kept"] += v == "KEPT"
    if res["status"] == "ok" and res["k"]:
        res["meaning_kept"] = res["judge_meaning_kept"] = round(res["kept"] / res["k"], 4)
    elif res["status"] == "ok":
        res["status"] = "SKIPPED: time cap"
    steps.put("judge", res)
    print(f"judge: status={res['status']} n={res['n']} k={res['k']} k_parsed={res['k_parsed']} meaning_kept={res.get('meaning_kept')}")
    return res
