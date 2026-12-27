#!/bin/bash
set -e
D="$(cd "$(dirname "$0")" && pwd)"; MODE="${1:-}"; shift || true
INDIR=""; [ "$1" = "--input-dir" ] && INDIR="$2"
case "$MODE" in 60) PFX=owner_60s; SCRIPT="$D/record_scripts/read_60s.txt"; CAP=120;;
                600) PFX=owner_10min; SCRIPT="$D/record_scripts/read_10min.txt"; CAP=240;;
                *) echo "usage: $0 60|600"; exit 1;; esac
OUT="${REC_OUT:-$D/voice/rec}"; mkdir -p "$OUT/blocks"; chmod 700 "$OUT"; tmutil addexclusion "$OUT" 2>/dev/null || true
command -v sox >/dev/null && command -v ffmpeg >/dev/null || { echo "need sox and ffmpeg (brew install sox ffmpeg)"; exit 1; }
rm -f "$OUT"/blocks/b_*.txt "$OUT"/blocks/b_*.wav
python3 - "$SCRIPT" "$OUT/blocks" "$MODE" <<'PY'
import sys; t=open(sys.argv[1]).read().strip()
bl=[b.strip() for b in t.split("\n---\n")] if sys.argv[3]=="600" else [t]
for i,b in enumerate(bl,1): open(f"{sys.argv[2]}/b_{i:02d}.txt","w").write(b+"\n")
print(len(bl))
PY
N=$(ls "$OUT"/blocks/b_*.txt | wc -l | tr -d ' ')
REC="sox -S -d -r 48000 -c 1 -b 16"
if [ -z "$INDIR" ]; then
cat <<TXT

VOICE RECORDING: $PFX ($N block(s)). Quiet room. Same mic you use in meetings. Mic about a hand away.
Read each text aloud at a normal, lively pace. Mistakes are fine: press Ctrl-C to stop a block, then r to retake it.
The meter shows your level: keep the bars in the middle. Peaks should not reach the right edge (clipping).
TXT
echo; echo "LEVEL CHECK: speak for 4 seconds at your normal volume (say anything)."
while true; do
  read -r -p "Press Enter, then talk... " _
  $REC "$OUT/level.wav" trim 0 4 2>&1 | tr '\r' '\n' | tail -1
  PK=$(sox "$OUT/level.wav" -n stat 2>&1 | awk '/Maximum amplitude/{print $3}')
  python3 - "$PK" <<'PY'
import sys,math; p=float(sys.argv[1]); db=20*math.log10(max(p,1e-6))
print(f"peak {db:.1f} dBFS ->", "TOO QUIET: raise the input volume (System Settings > Sound > Input) or move closer" if db<-24 else "TOO LOUD / clipping: lower the input volume or move back" if db>-3 else "good")
sys.exit(0 if -24<=db<=-3 else 3)
PY
  [ $? -eq 0 ] && break
done
fi
i=1
for tf in "$OUT"/blocks/b_*.txt; do
  b=$(basename "$tf" .txt); w="$OUT/blocks/$b.wav"
  if [ -n "$INDIR" ]; then cp "$INDIR/block_$(printf %02d $i).wav" "$OUT/blocks/${b}_in.wav"; sox "$OUT/blocks/${b}_in.wav" -r 48000 -c 1 -b 16 "$w"; rm "$OUT/blocks/${b}_in.wav"; echo "[test] block $i from file"; i=$((i+1)); continue; fi
  while true; do
    echo; echo "=== Block $i of $N ==================================================="; cat "$tf"; echo "====================================================================="
    read -r -p "Press Enter to start recording (Ctrl-C when done)... " _
    trap ':' INT; set +e; $REC "$w" trim 0 $CAP; set -e; trap - INT; echo
    echo "  length: $(soxi -d "$w")"
    read -r -p "Keep it? (Enter = keep, r = retake) " a; [ "$a" = "r" ] || break
  done
  i=$((i+1))
done
echo; echo "Levelling and joining (ffmpeg, -23 LUFS, no denoise)..."
python3 "$D/rec_post.py" "$OUT" "$PFX" "$OUT"/blocks/b_*.wav | tail -n +1 | head -40
cat "$OUT"/blocks/b_*.txt | tr '\n' ' ' | sed 's/  */ /g' > "$OUT/$PFX.txt"
python3 - "$OUT" "$PFX" <<'PY'
import sys,glob,json,os
o,p=sys.argv[1:3]; ts=sorted(glob.glob(f"{o}/blocks/b_*.txt"))
with open(f"{o}/{p}.manifest.jsonl","w") as f:
    for t in ts:
        n=os.path.basename(t)[:-4].split("_")[1]
        f.write(json.dumps(dict(audio=f"{o}/{p}_norm_{n}.wav",text=open(t).read().strip()))+"\n")
PY
chmod 600 "$OUT"/*.wav "$OUT"/*.txt 2>/dev/null || true
echo "Saved: $OUT/$PFX.wav ($(soxi -d "$OUT/$PFX.wav"))  text: $OUT/$PFX.txt"
