#!/bin/bash
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
export CHAIN_SERVE_RES=$T/serve CHAIN_ST=$T/state CHAIN_LOGD=$T/logs CHAIN_RES=$T/results CHAIN_LOG=$T/chain.log CHAIN_FAIL=$T/FAILURES.md CHAIN_SOURCE_ONLY=1
mkdir -p "$CHAIN_ST" "$CHAIN_LOGD" "$CHAIN_RES" "$CHAIN_SERVE_RES"

. "$HERE/../pc_up_chain.sh"
CALLS=$T/calls; : > "$CALLS"
TRAIN_FAILS=2; COLD_RC=0
health_state() { echo HEALTHY; }
push_lab_if_green() { echo "push_lab" >> "$CALLS"; }
pc_up() { return 0; }
wifi6() { return 0; }
nap() { :; }
sleep() { :; }
nohup() { "$@"; }
osascript() { :; }
scp() { local last="${*: -1}"; case "$*" in *state.json*) echo '{"period":"p0","done":{"decide":{"decision":"reject","ledger_id":"L1"},"judge":{"failing":["quality"],"quality":{"verdict":"not proven"}},"train":{"id":"lora-x","rows":300,"steps_done":38}}}' > "$last";; esac; return 0; }
ssh() { case "$*" in *nvidia-smi*) echo "0, 2000, 24564";; *"echo ok"*) echo ok;; *) echo "ssh $*" >> "$CALLS";; esac; return 0; }
curl() { case "$*" in */health*) echo '{"status":"ok"}';; *) echo '{}';; esac; }
DL_STARTED=0
pcps() { case "$1" in *DONE.txt*) [ -f "$T/dl_started" ] && echo True || echo False;; *ConvertFrom-Json*) echo /root/coach/adapters/p0/sft/adapter;; *) :;; esac; }
dl_start() { touch "$T/dl_started"; echo 99999 > "$ST/dl.pid"; date +%s > "$ST/dl.started"; log "download started (stub)"; }
bash() { case "$*" in *lab.sh*|*push_to_pc.sh*) echo "bash $*" >> "$CALLS"; return 0;; *) command bash "$@";; esac; }
python3() { case "$1" in *latency.py) echo "latency" >> "$CALLS"; echo '{}' >> "$RES/latency.jsonl"; return 0;; *parity.py) echo "parity $2" >> "$CALLS"; [ "$2" = decide ] && { echo "MODE=lora"; echo "WHY=stub"; }; return 0;; *) command python3 "$@";; esac; }
pc_wsl() {
  local name=$1; shift; echo "wsl $name $*" >> "$CALLS"; : > "$LOGD/$name.last"
  case "$*" in
    *inv.sh*) printf 'FT_VENV=yes\nTF_QWEN35=yes\nSMALL_BASE=none\nSCORERS_CACHED=no\n' > "$LOGD/$name.last"; return 0;;
    *prep_base.sh*) echo "BASE_DIR=/root/coach/base/qwen3.5-4b" > "$LOGD/$name.last"; return 0;;
    *convert.sh*) printf 'LORA_RC=0\nBASEF16_RC=0\nMERGE_RC=0\nMERGED_RC=0\n' > "$LOGD/$name.last"; return 0;;
    *fetch_converter.sh*) return 0;;
    *stages.sh*) case "$*" in
        *inputs,regate,teacher,datasets*) return $COLD_RC;;
        *choose_arm,train*) if [ $TRAIN_FAILS -gt 0 ]; then TRAIN_FAILS=$((TRAIN_FAILS - 1)); echo "STAGE_ERROR RuntimeError: unsloth" > "$LOGD/$name.last"; return 5; fi; return 0;;
        *) return 0;; esac;;
  esac; return 0; }
fail=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; fail=1; fi; }

( chain ); rc=$?
ok "chain rc 0" "[ $rc = 0 ]"
for s in push inventory download coldstart wait_download prep_base train convert parity serve gate report servelab chain; do ok "marker $s" "[ -f $ST/$s.done ]"; done
ok "train 3rd attempt without Unsloth" "grep -q 'wsl train env COACH_NO_UNSLOTH=1 bash' $CALLS"
ok "train first attempts with Unsloth" "[ \$(grep -c 'wsl train bash' $CALLS) = 2 ]"
ok "two FAILURES rows for train" "[ \$(grep -c 'chain / train' $CHAIN_FAIL) = 2 ]"
ok "order coldstart < train < convert < gate < report" "python3 -c \"
import sys; L=open('$CALLS').read().split(chr(10)); i=lambda s: next(n for n,l in enumerate(L) if s in l)
sys.exit(0 if i('wsl coldstart')<i('wsl train')<i('wsl convert')<i('parity gen')<i('wsl gate')<i('wsl report') else 1)\""
ok "servelab ran once (download done before it)" "[ \$(grep -c 'lab.sh preflight' $CALLS) -eq 1 ]"
ok "serve mode lora" "[ \$(cat $ST/serve_mode) = lora ]"
ok "first-gate.md written" "grep -q 'Decision: reject' $RES/first-gate.md"
ok "gate waited for nothing (wifi6 stub true)" "! grep -q 'not on Wi-Fi 6' $LOG"

rm -rf "$ST"/* "$CALLS"; : > "$CALLS"; COLD_RC=6
( chain ); rc=$?
ok "early stop halts" "[ -f $ST/HALTED ] && [ $rc != 0 ]"
ok "no train after halt" "! grep -q 'wsl train' $CALLS"
cp "$CALLS" /tmp/chain_calls.txt; exit $fail
