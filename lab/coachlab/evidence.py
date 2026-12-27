from __future__ import annotations

import random

HUMAN_VOTE = {"chall": 1.0, "champ": 0.0, "same": 0.5}


def mean(v: list[float]) -> float:
    return sum(v) / len(v) if v else float("nan")


def boot_ci(values: list[float], n: int, seed: int) -> tuple[float, float]:
    if not values:
        return float("nan"), float("nan")
    rng = random.Random(seed)
    k = len(values)
    ms = sorted(sum(values[rng.randrange(k)] for _ in range(k)) / k for _ in range(n))
    return ms[int(0.025 * n)], ms[min(n - 1, int(0.975 * n))]


def ppi_mean(f_all: list[float] | None, f_lab: list[float] | None, y_lab: list[float], n: int, seed: int,
             rect_scale: float = 1.0) -> dict:
    if not y_lab:
        return {"point": float("nan"), "lb95": float("nan"), "ub95": float("nan"), "n": 0}
    if not f_all or f_lab is None:
        lo, hi = boot_ci(y_lab, n, seed)
        return {"point": mean(y_lab), "lb95": lo, "ub95": hi, "n": len(y_lab), "method": "human_mean"}
    rect = [y - f for y, f in zip(y_lab, f_lab)]
    rng = random.Random(seed)
    N, k = len(f_all), len(rect)
    th = []
    for _ in range(n):
        th.append(sum(f_all[rng.randrange(N)] for _ in range(N)) / N + rect_scale * sum(rect[rng.randrange(k)] for _ in range(k)) / k)
    th.sort()
    return {"point": mean(f_all) + rect_scale * mean(rect), "lb95": th[int(0.025 * n)], "ub95": th[min(n - 1, int(0.975 * n))],
            "n": k, "n_surrogate": N, "method": "ppi"}


def agreement(judge_votes: list[float], human_votes: list[float]) -> tuple[float | None, int]:
    pairs = [(j, h) for j, h in zip(judge_votes, human_votes) if h != 0.5]
    if not pairs:
        return None, 0
    return sum(1.0 if j == h else 0.5 if j == 0.5 else 0.0 for j, h in pairs) / len(pairs), len(pairs)


def trusted(name: str, family: str, calib: dict | None, cfg: dict) -> tuple[bool, str]:
    if not calib:
        return False, "not calibrated on the user's labels"
    n_min, a_min = int(cfg.get("min_calib_items", 20)), float(cfg.get("min_judge_agreement", 0.70))
    self_family = family == cfg.get("teacher_family", "qwen")
    n = calib.get("n_period", 0) if self_family else calib.get("n", 0)
    a = calib.get("agree_period") if self_family else calib.get("agree")
    if n < n_min:
        return False, f"{n} calibration items < {n_min}" + (" (teacher family: needs lab-model pairs)" if self_family else "")
    if a is None or a < a_min:
        return False, f"agreement {a} < {a_min}"
    return True, f"agreement {round(a, 3)} on {n}"


def quality(cfg: dict, judges: dict, human: dict | None, approval: dict | None, grammar: dict | None) -> dict:
    out = {"pass": False, "provisional": False}
    n_h = (human or {}).get("n", 0)
    appr_up = bool(approval) and approval.get("status") != "insufficient_data" and approval.get("lb95", float("-inf")) > 0
    if n_h >= int(cfg.get("human_decides_at", 30)):
        return {**out, "pass": human["lb95"] > 0.5, "source": f"human:ab_{human.get('method')}", "value": round(human["point"], 4),
                "lb95": round(human["lb95"], 4), "n": n_h}
    veto = [k for k, v in judges.items() if v.get("trusted") and v.get("ub95", 1.0) < 0.5]
    if veto:
        return {**out, "source": "veto", "status": f"calibrated judge prefers the champion: {','.join(veto)}"}
    if appr_up:
        return {**out, "pass": True, "source": "human:approval", "lb95": approval["lb95"], "n": approval.get("n")}
    tj = sorted(((v.get("agree", 0), k) for k, v in judges.items() if v.get("trusted")), reverse=True)
    if tj:
        name = tj[0][1]
        j = judges[name]
        return {**out, "pass": j["lb95"] > float(cfg.get("judge_win_lb", 0.5)), "source": f"calibrated_judge:{name}",
                "value": j["value"], "lb95": j["lb95"], "n": j.get("n")}
    if cfg.get("allow_reffree_promote", False) and grammar and grammar.get("improve_lb") is not None:
        ok = grammar["improve_lb"] > 0
        return {**out, "pass": ok, "provisional": ok, "source": "reffree:grammar", "value": grammar.get("improve"),
                "lb95": grammar["improve_lb"]}
    return {**out, "source": "none", "status": "no teacher-independent evidence: label the period sheet or calibrate a judge"}
