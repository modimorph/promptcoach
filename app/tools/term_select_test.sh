#!/bin/bash
set -u
APP="$(cd "$(dirname "$0")/.." && pwd)"
DEMO="$APP/.build/debug/coachdemo"
S=pcsel
CLAUDE="${CLAUDE_BIN:-$HOME/.local/bin/claude}"
SAVED="$(pbpaste 2>/dev/null)"
fail=0
T() { tmux send-keys -t $S "$@"; }
rep() { local k=$1 n=$2 i; for ((i=0;i<n;i++)); do T "$k"; done; }
mouse() { local s hex; for s in "$@"; do hex=$(printf '\033[%s' "$s" | xxd -p | sed 's/../& /g'); tmux send-keys -t $S -H $hex; sleep 0.08; done; }
input() { tmux capture-pane -p -t $S | python3 -c '
import sys
L = sys.stdin.read().split("\n"); i = max(k for k, l in enumerate(L) if l.startswith("\u276f")); out = []
for l in L[i:]:
    if l.startswith("\u2500"): break
    out.append(l[2:] if l.startswith("\u276f") else l[2:] if l.startswith("  ") else l)
print("\n".join(out).rstrip())'; }   # Claude Code draws "❯" + NO-BREAK SPACE before the input
row() { echo $(( $(tmux display -p -t $S '#{cursor_y}') + 1 )); }
clear_input() { T End; T C-u; sleep 0.2; T End; T C-u; sleep 0.4; }
check() { if [ "$2" = "$3" ]; then echo "PASS $1"; else echo "FAIL $1 (want ${#3} chars, got ${#2} chars)"; fail=1; fi; }
plan_ok() { case "$1" in NOPLAN*|"") echo "FAIL no plan"; fail=1; return 1;; esac; return 0; }
cleanup() { tmux kill-session -t $S 2>/dev/null; printf '%s' "$SAVED" | pbcopy; }
trap cleanup EXIT

tmux kill-session -t $S 2>/dev/null
tmux new-session -d -s $S -x 120 -y 40 -c "$HOME" "env -u PR_TOKEN_TRACKING_EMAIL $CLAUDE --model haiku"
for _ in $(seq 40); do sleep 0.5; tmux capture-pane -p -t $S | grep -q "trust this folder\|^❯" && break; done
if tmux capture-pane -p -t $S | grep -q "trust this folder"; then
    sleep 1; T Down
    for _ in $(seq 10); do sleep 0.3; tmux capture-pane -p -t $S | grep -q "❯ Yes" && break; done
    tmux capture-pane -p -t $S | grep -q "❯ Yes" || { echo "FAIL trust dialog: Yes not selected"; exit 1; }
    T Enter
fi
for _ in $(seq 40); do sleep 0.5; tmux capture-pane -p -t $S | grep -q '^❯' && break; done
sleep 2
echo "claude: $(tmux capture-pane -p -t $S -S -60 | grep -o "Claude Code v[0-9.]*" | head -1)  mouse_any=$(tmux display -p -t $S '#{mouse_any_flag}') sgr=$(tmux display -p -t $S '#{mouse_sgr_flag}')"

TEXT="Can we also have the tool redo wording the text I chose"
T -l "$TEXT"; sleep 1.2
R=$(row); printf 'pcsel-sentinel' | pbcopy
mouse "<0;7;${R}M" "<32;20;${R}M" "<32;40;${R}M" "<0;40;${R}m"; sleep 0.8
SEL=$(pbpaste)
check "copy-on-select gave the selected text" "$SEL" "we also have the tool redo wording"
PLAN=$("$DEMO" --term-plan "$TEXT" "$SEL" "could the tool also fix this part")
plan_ok "$PLAN" || exit 1
IFS=' ' read -r L RT B <<< "${PLAN%%|*}"; NEW="${PLAN#*|}"
rep Left "$L"; rep Right "$RT"; rep BSpace "$B"; sleep 0.3
tmux set-buffer -b pcsel-rw "$NEW"; tmux paste-buffer -p -b pcsel-rw -t $S; sleep 0.8
check "only the selection replaced (plan $L/$RT/$B)" "$(input)" "Can could the tool also fix this part the text I chose"

clear_input
TEXT2="please read [link] and fix the layout bug now"
T -l "$TEXT2"; sleep 0.6; rep Left 25; sleep 0.4
R=$(row); printf 'pcsel-sentinel' | pbcopy
mouse "<0;10;${R}M" "<32;30;${R}M" "<32;39;${R}M" "<0;39;${R}m"; sleep 0.8
SEL2=$(pbpaste)
check "copy-on-select with a bracket span" "$SEL2" "read [link] and fix the layout"
VAR=$("$DEMO" --term-plan "$TEXT2" "$SEL2" "check [link] and repair the layout")
plan_ok "$VAR" || exit 1
IFS=' ' read -r L RT B <<< "${VAR%%|*}"; NEW="${VAR#*|}"
CUR=$(( ${#TEXT2} - 25 )); END=$(( ${#TEXT2} - L ))
if [ "$CUR" -ge "$END" ]; then L=$((CUR-END)); RT=0; else L=0; RT=$((END-CUR)); fi
rep Left "$L"; rep Right "$RT"; rep BSpace "$B"; sleep 0.3
tmux set-buffer -b pcsel-rw "$NEW"; tmux paste-buffer -p -b pcsel-rw -t $S; sleep 0.8
check "bracket selection replaced, caret walked Right $RT" "$(input)" "please check [link] and repair the layout bug now"

P2B=$("$DEMO" --term-plan "please read [Image #24] and fix the layout bug now" "read [Image #24] and fix the layout" "x"); rc=$?
check "selection across [Image #24] gives no plan (copy-only)" "$P2B:$rc" "NOPLAN:3"

clear_input; T -l "short prompt here"; sleep 0.4; printf 'pcsel-sentinel' | pbcopy
mouse "<0;12;2M" "<32;24;2M" "<0;30;2m"; sleep 0.8
OUT=$(pbpaste)
P3=$("$DEMO" --term-plan "short prompt here" "$OUT" "x"); rc=$?
check "output selection (${#OUT} chars) gives no plan" "$P3:$rc" "NOPLAN:3"
check "input untouched after the output drag" "$(input)" "short prompt here"

clear_input; T -l "abcdef"; sleep 0.3; T S-Left S-Left; sleep 0.3; T -l "X"; sleep 0.4
check "Shift+Left does not select (typing inserts)" "$(input)" "abcdXef"
clear_input
[ $fail = 0 ] && echo "TERM SELECT PASS" || echo "TERM SELECT FAIL"
exit $fail
