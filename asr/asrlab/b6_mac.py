import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import asrclient, export_mlx as X, parity as P, store

ASR = Path(__file__).resolve().parents[1]


def run(d: Path, keep: bool = False) -> dict:
    rep = {"started": time.strftime("%F %T %z")}
    names = json.loads((ASR / "runs/b6/names.json").read_text())
    mac_base = ASR / "runs/b6/sketch-mac-base.json"
    sb = json.loads(mac_base.read_text()) if mac_base.exists() else P.sketch_mlx(X.base_dir(), names)
    rep["p2_base"] = P.compare(sb, json.loads((d / "sketch-hf-base.json").read_text()))
    out = ASR / "models/b6-canary"
    try:
        rep["merge"] = X.merge(d / "adapter", out, 1.0)
        rep["p1_pass"] = rep["merge"]["unmapped"] == 0
        sm = P.sketch_mlx(out, names)
        rep["p2_merged"] = P.compare(sm, P.sketch_mlx_plus_adapter(X.base_dir(), d / "adapter", names))
        rep["p2_merged_vs_pc"] = P.compare(sm, json.loads((d / "sketch-hf-adapter.json").read_text()), tol=0.015)
        man = d / "eval-opus/manifest.jsonl"
        tmp = d / "mac-adapter.json"
        r = subprocess.run([sys.executable, "-m", "asrlab.mac_transcribe", str(out), str(man), str(tmp)], cwd=ASR,
                           capture_output=True, text=True, timeout=3600)
        rep["mac_transcribe"] = (r.stdout + r.stderr)[-300:]
        mac = json.loads(tmp.read_text())
        base = {}
        for row in store.read_jsonl(man):
            base[row["key"]] = asrclient.transcribe(man.parent / row["audio"], language="English")["text"]
        pc = json.loads((d / "pc-adapter-opus.json").read_text())
        rep["functional"] = P.functional(pc, mac, base, canary=True)
    finally:
        if not keep and out.exists():
            shutil.rmtree(out)
            rep["merged_copy"] = "deleted"
    f = rep.get("functional", {})
    rep["pass"] = bool(rep["p2_base"]["pass"] and rep.get("p1_pass") and rep.get("p2_merged", {}).get("pass")
                       and f.get("p4_pass") and f.get("p5_pass") and f.get("canary_pass"))
    store.write_json(d / "b6-report.json", rep)
    return rep


def main(argv=None):
    argv = argv or sys.argv[1:]
    rep = run(Path(argv[0]), keep="--keep" in argv)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("merge",)}, indent=1, default=str)[:3000])
    return 0 if rep["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
