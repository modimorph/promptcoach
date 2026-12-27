#!/bin/bash
set -u
APP="$(cd "$(dirname "$0")/.." && pwd)"
DEMO="$APP/.build/debug/coachdemo"
S=pcguard
CLAUDE="${CLAUDE_BIN:-$HOME/.local/bin/claude}"
W=$(mktemp -d /tmp/pcguard.XXXXXX); chmod 700 "$W"; ED="$W/ed"; mkdir -m 700 "$ED"
fail=0
T() { tmux send-keys -t $S "$@"; }
input() { tmux capture-pane -p -t $S | python3 -c '
import sys
L = sys.stdin.read().split("\n"); i = max(k for k, l in enumerate(L) if l.startswith("❯")); out = []
for l in L[i:]:
    if l.startswith("─"): break
    out.append(l[2:])
print("\n".join(out).rstrip())'; }
check() { if [ "$2" = "$3" ]; then echo "PASS $1"; else echo "FAIL $1"; echo "  want: $(printf %q "$3")"; echo "  got:  $(printf %q "$2")"; fail=1; fi; }
call() { "$DEMO" --editor-call "$@" > "$W/call.out" & local p=$!; for _ in $(seq 50); do grep -q ARMED "$W/call.out" 2>/dev/null && break; sleep 0.05; done
         T C-g; wait $p; tail -1 "$W/call.out"; }
cleanup() { tmux kill-session -t $S 2>/dev/null; rm -rf "$W"; }
trap cleanup EXIT

printf '#!/bin/bash\ncp "${@: -1}" %s/raw.txt\n' "$W" > "$W/stub.sh"; chmod +x "$W/stub.sh"
echo "{\"env\":{\"EDITOR\":\"$APP/tools/pc-editor\"}}" > "$W/settings.json"
tmux kill-session -t $S 2>/dev/null
tmux new-session -d -s $S -x 140 -y 45 -c "$W" "env -u EDITOR -u VISUAL -u PR_TOKEN_TRACKING_EMAIL PATH=/usr/bin:/bin:/usr/sbin:/sbin PROMPTCOACH_EDITOR_DIR=$ED PROMPTCOACH_REAL_EDITOR=$W/stub.sh $CLAUDE --model haiku --settings $W/settings.json"
for _ in $(seq 40); do sleep 0.5; tmux capture-pane -p -t $S | grep -q "trust this folder\|^❯" && break; done
if tmux capture-pane -p -t $S | grep -q "trust this folder"; then echo "FAIL trust dialog in $W"; exit 1; fi
sleep 1.5
echo "claude: $(tmux capture-pane -p -t $S -S -60 | grep -o "Claude Code v[0-9.]*" | head -1)"

T -l "List 60 numbered facts about rivers, one short sentence per line, plain text. No tools."; sleep 0.3; T Enter
sleep 3; for _ in $(seq 150); do sleep 1; c="$(tmux capture-pane -p -t $S)"; echo "$c" | grep -q "^⏺" && ! echo "$c" | grep -qi "esc to interrupt" && break; done; sleep 2
tmux capture-pane -p -t $S | grep -q "^⏺" && echo "PASS session has a last response" || { echo "FAIL no response"; fail=1; }

LINE="So when I am done with both what comes next"
T -l "$LINE"; sleep 0.6
SHOWN="$(input)"
T C-g; for _ in $(seq 50); do [ -s "$W/raw.txt" ] && break; sleep 0.1; done; sleep 1.0
grep -q "Claude's last response (for reference" "$W/raw.txt" 2>/dev/null && echo "PASS raw editor file carries the reference header (the 12:26 leak source): $(grep -c "^#" "$W/raw.txt") # lines, $(wc -c < "$W/raw.txt") bytes" \
    || { echo "FAIL no header in raw file: $(head -c 200 "$W/raw.txt" 2>/dev/null)"; fail=1; }
check "input unchanged after own Ctrl+G" "$(input)" "$SHOWN"

R=$(call read "$ED"); check "bridge read result ($R)" "$(cat "$ED/out.txt")" "$LINE"
sleep 0.5; check "input unchanged after the read" "$(input)" "$SHOWN"

tmux capture-pane -p -t $S -S -200 > "$W/screen.txt"
R=$("$DEMO" --guard "$W/raw.txt" 16); check "guard rejects the raw editor file" "${R%% *}" "REJECT"
echo "  raw: $R ($(wc -c < "$W/raw.txt") bytes)"
R=$("$DEMO" --guard "$W/screen.txt"); check "guard rejects the pane screen" "${R%% *}" "REJECT"
echo "  screen: $R"
printf '%s' "$LINE" > "$W/line.txt"
R=$("$DEMO" --guard "$W/line.txt" ${#LINE}); check "guard passes the typed line" "$R" "PASS"

printf '%s' "$LINE" > "$W/expect.txt"; NEW="When I am done with both, what comes next?"; printf '%s' "$NEW" > "$W/new.txt"
R=$(call write "$ED" "$W/expect.txt" "$W/new.txt"); check "write result" "$R" "written"
sleep 0.6; check "input holds the rewrite only" "$(input)" "$NEW"
ls "$ED" | grep -v "^out.txt$" | grep -q . && { echo "FAIL request dir not empty: $(ls "$ED")"; fail=1; } || echo "PASS no request or result files left"

[ $fail = 0 ] && echo "SCREEN GUARD PASS" || echo "SCREEN GUARD FAIL"
exit $fail
