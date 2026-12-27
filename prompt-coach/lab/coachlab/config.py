from __future__ import annotations

import os
import tomllib
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
DEFAULT = LAB / "config.toml"


def load(path: str | os.PathLike | None = None) -> dict:
    p = Path(path or os.environ.get("COACH_CONFIG") or DEFAULT)
    with open(p, "rb") as f:
        cfg = tomllib.load(f)
    cfg["_path"] = str(p)
    ov = os.environ.get("COACH_OVERLAY")
    for o in (ov.split(":") if ov else []):
        with open(o, "rb") as f:
            merge(cfg, tomllib.load(f))
    cfg["_overlay"] = ov or ""
    for env, key in (("COACH_DATA_DIR", "data_dir"), ("COACH_STATE_DIR", "state_dir"), ("COACH_EVENTS_DIR", "events_dir")):
        if os.environ.get(env):
            cfg["paths"][key] = os.environ[env]
    if os.environ.get("COACH_BASE_MODEL"):
        cfg["train"]["base_model"] = os.environ["COACH_BASE_MODEL"]
    apply_emb_floor(cfg)
    return cfg


def apply_emb_floor(cfg: dict) -> None:
    try:
        import json
        f = P(cfg["paths"]["state_dir"]) / "emb_floor.json"
        if f.exists():
            r = json.loads(f.read_text())
            if r.get("ready") and isinstance(r.get("emb_min"), (int, float)):
                cfg["_emb_min_config_toml"] = cfg["gate"]["emb_min"]
                cfg["gate"]["emb_min"] = float(r["emb_min"])
    except (OSError, ValueError, KeyError):
        pass


def merge(base: dict, over: dict) -> dict:
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            merge(base[k], v)
        else:
            base[k] = v
    return base


def P(s: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(s)))
