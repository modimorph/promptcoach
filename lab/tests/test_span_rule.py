from coachlab.datasets import expand_spans, sft_rows, kto_rows


def ev(**k):
    base = {"id": "x", "decision": "approve", "source": "typed", "original": "o", "rewrite": "r", "final_text": "r"}
    base.update(k)
    return base


def test_plain_event_passes():
    assert expand_spans([ev()]) == [ev()]


def test_locked_event_trains_only_on_segments():
    e = ev(original="pls fix LOG LINE and why", rewrite="Please fix LOG LINE and explain why.",
           spans=[{"kind": "typed", "start": 0, "end": 8}, {"kind": "pasted", "start": 8, "end": 16}, {"kind": "typed", "start": 16, "end": 24}],
           segments=[{"kind": "typed", "original": "pls fix", "rewrite": "Please fix"},
                     {"kind": "typed", "original": "and why", "rewrite": "and explain why."}])
    rows = sft_rows([], {}, [e], "S", 0.0)
    assert [r["prompt"][1]["content"] for r in rows] == ["pls fix", "and why"]
    assert all("LOG LINE" not in r["completion"][0]["content"] for r in rows)


def test_locked_event_without_segments_or_edit_is_dropped():
    sp = [{"kind": "pasted", "start": 0, "end": 1}, {"kind": "typed", "start": 1, "end": 2}]
    assert expand_spans([ev(spans=sp)]) == []
    assert kto_rows([ev(spans=sp, decision="edit", segments=[{"kind": "typed", "original": "a", "rewrite": "b"}])], "S") == []


def test_deny_segment_keeps_original_as_final():
    e = ev(decision="deny", final_text="o", spans=[{"kind": "other", "start": 0, "end": 1}],
           segments=[{"kind": "stt", "original": "a b", "rewrite": "A b."}])
    (d,) = expand_spans([e])
    assert d["final_text"] == "a b" and d["source"] == "stt" and "spans" not in d
