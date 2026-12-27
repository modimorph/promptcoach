from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "rw"

from rw import common as C  # noqa: E402

CHAMP_OUT = "gate_outputs_champ.jsonl"
SUBDIR = "ab"
VOTE = {"y": 1.0, "x": 0.0, "same": 0.5}


def _labels():
    C.add_paths()
    from coachlab import labels as L
    return L


def build(steps: C.Steps, items: list[dict], n: int = 30, seed: int = 7) -> Path | None:
    from rw import judge as J
    chall = J.load_outputs(steps.dir / J.OUTPUTS, items)
    champ = J.load_outputs(steps.dir / CHAMP_OUT, items)
    golden = [{"gid": it["id"], "kind": "rewrite", "input": it["src"], "champ_out": champ[it["id"]], "chall_out": chall[it["id"]]}
              for it in items if it["id"] in chall and it["id"] in champ]
    L = _labels()
    pairs = L.period_pairs(golden, n, seed)
    if not pairs:
        return None
    return L.build_sheet(pairs, steps.dir / SUBDIR, f"rw{steps.date}", seed)


def import_labels(export: Path, steps: C.Steps) -> dict:
    return _labels().import_export(Path(export), steps.dir / SUBDIR)


def load_ab(steps_dir: Path) -> dict | None:
    p = Path(steps_dir) / SUBDIR / "labels.jsonl"
    if not p.exists():
        return None
    human = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        try:
            h = json.loads(ln).get("human")
        except ValueError:
            continue
        if h in VOTE:
            human.append(VOTE[h])
    return {"human": human, "judge_all": None, "judge_lab": None} if human else None


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); i = sub.add_parser("import"); i.add_argument("export")
    for s in (b, i):
        s.add_argument("--date", required=True); s.add_argument("--state-dir", default=str(C.ROOT / "state"))
    a = ap.parse_args(argv)
    steps = C.Steps(Path(a.state_dir), a.date)
    if a.cmd == "build":
        from eval import baseline as B
        print(build(steps, B.load_json(C.EVAL / "sets" / "rw_gate.json")["items"]))
    else:
        print(json.dumps(import_labels(Path(a.export), steps)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
