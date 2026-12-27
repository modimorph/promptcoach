import os


def headers(tag, pid):
    try:
        h = {"X-VL-Utt": f"{tag}-{pid}", "X-VL-Src": os.environ.get("VOICE_LIVE_CAPTURE_SRC", "live")}
        if os.environ.get("VOICE_LIVE_PRIVATE") == "1":
            h["X-VL-Private"] = "1"
        return h
    except Exception:
        return {}
