#!/usr/bin/env python3
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "capture"))


def main() -> int:
    from vi_crypto import Box
    box = Box()
    root = Path(sys.argv[1])
    for f in sorted((root / "utt").glob("*.jsonl.vi")):
        try:
            for r in box.read_jsonl(f):
                sys.stdout.write(json.dumps(r, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001  (one bad file never hides the others)
            continue
    return 0


if __name__ == "__main__":
    sys.exit(main())
