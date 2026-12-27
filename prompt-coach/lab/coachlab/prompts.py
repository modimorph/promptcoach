from __future__ import annotations

from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
DIR = LAB / "prompts"
COMPARE_VERSION = "v6"
LEGACY = "legacy"


def base_version() -> str:
    return (DIR / "BASE_VERSION").read_text().strip()


def rewrite_system(version: str | None = None) -> str:
    return (DIR / f"rewrite_{version or base_version()}.txt").read_text().strip()


def event_prompt_version(ev: dict) -> str:
    pv = ev.get("prompt_version")
    return pv if isinstance(pv, str) and pv else LEGACY


def split_by_prompt(events: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for e in events:
        out.setdefault(event_prompt_version(e), []).append(e)
    return out


def click_pairs(events: list[dict]) -> list[dict]:
    rows = []
    for e in events:
        vs, a = e.get("versions"), e.get("approved_version")
        if e.get("decision") != "approve" or not isinstance(vs, list) or not isinstance(a, int) or not 1 <= a <= len(vs):
            continue
        pvs = [(v.get("prompt_version") or LEGACY) for v in vs]
        if len({p for p in pvs if p != LEGACY}) < 2:
            continue
        for i, v in enumerate(vs):
            if i != a - 1 and pvs[i] != pvs[a - 1] and v.get("text") and v["text"] != vs[a - 1].get("text"):
                rows.append({"id": e.get("id"), "original": e["original"], "chosen": vs[a - 1]["text"], "chosen_pv": pvs[a - 1],
                             "rejected": v["text"], "rejected_pv": pvs[i]})
    return rows


def stats(events: list[dict]) -> dict:
    labelled = ("approve", "deny", "edit")
    per: dict[str, dict] = {}
    both = pref = both_approved = 0
    for e in events:
        if e.get("decision") not in labelled:
            continue
        vs = e.get("versions") if isinstance(e.get("versions"), list) else None
        shown_pvs = {(v.get("prompt_version") or LEGACY) for v in vs} if vs else {event_prompt_version(e)}
        for pv in shown_pvs:
            per.setdefault(pv, {"shown": 0, "approved": 0})["shown"] += 1
        chosen = event_prompt_version(e)
        if vs and isinstance(e.get("approved_version"), int) and 1 <= e["approved_version"] <= len(vs):
            chosen = vs[e["approved_version"] - 1].get("prompt_version") or LEGACY
        if e.get("decision") == "approve":
            per.setdefault(chosen, {"shown": 0, "approved": 0})["approved"] += 1
        base, cmp_ = base_version(), COMPARE_VERSION
        if base in shown_pvs and cmp_ in shown_pvs:
            both += 1
            if e.get("decision") == "approve":
                both_approved += 1
                pref += chosen == cmp_
    for v in per.values():
        v["rate"] = (v["approved"] / v["shown"]) if v["shown"] else None
    return {"per_pv": per, "both": both, "both_approved": both_approved, "v6_pref": pref,
            "v6_pref_rate": (pref / both_approved) if both_approved else None}


def line(events: list[dict]) -> str:
    s = stats(events)
    parts = [f"{pv} {v['approved']}/{v['shown']} ({v['rate']*100:.0f}%)" for pv, v in sorted(s["per_pv"].items()) if v["rate"] is not None]
    pref = f"{s['v6_pref']}/{s['both_approved']} ({s['v6_pref_rate']*100:.0f}%)" if s["both_approved"] else "n/a"
    return f"approve rate by prompt: {', '.join(parts) or 'n/a'}; {COMPARE_VERSION} preferred when both shown: {pref} (both shown {s['both']})"
