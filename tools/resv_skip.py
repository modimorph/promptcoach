#!/usr/bin/env python3
import datetime, json, pathlib, sys
R = pathlib.Path.home() / "cluster/reservations/prompt-coach.json"
S = pathlib.Path.home() / "cluster/prompt-coach/lab/skip-dates.txt"
today = datetime.date.today().isoformat()
skips = S.read_text().split() if S.exists() else []
d = json.loads(R.read_text())
if sys.argv[1:] == ["apply"] and today in skips and "windows_orig" not in d:
    d["windows_orig"] = d["windows"]; d["windows"] = ""; d["skip_dates"] = skips
    d["note"] = f"{today} skipped (GPU reserved tonight); restored by tools/resv_skip.py restore"
elif sys.argv[1:] == ["restore"] and "windows_orig" in d and today not in skips:
    d["windows"] = d.pop("windows_orig"); d.pop("skip_dates", None); d.pop("note", None)
else:
    print("no change", d["windows"]); sys.exit(0)
R.write_text(json.dumps(d, indent=1)); print("now", repr(d["windows"]))
