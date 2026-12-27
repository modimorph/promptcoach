import json
import sys
import time
from pathlib import Path


def main(argv=None):
    argv = argv or sys.argv[1:]
    model_dir, man, out = Path(argv[0]), Path(argv[1]), Path(argv[2])
    from mlx_audio.stt.utils import load_model
    t0 = time.time()
    m = load_model(str(model_dir))
    res = {}
    for line in man.read_text().splitlines():
        r = json.loads(line)
        a = Path(r["audio"]); a = a if a.is_absolute() else man.parent / a
        g = m.generate(str(a), language="English")
        res[r["key"]] = (getattr(g, "text", g) or "").strip()
    out.write_text(json.dumps(res))
    print(f"{len(res)} clips in {time.time() - t0:.0f} s -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
