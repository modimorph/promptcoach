#!/usr/bin/env python3
import argparse
import html
import json
from pathlib import Path

BOARD = Path(__file__).resolve().parent


def load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return {}


def f(v, nd=4):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.{nd}g}"
    return html.escape(str(v))


def mde_of(aa, model, key):
    m = ((aa.get(model) or {}).get("metrics") or {}).get(key)
    return m.get("mde") if isinstance(m, dict) else None


def rows(base, aa):
    d0 = base.get("day0", {})
    ch = base.get("cheap", {})
    out = []
    rw, rwc = d0.get("rewriter", {}), (ch.get("R0") or {})
    out.append(("Rewriter", [
        ("guard fail rate", rw.get("guard_fail_rate"), mde_of(aa, "rewriter", "guard_fail_rate"), rwc.get("guard_fail_rate")),
        ("fidelity violation rate", rw.get("fidelity_violation_rate"), mde_of(aa, "rewriter", "fidelity_violation_rate"), rwc.get("fidelity_violation_rate")),
        ("formal words (count)", rw.get("formal_words"), None, rwc.get("formal_words")),
        ("edit ratio (mean)", rw.get("edit_ratio_mean"), mde_of(aa, "rewriter", "edit_ratio_mean"), rwc.get("edit_ratio_mean")),
        ("compute p50 / p90 ms", f"{f(rw.get('compute_p50_ms'))} / {f(rw.get('compute_p90_ms'))}", None, f"{f(rwc.get('compute_p50_ms'))} / {f(rwc.get('compute_p90_ms'))}"),
        ("n items", rw.get("n"), None, rwc.get("n")),
    ], rwc.get("status")))
    asr, a0 = d0.get("asr", {}), (ch.get("A0") or {}).get("sets", {})
    arows = []
    for k in ("noreg_voxpopuli", "noreg_earnings22", "dictation_gold"):
        s = asr.get(k, {})
        arows.append((f"WER {k}", s.get("wer"), None, (a0.get(k) or {}).get("wer")))
    arows.append(("CER voxpopuli", (asr.get("noreg_voxpopuli") or {}).get("cer"), None, (a0.get("noreg_voxpopuli") or {}).get("cer")))
    arows.append(("RTF voxpopuli", (asr.get("noreg_voxpopuli") or {}).get("rtf"), None, None))
    arows.append(("dictation gold n", (asr.get("dictation_gold") or {}).get("n"), None, None))
    out.append(("ASR", arows, (ch.get("A0") or {}).get("status")))
    t, t0 = d0.get("tts", {}), (ch.get("T0") or {})
    out.append(("TTS", [
        ("ECAPA mean (gate clips)", t.get("ecapa_mean"), mde_of(aa, "tts", "ecapa_mean"), t0.get("ecapa_mean")),
        ("second speaker model", None, None, None),
        ("TTS-audio WER", t.get("tts_wer"), (((aa.get("tts") or {}).get("metrics") or {}).get("tts_wer") or {}).get("mde"), t0.get("tts_wer")),
        ("first audio p50 / p90 ms", f"{f(t.get('first_audio_p50_ms'))} / {f(t.get('first_audio_p90_ms'))}", None, None),
        ("n texts", t.get("n"), None, t0.get("n")),
    ], t0.get("status")))
    return out


def build(base, aa):
    h = ["<!doctype html><meta charset=utf-8><title>voice-improve mini board</title>",
         "<style>body{font:14px system-ui;margin:24px;max-width:900px}table{border-collapse:collapse;margin:12px 0 24px;width:100%}"
         "td,th{border:1px solid #ccc;padding:5px 9px;text-align:left}th{background:#f3f3f3}h2{margin:18px 0 0}.n{color:#777;font-size:12px}</style>",
         "<h1>voice-improve: day 0</h1>",
         f"<p class=n>Updated {html.escape(str(base.get('updated', 'never')))}. Day-0 row = the champion on the gate sets. MDE = the A/A noise floor "
         "(max of seed gap and CI half-width): a gain smaller than it is not counted. Cheap = no-training baseline. '-' means not measured yet.</p>"]
    prov = (base.get("day0") or {}).get("provenance") or {}
    if prov:
        h.append(f"<p class=n>sets {html.escape(str(prov.get('sets_sha256'))[:12])} / manifest {html.escape(str(prov.get('manifest_sha256'))[:12])} / protocol {html.escape(str(prov.get('protocol_sha256'))[:12])}</p>")
    for name, rs, status in rows(base, aa):
        h.append(f"<h2>{name}</h2><table><tr><th>metric<th>day 0 (champion)<th>MDE (A/A)<th>cheap baseline</tr>")
        for m, d, e, c in rs:
            h.append(f"<tr><td>{html.escape(m)}<td>{f(d)}<td>{f(e)}<td>{f(c)}</tr>")
        h.append("</table>")
        if status:
            h.append(f"<p class=n>cheap baseline status: {html.escape(str(status))}</p>")
    return "\n".join(h)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(BOARD / "index_mini.html"))
    a = ap.parse_args()
    Path(a.out).write_text(build(load(BOARD / "baselines.json"), load(BOARD / "aa.json")), encoding="utf-8")
    print("wrote", a.out)
