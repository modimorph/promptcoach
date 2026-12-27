#!/bin/bash
set -u
usage() {
  cat <<'USAGE'
serve/lab.sh: serving latency lab. Runs on the Mac; every model runs on the PC GPU.
  serve/lab.sh preflight        health, GPU gate, push scripts, llama-server --help, model list
  serve/lab.sh arms             list the arms
  serve/lab.sh run ARM [ARM..]  run arms (each: GPU gate -> start server -> latency.py -> stop)
  serve/lab.sh all              every arm whose inputs exist
  serve/lab.sh sglang MODE      SGLang in WSL (bf16 | fp8 | ngram)
  serve/lab.sh bench            llama-bench rows -> results/llama-bench.jsonl
  serve/lab.sh compare          predicted vs measured table -> results/latency-table.md
Never starts while another GPU job runs, with GPU use over 10 %, inside a reservation window or with under 6 GB VRAM free.
USAGE
}
HERE="$(cd "$(dirname "$0")" && pwd)"
RES="$HERE/results"; mkdir -p "$RES/arms"
PC_DIR='C:\cluster\prompt-coach\serve'
PC_DIR_SCP='C:/cluster/prompt-coach/serve'
URL="http://100.100.0.10:8083"
LOG="$RES/lab.log"
PS="powershell -NoProfile -ExecutionPolicy Bypass"
LAB_LOG_PC='C:\cluster\logs\coach-lab.log'
CC="$HOME/control-room/chipcast"
FAIL="$HOME/control-room/research/prompt-coach/FAILURES.md"

M_Q35_4B_Q4='C:\models\prompt-coach\qwen3.5-4b\gguf\Qwen3.5-4B-Q4_K_M.gguf'
M_Q35_4B_Q8='C:\models\prompt-coach\qwen3.5-4b\gguf\Qwen3.5-4B-Q8_0.gguf'
M_DRAFT='C:\models\prompt-coach\draft\draft.gguf'

log() { echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
fail_row() {
  echo "| $(date '+%F %H:%M %z') | serve / $1 | $2 | $3 | $4 | open |" >> "$FAIL"; }
pcps() {
  local enc; enc=$(printf '%s' "\$ProgressPreference='SilentlyContinue'; $1" | iconv -f UTF-8 -t UTF-16LE | base64 | tr -d '\n')
  ssh -o ConnectTimeout=10 pc "powershell -NoProfile -ExecutionPolicy Bypass -EncodedCommand $enc" 2>&1 | tr -d '\r' | grep -v -e '^#< CLIXML' -e '^<Objs '; }
exists_pc() { pcps "if (Test-Path -LiteralPath '$1') { 'yes' } else { 'no' }" | tail -1; }

pc_up() { ssh -o ConnectTimeout=8 -o BatchMode=yes pc "echo ok" 2>/dev/null | tr -d '\r' | grep -q ok; }

gpu_gate() {
  local r
  r=$(python3.13 -c "import sys; sys.path.insert(0, '$HOME/cluster/harness'); import gpuguard; print(len([x for x in gpuguard.active_reservations() if str(x.get('owner','')).lower() != 'prompt-coach']))" 2>/dev/null || echo 0)
  if [ "${r:-0}" != "0" ]; then log "GATE refuse: $r active reservation window(s)"; return 1; fi
  for port in 8188 8189; do
    q=$(curl -s --max-time 4 "http://100.100.0.10:$port/queue" || true)
    if [ -n "$q" ] && python3 -c "import json,sys; j=json.loads(sys.argv[1]); sys.exit(0 if j.get('queue_running') else 1)" "$q" 2>/dev/null; then
      log "GATE refuse: ComfyUI :$port is rendering"; return 1; fi
  done
  local i util used total
  for i in 1 2 3; do
    read -r util used total <<<"$(ssh -o ConnectTimeout=10 pc 'nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits' 2>/dev/null | tr -d '\r' | tr ',' ' ')"
    if [ -z "${util:-}" ]; then log "GATE refuse: nvidia-smi unreadable"; return 1; fi
    if [ "$util" -gt 10 ]; then log "GATE refuse: GPU util $util % (sample $i)"; return 1; fi
    sleep 2
  done
  if [ $((total - used)) -lt 6000 ]; then log "GATE refuse: only $((total - used)) MiB VRAM free"; return 1; fi
  log "GATE ok: util $util %, $used/$total MiB used"
  return 0
}

base_model() {
  if [ "$(exists_pc "$M_Q35_4B_Q4")" = "yes" ]; then echo "$M_Q35_4B_Q4"; return; fi
  pcps "(Get-Content C:\\cluster\\big-model.txt -TotalCount 1).Trim()" | tail -1
}
model_key() { case "$1" in *Qwen3.5-4B*Q8*) echo "qwen3.5-4b Q8_0";; *Qwen3.5-4B*) echo "qwen3.5-4b Q4_K_M";;
  *Qwen3-1.7B*|*qwen3-1.7b*|*Qwen3-1_7B*) echo "qwen3-1.7b Q4_K_M";; *) echo "unknown";; esac; }
model_arch() { case "$1" in *Qwen3.5*|*qwen3.5*) echo qwen35;; *) echo qwen3;; esac; }
model_cfg() { case "$1" in *Qwen3.5-4B*) echo "$HERE/configs/qwen3.5-4b.config.json";; *) echo "$HERE/configs/qwen3-1.7b.min.json";; esac; }

arms_table() { cat <<'EOF'
base|base|||
plain|base|||--mode plain
nocache|base|||--no-cache
nographs|base||GGML_CUDA_DISABLE_GRAPHS=1|
nofa|base|-fa off||
ngram-simple|base|--spec-type ngram-simple||
ngram-mod|base|--spec-type ngram-mod||
mtp|base|--spec-type draft-mtp||
draft|base|-md DRAFT||
lora-1|base|--lora LORA_A||
lora-swap-a|base|--lora LORA_A --lora LORA_B --lora-init-without-apply||--lora [{"id":0,"scale":1.0},{"id":1,"scale":0.0}]
lora-swap-b|base|--lora LORA_A --lora LORA_B --lora-init-without-apply||--lora [{"id":0,"scale":0.0},{"id":1,"scale":1.0}]
q8|q8|||
EOF
}

push_scripts() {
  pcps "New-Item -ItemType Directory -Force -Path '$PC_DIR\\lora','C:\\cluster\\logs' | Out-Null"
  scp -q "$HERE/pc/coach-serve.ps1" "$HERE/pc/coach-stop.ps1" "$HERE/pc/register-coach-task.ps1" "$HERE/pc/make-loras.ps1" \
      "$HERE/make_dummy_lora.py" "$HERE/configs/qwen3.5-4b.config.json" "$HERE/configs/qwen3-1.7b.min.json" \
      "pc:$PC_DIR_SCP/"
}

make_loras() {
  local m="$1"
  ssh pc "$PS -File $PC_DIR\\make-loras.ps1 -Arch $(model_arch "$m") -Cfg $(basename "$(model_cfg "$m")")" 2>&1 | tr -d '\r' | tee -a "$LOG"
}

flags_known() {
  local f
  for f in $(echo "$1" | tr ' ' '\n' | grep -E '^-'); do
    grep -q -- "$f" "$RES/llama-server-help.txt" || { echo "$f"; return 1; }
  done
  return 0
}

start_server() {
  scp -q "$2" "pc:$PC_DIR_SCP/arm-$1.txt"
  nohup ssh -o ServerAliveInterval=15 pc "$PS -File $PC_DIR\\coach-serve.ps1 -ArmFile $PC_DIR\\arm-$1.txt -Log $LAB_LOG_PC" \
    > "$RES/arms/ssh-$1.log" 2>&1 &
  echo $! > "$RES/arms/ssh-$1.pid"
  local t=0
  while [ $t -lt 180 ]; do
    if curl -s --max-time 3 "$URL/health" | grep -q '"ok"'; then log "server up for $1 after ${t}s"; return 0; fi
    if ! kill -0 "$(cat "$RES/arms/ssh-$1.pid")" 2>/dev/null; then log "server for $1 exited early"; return 1; fi
    sleep 3; t=$((t + 3))
  done
  log "server for $1 not healthy after 180 s"; return 1
}

stop_server() {
  ssh pc "$PS -File $PC_DIR\\coach-stop.ps1" 2>&1 | tr -d '\r' | tee -a "$LOG"
  [ -f "$RES/arms/ssh-$1.pid" ] && kill "$(cat "$RES/arms/ssh-$1.pid")" 2>/dev/null
  rm -f "$RES/arms/ssh-$1.pid"
}

run_arm() {
  local name="$1" line model flags env lat m mkey
  line=$(arms_table | grep "^$name|") || { log "unknown arm $name"; return 1; }
  IFS='|' read -r _ model flags env lat <<<"$line"
  m=$(base_model)
  if [ "$model" = "q8" ]; then
    case "$m" in *Qwen3.5-4B*) m="$M_Q35_4B_Q8";; *) log "SKIP $name: no Q8 of the fallback model on the PC (download = model engineer)"; return 0;; esac
    [ "$(exists_pc "$m")" = "yes" ] || { log "SKIP $name: $m not on the PC"; return 0; }
  fi
  mkey=$(model_key "$m")
  case "$flags" in *DRAFT*) [ "$(exists_pc "$M_DRAFT")" = "yes" ] || { log "SKIP $name: no draft gguf at $M_DRAFT"; return 0; }
                            flags="${flags//DRAFT/\"$M_DRAFT\"}";; esac
  case "$flags" in *draft-mtp*) case "$m" in *Qwen3.5*) ;; *) log "SKIP $name: model has no MTP head"; return 0;; esac;; esac
  case "$flags" in *LORA_*) make_loras "$m"; local arch; arch=$(model_arch "$m")
                            flags="${flags//LORA_A/$PC_DIR\\lora\\$arch-a.gguf}"; flags="${flags//LORA_B/$PC_DIR\\lora\\$arch-b.gguf}";; esac
  local bad; bad=$(flags_known "$flags") || { log "SKIP $name: flag $bad not in this llama-server build"
    fail_row "$name" "flag $bad missing in llama-server --help" "PC llama.cpp build 11719 too old for this arm" "newer llama.cpp build (needs the user's approval) or drop the arm"; return 0; }
  gpu_gate || return 3
  local af="$RES/arms/arm-$name.txt"
  { echo "$m"; echo "$flags"; [ -n "$env" ] && echo "ENV $env"; } > "$af"
  log "ARM $name: model=$m flags='$flags' env='$env'"
  if ! start_server "$name" "$af"; then
    pcps "Get-Content C:\\cluster\\logs\\coach-lab.log -Tail 15" > "$RES/arms/fail-$name.log"
    fail_row "$name" "server did not start" "see serve/results/arms/fail-$name.log" "read the log, fix flags" ; stop_server "$name"; return 1
  fi

  if [ -n "$lat" ]; then
    case "$lat" in --lora*) python3 "$HERE/latency.py" --url "$URL" --arm "$name" --note "$mkey" --lora "${lat#--lora }";;
                   *) python3 "$HERE/latency.py" --url "$URL" --arm "$name" --note "$mkey" $lat;; esac
  else python3 "$HERE/latency.py" --url "$URL" --arm "$name" --note "$mkey"; fi
  local rc=$?
  [ $rc -ne 0 ] && fail_row "$name" "latency.py exit $rc" "see serve/results/lab.log" "check server log"
  [ "$name" = "lora-swap-a" ] && [ "${KEEP_FOR_B:-0}" = "1" ] && return $rc
  stop_server "$name"
  return $rc
}

case "${1:-}" in
  preflight)
    pc_up || { log "PC DOWN (ssh)"; exit 2; }
    push_scripts
    ssh pc "C:\\cluster\\llama.cpp\\llama-server.exe --help" 2>&1 | tr -d '\r' > "$RES/llama-server-help.txt"
    ssh pc "C:\\cluster\\llama.cpp\\llama-server.exe --version" 2>&1 | tr -d '\r' | tail -3 | tee -a "$LOG"
    for f in --spec-type ngram-simple ngram-mod draft-mtp --lora-init-without-apply --reasoning-budget -fa --metrics; do
      grep -q -- "$f" "$RES/llama-server-help.txt" && log "help has $f" || log "help LACKS $f"; done
    pcps "Get-ChildItem C:\\models\\gguf,C:\\models\\prompt-coach -Recurse -Filter *.gguf -ErrorAction SilentlyContinue | ForEach-Object { '{0} {1:N2} GB' -f \$_.FullName, (\$_.Length/1GB) }" | tee "$RES/pc-ggufs.txt"
    log "base model: $(base_model)"
    gpu_gate; exit $? ;;
  arms) arms_table | cut -d'|' -f1-3 | column -t -s'|' ;;
  run) shift; for a in "$@"; do run_arm "$a" || log "arm $a rc=$?"; done ;;
  all)
    for a in $(arms_table | cut -d'|' -f1); do
      [ "$a" = "lora-swap-b" ] && continue
      if [ "$a" = "lora-swap-a" ]; then KEEP_FOR_B=1 run_arm lora-swap-a
        python3 "$HERE/latency.py" --url "$URL" --arm lora-swap-b --note "$(model_key "$(base_model)")" --lora '[{"id":0,"scale":0.0},{"id":1,"scale":1.0}]'
        stop_server lora-swap-a; continue; fi
      run_arm "$a" || log "arm $a rc=$?"
    done ;;
  bench)
    pc_up || { log "PC DOWN"; exit 2; }
    gpu_gate || exit 3
    m=$(base_model)
    for mm in "$m" "$M_Q35_4B_Q8"; do
      [ "$(exists_pc "$mm")" = "yes" ] || continue
      log "llama-bench $mm"
      ssh pc "C:\\cluster\\llama.cpp\\llama-bench.exe -m \"$mm\" -ngl 99 -p 120 -n 50 -fa 0,1 -r 1 -o jsonl" 2>/dev/null \
        | tr -d '\r' | grep '^{' >> "$RES/llama-bench.jsonl"
    done
    tail -4 "$RES/llama-bench.jsonl" ;;
  sglang)
    pc_up || { log "PC DOWN"; exit 2; }
    gpu_gate || exit 3
    scp -q "$HERE/pc/sglang-arm.sh" "$HERE/latency.py" "pc:$PC_DIR_SCP/"
    pcps "& 'C:\\Program Files\\WSL\\wsl.exe' -d Ubuntu-24.04 -- bash /mnt/c/cluster/prompt-coach/serve/sglang-arm.sh ${2:-bf16}" | tee -a "$LOG"
    scp -q "pc:$PC_DIR_SCP/results-sglang.jsonl" "$RES/results-sglang.jsonl" 2>/dev/null && log "sglang rows: $(wc -l < "$RES/results-sglang.jsonl")" ;;
  compare)
    "$CC/.venv/bin/python" "$HERE/chipcast_predict.py" --chipcast "$CC" --json "$RES/chipcast-predictions.json" > "$RES/chipcast-predictions.md"
    python3 "$HERE/compare.py" ;;
  *) usage; exit 1 ;;
esac
