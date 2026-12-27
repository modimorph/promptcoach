import json
import os
import sys

MODEL = os.environ.get("ASR_VOTE_MODEL", "deepdml/faster-whisper-large-v3-turbo-ct2")


def main(argv=None):
    argv = argv or sys.argv[1:]
    paths = json.load(open(argv[0]))
    from faster_whisper import WhisperModel
    m = WhisperModel(MODEL, device="cuda", compute_type="float16")
    out = {}
    for p in paths:
        segs, _ = m.transcribe(p, language="en", beam_size=5, vad_filter=True)
        out[p] = " ".join(s.text.strip() for s in segs).strip()
    json.dump(out, open(argv[1], "w"))
    print(f"vote: {len(out)} clips")
    return 0


if __name__ == "__main__":
    sys.exit(main())
