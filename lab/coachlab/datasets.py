from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import random
import sys
from pathlib import Path

from . import config as C
from . import schema
from . import textops as T
from .harvest import read_jsonl, write_jsonl

LAB = Path(__file__).resolve().parent.parent


def rewrite_system(name: str | None = None) -> str:
    from . import prompts as PR
    return PR.rewrite_system((name or "").replace("rewrite_", "") or None)


def prompt_msgs(original: str, system: str) -> list[dict]:
    return [{"role": "system", "content": system}, {"role": "user", "content": original}]


def asst(text: str) -> list[dict]:
    return [{"role": "assistant", "content": text}]


def is_dev(pid: str, frac: float) -> bool:
    return int(hashlib.sha1(pid.encode()).hexdigest()[:8], 16) % 1000 < frac * 1000


def split_events(evs: list[dict], now: dt.datetime, heldout_days: int) -> tuple[list[dict], list[dict]]:
    cut = now - dt.timedelta(days=heldout_days)
    tr = [e for e in evs if schema.parse_ts(e["ts"]) < cut]
    ho = [e for e in evs if schema.parse_ts(e["ts"]) >= cut]
    return tr, ho


class NearDup:
    def __init__(self, texts, thr: float):
        from . import clean as CL
        self.CL, self.thr, self.exact, self.sh, self.buckets = CL, thr, set(), [], {}
        for t in texts:
            n = CL.norm(t)
            if not n:
                continue
            self.exact.add(n)
            sh = CL.shingles(n)
            idx = len(self.sh)
            self.sh.append(sh)
            for bd in self._bands(sh):
                self.buckets.setdefault(bd, []).append(idx)

    def _bands(self, sh):
        mh = self.CL.minhash(sh)
        return [(b, tuple(mh[b * 4:(b + 1) * 4])) for b in range(16)]

    def hit(self, text: str) -> bool:
        n = self.CL.norm(text or "")
        if not n:
            return False
        if n in self.exact:
            return True
        sh = self.CL.shingles(n)
        cands = {j for bd in self._bands(sh) for j in self.buckets.get(bd, ())}
        return any(self.CL.jaccard(sh, self.sh[j]) >= self.thr for j in cands)


def drop_leaks(events: list[dict], guard: NearDup) -> tuple[list[dict], int]:
    keep = [e for e in events if not any(guard.hit(e.get(k, "")) for k in ("original", "rewrite", "final_text"))]
    return keep, len(events) - len(keep)


LOCKED_KINDS = {"pasted", "other", "bracket"}


def expand_spans(events: list[dict]) -> list[dict]:
    out = []
    for e in events:
        spans = e.get("spans") or []
        if not any(s.get("kind") in LOCKED_KINDS for s in spans):
            out.append(e)
            continue
        if e.get("decision") == "edit" or not e.get("segments"):
            continue
        for seg in e["segments"]:
            d = dict(e, original=seg["original"], rewrite=seg["rewrite"], source=seg.get("kind", e.get("source")))
            d["final_text"] = seg["rewrite"] if e["decision"] == "approve" else seg["original"]
            d.pop("spans", None); d.pop("segments", None)
            out.append(d)
    return out


def _tv(cfg):
    from . import teacher as TE
    return TE.cache_version(cfg["teacher"]["version"])


def sft_rows(train_prompts: list[dict], teacher: dict[str, dict], events: list[dict], system: str,
             keep_identity_share: float, seed: int = 7) -> list[dict]:
    rows = []
    for e in expand_spans(events):
        if e["decision"] == "approve":
            rows.append({"prompt": prompt_msgs(e["original"], system), "completion": asst(e["rewrite"]), "src": "approve"})
        elif e["decision"] == "edit":
            r = {"prompt": prompt_msgs(e["original"], system), "completion": asst(e["final_text"]), "src": "edit"}
            rows += [r, dict(r)]
    changed, ident = [], []
    for p in train_prompts:
        t = teacher.get(p["pid"])
        if not t or not t.get("ok"):
            continue
        r = {"prompt": prompt_msgs(p["text"], system), "completion": asst(t["rewrite"]), "src": "teacher"}
        (changed if t.get("changed") else ident).append(r)
    cap = int(keep_identity_share * (len(changed) + len(ident)))
    random.Random(seed).shuffle(ident)
    rows += changed + ident[:cap]
    return rows


def kto_rows(events: list[dict], system: str) -> list[dict]:
    rows = []
    for e in expand_spans(events):
        p = prompt_msgs(e["original"], system)
        if e["decision"] == "approve":
            rows.append({"prompt": p, "completion": asst(e["rewrite"]), "label": True})
        elif e["decision"] == "deny":
            rows.append({"prompt": p, "completion": asst(e["rewrite"]), "label": False})
        elif e["decision"] == "edit":
            rows.append({"prompt": p, "completion": asst(e["rewrite"]), "label": False})
            rows.append({"prompt": p, "completion": asst(e["final_text"]), "label": True})
    return rows


def version_pair_rows(events: list[dict], system: str) -> list[dict]:
    rows = []
    for e in events:
        vs, a = e.get("versions"), e.get("approved_version")
        if e.get("decision") != "approve" or e.get("spans") or not isinstance(vs, list) or len(vs) < 2 or not isinstance(a, int) or not 1 <= a <= len(vs):
            continue
        chosen = vs[a - 1].get("text")
        for i, v in enumerate(vs):
            if i != a - 1 and v.get("text") and v["text"] != chosen:
                rows.append({"prompt": prompt_msgs(e["original"], system), "chosen": asst(chosen), "rejected": asst(v["text"]), "src": "version"})
    return rows


def dpo_rows(events: list[dict], system: str, deny_as_identity_pair: bool = True) -> list[dict]:
    rows = version_pair_rows(events, system)
    for e in expand_spans(events):
        p = prompt_msgs(e["original"], system)
        if e["decision"] == "edit":
            rows.append({"prompt": p, "chosen": asst(e["final_text"]), "rejected": asst(e["rewrite"])})
        elif e["decision"] == "deny" and deny_as_identity_pair and e["original"] != e["rewrite"]:
            rows.append({"prompt": p, "chosen": asst(e["original"]), "rejected": asst(e["rewrite"])})
    return rows


def heldout_rows(events: list[dict]) -> list[dict]:
    out = []
    for e in expand_spans(events):
        if e["decision"] in ("approve", "deny", "edit"):
            out.append({"id": e["id"], "original": e["original"], "rewrite": e["rewrite"], "label": int(e["decision"] == "approve")})
    return out


def propose_golden(dev_prompts: list[dict], teacher: dict[str, dict], n_rewrite: int = 120, n_keep: int = 40,
                   seed: int = 7) -> list[dict]:
    rw, kp = [], []
    for p in dev_prompts:
        t = teacher.get(p["pid"])
        if not t or not t.get("ok"):
            continue
        item = {"gid": p["pid"], "input": p["text"], "ref": t["rewrite"], "teacher_version": t.get("teacher_version")}
        (rw if t.get("changed") else kp).append({**item, "kind": "rewrite" if t.get("changed") else "keep"})
    rng = random.Random(seed)
    rng.shuffle(rw)
    rng.shuffle(kp)
    rows = sorted(rw[:n_rewrite] + kp[:n_keep], key=lambda r: r["gid"])
    golden_version(rows)
    return rows


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def golden_version(rows: list[dict]) -> str | None:
    vs = {r.get("teacher_version") for r in rows}
    if len(vs) > 1:
        raise ValueError(f"golden refs come from several teacher versions: {sorted(map(str, vs))}; freeze from one version only")
    return next(iter(vs), None)


def freeze_golden(rows: list[dict], path: Path) -> dict:
    path = Path(path)
    lock = path.with_suffix(".lock")
    if path.exists() or lock.exists():
        raise FileExistsError(f"golden set already frozen: {path}")
    version = golden_version(rows)
    write_jsonl(path, rows)
    info = {"teacher_version": version, "sha256": sha256_file(path), "n": len(rows), "kinds": {k: sum(r["kind"] == k for r in rows) for k in ("rewrite", "keep")},
            "frozen_at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
    lock.write_text(json.dumps(info, indent=1))
    return info


def load_golden(path: Path) -> list[dict]:
    path = Path(path)
    info = json.loads(path.with_suffix(".lock").read_text())
    if sha256_file(path) != info["sha256"]:
        raise ValueError("golden set changed after freeze (sha256 mismatch)")
    return read_jsonl(path)


def build(cfg: dict, period: str, now: dt.datetime | None = None) -> dict:
    d = C.P(cfg["paths"]["data_dir"])
    now = now or dt.datetime.now().astimezone()
    system = rewrite_system()
    prompts = read_jsonl(d / "clean" / "prompts.jsonl")
    events = read_jsonl(d / "clean" / "events.jsonl")
    teacher = {r["pid"]: r for r in read_jsonl(d / "teacher" / "cache.jsonl") if r.get("teacher_version") == _tv(cfg)}
    frac = cfg["split"]["dev_fraction"]
    train_p = [p for p in prompts if not is_dev(p["pid"], frac)]
    from . import prompts as PR
    by_pv = PR.split_by_prompt(events)
    base_pv = PR.base_version()
    events = by_pv.get(base_pv, [])
    ev_tr, ev_ho = split_events(events, now, cfg["split"]["heldout_days"])
    thr = float(cfg.get("clean", {}).get("near_dup_jaccard", 0.85))
    gpath = d / "golden" / "golden.jsonl"
    golden_in = [g["input"] for g in read_jsonl(gpath)] if gpath.exists() else []
    gold = NearDup(golden_in, thr)
    n_tp = len(train_p)
    train_p = [p for p in train_p if not gold.hit(p["text"])]
    ev_tr, n_ev_dev = drop_leaks(ev_tr, NearDup(golden_in + [p["text"] for p in prompts if is_dev(p["pid"], frac)], thr))
    ev_tr, n_ev_ho = drop_leaks(ev_tr, NearDup([x for e in ev_ho for x in (e["original"], e["final_text"])], thr))
    out = d / "datasets" / period
    other = {pv: write_jsonl(out / "events_by_prompt" / f"{pv}.jsonl", es) for pv, es in by_pv.items() if pv != base_pv}
    n_pairs = write_jsonl(out / "click_pairs.jsonl", PR.click_pairs([e for es in by_pv.values() for e in es]))
    n = {
        "events_by_prompt": {base_pv: len(events), **other}, "click_pairs": n_pairs,
        "sft": write_jsonl(out / "sft.jsonl", sft_rows(train_p, teacher, ev_tr, system, cfg["teacher"]["keep_identity_share"])),
        "kto": write_jsonl(out / "kto.jsonl", kto_rows(ev_tr, system)),
        "dpo": write_jsonl(out / "dpo.jsonl", dpo_rows(ev_tr, system, cfg.get("dpo", {}).get("deny_as_identity_pair", True))),
        "heldout": write_jsonl(out / "heldout.jsonl", heldout_rows(ev_ho)),
        "train_prompts": len(train_p), "dev_prompts": sum(1 for p in prompts if is_dev(p["pid"], frac)),
        "teacher_ok": sum(1 for t in teacher.values() if t.get("ok")), "events_train": len(ev_tr), "events_heldout": len(ev_ho),
        "train_prompts_dropped_leak": n_tp - len(train_p), "events_dropped_leak": n_ev_dev + n_ev_ho,
    }
    todo = sorted((p for p in prompts if p["pid"] not in teacher), key=lambda p: not is_dev(p["pid"], frac))
    n["teacher_todo"] = write_jsonl(out / "teacher_todo.jsonl", todo)
    (out / "manifest.json").write_text(json.dumps({"period": period, "built": now.isoformat(timespec="seconds"), "counts": n}, indent=1))
    return n


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "golden-freeze"])
    ap.add_argument("--period", required=True)
    ap.add_argument("--config")
    a = ap.parse_args(argv)
    cfg = C.load(a.config)
    if a.cmd == "build":
        print(json.dumps(build(cfg, a.period)))
    else:
        d = C.P(cfg["paths"]["data_dir"])
        prompts = read_jsonl(d / "clean" / "prompts.jsonl")
        teacher = {r["pid"]: r for r in read_jsonl(d / "teacher" / "cache.jsonl") if r.get("teacher_version") == _tv(cfg)}
        dev = [p for p in prompts if is_dev(p["pid"], cfg["split"]["dev_fraction"])]
        print(json.dumps(freeze_golden(propose_golden(dev, teacher), d / "golden" / "golden.jsonl")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
