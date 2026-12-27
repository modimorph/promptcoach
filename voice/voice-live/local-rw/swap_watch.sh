#!/bin/bash
V=$HOME/cluster/voice-live; L=$V/local-rw; LOG=$V/logs/swap_watch.log
M4=$HOME/cluster/models/mlx/Qwen3.5-4B-MLX-4bit; PLAN="$HOME/control-room/research/voice-live/plan.md"
FAIL="$HOME/control-room/research/voice-live/FAILURES.md"
ts(){ date '+%d %b %Y %H:%M'; }
log(){ echo "$(date +%T) $*" >> $LOG; }
fail(){ echo "- $(ts), mid-sonnet: $*" >> "$FAIL"; log "FAIL $*"; exit 1; }
log armed
while true; do
  [ "$(stat -f%z $M4/model.safetensors 2>/dev/null)" = 3034300695 ] && ! pgrep -f "local-rw/fetch.sh|fetch.sh" >/dev/null && break
  sleep 20
done
log "file complete, hashing"
want=$(cat $L/pc_sha_4b.txt); got=$(shasum -a 256 $M4/model.safetensors | cut -d' ' -f1)
[ "$want" = "$got" ] || fail "4B copy sha256 mismatch (pc $want, mac $got); not swapped. Delete model.safetensors and re-run fetch.sh."
log "sha ok"
ln -sfn $M4 $HOME/cluster/models/mlx/local-rw-current
launchctl kickstart -k gui/$(id -u)/com.owner.local-rw
ok=0; for i in $(seq 1 60); do
  r=$(curl -s -m 20 http://127.0.0.1:8796/v1/models) && echo "$r" | grep -q Qwen3.5 && { ok=1; break; }; sleep 5; done
[ $ok = 1 ] || fail "after swap :8796 did not report Qwen3.5-4B within 5 min (last: $r)"
log "serving 4B"
M=$(echo "$r" | python3 -c 'import sys,json;print(json.load(sys.stdin)["data"][0]["id"])' 2>/dev/null || echo default_model)
curl -s -m 60 http://127.0.0.1:8796/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"default_model","max_tokens":4,"messages":[{"role":"user","content":"hi"}]}' >/dev/null
$HOME/.local/share/uv/tools/mlx-lm/bin/python $L/probe.py http://127.0.0.1:8796/v1 default_model 7 qwen35-4b-real > $V/logs/probe_4b_real.txt 2>&1 || fail "probe.py on the real 4B failed, see logs/probe_4b_real.txt"
ram=$(vm_stat | awk '/Pages free/{f=$3}/Pages active/{a=$3}END{print "free_pages="f" active_pages="a}'); rss=$(ps -axo rss,command | grep -E "mlx_lm|pocket|mlx-audio|mlx_audio" | grep -v grep | awk '{printf "%s:%.0fMB ",$2" "$3,$1/1024}')
sum=$(tail -12 $V/logs/probe_4b_real.txt | tr '\n' ' ')
echo "- $(ts), mid-sonnet: \"4B live on :8796\" (Qwen3.5-4B-MLX-4bit, sha256 verified). Probe: $sum RAM: $rss $ram" >> "$PLAN"
log "done, decision line written"
