#!/bin/bash
cd "$HOME/cluster/voice-live"
LOG=stream/runs/watcher.log; echo $$ > stream/runs/watcher.pid
K="$HOME/cluster/voice-live/models/kyutai-stt-1b"
done4b=0; donek=0
log(){ echo "$(date '+%H:%M:%S') $*" >> "$LOG"; }
log "watcher start"
while [ $done4b = 0 ] || [ $donek = 0 ]; do
  if pgrep -f "live/live.py.*sessions/" >/dev/null || pgrep -f "live/live.py --mode MUTE" >/dev/null; then sleep 60; continue; fi
  if [ $done4b = 0 ]; then
    tgt=$(readlink "$HOME/cluster/models/mlx/local-rw-current")
    if [ -n "$tgt" ] && ! echo "$tgt" | grep -q "0.6B" && curl -s -m 2 http://127.0.0.1:8796/v1/models >/dev/null; then
      log "4B landed ($tgt): presets smooth fast strong interp on the Mac rewriter"
      RW=local stream/run_presets.sh quick smooth fast strong interp >> "$LOG" 2>&1
      done4b=1; log "4B retest done"
    fi
  fi
  if [ $donek = 0 ] && [ -f "$K/model.safetensors" ] && [ "$(stat -f %z "$K/model.safetensors" 2>/dev/null)" = 1978423648 ] \
     && [ "$(stat -f %z "$K"/mimi*.safetensors 2>/dev/null)" = 384644900 ] && ls "$K"/tokenizer*.model >/dev/null 2>&1 && [ -f "$K/config.json" ]; then
    log "Kyutai landed: commit-lag probe, then smooth, raw and fast with --asr kyutai"
    .venv/bin/python stream/asr_probe.py stream/test/mono60_16k.raw kyutai stream/test/probe_mono60_kyutai.jsonl >> "$LOG" 2>&1
    .venv/bin/python stream/la_sim.py stream/test/probe_mono60_kyutai.jsonl stream/test/probe_mono60_st.jsonl stream/test/mono60_ref.txt >> "$LOG" 2>&1
    ASR=kyutai stream/run_presets.sh quick smooth raw fast >> "$LOG" 2>&1
    donek=1; log "Kyutai retest done"
  fi
  sleep 60
done
log "watcher end"
