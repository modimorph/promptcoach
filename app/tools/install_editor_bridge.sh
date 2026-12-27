#!/bin/bash
set -euo pipefail
APP="$(cd "$(dirname "$0")/.." && pwd)"
BASE="${PROMPTCOACH_CONFIG_DIR:-$HOME/.config/prompt-coach}"
BIN="$BASE/bin"; HELPER="$BIN/pc-editor"
ED="$BASE/editor"
SETTINGS="${CLAUDE_SETTINGS:-$HOME/.claude/settings.json}"
MODE="${1:-install}"

mkdir -p "$BIN"; mkdir -p "$ED"; chmod 700 "$ED"
install -m 755 "$APP/tools/pc-editor" "$HELPER"
BAK="$SETTINGS.bak-promptcoach-editor-$(date +%Y%m%d-%H%M%S)"
cp -p "$SETTINGS" "$BAK"
python3 - "$SETTINGS" "$HELPER" "$MODE" <<'PY'
import json, os, re, sys, tempfile
path, helper, mode = sys.argv[1:4]
raw = open(path, encoding="utf-8").read()
old = json.loads(raw)
env = old.get("env", {})
want = dict(old); want["env"] = dict(env)
if mode == "--uninstall":
    if env.get("EDITOR") != helper:
        print("settings: EDITOR is not the helper, nothing to undo"); sys.exit(0)
    real = env.get("PROMPTCOACH_REAL_EDITOR")
    del want["env"]["EDITOR"]; want["env"].pop("PROMPTCOACH_REAL_EDITOR", None)
    if real: want["env"]["EDITOR"] = real
    new = json.dumps(want, indent=2, ensure_ascii=False) + "\n"
else:
    if env.get("EDITOR") == helper:
        print("settings: EDITOR already set to the helper"); sys.exit(0)
    want["env"]["EDITOR"] = helper
    if env.get("EDITOR"):
        want["env"]["PROMPTCOACH_REAL_EDITOR"] = env["EDITOR"]
        new = json.dumps(want, indent=2, ensure_ascii=False) + "\n"
    else:
        m = re.search(r'("env"\s*:\s*\{)(\s*)', raw)
        if m:   # one new line, same indent as the next key
            ind = m.group(2) if m.group(2).startswith("\n") else "\n    "
            sep = "," if env else ""
            new = raw[:m.end(1)] + ind + json.dumps("EDITOR") + ": " + json.dumps(helper) + sep + raw[m.end(1):]
        else:
            new = json.dumps(want, indent=2, ensure_ascii=False) + "\n"
if json.loads(new) != want:
    sys.exit("settings: the edit would change more than env.EDITOR; nothing written")
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".settings.promptcoach.")
with os.fdopen(fd, "w", encoding="utf-8") as f: f.write(new)
os.chmod(tmp, os.stat(path).st_mode & 0o777)
os.replace(tmp, path)
print("settings: " + ("EDITOR removed" if mode == "--uninstall" else "EDITOR -> " + helper))
PY
if [ "$MODE" = "--uninstall" ]; then rm -f "$ED/installed"; echo "bridge off (backup: $BAK)"; exit 0; fi
[ -f "$ED/installed" ] || touch "$ED/installed"
echo "helper: $HELPER"
echo "backup: $BAK"
echo "marker: $ED/installed ($(stat -f %Sm "$ED/installed"))"
echo "Claude Code sessions started from now on use the bridge. Running ones keep the key buffer."
