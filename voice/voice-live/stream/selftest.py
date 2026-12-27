#!/usr/bin/env python3
import hashlib
import json
import pathlib
import signal
import subprocess
import sys
import time

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

HOME = pathlib.Path(__file__).resolve().parent.parent
T = HOME / "stream/test"
SETS = {"quick": ["s0_example", "s1_status", "s2_client"],
        "full": ["s0_example", "s1_status", "s2_client", "s3_plan", "s4_problem", "s5_opinion", "s6_question"]}
SR = 48000


def build(names):
    key = hashlib.sha1("".join((T / "scripts" / f"{n}.txt").read_text() for n in names).encode()).hexdigest()[:10]
    wav = T / f"selftest_{key}.wav"
    if not wav.exists():
        parts = [np.zeros(int(SR * 0.8), np.float32)]
        for n in names:
            aiff = T / f"_{n}.aiff"
            subprocess.run(["say", "-v", "Samantha", "-r", "165", "-f", str(T / "scripts" / f"{n}.txt"), "-o", str(aiff)], check=True)
            a, sr = sf.read(aiff, dtype="float32", always_2d=True)
            parts += [resample_poly(a[:, 0], SR, sr).astype(np.float32), np.zeros(int(SR * 1.5), np.float32)]
            aiff.unlink()
        sf.write(wav, np.concatenate(parts), SR, subtype="PCM_16")
    truth = wav.with_suffix(".truth.jsonl")
    if not truth.exists():
        a, _ = sf.read(wav, dtype="float32")
        raw = (np.clip(resample_poly(a, 1, 3), -1, 1) * 32767).astype("<i2").tobytes()
        p = subprocess.run([str(HOME / "stream/swift/applestt"), "st"], input=raw, capture_output=True)
        with open(truth, "w") as f:
            f.write(json.dumps({"t0": 0}) + "\n")
            for l in p.stdout.decode().splitlines():
                d = json.loads(l)
                if d.get("final"):
                    d["t"] = 0
                    f.write(json.dumps(d) + "\n")
    return wav, truth


def main():
    label = sys.argv[1]
    argv = sys.argv[2:]
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    argv = argv[:argv.index("--")] if "--" in argv else argv
    st = argv[argv.index("--set") + 1] if "--set" in argv else "quick"
    wav, truth = build(SETS[st])
    run = HOME / "stream/runs" / f"self_{label}"
    if run.exists():
        subprocess.run(["rm", "-rf", str(run)])
    run.mkdir(parents=True)
    log = open(run / "pipeline.log", "w")
    cmd = [str(HOME / ".venv/bin/python"), str(HOME / "live/live.py"), "--engine", "stream", "--mic", "BlackHole 2ch",
           "--out", f"file:{run}/sink.wav", "--mode", "LIVE", "--panel-hosts", "", "--session-dir", str(run)] + extra
    p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    t_end = time.time() + 120
    while time.time() < t_end and "[mode]" not in (run / "pipeline.log").read_text():
        if p.poll() is not None:
            sys.exit("pipeline died:\n" + (run / "pipeline.log").read_text()[-2000:])
        time.sleep(0.2)
    time.sleep(1.0)
    import sounddevice as sd
    dev = next(i for i, d in enumerate(sd.query_devices()) if "BlackHole 2ch" in d["name"] and d["max_output_channels"] > 0)
    a, _ = sf.read(wav, dtype="float32")
    sd.play(np.stack([a, a], 1), SR, device=dev, blocking=True)
    time.sleep(8)
    p.send_signal(signal.SIGTERM)
    p.wait(60)
    r = subprocess.run([str(HOME / ".venv/bin/python"), str(HOME / "stream/score.py"), str(run), str(wav), str(truth),
                        "--label", label, "--args=" + " ".join(extra)], capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-2000:])


if __name__ == "__main__":
    main()
