import argparse
import datetime as dt
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from . import store

HELP = "Enter=right as heard  e=edit  E=$EDITOR  r=replay  x=unusable  s=skip  b=back  q=quit"


def duration(p: Path) -> float | None:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                           capture_output=True, text=True, timeout=10)
        return round(float(r.stdout.strip()), 2)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


class Player:
    def __init__(self):
        self.p = None
        self.tmp = tempfile.mkdtemp(prefix="asrv-")
        os.chmod(self.tmp, 0o700)

    def play(self, src: Path):
        self.stop()
        wav = Path(self.tmp) / "clip.wav"
        try:
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(src), str(wav)], check=True, timeout=30)
            self.p = subprocess.Popen(["afplay", str(wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"  (cannot play: {e})")

    def stop(self):
        if self.p and self.p.poll() is None:
            self.p.terminate()
        self.p = None

    def close(self):
        self.stop()
        for f in Path(self.tmp).glob("*"):
            f.unlink()
        os.rmdir(self.tmp)


def edit_inline(text: str) -> str:
    try:
        import readline
        readline.set_startup_hook(lambda: readline.insert_text(text))
        try:
            return input("  you said> ")
        finally:
            readline.set_startup_hook(None)
    except ImportError:
        return input("  you said> ")


def edit_editor(text: str) -> str:
    fd, p = tempfile.mkstemp(suffix=".txt"); os.close(fd); os.chmod(p, 0o600)
    Path(p).write_text(text)
    subprocess.call([os.environ.get("EDITOR", "nano"), p])
    out = Path(p).read_text().strip()
    os.unlink(p)
    return out


def queue(r: Path, n: int, keys: list[str] | None = None) -> list[dict]:
    done = store.gold(r)
    cs = [c for c in store.clips(r) if store.audio_path(r, c["audio_ref"]).exists() and c["key"] not in done]
    if keys:
        cs = [c for c in cs if c["key"] in set(keys)]
    return cs[::-1][:n]


def draft_raw(r: Path, c: dict) -> dict:
    if c["raw"] or c.get("raw_source"):
        return c
    try:
        from . import asrclient
        c["raw"] = asrclient.transcribe(store.audio_path(r, c["audio_ref"]))["text"]
        c["raw_source"] = "retranscribed"
    except Exception as e:  # noqa: BLE001
        c["raw_source"] = f"none ({type(e).__name__})"
    return c


def record(r: Path, c: dict, gold_text: str | None, status: str, dur: float | None):
    store.append_jsonl(store.gold_path(r), {
        "key": c["key"], "audio_ref": c["audio_ref"], "event_id": c["event_id"], "stt_raw": c["raw"],
        "raw_source": c.get("raw_source", "app"),
        "gold": gold_text if gold_text is not None else "", "status": status, "dur_s": dur,
        "heldout": store.is_heldout(c["key"]), "verified_at": dt.datetime.now().astimezone().isoformat(timespec="seconds")})


def run(r: Path, n: int, ask=input, play=True, keys=None) -> dict:
    items = queue(r, n, keys)
    if not items:
        print("Nothing to verify: no kept dictation clips without a gold transcript.")
        return {"done": 0}
    pl = Player() if play else None
    i, stats = 0, {"verified": 0, "corrected": 0, "unusable": 0, "skipped": 0}
    print(f"{len(items)} clip(s). {HELP}")
    try:
        while 0 <= i < len(items):
            c = items[i] if not play else draft_raw(r, items[i])
            ap = store.audio_path(r, c["audio_ref"])
            dur = duration(ap)
            print(f"\n[{i + 1}/{len(items)}] {(c['ts'] or '')[:16]}  {dur or '?'} s  {'event' if c['linked'] else 'orphan'}")
            print("  ASR heard:\n    " + (c["raw"] or "(empty)").replace("\n", "\n    "))
            if pl:
                pl.play(ap)
            k = ask("  > ").strip()
            if k == "q":
                break
            if k == "r":
                continue
            if k == "b":
                i = max(0, i - 1); continue
            if k == "s":
                stats["skipped"] += 1; i += 1; continue
            if k == "x":
                record(r, c, None, "unusable", dur); stats["unusable"] += 1; i += 1; continue
            if k in ("e", "E"):
                t = edit_inline(c["raw"]) if k == "e" else edit_editor(c["raw"])
                t = t.strip()
                if not t:
                    print("  empty: not saved"); continue
                st = "verified" if t == c["raw"].strip() else "corrected"
                record(r, c, t, st, dur); stats[st] += 1; i += 1; continue
            if k == "":
                if not c["raw"].strip():
                    print("  ASR text is empty: use e to type it, or x"); continue
                record(r, c, c["raw"].strip(), "verified", dur); stats["verified"] += 1; i += 1; continue
            print("  " + HELP)
    finally:
        if pl:
            pl.close()
    lock = store.heldout_lock(r)
    stats["gold_total"] = len(store.gold(r)); stats["heldout"] = len(lock["keys"])
    print(f"\nsaved: {stats}. Held-out (frozen): {len(lock['keys'])}. Gold file: {store.gold_path(r)}")
    if lock["violations"]:
        print(f"held-out lock violations: {lock['violations']}")
    return stats


def main(argv=None):
    ap = argparse.ArgumentParser(description="Confirm or correct what you said in a few kept dictation clips (G1 gold).")
    ap.add_argument("-n", type=int, default=10, help="clips this session (default 10, about 5 min)")
    ap.add_argument("--root")
    ap.add_argument("--status", action="store_true", help="counts only")
    a = ap.parse_args(argv)
    r = store.root(a.root)
    if a.status:
        g = store.gold(r)
        print(f"gold {len(g)} (held-out {sum(1 for v in g.values() if v['heldout'])}), to verify {len(queue(r, 10**6))}")
        return 0
    run(r, a.n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
