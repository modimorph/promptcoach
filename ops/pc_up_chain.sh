#!/bin/bash
set -u
usage() {
  cat <<'USAGE'
pc_up_chain.sh: when the PC is back, run the prompt-coach chain unattended up to the first eval-gate result.
Every finished step writes ops/state/<step>.done and a rerun skips it; the whole chain is retried up to 4 times.
  ops/pc_up_chain.sh start    run detached (nohup + caffeinate), pid in ops/state/chain.pid, log ops/chain.log
  ops/pc_up_chain.sh status   alive or not, finished steps, last log lines
  ops/pc_up_chain.sh stop     stop the chain and its SSH sessions
  ops/pc_up_chain.sh run      run in the foreground (what start runs)
  ops/pc_up_chain.sh dry      local checks only; touches nothing on the PC
USAGE
}
OPS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$OPS")"
SMALL=${CHAIN_SMALL:-0}
if [ "$SMALL" = 1 ]; then SFX=-small; else SFX=; fi
ST="${CHAIN_ST:-$OPS/state$SFX}"; LOGD="${CHAIN_LOGD:-$OPS/logs$SFX}"; RES="${CHAIN_RES:-$OPS/results$SFX}"; SRES="${CHAIN_SERVE_RES:-$ROOT/serve/results}"
mkdir -p "$ST" "$LOGD" "$RES"
LOG="${CHAIN_LOG:-$OPS/chain$SFX.log}"
FAIL="${CHAIN_FAIL:-$HOME/control-room/research/prompt-coach/FAILURES.md}"
HEALTH="$HOME/.claude/skills/cluster-engineer/scripts/health.py"
PCIP=100.100.0.10
URL="http://$PCIP:8083"
WROOT='C:\cluster\prompt-coach'
LROOT=/mnt/c/cluster/prompt-coach
WMOD='C:\models\prompt-coach'
LMOD=/mnt/c/models/prompt-coach
HF4B_L=$LMOD/qwen3.5-4b/hf
Q4_W="$WMOD"'\qwen3.5-4b\gguf\Qwen3.5-4B-Q4_K_M.gguf'
F16_W="$WMOD"'\qwen3.5-4b\gguf\Qwen3.5-4B-F16.gguf'
BNAME=qwen3.5-4b; F16_L=$LMOD/qwen3.5-4b/gguf/Qwen3.5-4B-F16.gguf
if [ "$SMALL" = 1 ]; then
  BNAME=qwen3-0.6b
  HF4B_L=${CHAIN_SMALL_BASE:-/home/user/.cache/huggingface/hub/models--Qwen--Qwen3-0.6B/snapshots/c1899de289a04d12100db370d81485cdf75e47ca}
  Q4_W="$WMOD"'\qwen3-0.6b\gguf\Qwen3-0.6B-Q4_K_M.gguf'; F16_W="$WMOD"'\qwen3-0.6b\gguf\Qwen3-0.6B-F16.gguf'
  F16_L=$LMOD/qwen3-0.6b/gguf/Qwen3-0.6B-F16.gguf
fi
DEADLINE_H=${CHAIN_DEADLINE_H:-72}
SMOKE_AFTER_MIN=${SMOKE_AFTER_MIN:-90}
SSHO="-o ConnectTimeout=15 -o ServerAliveInterval=30 -o ServerAliveCountMax=10 -o BatchMode=yes"

log() { echo "$(date '+%F %T') $*" >> "$LOG"; }
fail_row() {
  echo "| $(date '+%F %H:%M %z') | chain / $1 | $2 | $3 | $4 | open |" >> "$FAIL"; log "FAIL $1: $2 ($3)"; }
halt() { echo "$(date '+%F %T') $*" > "$ST/HALTED"; log "HALT: $*"; exit 1; }
done_p() { [ -f "$ST/$1.done" ]; }
mark() { date '+%F %T' > "$ST/$1.done"; log "step $1 done"; }
deadline() { cat "$ST/deadline" 2>/dev/null || echo 0; }
past_deadline() { [ "$(date +%s)" -ge "$(deadline)" ]; }
TMO=/opt/homebrew/bin/timeout
HB_LAST=$(date +%s)
nap() { sleep "$1"; local n; n=$(date +%s); [ $((n - HB_LAST)) -ge 600 ] && { HB_LAST=$n; log "heartbeat: alive, waiting (pid $$)"; }; return 0; }

psq() { local s=${1//\'/\'\'}; printf "'%s'" "$s"; }     # one PowerShell single-quoted argument
pcps() {
  local enc; enc=$(printf '%s' "$1" | iconv -f UTF-8 -t UTF-16LE | base64 | tr -d '\n')

  ssh $SSHO pc "powershell -NoProfile -ExecutionPolicy Bypass -EncodedCommand $enc"; }
pc_wsl() {
  local name=$1; shift; local cmd="& 'C:\\Program Files\\WSL\\wsl.exe' -d Ubuntu-24.04 --" a
  for a in "$@"; do cmd="$cmd $(psq "$a")"; done
  echo "== $(date '+%F %T') $*" >> "$LOGD/$name.log"
  pcps "$cmd; 'CHAIN_RC=' + \$LASTEXITCODE; exit \$LASTEXITCODE" > "$LOGD/$name.last" 2>&1; local rc=$?
  tr -d '\r' < "$LOGD/$name.last" > "$LOGD/$name.last.t"; mv "$LOGD/$name.last.t" "$LOGD/$name.last"
  if [ $rc != 255 ]; then local m; m=$(grep -E '^CHAIN_RC=[0-9]+$' "$LOGD/$name.last" | tail -1 | cut -d= -f2); [ -n "$m" ] && rc=$m; fi
  cat "$LOGD/$name.last" >> "$LOGD/$name.log"; echo "== rc=$rc" >> "$LOGD/$name.log"
  return $rc; }
pc_up() { $TMO 60 ssh $SSHO -o ConnectTimeout=8 pc "echo ok" 2>/dev/null | tr -d '\r' | grep -q ok; }
wifi6() { $TMO 60 bash -c "$(declare -f pcps); SSHO='$SSHO'; pcps \"\$1\"" _ "& C:\\cluster\\prompt-coach\\ops\\pc\\wifi6.ps1" 2>/dev/null | tr -d '\r' | grep -q '^WIFI6 '; }
wifi6_default() { $TMO 60 bash -c "$(declare -f pcps); SSHO='$SSHO'; pcps \"\$1\"" _ "& C:\\cluster\\prompt-coach\\ops\\pc\\wifi6.ps1" 2>/dev/null | tr -d '\r' | grep -qx 'DEFAULT_HOME yes'; }

health_state() { $TMO 60 python3.13 "$HEALTH" 2>/dev/null | grep -m1 -E '^pc +(HEALTHY|DEGRADED|DOWN)' | awk '{print $2}'; }
wait_health() {
  local s deg=0 n=0
  while :; do
    past_deadline && halt "PC not HEALTHY within ${DEADLINE_H} h"
    s=$(health_state)
    if [ "$s" = HEALTHY ]; then [ $n -gt 0 ] && log "PC HEALTHY after $n polls"; return 0; fi
    if [ "$s" = DEGRADED ] && pc_up; then deg=$((deg + 1)); [ $deg -ge 3 ] && { log "PC DEGRADED 3 polls, ssh ok: going on"; return 0; }
    else deg=0; fi
    n=$((n + 1)); [ $((n % 15)) -eq 1 ] && log "waiting for the PC: health=${s:-unknown} (poll every 2 min)"
    nap 120
  done; }
ensure_pc() { pc_up && return 0; log "PC unreachable: back to the health wait"; wait_health; }

gpu_gate() {
  local need=${1:-6000} r q util used total i ok n=0
  while :; do
    past_deadline && halt "GPU never free before the deadline"
    ok=1
    r=$(python3.13 -c "import sys; sys.path.insert(0, '$HOME/cluster/harness'); import gpuguard; print(len([x for x in gpuguard.active_reservations() if str(x.get('owner','')).lower() != 'prompt-coach']))" 2>/dev/null || echo 0)
    [ "${r:-0}" != 0 ] && { ok=0; why="reservation window"; }
    for port in 8188 8189; do
      q=$(curl -s --max-time 4 "http://$PCIP:$port/queue" || true)
      if [ -n "$q" ] && python3 -c "import json,sys; j=json.loads(sys.argv[1]); sys.exit(0 if (j.get('queue_running') or j.get('queue_pending')) else 1)" "$q" 2>/dev/null; then ok=0; why="ComfyUI :$port busy"; fi
    done
    if [ $ok = 1 ]; then
      for i in 1 2 3; do
        read -r util used total <<<"$($TMO 60 ssh $SSHO pc 'nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits' 2>/dev/null | tr -d '\r' | tr ',' ' ')"
        [ -z "${util:-}" ] && { ok=0; why="nvidia-smi unreadable"; break; }
        [ "$util" -gt 10 ] && { ok=0; why="GPU util $util %"; break; }
        sleep 5
      done
      [ $ok = 1 ] && [ $((total - used)) -lt "$need" ] && { ok=0; why="only $((total - used)) MiB free, need $need"; }
    fi
    [ $ok = 1 ] && { log "GPU gate ok (need $need MiB)"; return 0; }
    n=$((n + 1)); [ $((n % 10)) -eq 1 ] && log "GPU gate waiting: $why"
    nap 120
  done; }

period() {
  [ -s "$ST/period" ] || { (cd "$ROOT/lab" && ../.venv/bin/python -m coachlab.nightly period) | sed "s/\$/$( [ "$SMALL" = 1 ] && echo -q06)/" > "$ST/period"; }
  cat "$ST/period"; }
run_stages() {
  local name=$1; shift; local rc att=0 env=""
  while :; do
    ensure_pc
    if [ "$name" = train ] && [ $att -ge 2 ]; then env="env COACH_NO_UNSLOTH=1"; log "train: attempt $((att + 1)) without Unsloth (transformers + PEFT path)"; fi

    pc_wsl "$name" $env bash "$LROOT/ops/pc/stages.sh" "$@"; rc=$?
    case $rc in
      0) return 0 ;;
      3) log "$name: period locked by another run; retry in 5 min"; nap 300 ;;
      4) log "$name: stopped by the guard or deadline ($(grep -m1 RESULT "$LOGD/$name.last" | cut -c1-200)); retry in 10 min"; nap 600 ;;
      6) fail_row "$name" "lab stage ended the period early: $(grep -m1 -E 'EARLY_STOP|RESULT' "$LOGD/$name.last" | cut -c1-200)" "see ops/logs/$name.log" "needs a human (data or base model)"; return 6 ;;
      7) fail_row "$name" "no ~/ft venv or lab folder in WSL" "inventory" "set up ~/ft (needs the user's approval)"; return 7 ;;
      255) log "$name: SSH dropped (rc 255); resuming after the health wait"; nap 60 ;;
      *) att=$((att + 1))
         fail_row "$name" "stage error rc=$rc, attempt $att: $(grep -m1 -E 'STAGE_ERROR|Error' "$LOGD/$name.last" | cut -c1-200)" "see ops/logs/$name.log" "next attempt resumes at the failed stage"
         [ $att -ge 3 ] && return 5; nap 120 ;;
    esac
  done; }

s_push() {
  ensure_pc
  bash "$ROOT/lab/scheduler/push_to_pc.sh" >> "$LOGD/push.log" 2>&1 || { fail_row push "push_to_pc.sh failed" "see ops/logs/push.log" "retry"; return 1; }
  tar -C "$ROOT" --exclude '__pycache__' -czf /tmp/coach-ops.tgz ops/pc || return 1
  scp -q /tmp/coach-ops.tgz pc:C:/cluster/prompt-coach/coach-ops.tgz && ssh $SSHO pc "tar -xzf C:\\cluster\\prompt-coach\\coach-ops.tgz -C C:\\cluster\\prompt-coach" || return 1
  pcps "New-Item -ItemType Directory -Force -Path '$WROOT\\serve','$WROOT\\ops\\state','C:\\cluster\\logs' | Out-Null" >/dev/null
  scp -q "$ROOT/serve/pc/coach-serve.ps1" "$ROOT/serve/pc/coach-stop.ps1" "$ROOT/serve/pc/coach-restart.ps1" pc:C:/cluster/prompt-coach/serve/ || return 1
  scp -q "$ROOT/download/pc-coach-dl.ps1" pc:C:/cluster/pc-coach-dl.ps1 || return 1
  COPYFILE_DISABLE=1 tar -C "$ROOT" --exclude '._*' --exclude '__pycache__' -czf /tmp/coach-serve.tgz serve/pc serve/configs serve/make_dummy_lora.py serve/results/demo/rows4b.json || return 1
  scp -q /tmp/coach-serve.tgz pc:C:/cluster/prompt-coach/coach-serve.tgz && ssh $SSHO pc "tar -xzf C:\\cluster\\prompt-coach\\coach-serve.tgz -C C:\\cluster\\prompt-coach" || return 1
  scp -q "$ROOT/serve/pc/make-loras.ps1" "$ROOT/serve/make_dummy_lora.py" pc:C:/cluster/prompt-coach/serve/ || return 1
  log "pushed lab, data, ops/pc, serve scripts, day lab, download script"; }

s_inventory() {
  ensure_pc
  pc_wsl inventory bash "$LROOT/ops/pc/inv.sh"; local rc=$?
  pcps "& $WROOT\\ops\\pc\\winfacts.ps1" 2>&1 | tr -d '\r' >> "$LOGD/inventory.last"
  grep -E '^[A-Z_0-9]+=' "$LOGD/inventory.last" > "$RES/inventory.txt"
  grep -q '^FT_VENV=yes' "$RES/inventory.txt" || fail_row inventory "WSL ~/ft venv missing" "inv.sh" "training cannot run until ~/ft exists"
  grep -q '^TF_QWEN35=yes' "$RES/inventory.txt" || fail_row inventory "transformers in ~/ft does not know qwen3_5" "old transformers" "upgrade needs the user's approval (code install); train will fail"
  log "inventory rc=$rc: $(tr '\n' ' ' < "$RES/inventory.txt" | cut -c1-600)"
  [ $rc = 0 ] || [ $rc = 1 ]; }
inv() { grep -m1 "^$1=" "$RES/inventory.txt" 2>/dev/null | cut -d= -f2- | cut -d' ' -f1; }

dl_done() { $TMO 60 bash -c "$(declare -f pcps); SSHO='$SSHO'; pcps \"\$1\"" _ "Test-Path '$WMOD\\qwen3.5-4b\\DONE.txt'" 2>/dev/null | tr -d '\r' | grep -q True; }
hf_done() {
  $TMO 60 bash -c "$(declare -f pcps); SSHO='$SSHO'; pcps \"\$1\"" _ "Select-String -Path C:\\cluster\\logs\\pc-coach-dl.log -Pattern 'ok vocab.json' -Quiet" 2>/dev/null | tr -d '\r' | grep -q True; }
dl_alive() { local p; p=$(cat "$ST/dl.pid" 2>/dev/null); [ -n "$p" ] && kill -0 "$p" 2>/dev/null; }
dl_start() {
  if ! wifi6; then log "download: PC default route is not Wi-Fi 6; not starting (retry later)"; return 1; fi
  nohup ssh $SSHO pc "powershell -NoProfile -ExecutionPolicy Bypass -File C:\\cluster\\pc-coach-dl.ps1" >> "$LOGD/download.log" 2>&1 &
  echo $! > "$ST/dl.pid"; date +%s > "$ST/dl.started"
  echo $(( $(cat "$ST/dl.restarts" 2>/dev/null || echo 0) + 1 )) > "$ST/dl.restarts"
  log "download started (held SSH pid $(cat "$ST/dl.pid"); PC log C:\\cluster\\logs\\pc-coach-dl.log)"; }
dl_state() {
  if dl_done; then echo "done"; elif dl_alive; then echo "running"; else echo "failed"; fi; }
s_download() { dl_done && { log "download already DONE on the PC"; return 0; }; dl_start || true; return 0; }

s_coldstart() { run_stages coldstart --period "$(period)" --stages inputs,regate,teacher,datasets; }

gguf_ok() { $TMO 60 bash -c "$(declare -f pcps); SSHO='$SSHO'; pcps \"\$1\"" _ "Select-String -Path C:\\cluster\\logs\\pc-coach-dl.log -Pattern 'ok Qwen3.5-4B-Q4_K_M.gguf' -Quiet" 2>/dev/null | tr -d '\r' | grep -q True; }
s_servelab() {
  [ -f "$SRES/lab.done" ] && return 0
  local t=0 w=0
  if [ "${1:-}" = early ] && ! gguf_ok; then log "servelab: GGUF not on the PC yet; moved after the gate (HF base downloads first)"; return 1; fi
  until gguf_ok; do
    w=$((w + 1)); [ $w -ge 45 ] && { log "servelab: Qwen3.5-4B GGUF not on the PC after 90 min; lab runs on the fallback model"; break; }
    [ $((w % 10)) -eq 1 ] && log "servelab: waiting for the Qwen3.5-4B GGUF (download)"
    nap 120; ensure_pc
  done
  until bash "$ROOT/serve/lab.sh" preflight >> "$LOGD/servelab.log" 2>&1; do
    t=$((t + 1)); [ $t -ge 20 ] && { fail_row servelab "preflight or GPU gate refused 20 times" "see serve/results/lab.log" "rerun serve/lab.sh later"; return 1; }
    nap 180; ensure_pc
  done
  echo "measured $(date '+%F %H:%M') by ops chain" > "$SRES/pc-status.txt"
  bash "$ROOT/serve/lab.sh" all >> "$LOGD/servelab.log" 2>&1
  bash "$ROOT/serve/lab.sh" bench >> "$LOGD/servelab.log" 2>&1
  for m in bf16 fp8 ngram; do bash "$ROOT/serve/lab.sh" sglang $m >> "$LOGD/servelab.log" 2>&1; done
  bash "$ROOT/serve/lab.sh" compare >> "$LOGD/servelab.log" 2>&1
  date '+%F %T' > "$SRES/lab.done"; }

s_servelab_early() { s_servelab early; }

s_smoke() {
  local sb; sb=$(inv SMALL_BASE)
  [ -n "$sb" ] && [ "$sb" != none ] || { log "smoke: no small HF base on the PC; skipped"; return 0; }
  pc_wsl smoke bash "$LROOT/ops/pc/smoke_prep.sh"
  run_stages smoke smoke --period smoke-001 --stages inputs,regate,teacher,datasets,choose_arm,train,eval_gen,judge,decide,report --base "$sb"
  local rc=$?; [ $rc = 0 ] || fail_row smoke "smoke run on $sb ended rc=$rc" "see ops/logs/smoke.log" "advisory only; the real run goes on"
  return 0; }

s_wait_download() {
  local s t0 now
  t0=$(cat "$ST/dl.started" 2>/dev/null || date +%s)
  while :; do
    past_deadline && halt "download not DONE within ${DEADLINE_H} h"
    ensure_pc
    s=$(dl_state)
    case $s in
      done) log "download DONE"; return 0 ;;
      running) if hf_done; then log "HF base complete (GGUF still downloading): train may start"; return 0; fi ;;
      failed) local n; n=$(cat "$ST/dl.restarts" 2>/dev/null || echo 0)
              tail -3 "$LOGD/download.log" | tr -d '\r' | while read -r l; do log "download log: $l"; done
              if [ "$n" -ge 8 ]; then fail_row download "download failed $n times" "see ops/logs/download.log and C:\\cluster\\logs\\pc-coach-dl.log" "check Wi-Fi 6 and HF"; halt "download failed $n times"; fi
              dl_start || true ;;
    esac
    now=$(date +%s)
    if ! done_p smoke && [ $((now - t0)) -ge $((SMOKE_AFTER_MIN * 60)) ]; then
      log "download not done after $SMOKE_AFTER_MIN min: smoke train on a small base while waiting"; s_smoke; mark smoke; fi
    nap 120
  done; }

s_prep_base() {
  pc_wsl prep_base bash "$LROOT/ops/pc/prep_base.sh" "$HF4B_L" "$BNAME" || { fail_row prep_base "copy of the HF base to WSL failed" "see ops/logs/prep_base.log" "retry"; return 1; }
  grep -m1 '^BASE_DIR=' "$LOGD/prep_base.last" | cut -d= -f2- > "$ST/base_dir"; [ -s "$ST/base_dir" ]; }
base_dir() { cat "$ST/base_dir"; }

push_lab_if_green() {
  if (cd "$ROOT/lab" && /opt/homebrew/bin/timeout 900 ../.venv/bin/python -m pytest -q -p no:cacheprovider >/dev/null 2>&1); then
    bash "$ROOT/lab/scheduler/push_to_pc.sh" >> "$LOGD/push.log" 2>&1 && log "re-pushed lab (Mac tests green)"
  else log "lab tests red on the Mac: keeping the PC's earlier lab copy"; fi; }
s_train() { push_lab_if_green; run_stages train --period "$(period)" --stages choose_arm,train --base "$(base_dir)"; }

s_convert() {
  local P; P=$(period)
  if wifi6_default; then pc_wsl convert bash "$LROOT/ops/pc/fetch_converter.sh" || fail_row convert "llama.cpp converter fetch failed" "see ops/logs/convert.log" "SGLang fallback"
  else log "convert: default route is not Wi-Fi 6: using the converter staged on the PC (ops/pc/stage_bound.ps1)"; fi
  pc_wsl convert bash "$LROOT/ops/pc/convert.sh" "$LROOT/state/runs/$P/state.json" "$(base_dir)" "$LMOD/challenger/$P" "$F16_L"
  [ $? = 255 ] && { log "convert: SSH dropped; the step reruns"; return 1; }
  grep -E '^(LORA_RC|BASEF16_RC|MERGE_RC|MERGED_RC)=' "$LOGD/convert.last" > "$ST/convert.env"
  for k in LORA_RC BASEF16_RC MERGE_RC MERGED_RC; do grep -q "^$k=" "$ST/convert.env" || echo "$k=9" >> "$ST/convert.env"; done

  . "$ST/convert.env"
  [ "$LORA_RC" = 0 ] || fail_row convert "convert_lora_to_gguf.py rc=$LORA_RC on the Qwen3.5 adapter" "see C:\\models\\prompt-coach\\challenger\\$P\\lora.log" "merged fallback"
  [ "$MERGED_RC" = 0 ] || fail_row convert "merged GGUF rc=$MERGED_RC (merge rc=$MERGE_RC)" "see ops/logs/convert.log" "LoRA GGUF or SGLang"
  if [ "$SMALL" = 1 ] && [ "$BASEF16_RC" = 0 ]; then
    pcps "if (-not (Test-Path '$Q4_W')) { & C:\\cluster\\llama.cpp\\llama-quantize.exe '$F16_W' '$Q4_W' Q4_K_M }; Test-Path '$Q4_W'" 2>>"$LOGD/convert.log" | tr -d '\r' | grep -q True \
      || fail_row convert "llama-quantize of the small base failed" "see ops/logs-small/convert.log" "lora serve mode will fail; merged used"
  fi
  if [ "$MERGED_RC" = 0 ]; then
    ssh $SSHO pc "C:\\cluster\\llama.cpp\\llama-quantize.exe $WMOD\\challenger\\$P\\merged-f16.gguf $WMOD\\challenger\\$P\\merged-Q4_K_M.gguf Q4_K_M" >> "$LOGD/convert.log" 2>&1 \
      && echo "QUANT_RC=0" >> "$ST/convert.env" || { echo "QUANT_RC=1" >> "$ST/convert.env"; fail_row convert "llama-quantize of the merged model failed" "see ops/logs/convert.log" "serve merged f16"; }
  fi
  log "convert: $(tr '\n' ' ' < "$ST/convert.env")"; }

start_server() {
  local name=$1 f="$ST/arm-$1.txt" t=0
  printf '%s\r\n%s\r\n' "$2" "$3" > "$f"
  scp -q "$f" "pc:C:/cluster/prompt-coach/serve/arm-$name.txt" || return 1
  nohup ssh $SSHO pc "powershell -NoProfile -ExecutionPolicy Bypass -File $WROOT\\serve\\coach-serve.ps1 -ArmFile $WROOT\\serve\\arm-$name.txt" > "$LOGD/server-$name.log" 2>&1 &
  echo $! > "$ST/server.pid"
  while [ $t -lt 300 ]; do
    curl -s --max-time 3 "$URL/health" | grep -q '"ok"' && { log "server $name up after ${t}s"; return 0; }
    kill -0 "$(cat "$ST/server.pid")" 2>/dev/null || { log "server $name exited early"; break; }
    sleep 5; t=$((t + 5))
  done
  pcps "Get-Content C:\\cluster\\logs\\coach-serve.log -Tail 20" 2>&1 | tr -d '\r' > "$LOGD/server-$name.fail"
  stop_server; return 1; }
stop_server() {
  ssh $SSHO pc "powershell -NoProfile -ExecutionPolicy Bypass -File $WROOT\\serve\\coach-stop.ps1" >> "$LOG" 2>&1
  [ -f "$ST/server.pid" ] && kill "$(cat "$ST/server.pid")" 2>/dev/null; rm -f "$ST/server.pid"; sleep 3; }

s_parity() {
  local P D; P=$(period); D="$RES/parity-$P"; mkdir -p "$D"; rm -f "$D/base.json" "$D/lora.json" "$D/merged.json"

  . "$ST/convert.env"
  local C="$WMOD\\challenger\\$P"
  if [ "${BASEF16_RC:-9}" = 0 ]; then
    gpu_gate 12000
    if start_server base "$F16_W" ""; then python3 "$OPS/parity.py" gen --url "$URL" --label base --dir "$D" >> "$LOG" 2>&1; stop_server; fi
    if [ "$LORA_RC" = 0 ]; then gpu_gate 12000
      if start_server lora "$F16_W" "--lora $C\\lora-f16.gguf"; then python3 "$OPS/parity.py" gen --url "$URL" --label lora --dir "$D" >> "$LOG" 2>&1; stop_server
      else fail_row parity "llama-server refused base + LoRA GGUF" "see ops/logs/server-lora.fail" "merged fallback"; fi
    fi
  fi
  if [ "$MERGED_RC" = 0 ]; then gpu_gate 12000
    if start_server merged "$C\\merged-f16.gguf" ""; then python3 "$OPS/parity.py" gen --url "$URL" --label merged --dir "$D" >> "$LOG" 2>&1; stop_server
    else fail_row parity "llama-server refused the merged GGUF" "see ops/logs/server-merged.fail" "SGLang fallback"; fi
  fi
  pc_up || { log "parity: PC dropped; the step reruns"; return 1; }
  python3 "$OPS/parity.py" decide --dir "$D" --lora-rc "$LORA_RC" --merged-rc "$MERGED_RC" > "$ST/parity.out" 2>&1
  grep -m1 '^MODE=' "$ST/parity.out" | cut -d= -f2 > "$ST/serve_mode"
  log "parity: $(tr '\n' ' ' < "$ST/parity.out")"
  [ "$(cat "$ST/serve_mode")" = lora ] || fail_row parity "challenger not served as LoRA GGUF: $(grep -m1 '^WHY=' "$ST/parity.out" | cut -d= -f2-)" "see $D/parity.json" "serving $(cat "$ST/serve_mode")"
  [ -s "$ST/serve_mode" ]; }

s_serve() {
  local P M C; P=$(period); M=$(cat "$ST/serve_mode"); C="$WMOD\\challenger\\$P"

  . "$ST/convert.env"
  local model flags
  case $M in
    lora) model="$Q4_W"; flags="--lora $C\\lora-f16.gguf" ;;
    merged) if [ "${QUANT_RC:-1}" = 0 ]; then model="$C\\merged-Q4_K_M.gguf"; else model="$C\\merged-f16.gguf"; fi; flags="" ;;
    sglang) gpu_gate 14000
            local ad; ad=$(pcps "(Get-Content '$WROOT\\state\\runs\\$P\\state.json' | ConvertFrom-Json).done.train.adapter" 2>/dev/null | tr -d '\r' | tail -1)
            pc_wsl serve bash "$LROOT/ops/pc/sglang_lora.sh" "$(base_dir)" "$ad"; local rc=$?
            echo "mode=sglang rc=$rc $(grep -m1 SGLANG "$LOGD/serve.last")" > "$RES/challenger.txt"
            [ $rc = 0 ] || fail_row serve "SGLang LoRA serve failed rc=$rc" "see ops/logs/serve.log" "no served challenger; gate still runs on HF"
            return 0 ;;
    *) fail_row serve "unknown serve mode '$M'" "parity step" "check ops/state/parity.out"; return 1 ;;
  esac
  gpu_gate 8000
  if start_server challenger "$model" "$flags"; then
    python3 "$ROOT/serve/latency.py" --url "$URL" --arm "challenger-$M" --note "$P qwen3.5-4b $M" --out "$RES/latency.jsonl" >> "$LOG" 2>&1
    echo "mode=$M model=$model flags=$flags latency_rows=$(wc -l < "$RES/latency.jsonl" 2>/dev/null | tr -d ' ')" > "$RES/challenger.txt"
    stop_server
  else
    fail_row serve "challenger ($M) did not start on :8083" "see ops/logs/server-challenger.fail" "gate still runs on HF"
    echo "mode=$M FAILED to start" > "$RES/challenger.txt"
  fi
  return 0; }

s_gate() {
  local n=0
  until wifi6_default || [ "$(inv SCORERS_CACHED)" = yes ]; do
    n=$((n + 1)); [ $((n % 6)) -eq 1 ] && log "gate: PC not on Wi-Fi 6; scorer models may need a download; waiting"
    past_deadline && halt "PC never on Wi-Fi 6 for the gate"; nap 600; ensure_pc
  done
  push_lab_if_green
  run_stages gate --period "$(period)" --stages eval_gen,judge,decide --base "$(base_dir)"; }

s_report() {
  local P; P=$(period)
  run_stages report --period "$P" --stages report --base "$(base_dir)" || return $?
  mkdir -p "$ROOT/reports" "$ROOT/state"
  scp -q -r "pc:C:/cluster/prompt-coach/state/reports/*" "$ROOT/reports/" 2>/dev/null
  scp -q "pc:C:/cluster/prompt-coach/state/promote-ledger.jsonl" "pc:C:/cluster/prompt-coach/state/champion.json" "$ROOT/state/" 2>/dev/null
  scp -q "pc:C:/cluster/prompt-coach/state/runs/$P/state.json" "$RES/state-$P.json" 2>/dev/null
  python3 - "$RES/state-$P.json" "$RES/first-gate.md" "$(cat "$ST/serve_mode" 2>/dev/null)" "$RES/challenger.txt" <<'PY'
import json, sys, pathlib
st = json.loads(pathlib.Path(sys.argv[1]).read_text()); d = st.get("done", {})
ch = pathlib.Path(sys.argv[4]).read_text().strip() if pathlib.Path(sys.argv[4]).exists() else "none"
L = [f"# First eval-gate result: period {st.get('period')}", "",
     f"- Decision: {d.get('decide', {}).get('decision')} (ledger {d.get('decide', {}).get('ledger_id')})",
     f"- Failing gates: {d.get('judge', {}).get('failing')}",
     f"- Quality: {json.dumps(d.get('judge', {}).get('quality'))[:600]}",
     f"- Label sheet: {d.get('judge', {}).get('sheet', 'none')}",
     f"- Train: {json.dumps({k: d.get('train', {}).get(k) for k in ('id', 'rows', 'steps_done', 'train_loss')})}",
     f"- Teacher: {json.dumps(d.get('teacher'))[:300]}", f"- Datasets: {json.dumps(d.get('datasets'))[:300]}",
     f"- Serve mode (parity): {sys.argv[3]}; challenger: {ch}", f"- Report: {d.get('report', {}).get('report')}"]
pathlib.Path(sys.argv[2]).write_text("\n".join(L) + "\n")
PY
  log "first gate: $(grep -m1 Decision "$RES/first-gate.md")"
  osascript -e "display notification \"$(grep -m1 Decision "$RES/first-gate.md" | tr -d '\"')\" with title \"Prompt Coach chain\"" 2>/dev/null
  return 0; }

step() {
  done_p "$1" && return 0
  [ -f "$ST/HALTED" ] && exit 1
  log "step $1 start"
  "$2"; local rc=$?
  if [ $rc = 0 ]; then mark "$1"; return 0; fi
  log "step $1 rc=$rc"; return $rc; }

chain_small() {
  [ -s "$ST/deadline" ] || echo $(( $(date +%s) + DEADLINE_H * 3600 )) > "$ST/deadline"
  wait_health
  [ -s "$RES/inventory.txt" ] || cp "$OPS/results/inventory.txt" "$RES/inventory.txt"
  step coldstart s_coldstart || { [ -f "$ST/HALTED" ] || halt "coldstart failed (see FAILURES.md)"; }
  step prep_base s_prep_base || return 1
  step train s_train || halt "train failed (see FAILURES.md, ops/logs-small/train.log)"
  step convert s_convert || return 1
  step parity s_parity || return 1
  step serve s_serve || return 1
  step gate s_gate || halt "eval gate failed (see FAILURES.md, ops/logs-small/gate.log)"
  step report s_report || return 1
  mark chain; return 0; }

chain() {
  [ "$SMALL" = 1 ] && { chain_small; return $?; }
  [ -s "$ST/deadline" ] || echo $(( $(date +%s) + DEADLINE_H * 3600 )) > "$ST/deadline"
  wait_health
  step push s_push || return 1
  step inventory s_inventory || return 1
  step download s_download || return 1
  step coldstart s_coldstart || { [ -f "$ST/HALTED" ] || halt "coldstart failed (see FAILURES.md)"; }
  [ "$(dl_state)" = done ] || step servelab s_servelab_early
  step wait_download s_wait_download || return 1
  step prep_base s_prep_base || return 1
  step train s_train || halt "train failed (see FAILURES.md, ops/logs/train.log)"
  step convert s_convert || return 1
  step parity s_parity || return 1
  step serve s_serve || return 1
  step gate s_gate || halt "eval gate failed (see FAILURES.md, ops/logs/gate.log)"
  step report s_report || return 1
  step servelab s_servelab
  mark chain; return 0; }

main_run() {
  [ -s "$ST/deadline" ] || echo $(( $(date +%s) + DEADLINE_H * 3600 )) > "$ST/deadline"
  log "chain run pid $$ (deadline $(date -r "$(deadline)" '+%F %T'))"
  local a
  for a in 1 2 3 4; do
    done_p chain && { log "chain already finished"; return 0; }
    [ -f "$ST/HALTED" ] && { log "HALTED: $(cat "$ST/HALTED")"; return 1; }
    log "chain attempt $a"
    ( chain ); local rc=$?
    done_p chain && { log "chain finished"; return 0; }
    [ -f "$ST/HALTED" ] && return 1
    log "chain attempt $a ended rc=$rc; resume in 60 s"; sleep 60
  done
  fail_row chain "4 chain attempts without finishing" "see ops/chain.log" "rerun: ops/pc_up_chain.sh start"; return 1; }

[ "${CHAIN_SOURCE_ONLY:-0}" = 1 ] && return 0 2>/dev/null
case "${1:-}" in
  start)
    p=$(cat "$ST/chain.pid" 2>/dev/null)
    if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then echo "already running pid $p"; exit 0; fi
    rm -f "$ST/HALTED"
    for w in $(pgrep -f 'wait-and-run.sh'); do
      lsof -a -p "$w" -d cwd -Fn 2>/dev/null | grep -q 'prompt-coach/serve' || continue
      kill "$w" && log "stopped the separate serve waiter pid $w (the chain runs serve/lab.sh itself)"; done
    nohup bash "$OPS/pc_up_chain.sh" run >> "$LOG" 2>&1 &
    p=$!; echo $p > "$ST/chain.pid"; disown $p 2>/dev/null
    nohup caffeinate -i -w "$p" >/dev/null 2>&1 &
    echo "started pid $p, log $LOG" ;;
  run) main_run ;;
  push)
    pc_up || { echo "PC unreachable"; exit 2; }
    (cd "$ROOT/lab" && ../.venv/bin/python -m pytest -q -p no:cacheprovider >/dev/null 2>&1) || { echo "lab tests red: not pushing"; exit 3; }
    s_push && echo "pushed $(date '+%F %T')" ;;
  status)
    p=$(cat "$ST/chain.pid" 2>/dev/null)
    if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then echo "running pid $p"; else echo "not running"; fi
    [ -f "$ST/HALTED" ] && echo "HALTED: $(cat "$ST/HALTED")"
    echo "done: $(cd "$ST" && ls ./*.done 2>/dev/null | sed 's|^\./||; s|\.done$||' | tr '\n' ' ')"
    tail -5 "$LOG" ;;
  stop)
    p=$(cat "$ST/chain.pid" 2>/dev/null); [ -n "$p" ] && pkill -P "$p"; [ -n "$p" ] && kill "$p" 2>/dev/null
    for f in server.pid dl.pid; do q=$(cat "$ST/$f" 2>/dev/null); [ -n "$q" ] && kill "$q" 2>/dev/null; done
    echo "stopped" ;;
  dry)
    rc=0
    for f in "$0" "$OPS"/pc/*.sh "$ROOT"/serve/lab.sh "$ROOT"/lab/scheduler/push_to_pc.sh; do /bin/bash -n "$f" && echo "bash -n ok  $f" || { echo "bash -n FAIL $f"; rc=1; }; done
    for f in "$OPS"/pc/*.py "$OPS"/parity.py; do python3 -m py_compile "$f" && echo "py ok  $f" || { echo "py FAIL $f"; rc=1; }; done
    (cd "$ROOT/lab" && ../.venv/bin/python -m coachlab.nightly period) && echo "period ok"
    exit $rc ;;
  *) usage; exit 1 ;;
esac
