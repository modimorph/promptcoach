#!/bin/bash
set -u
APP="$(cd "$(dirname "$0")/.." && pwd)"
DEMO="$APP/.build/debug/coachdemo"
S=pcedit
CLAUDE="${CLAUDE_BIN:-$HOME/.local/bin/claude}"
W=$(mktemp -d /tmp/pcedit.XXXXXX); chmod 700 "$W"; ED="$W/ed"; mkdir -m 700 "$ED"
fail=0
T() { tmux send-keys -t $S "$@"; }
nl() { T -l '\'; T Enter; }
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

printf '#!/bin/bash\nprintf "stub" > %s/stub-ran\n' "$W" > "$W/stub.sh"; chmod +x "$W/stub.sh"
echo "{\"env\":{\"EDITOR\":\"$APP/tools/pc-editor\"}}" > "$W/settings.json"
tmux kill-session -t $S 2>/dev/null
tmux new-session -d -s $S -x 140 -y 45 -c "$W" "env -u EDITOR -u VISUAL -u PR_TOKEN_TRACKING_EMAIL PATH=/usr/bin:/bin:/usr/sbin:/sbin PROMPTCOACH_EDITOR_DIR=$ED PROMPTCOACH_REAL_EDITOR=$W/stub.sh $CLAUDE --model haiku --settings $W/settings.json"
for _ in $(seq 40); do sleep 0.5; tmux capture-pane -p -t $S | grep -q "trust this folder\|^❯" && break; done
if tmux capture-pane -p -t $S | grep -q "trust this folder"; then echo "FAIL trust dialog in $W (expected none for /tmp)"; exit 1; fi
sleep 1.5
echo "claude: $(tmux capture-pane -p -t $S -S -60 | grep -o "Claude Code v[0-9.]*" | head -1)"

python3 -c "open('$W/paste.txt','w').write('\n'.join('pasted log line %d' % i for i in range(5)))"
T -l "Let's do this:"; nl; T -l "* We should list the steps."; nl
tmux load-buffer -b pce "$W/paste.txt"; tmux paste-buffer -p -b pce -t $S; sleep 0.4
nl; T -l "* see [Image #3] for the idea. Keep the chart at a lower resolution."; nl
T -l "* So for each step we will plan which image to use"; sleep 0.5
for _ in 1 2 3 4 5 6; do T Left; done; sleep 0.3
SHOWN="$(input)"
WANT="Let's do this:
* We should list the steps.
$(cat "$W/paste.txt")
* see [Image
* So for each step we will plan which image to use"
R=$(call read "$ED"); check "read returns the whole input ($R)" "$(cat "$ED/out.txt")" "$WANT"
sleep 0.5; check "input unchanged after the read" "$(input)" "$SHOWN"
T -l "Q"; sleep 0.4
check "caret kept its place (Q lands 6 left of the end)" "$(input | tail -1)" "* So for each step we will plan which image Qto use"
T BSpace; sleep 0.3

printf '%s' "$WANT" > "$W/expect.txt"
NEW="Let's do this:
* Plan the shots first.
$(cat "$W/paste.txt")
* Use [Image
* For each video, plan which image to use."
printf '%s' "$NEW" > "$W/new.txt"
R=$(call write "$ED" "$W/expect.txt" "$W/new.txt"); check "write result" "$R" "written"
sleep 0.6
R=$(call read "$ED"); check "input now holds the rewrite, byte for byte" "$(cat "$ED/out.txt")" "$NEW"
if input | grep -q "\[Pasted text #1"; then echo "PASS verbatim paste collapsed again"; else echo "INFO paste shown inline: $(input | head -3 | tr '\n' '|')"; fi

T -l " extra"; sleep 0.4
R=$(call write "$ED" "$W/new.txt" "$W/expect.txt"); check "stale write refused" "${R%% *}" "changed"
check "current text returned" "$(cat "$ED/out.txt")" "$NEW extra"
sleep 0.4; check "input kept the typing" "$(input | tail -1)" "* For each video, plan which image to use. extra"

rm -f "$W/stub-ran"; T C-g; sleep 1.2
check "own Ctrl+G opens the real editor" "$(cat "$W/stub-ran" 2>/dev/null)" "stub"
ls "$ED" | grep -v "^out.txt$" | grep -q . && { echo "FAIL request dir not empty: $(ls "$ED")"; fail=1; } || echo "PASS no request or result files left"

[ $fail = 0 ] && echo "TERM EDITOR PASS" || echo "TERM EDITOR FAIL"
exit $fail
