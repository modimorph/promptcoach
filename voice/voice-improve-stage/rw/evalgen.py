from __future__ import annotations

import time
from pathlib import Path

from . import common as C

NOT_MEASURED = "not measured"


def load_pair(base_path: str, adapter_dir: str, max_len: int = 1024):
    C.add_paths()
    import unsloth  # noqa: F401
    from unsloth import FastLanguageModel
    model, tok = FastLanguageModel.from_pretrained(adapter_dir, max_seq_length=max_len, load_in_4bit=True, dtype=None)
    FastLanguageModel.for_inference(model)
    return model, tok


def make_call(model, tok, adapter_on: bool):
    import contextlib
    from coachlab import train as CT

    ttok = getattr(tok, "tokenizer", tok)

    def call(system: str, user: str, max_tokens: int):
        prompt = CT.render_prompt(tok, [{"role": "system", "content": system}, {"role": "user", "content": user}])
        ids = ttok(text=prompt, return_tensors="pt", add_special_tokens=False).to(model.device)
        ctx = contextlib.nullcontext() if adapter_on else model.disable_adapter()
        t = time.perf_counter()
        import torch
        with torch.no_grad(), ctx:
            out = model.generate(**ids, max_new_tokens=max_tokens, do_sample=False)
        ms = (time.perf_counter() - t) * 1e3
        return ttok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip(), ms, ms
    return call


ERROR_LIMIT = 0.10


def score_arm(items: list[dict], call, ck, arm: str, deadline_ts: float | None, clock=time.time) -> tuple[list[dict], bool]:
    from eval import baseline as B
    complete = True
    for it in items:
        key = f"{arm}:{it['id']}"
        if ck.has(key) and not ck.rows[key].get("error"):
            continue
        if deadline_ts and clock() >= deadline_ts:
            complete = False
            break
        r = B.rw_generate(it, call=call)
        r.pop("out", None)
        ck.add(key, session=it.get("session"), **r)
    rows = [{k: v for k, v in ck.rows[f"{arm}:{i['id']}"].items() if k != "key"} for i in items if f"{arm}:{i['id']}" in ck.rows]
    return rows, complete


def aggregate(rows: list[dict]) -> dict:
    from eval import baseline as B
    a = B.rw_aggregate(rows)
    for k in ("compute_p50_ms", "compute_p90_ms", "wall_p50_ms", "wall_p90_ms"):
        a[k] = NOT_MEASURED
    a["errors"] = sum(1 for r in rows if r.get("error"))
    return a


def run(steps: C.Steps, train_res: dict, gate_path: Path, limit: int | None, deadline_ts: float | None, base_path: str | None = None,
        calls=None, clock=time.time) -> dict:
    if train_res.get("status") != "ok" or not train_res.get("adapter"):
        return {"status": "SKIPPED: no adapter", "train_status": train_res.get("status")}
    from eval import baseline as B
    items = B.load_json(gate_path)["items"]
    items = items[:limit] if limit else items
    ck = B.Ckpt(steps.dir / "evalgen.jsonl")
    if calls is None:
        model, tok = load_pair(base_path or "", train_res["adapter"])
        calls = {"challenger": make_call(model, tok, True), "champion": make_call(model, tok, False)}
    out, complete = {}, True
    for arm in ("champion", "challenger"):
        rows, ok = score_arm(items, calls[arm], ck, arm, deadline_ts, clock)
        complete = complete and ok
        out[arm] = aggregate(rows)
    err_rate = {a: (out[a]["errors"] / max(1, out[a].get("n", len(items)))) for a in ("champion", "challenger")}
    bad = [a for a, r in err_rate.items() if r > ERROR_LIMIT]
    out["error_rate"] = {a: round(r, 3) for a, r in err_rate.items()}
    if bad:
        complete = False
        out["status"] = "error"
        out["error_arms"] = bad
    else:
        out["status"] = "ok" if complete else "SKIPPED: deadline"
    out["complete"] = complete
    out["smoke_passed"] = (out["champion"]["errors"] == 0 and out["challenger"]["errors"] == 0
                           and (out["challenger"].get("guard_fail_rate") or 0) < 1)
    out["n_items"] = len(items)
    out["compute_p90_ms"] = NOT_MEASURED
    print(f"evalgen: n={len(items)} complete={complete} champ_guard={out['champion'].get('guard_fail_rate')} "
          f"chall_guard={out['challenger'].get('guard_fail_rate')}")
    return out
