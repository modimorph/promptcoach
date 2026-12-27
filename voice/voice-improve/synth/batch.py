from __future__ import annotations

from . import asr_gen, common as C, dual_filter as DF
from .pool import Pool


def asr_batch(batch_id: str, texts: list[dict], engines: list, asr_a, asr_b, out_dir, pool: Pool, n_per_engine: int = 20,
              bound: float | None = None, seed: int = 11, now=None, gpu_busy: bool = False) -> dict:
    source_text = {t["utt_id"]: t["text"] for t in texts}
    recs, render = [], []
    for e in engines:
        r, c = asr_gen.render_batch(texts, e, out_dir, n_per_engine, seed, now=now, gpu_busy=gpu_busy)
        recs += r
        render.append(c)
    scored = DF.score_clips(recs, source_text, asr_a, asr_b)
    frozen = DF.freeze_bound(scored) if bound is None else None
    used = frozen["bound_wer"] if frozen else bound
    verdicts, counts = DF.apply_bound(scored, used)
    pool_res = pool.add_many([{**{k: v for k, v in r.items() if k != "path"}, "kind": "asr", "audio_path": r["path"]} for r in verdicts])
    C.lineage_line(batch_id, "asr", [r["id"] for r in verdicts] + [r["source_id"] for r in verdicts],
                   [r["sha256"] for r in verdicts], {"keep_drop": counts, "bound": used})
    return {"batch": batch_id, "render": render, "bound": used, "bound_frozen_now": frozen, "keep_drop": counts, "pool": pool_res}


def rw_batch(batch_id: str, reals: list[dict], pool: Pool, date: str, **kw) -> dict:
    from . import rw_gen
    rows, stats = rw_gen.make_batch(reals, **kw)
    res = pool.add_many([{"id": r["id"], "source_id": r["source_id"], "engine": f"rw-{r['kind']}", "date": date,
                          "verdict": "keep", "sha256": C.text_sha(r["input"] + "\n" + r["target"]), "synthetic": True,
                          "kind": "rw", "input": r["input"], "target": r["target"], "edit": r["edit"]} for r in rows])
    C.lineage_line(batch_id, "rw", [r["id"] for r in rows] + [r["source_id"] for r in rows],
                   [C.text_sha(r["input"] + "\n" + r["target"]) for r in rows], stats)
    return {"batch": batch_id, **stats, "pool": res}
