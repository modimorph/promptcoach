#!/bin/bash
set -u
APP="$(cd "$(dirname "$0")/.." && pwd)"
DEMO="$APP/.build/debug/coachdemo"
S=pcselw
CLAUDE="${CLAUDE_BIN:-$HOME/.local/bin/claude}"
W=$(mktemp -d /tmp/pcselw.XXXXXX); chmod 700 "$W"; ED="$W/ed"; mkdir -m 700 "$ED"
SAVED="$(pbpaste 2>/dev/null)"
fail=0
T() { tmux send-keys -t $S "$@"; }
nl() { T -l '\'; T Enter; }
mouse() { local s hex; for s in "$@"; do hex=$(printf '\033[%s' "$s" | xxd -p | sed 's/../& /g'); tmux send-keys -t $S -H $hex; sleep 0.08; done; }
row() { echo $(( $(tmux display -p -t $S '#{cursor_y}') + 1 )); }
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
cleanup() { tmux kill-session -t $S 2>/dev/null; rm -rf "$W"; printf '%s' "$SAVED" | pbcopy; }
trap cleanup EXIT
[ -x "$DEMO" ] || { echo "FAIL build first: swift build (needs $DEMO)"; exit 1; }

printf '#!/bin/bash\nprintf "stub" > %s/stub-ran\n' "$W" > "$W/stub.sh"; chmod +x "$W/stub.sh"
echo "{\"env\":{\"EDITOR\":\"$APP/tools/pc-editor\"}}" > "$W/settings.json"
tmux kill-session -t $S 2>/dev/null
tmux new-session -d -s $S -x 140 -y 45 -c "$W" "env -u EDITOR -u VISUAL -u PR_TOKEN_TRACKING_EMAIL PATH=/usr/bin:/bin:/usr/sbin:/sbin PROMPTCOACH_EDITOR_DIR=$ED PROMPTCOACH_REAL_EDITOR=$W/stub.sh $CLAUDE --model haiku --settings $W/settings.json"
for _ in $(seq 40); do sleep 0.5; tmux capture-pane -p -t $S | grep -q "trust this folder\|^❯" && break; done
if tmux capture-pane -p -t $S | grep -q "trust this folder"; then echo "FAIL trust dialog in $W (expected none for /tmp)"; exit 1; fi
sleep 1.5
echo "claude: $(tmux capture-pane -p -t $S -S -60 | grep -o "Claude Code v[0-9.]*" | head -1)"

L1="Can we also have the tool redo wording the text I chose with mouse"
L2="and keep the rest of my prompt as it is"
T -l "$L1"; nl; T -l "$L2"; sleep 1.0
R2=$(row); R1=$((R2 - 1))
mouse "<0;10;${R1}M" "<0;10;${R1}m"; sleep 0.4
printf 'pcselw-sentinel' | pbcopy
mouse "<0;7;${R1}M" "<32;20;${R1}M" "<32;40;${R1}M" "<0;40;${R1}m"; sleep 0.8
SEL=$(pbpaste)
check "copy-on-select gave the selected text" "$SEL" "we also have the tool redo wording"
SHOWN="$(input)"
R=$(call read "$ED"); check "read returns the whole input ($R)" "$(cat "$ED/out.txt")" "$L1
$L2"
cp "$ED/out.txt" "$W/whole.txt"; printf '%s' "$SEL" > "$W/sel.txt"; printf '%s' "could the tool also fix this part" > "$W/rw.txt"
"$DEMO" --sel-whole "$W/whole.txt" "$W/sel.txt" "$W/rw.txt" > "$W/new.txt"; rc=$?
check "selection located once in the whole input" "$rc" "0"
WANT="Can could the tool also fix this part the text I chose with mouse
$L2"
check "new whole text = only the selection replaced" "$(cat "$W/new.txt")" "$WANT"
sleep 0.4; check "input unchanged after the read" "$(input)" "$SHOWN"
R=$(call write "$ED" "$W/whole.txt" "$W/new.txt"); check "CAS write result" "$R" "written"
sleep 0.6
R=$(call read "$ED"); check "input now holds it, byte for byte" "$(cat "$ED/out.txt")" "$WANT"

printf '%s' "$WANT" > "$W/whole2.txt"; printf '%s' "keep the rest of my prompt and nothing" > "$W/sel2.txt"
"$DEMO" --sel-whole "$W/whole2.txt" "$W/sel2.txt" "$W/rw.txt" > "$W/new2.txt"; rc=$?
check "text not in the input: NOTFOUND" "$(cat "$W/new2.txt") $rc" "NOTFOUND 3"
printf 'the the box' > "$W/whole3.txt"; printf 'the' > "$W/sel3.txt"
"$DEMO" --sel-whole "$W/whole3.txt" "$W/sel3.txt" "$W/rw.txt" > "$W/new3.txt"; rc=$?
check "text found twice: NOTFOUND (never guess)" "$(cat "$W/new3.txt") $rc" "NOTFOUND 3"

T -l " Z"; sleep 0.4
R=$(call write "$ED" "$W/whole.txt" "$W/new.txt"); check "stale selection write refused" "${R%% *}" "changed"
ls "$ED" | grep -v "^out.txt$" | grep -q . && { echo "FAIL request dir not empty: $(ls "$ED")"; fail=1; } || echo "PASS no request or result files left"

[ $fail = 0 ] && echo "TERM SELECT WHOLE PASS" || echo "TERM SELECT WHOLE FAIL"
exit $fail
