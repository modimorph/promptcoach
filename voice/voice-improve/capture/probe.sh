for v in asr tts; do echo == $v; ~/$v/bin/python - <<'PY'
import sys
print(sys.version.split()[0])
for m in ("cryptography","speechbrain","soundfile","torch","torchaudio","numpy"):
    try:
        mod=__import__(m); print(m, getattr(mod,"__version__","ok"))
    except Exception as e: print(m,"MISSING")
PY
done
ls -la ~/vi ~/.vi 2>&1 | head; ls /mnt/c/cluster | head -60; ls /mnt/c/cluster/voice-live /mnt/c/cluster/voice-live/voice | head -40
