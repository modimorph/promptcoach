import json
import os
import subprocess
import sys

import numpy as np


def load(path):
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32).copy()

MODEL = os.environ.get("ASR_TRAIN_WHISPER", "deepdml/faster-whisper-large-v3-turbo-ct2")


def main():
    items = json.load(open(sys.argv[1]))
    from faster_whisper import WhisperModel
    m = WhisperModel(MODEL, device="cuda", compute_type="float16")
    out = {}
    for it in items:
        segs, _ = m.transcribe(load(it["path"]), language="en", beam_size=5, vad_filter=True,
                               vad_parameters={"min_silence_duration_ms": 500})
        out[it["sid"]] = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segs]
    json.dump(out, open(sys.argv[2], "w"))
    print(f"seg_whisper: {len(out)} files, {sum(len(v) for v in out.values())} segments")


if __name__ == "__main__":
    main()
