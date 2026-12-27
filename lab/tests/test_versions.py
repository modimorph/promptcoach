from coachlab import clean, datasets, schema


def ev(**kw):
    e = {"id": "abcdefgh01", "ts": "2026-11-20T10:00:00+03:00", "source": "typed", "app": "a", "original": "helo",
         "rewrite": "Hello.", "decision": "approve", "final_text": "Hello.", "latency_ms": 1, "model_version": "m",
         "versions": [{"text": "Hello."}, {"text": "Hi."}], "approved_version": 1}
    e.update(kw)
    return e


def test_schema_accepts_versions():
    assert schema.validate(ev()) == []
    assert schema.validate(ev(versions="x"))


def test_pairs_chosen_is_approved_rejected_are_the_rest():
    rows = datasets.version_pair_rows([ev(versions=[{"text": "A."}, {"text": "B."}, {"text": "C."}], approved_version=2, rewrite="B.", final_text="B.")], "sys")
    assert [r["rejected"][-1]["content"] if isinstance(r["rejected"], list) else r["rejected"] for r in rows] and len(rows) == 2
    assert all("B." in str(r["chosen"]) for r in rows)


def test_no_pairs_for_deny_single_version_or_locked_spans():
    assert datasets.version_pair_rows([ev(decision="deny", final_text="helo", approved_version=None)], "s") == []
    assert datasets.version_pair_rows([ev(versions=[{"text": "A."}], approved_version=1)], "s") == []
    assert datasets.version_pair_rows([ev(spans=[{"start": 0, "end": 1, "kind": "pasted"}])], "s") == []


def test_clean_redacts_version_texts(monkeypatch):
    seen = []
    def fake(texts, gl):
        seen.extend(texts); return [t.replace("sk-SECRET123", "[KEY]") for t in texts], set(), {}
    monkeypatch.setattr(clean, "redact_batch", fake)
    out, _ = clean.clean_events([ev(versions=[{"text": "Hello."}, {"text": "use sk-SECRET123 now"}])], None)
    assert "sk-SECRET123" in " ".join(seen)
    assert out[0]["versions"][1]["text"] == "use [KEY] now"
