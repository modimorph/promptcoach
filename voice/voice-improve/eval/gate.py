from __future__ import annotations

import contextlib
import contextvars
import hashlib
import math
import os
import sys
from pathlib import Path

try:
    import tomllib as _toml
except ModuleNotFoundError:
    import tomli as _toml

from . import stats as S

EVAL_DIR = Path(__file__).resolve().parent
ROOT = EVAL_DIR.parent
PROTOCOL_PATH = EVAL_DIR / "protocol.toml"
PROTOCOL_SHA_PATH = EVAL_DIR / "protocol.sha256"
LOCKED_DIRS: list[Path] = [EVAL_DIR / "locked"]
MODELS = ("rewriter", "asr", "tts")


class ProtocolHashError(RuntimeError):
    pass


class LockedAccessError(PermissionError):
    pass


def _is_locked(path) -> bool:
    try:
        p = os.path.realpath(os.fsdecode(path))
    except (TypeError, ValueError):
        return False
    for d in LOCKED_DIRS:
        d = os.path.realpath(str(d))
        if p == d or p.startswith(d + os.sep):
            return True
    return False


def refuse_locked(path) -> Path:
    if _is_locked(path):
        raise LockedAccessError(f"gate code may not open the locked sets: {path}")
    return Path(path)


_GUARD = contextvars.ContextVar("vi_gate_locked_guard", default=False)
_AUDIT_EVENTS = {"open", "os.listdir", "os.scandir", "glob.glob", "shutil.copyfile", "shutil.copytree", "os.rename"}


def _audit(event, args):
    if not _GUARD.get() or event not in _AUDIT_EVENTS or not args:
        return
    target = args[0]
    if isinstance(target, int) or target is None:
        return
    if _is_locked(target):
        raise LockedAccessError(f"locked set access refused inside gate code ({event}): {target}")


if not getattr(sys, "_vi_gate_audit_installed", False):
    sys.addaudithook(_audit)
    sys._vi_gate_audit_installed = True


@contextlib.contextmanager
def locked_guard():
    tok = _GUARD.set(True)
    try:
        yield
    finally:
        _GUARD.reset(tok)


def load_protocol(path: str | os.PathLike = PROTOCOL_PATH, sha_path: str | os.PathLike = PROTOCOL_SHA_PATH) -> dict:
    with locked_guard():
        path, sha_path = refuse_locked(path), refuse_locked(sha_path)
        raw = Path(path).read_bytes()
        got = hashlib.sha256(raw).hexdigest()
        try:
            want = Path(sha_path).read_text().split()[0].strip().lower()
        except (FileNotFoundError, IndexError):
            raise ProtocolHashError(f"no protocol hash at {sha_path}: refusing to load {path}")
        if got != want:
            raise ProtocolHashError(f"protocol.toml sha256 {got[:12]} != {want[:12]} in {Path(sha_path).name}: "
                                    "the protocol changed; a change needs a dated Decisions line and a new hash")
        proto = _toml.loads(raw.decode())
        proto["_sha256"] = got
        return proto


PROTOCOL_V2_PATH = EVAL_DIR / "protocol_v2.toml"
PROTOCOL_V2_SHA_PATH = EVAL_DIR / "protocol_v2.sha256"
V2_SECTIONS = ("meta_v2", "confirm", "candidates", "rank_guard", "synthetic", "replay", "control_vector", "lock")


def load_protocol_v2(path: str | os.PathLike = PROTOCOL_V2_PATH, sha_path: str | os.PathLike = PROTOCOL_V2_SHA_PATH,
                     v1_path: str | os.PathLike = PROTOCOL_PATH,
                     v1_sha_path: str | os.PathLike = PROTOCOL_SHA_PATH) -> dict:
    proto = load_protocol(v1_path, v1_sha_path)
    with locked_guard():
        path, sha_path = refuse_locked(path), refuse_locked(sha_path)
        raw = Path(path).read_bytes()
        got = hashlib.sha256(raw).hexdigest()
        try:
            want = Path(sha_path).read_text().split()[0].strip().lower()
        except (FileNotFoundError, IndexError):
            raise ProtocolHashError(f"no protocol v2 hash at {sha_path}: refusing to load {path}")
        if got != want:
            raise ProtocolHashError(f"protocol_v2.toml sha256 {got[:12]} != {want[:12]} in {Path(sha_path).name}: "
                                    "v2 changed; a change needs a dated Decisions line and a new hash")
        v2 = _toml.loads(raw.decode())
        clash = sorted(set(v2) & set(proto))
        if clash:
            raise ProtocolHashError(f"protocol v2 redefines v1 sections {clash}: v2 is append-only")
        want_v1 = (v2.get("meta_v2") or {}).get("v1_sha256")
        if want_v1 and want_v1 != proto["_sha256"]:
            raise ProtocolHashError(f"protocol v2 extends v1 {want_v1[:12]}, but v1 on disk is {proto['_sha256'][:12]}")
        merged = {**proto, **v2}
        merged["_sha256_v2"] = got
        return merged


def _veto(v: dict, champ: dict, chall: dict, boot: dict) -> dict:
    kind, key = v["kind"], v.get("key")
    out = {"kind": kind}
    try:
        if kind == "latinx":
            w, s = chall[v["wer_key"]], chall[v["sim_key"]]
            wc, sc = champ[v["wer_key"]], champ[v["sim_key"]]
            dropped = w > v["max_wer"] or s < v["min_sim"]
            loses_both = w > wc and s < sc
            out.update(chall_wer=w, chall_sim=s, champ_wer=wc, champ_sim=sc, dropped=dropped, loses_both=loses_both,
                       ok=not dropped and not loses_both)
            return out
        if kind == "bootstrap_not_lower":
            a_map, b_map = champ[key], chall[key]
            ids = sorted(set(a_map) & set(b_map))
            if len(ids) < v.get("min_items", 1) or set(a_map) != set(b_map):
                out.update(ok=False, why=f"need the same {v.get('min_items')}+ items on both sides; "
                                         f"have {len(ids)} shared, {len(a_map)} vs {len(b_map)}")
                return out
            d, lo, hi = S.block_bootstrap([a_map[i] for i in ids], [b_map[i] for i in ids], ids,
                                          n=boot["resamples"], seed=boot["seed"], alpha=boot["alpha"])
            out.update(delta=d, lo=lo, hi=hi, n=len(ids), ok=hi >= 0)
            return out
        x = chall[key]
        if kind == "true":
            out.update(chall=x, ok=x is True)
        elif kind == "max":
            out.update(chall=x, limit=v["limit"], ok=x <= v["limit"])
        elif kind == "min":
            out.update(chall=x, limit=v["limit"], ok=x >= v["limit"])
        elif kind == "not_above_champion":
            c = champ[key]
            out.update(chall=x, champ=c, tol=v["tol"], ok=x <= c + v["tol"] + 1e-12)
        elif kind == "not_below_champion":
            c = champ[key]
            out.update(chall=x, champ=c, tol=v["tol"], ok=x >= c - v["tol"] - 1e-12)
        elif kind == "ratio_not_above_champion":
            c = champ[key]
            out.update(chall=x, champ=c, tol=v["tol"], ok=x <= c * (1 + v["tol"]) + 1e-12)
        else:
            out.update(ok=False, why=f"unknown veto kind {kind}")
    except (KeyError, TypeError) as e:
        out.update(ok=False, why=f"missing or bad input: {e}")
    if isinstance(out.get("chall"), float) and math.isnan(out["chall"]):
        out.update(ok=False, why="NaN")
    return out


def _aa_gap(aa: dict | None, key: str):
    if not isinstance(aa, dict):
        return None
    g = aa.get("gaps", aa)
    v = g.get(key) if isinstance(g, dict) else None
    return None if v is None else float(v)


def _primary_rewriter(cfg: dict, champ: dict, chall: dict, aa: dict | None, boot: dict) -> dict:
    ab = chall.get("ab") or {}
    human = list(ab.get("human") or [])
    out = {"metric": cfg["primary"], "n": len(human), "min_items": cfg["min_items"]}
    if len(human) < cfg["min_items"]:
        return {**out, "ok": False, "why": f"{len(human)} labelled A/B items < {cfg['min_items']}"}
    r = S.ppi_winrate(human, ab.get("judge_all"), ab.get("judge_lab"), n=boot["resamples"], seed=boot["seed"],
                      rect_scale=float(ab.get("rect_scale", 1.0)))
    gain = r["point"] - 0.5
    half = S.ci_half(r["lb95"], r["ub95"]) if cfg.get("mde_use_ci_half", True) else 0.0
    gap = _aa_gap(aa, cfg["aa_primary_key"])
    if gap is None and cfg.get("aa_primary_required"):
        return {**out, "ok": False, "why": "A/A gap of the primary missing"}
    m = S.mde(gap if gap is not None else 0.0, half)
    ok = r["lb95"] > cfg["pass_lb_gt"] and gain > m
    return {**out, "point": r["point"], "lb95": r["lb95"], "ub95": r["ub95"], "method": r.get("method"), "gain": gain,
            "mde": m, "aa_gap": gap, "mde_source": "aa+ci" if gap is not None else "ci only (no A/A gap for the primary)",
            "ok": ok}


def _primary_asr(cfg: dict, champ: dict, chall: dict, aa: dict | None, boot: dict) -> dict:
    out = {"metric": cfg["primary"]}
    try:
        a = {u["id"]: u for u in champ["utts"]}
        b = {u["id"]: u for u in chall["utts"]}
    except (KeyError, TypeError) as e:
        return {**out, "ok": False, "why": f"missing utts: {e}"}
    if set(a) != set(b) or not a:
        return {**out, "ok": False, "why": f"champion and challenger utterance ids differ ({len(a)} vs {len(b)})"}
    ids = sorted(a)
    blocks = [a[i]["session"] for i in ids]
    if any(a[i]["session"] != b[i]["session"] or a[i]["n_ref"] != b[i]["n_ref"] for i in ids):
        return {**out, "ok": False, "why": "session or reference length differs for the same id"}
    nb = len(set(blocks))
    if nb < cfg["min_blocks"]:
        return {**out, "ok": False, "n_blocks": nb, "why": f"{nb} sessions < {cfg['min_blocks']}: no block bootstrap"}
    r = S.wer_rel([(a[i]["edits"], a[i]["n_ref"]) for i in ids], [(b[i]["edits"], b[i]["n_ref"]) for i in ids], blocks,
                  n=boot["resamples"], seed=boot["seed"], alpha=boot["alpha"])
    gap = _aa_gap(aa, cfg["aa_primary_key"])
    if gap is None and cfg.get("aa_primary_required"):
        return {**out, **r, "ok": False, "why": "A/A gap of wer_rel missing: no noise floor"}
    m = S.mde(gap if gap is not None else 0.0, S.ci_half(r["lo"], r["hi"]) if cfg.get("mde_use_ci_half", True) else 0.0)
    gain = -r["rel"]
    return {**out, **r, "gain": gain, "mde": m, "aa_gap": gap, "ok": r["hi"] < 0 and gain > m}


def _primary_tts(cfg: dict, champ: dict, chall: dict, aa: dict | None, boot: dict) -> dict:
    out = {"metric": cfg["primary"]}
    p = chall.get("picks") or {}
    try:
        k, n = int(p["k"]), int(p["n"])
    except (KeyError, TypeError, ValueError):
        return {**out, "ok": False, "why": "missing picks {k, n}"}
    need_n, need_k = cfg["n_pairs"], cfg["pass_k_min"]
    if n < need_n or not 0 <= k <= n:
        return {**out, "k": k, "n": n, "ok": False, "why": f"{n} pairs < {need_n}"}
    k_min = math.ceil(need_k / need_n * n)
    rate, gain = k / n, k / n - 0.5
    gap = _aa_gap(aa, cfg["aa_primary_key"])
    if gap is None and cfg.get("aa_primary_required"):
        return {**out, "k": k, "n": n, "ok": False, "why": "A/A gap of the pick rate missing"}
    half = 0.0
    if cfg.get("mde_use_ci_half", False):
        lo, hi = S._import("asrlab", "metrics", S._ASR_DIRS).wilson(k, n)
        half = S.ci_half(lo, hi)
    m = S.mde(gap if gap is not None else 0.0, half)
    return {**out, "k": k, "n": n, "k_min": k_min, "rate": rate, "p_one_sided": S.binom_one_sided(k, n), "gain": gain,
            "mde": m, "aa_gap": gap, "ok": k >= k_min and gain > m}


_PRIMARY = {"rewriter": _primary_rewriter, "asr": _primary_asr, "tts": _primary_tts}


def _stage_cfg(proto: dict, model: str, stage: str) -> dict:
    cfg = {k: v for k, v in proto[model].items() if k not in ("veto", "final", "rollback", "c_pool", "mos_proxy")}
    if stage == "final":
        fin = proto[model].get("final", {})
        cfg.update({k: v for k, v in fin.items() if k not in ("same_as_nightly", "report_late_part_separately")})
    elif stage != "nightly":
        raise ValueError(f"stage must be nightly or final, not {stage}")
    return cfg


def decide(model: str, champion_scores: dict, challenger_scores: dict, aa: dict | None, protocol: dict | None = None,
           stage: str = "nightly") -> dict:
    if model not in MODELS:
        raise ValueError(f"unknown model {model}; one of {MODELS}")
    with locked_guard():
        proto = protocol if protocol is not None else load_protocol()
        if "_sha256" not in proto:
            raise ProtocolHashError("protocol dict was not produced by load_protocol()")
        boot = proto["bootstrap"]
        cfg = _stage_cfg(proto, model, stage)
        champion_scores, challenger_scores = champion_scores or {}, challenger_scores or {}
        failing, numbers = [], {}
        if proto["mde"].get("aa_required", True) and not isinstance(aa, dict):
            failing.append("aa_missing")
            numbers["aa"] = "no A/A entry for this model: no promotion before the noise floor exists"
        prim = _PRIMARY[model](cfg, champion_scores, challenger_scores, aa, boot)
        numbers["primary"] = prim
        if not prim["ok"]:
            failing.append(f"primary:{cfg['primary']}")
        numbers["vetoes"] = {}
        for v in proto[model].get("veto", []):
            r = _veto(v, champion_scores, challenger_scores, boot)
            numbers["vetoes"][v["name"]] = r
            if not r["ok"]:
                failing.append(f"veto:{v['name']}")
        return {"model": model, "stage": stage, "decision": "reject" if failing else "promote", "failing": failing,
                "numbers": numbers, "protocol_sha256": proto["_sha256"]}


def rollback_check(live: dict, day0_fallback_rate: float, protocol: dict | None = None) -> dict:
    proto = protocol if protocol is not None else load_protocol()
    rb = proto["rewriter"]["rollback"]
    trig = []
    ts = sorted(live.get("error_times") or [])
    n_err, win = rb["errors_n"], rb["errors_window_s"]
    if any(ts[i + n_err - 1] - ts[i] <= win for i in range(len(ts) - n_err + 1)):
        trig.append(f"{n_err} errors in {win} s")
    n = int(live.get("n_utts", 0))
    if n >= rb["rates_checked_at_n"]:
        fr = live.get("fallback_rate_excl_filler")
        if fr is not None and fr - day0_fallback_rate > rb["fallback_rate_rise_gt"]:
            trig.append(f"fallback rate {fr:.3f} > day-0 {day0_fallback_rate:.3f} + {rb['fallback_rate_rise_gt']}")
        p90 = live.get("server_p90_ms")
        if p90 is not None and p90 > rb["server_p90_ms_gt"]:
            trig.append(f"server p90 {p90} ms > {rb['server_p90_ms_gt']} ms")
    return {"rollback": bool(trig), "triggers": trig, "n_utts": n, "window_done": n >= rb["window_utts"]}


def y8_decide(apple: dict, pc: dict, protocol: dict | None = None) -> dict:
    proto = protocol if protocol is not None else load_protocol()
    y = proto["y8"]
    n = len(apple["counts"])
    if n < y["n_recordings"] or len(pc["counts"]) != n or len(apple["lags_ms"]) != n or len(pc["lags_ms"]) != n:
        return {"pass": False, "why": f"need {y['n_recordings']} paired recordings, have {n}/{len(pc['counts'])}"}

    def wer(c):
        return sum(e for e, _ in c) / (sum(r for _, r in c) or 1)

    w_a, w_p = wer(apple["counts"]), wer(pc["counts"])
    med_a, med_p = S.percentile(apple["lags_ms"], 50), S.percentile(pc["lags_ms"], 50)
    p90_a, p90_p = S.percentile(apple["lags_ms"], 90), S.percentile(pc["lags_ms"], 90)
    rules = {"wer": w_p - w_a <= y["wer_max_worse"] + 1e-12,
             "median_lag": med_p - med_a <= y["median_lag_max_worse_ms"],
             "p90_lag": p90_p - p90_a <= y["p90_lag_max_worse_ms"]}
    return {"pass": all(rules.values()), "rules": rules, "wer_apple": w_a, "wer_pc": w_p, "median_ms_apple": med_a,
            "median_ms_pc": med_p, "p90_ms_apple": p90_a, "p90_ms_pc": p90_p, "n": n}
