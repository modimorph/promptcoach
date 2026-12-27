import shutil
import subprocess
from pathlib import Path

FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"


def load(path: Path | str, sr: int = 16000):
    import numpy as np
    r = subprocess.run([FFMPEG, "-nostdin", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True, check=True, timeout=120)
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def opus_roundtrip(src: Path | str, dst_opus: Path | str, bitrate: str = "16k") -> Path:
    subprocess.run([FFMPEG, "-nostdin", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "16000", "-c:a", "libopus",
                    "-b:a", bitrate, "-application", "voip", str(dst_opus)], check=True, timeout=120)
    return Path(dst_opus)
