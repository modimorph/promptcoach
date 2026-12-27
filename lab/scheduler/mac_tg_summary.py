#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import statistics
import subprocess
import sys
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
ROOT = LAB.parent
sys.path.insert(0, str(LAB))
from coachlab import week  # noqa: E402

NA = "n/a"
LABELLED = ("approve", "deny", "edit")


def _jsonl(p: Path) -> list[dict]:
    out = []
    try:
        for line in p.read_text().splitlines():
            try:
                if line.strip():
                    out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def live_decisions(entries: list[dict]) -> list[dict]:
    later, keep = set(), []
    for e in reversed(entries):
        if e.get("type") == "void":
            later |= set(e.get("voids", []))
        elif e.get("type") == "decision" and e.get("id") not in later:
            keep.append(e)
    return keep[::-1]


def _f(v, nd=2):
    return f"{v:.{nd}f}" if isinstance(v, (int, float)) and not isinstance(v, bool) else NA


def night_line(root: Path, today: dt.date, sched):
    nd = today - dt.timedelta(days=1)
    n = week.night(sched, nd)
    sched_txt = f"scheduled {n['arm']} ({n.get('id', '?')})" if n else "no schedule entry"
    decs = [e for e in live_decisions(_jsonl(root / "state" / "promote-ledger.jsonl"))
            if week.period_date(str(e.get("period", ""))) == nd]
    if not decs:
        why = "no ledger entry"
        for line in reversed(_read_lines(root / "logs" / "skipped-nights.log")):
            if line.startswith(today.isoformat()):
                why = "PC off at report time"
                break
        return [f"Last night ({nd}): no run, {why}; {sched_txt}"], None
    d = decs[-1]
    trained = d.get("arm", NA)
    fb = " (fallback)" if n and trained != n["arm"] else ""
    head = f"Last night ({nd}): {d.get('period', NA)}, {sched_txt}, trained {trained}{fb}"
    return [head], d


def _read_lines(p: Path) -> list[str]:
    try:
        return p.read_text().splitlines()
    except OSError:
        return []


def gate_lines(root: Path, d: dict | None) -> list[str]:
    champ = NA
    try:
        champ = json.loads((root / "state" / "champion.json").read_text()).get("id", NA)
    except (OSError, ValueError):
        if d:
            champ = d.get("champion", NA)
    if not d:
        return [f"Gate: {NA}; champion {champ}"]
    g = d.get("gates", {}) or {}
    fail = ",".join(d.get("failing") or []) or "none"
    mg, ki, ln = g.get("meaning_guard", {}), g.get("keep_items", {}), g.get("length", {})
    q, ab, ap = g.get("quality", {}), g.get("human_ab", {}), g.get("approval", {})
    return [
        f"Gate: {d.get('decision', NA)} (failing: {fail}); champion {champ}",
        f"meaning-guard fail {_f(mg.get('value'), 3)} vs champ {_f(mg.get('champion'), 3)}; "
        f"keep_items {_f(ki.get('value'))} vs {_f(ki.get('champion'))}; length x{_f(ln.get('value'))}",
        f"quality {str(q.get('status', NA) if q else NA)[:40]} (src {q.get('source', NA) if q else NA}); "
        f"human_ab n={ab.get('n', NA) if ab else NA}; approval n={ap.get('n', NA) if ap else NA}",
    ]


def load_events(root: Path) -> list[dict]:
    files = [root / "data" / "events.jsonl", *sorted((root / "data" / "events").glob("events-*.jsonl"))]
    by_id: dict = {}
    for i, f in enumerate(files):
        for j, e in enumerate(_jsonl(f)):
            by_id[e.get("id", f"{i}-{j}")] = e
    return list(by_id.values())


def event_lines(root: Path, today: dt.date) -> list[str]:
    y = (today - dt.timedelta(days=1)).isoformat()
    ev = [e for e in load_events(root) if str(e.get("ts", ""))[:10] == y]
    if not (root / "data" / "events.jsonl").exists() and not ev:
        return [f"Events {y}: {NA}", f"Approve rate: {NA}", f"Median latency: {NA}"]
    cnt: dict[str, int] = {}
    for e in ev:
        cnt[e.get("decision", "?")] = cnt.get(e.get("decision", "?"), 0) + 1
    counts = ", ".join(f"{k} {v}" for k, v in sorted(cnt.items())) or "none"
    den = sum(cnt.get(k, 0) for k in LABELLED)
    rate = f"{100 * cnt.get('approve', 0) / den:.0f}% (n={den})" if den else f"{NA} (n=0)"
    lat = [e["latency_ms"] for e in ev if e.get("decision") in (*LABELLED, "timeout")
           and isinstance(e.get("latency_ms"), (int, float)) and e["latency_ms"] > 0]
    med = f"{statistics.median(lat):.0f} ms (n={len(lat)})" if lat else f"{NA} (n=0)"
    try:
        from coachlab import prompts as PR
        pl = PR.line(ev)
    except Exception:
        pl = f"approve rate by prompt: {NA}"
    return [f"Events {y}: {len(ev)} ({counts})", f"Approve rate: {rate}", pl, f"Median latency: {med}"]


def open_sheets(root: Path) -> str:
    d = root / "data" / "labels"
    if not d.exists():
        return NA
    return str(sum(1 for s in d.glob("*/sheet.html") if not (s.parent / "labels.jsonl").exists()))


def day_lab_line(root: Path, today: dt.date) -> str:
    y = today - dt.timedelta(days=1)
    for day in (today, y):
        p = root / "serve" / "results" / "day" / day.isoformat() / "summary.json"
        if p.exists():
            try:
                s = json.loads(p.read_text())
            except (OSError, ValueError):
                return f"Day lab {day}: summary unreadable"
            bits = [f"{k}={v}" for k, v in s.items()
                    if isinstance(v, (int, float, str)) and not isinstance(v, bool) and len(str(v)) <= 30][:5]
            return f"Day lab {day}: " + (", ".join(bits) or "summary present")
    return "Day lab: no day lab"


ASR_STALE_H = 36
DASH = "-"


def _v(x, fmt="{}"):
    return DASH if x is None else fmt.format(x)


def _pct(x, nd=0):
    return DASH if not isinstance(x, (int, float)) or isinstance(x, bool) else f"{100 * x:.{nd}f}%"


def _g(d, k):
    v = d.get(k) if isinstance(d, dict) else None
    return v if isinstance(v, dict) else {}


def asr_lines(root: Path, now: dt.datetime | None = None) -> list[str]:
    now = now or dt.datetime.now().astimezone()
    p = root / "asr" / "reports" / "latest.json"
    try:
        r = json.loads(p.read_text())
        if not isinstance(r, dict):
            raise ValueError
        try:
            ts = dt.datetime.fromisoformat(str(r["generated_at"]))
            if ts.tzinfo is None:
                ts = ts.astimezone()
        except (KeyError, ValueError):
            ts = dt.datetime.fromtimestamp(p.stat().st_mtime).astimezone()
    except (OSError, ValueError):
        return ["ASR: no report"]
    if now - ts > dt.timedelta(hours=ASR_STALE_H):
        return ["ASR: no report"]
    dc, lk, gd, sp, vo = (_g(r, k) for k in ("dictations", "link", "gold", "splitter", "vocab"))
    lg, wr, pu = _g(r, "last_gate"), _g(r, "wer"), _g(r, "purge")
    mins = dc.get("minutes")
    head = f"ASR {_v(r.get('date'))} ({_v(r.get('status'))}): dictations {_v(dc.get('n'))} ({_v(None if mins is None else f'{mins:.1f}')} min)"
    head += f"; link {_pct(lk.get('rate'))} (event {_v(lk.get('event'))}, orphan {_v(lk.get('orphan'))}, no audio {_v(lk.get('missing_audio'))})"
    out = [head]
    if r.get("status") != "ok" and r.get("note"):
        out.append("ASR note: " + str(r["note"])[:100])
    prec = sp.get("precision")
    out.append(f"Spans: accepted {_v(sp.get('cumulative_accepted'))}/{_v(sp.get('trigger_n'))} cumulative (+{_v(sp.get('accepted'))} new, "
               f"{_v(sp.get('candidates'))} candidates, labels {_v(sp.get('labels'))}, precision {_pct(prec)}); "
               f"gold verified {_v(gd.get('verified'))}, to verify {_v(gd.get('to_verify'))}")
    out.append(f"Vocab {_v(vo.get('size'))} (+{_v(vo.get('added'))}/-{_v(vo.get('removed'))})")
    fail = ",".join(str(x) for x in (lg.get("failing") or [])) or "none"
    out.append(f"ASR champion {_v(r.get('champion'))}; last gate {_v(lg.get('date'))} {_v(lg.get('decision'))} (failing: {fail})")
    out.append(f"WER personal {_pct(wr.get('personal'), 1)} (n={_v(wr.get('n_personal'))}), general {_pct(wr.get('general'), 1)}")
    out.append(f"Purge mac {_v(pu.get('mac'))}, pc {_v(pu.get('pc'))}")
    return out


def build_message(root: Path, today: dt.date, sched="auto", test=False, now: dt.datetime | None = None) -> str:
    if sched == "auto":
        try:
            sched = week.load()
        except Exception:
            sched = None
    lines = [f"Prompt Coach {today}" + (" [test]" if test else "")]
    for fn in (lambda: _night_block(root, today, sched), lambda: event_lines(root, today),
               lambda: [f"Open label sheets: {open_sheets(root)}"], lambda: [day_lab_line(root, today)],
               lambda: asr_lines(root, now)):
        try:
            lines += fn()
        except Exception as ex:
            lines.append(f"section error: {type(ex).__name__}")
    msg = "\n".join(lines)
    return ("[test] " + msg) if test else msg


def _night_block(root, today, sched):
    head, d = night_line(root, today, sched)
    return head + (gate_lines(root, d) if d else [f"Gate: {NA}; champion {gate_lines(root, None)[0].split('champion ')[-1]}"])


def secret(name: str) -> str:
    try:
        r = subprocess.run(["security", "find-generic-password", "-s", name, "-w"],
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _q(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def build_curl(token: str, chat_id: str, text: str) -> tuple[list[str], str]:
    cfg = (f'url = "{_q("https://api.telegram.org/bot" + token + "/sendMessage")}"\n'
           f'form-string = "{_q("chat_id=" + chat_id)}"\n'
           f'form-string = "{_q("text=" + text)}"\n')
    return ["curl", "-sS", "--max-time", "30", "-K", "-"], cfg


def log(root: Path, today: dt.date, msg: str):
    d = root / "logs"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / f"tg-summary-{today}.log", "a") as f:
        f.write(f"{dt.datetime.now().astimezone().isoformat(timespec='seconds')} {msg}\n")


def send(root: Path, today: dt.date, text: str) -> bool:
    token, chat = secret("telegram-bot-token"), secret("telegram-bot-userid")
    if not token or not chat:
        log(root, today, "send failed: keychain item missing")
        return False
    argv, cfg = build_curl(token, chat, text)
    try:
        r = subprocess.run(argv, input=cfg, capture_output=True, text=True, timeout=45)
        ok = json.loads(r.stdout).get("ok") is True
        log(root, today, f"telegram ok={str(ok).lower()} rc={r.returncode}")
        return ok
    except Exception as ex:
        log(root, today, f"send failed: {type(ex).__name__}")
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    today = dt.date.fromisoformat(a.date) if a.date else dt.date.today()
    msg = build_message(ROOT, today, test=a.test)
    if a.dry_run:
        print(msg)
        return 0
    ok = send(ROOT, today, msg)
    print(f"telegram ok={str(ok).lower()}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
