from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

from . import config as C

BASE = {"id": "base", "adapter": None, "base_model": None, "period": None, "promoted_at": None, "history": []}


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


class Ledger:
    def __init__(self, state_dir):
        self.dir = Path(state_dir)
        self.champ_path = self.dir / "champion.json"
        self.path = self.dir / "promote-ledger.jsonl"

    def champion(self) -> dict:
        return json.loads(self.champ_path.read_text()) if self.champ_path.exists() else dict(BASE)

    def set_champion(self, new: dict):
        old = self.champion()
        hist = old.pop("history", [])
        if old.get("id") == new.get("id"):
            new = {**new, "promoted_at": old.get("promoted_at") or _now(), "history": hist}
        else:
            new = {**new, "promoted_at": _now(), "history": ([old] + hist)[:20]}
        _atomic_write(self.champ_path, json.dumps(new, indent=1))
        return new

    def rollback(self) -> dict:
        cur = self.champion()
        if not cur.get("history"):
            raise RuntimeError("no earlier champion to roll back to")
        prev, rest = cur["history"][0], cur["history"][1:]
        prev = {**prev, "history": rest, "rolled_back_from": cur["id"]}
        _atomic_write(self.champ_path, json.dumps(prev, indent=1))
        self.append({"type": "rollback", "from": cur["id"], "to": prev["id"]})
        return prev

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(l) for l in self.path.read_text().splitlines() if l.strip()]

    def append(self, e: dict) -> dict:
        e = {"ts": _now(), **e}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a") as f:
            f.write(json.dumps(e) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return e

    def record(self, period: str, arm: str, challenger: dict, decision: str, gates: dict, failing: list[str],
               addresses: list[str] | None = None, note: str = "") -> dict:
        champ = self.champion()
        eid = f"{period}-{arm}-{challenger['id'][-6:]}"
        e = self.append({"type": "decision", "id": eid, "period": period, "arm": arm, "challenger": challenger["id"],
                         "champion": champ["id"], "decision": decision, "failing": failing, "gates": gates,
                         "addresses": addresses or [], "note": note})
        if decision == "promote":
            self.set_champion(challenger)
            if addresses:
                self.close(addresses, f"addressed by promoted {eid}")
        return e

    def close(self, ids: list[str], why: str):
        return self.append({"type": "close", "closes": list(ids), "why": why})

    def reopen(self, ids: list[str], why: str):
        return self.append({"type": "reopen", "opens": list(ids), "why": why})

    def void(self, ids: list[str], why: str):
        return self.append({"type": "void", "voids": list(ids), "why": why})

    def _live(self, es: list[dict]) -> list[bool]:
        live, later = [True] * len(es), set()
        for i in range(len(es) - 1, -1, -1):
            e = es[i]
            if e.get("type") == "void":
                later |= set(e["voids"])
            elif e.get("type") == "decision" and e.get("id") in later:
                live[i] = False
        return live

    def open_reminders(self) -> list[dict]:
        closed = set()
        es = self.entries()
        live = self._live(es)
        for e in es:
            if e.get("type") == "close":
                closed |= set(e["closes"])
            elif e.get("type") == "reopen":
                closed -= set(e["opens"])
        return [e for e, ok in zip(es, live) if ok and e.get("type") == "decision" and e["decision"] in ("reject", "error")
                and e["id"] not in closed]

    def decided(self, period: str) -> dict | None:
        es = self.entries()
        for e, ok in reversed(list(zip(es, self._live(es)))):
            if ok and e.get("type") == "decision" and e["period"] == period:
                return e
        return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["show", "open", "close", "void", "rollback"])
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--why", default="closed by hand")
    ap.add_argument("--config")
    a = ap.parse_args(argv)
    L = Ledger(C.P(C.load(a.config)["paths"]["state_dir"]))
    if a.cmd == "show":
        print(json.dumps({"champion": L.champion(), "entries": len(L.entries()), "open": [e["id"] for e in L.open_reminders()]}, indent=1))
    elif a.cmd == "open":
        for e in L.open_reminders():
            print(e["id"], e["decision"], ",".join(e["failing"]))
    elif a.cmd == "close":
        L.close(a.ids, a.why)
    elif a.cmd == "void":
        print(json.dumps(L.void(a.ids, a.why)))
    else:
        print(json.dumps(L.rollback()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
