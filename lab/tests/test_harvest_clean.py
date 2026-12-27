import json
import os
import random
import string

import pytest

from coachlab import clean, harvest, schema


def turn(text=None, content=None, **kw):
    d = {"type": "user", "isSidechain": False, "origin": {"kind": "human"}, "promptSource": "typed", "entrypoint": "cli",
         "uuid": kw.pop("uuid", None) or "".join(random.choices(string.hexdigits, k=12)), "timestamp": kw.pop("ts", "2026-11-19T10:00:00Z"),
         "sessionId": "s1", "cwd": "/x", "message": {"role": "user", "content": content if content is not None else text}}
    d.update(kw)
    return json.dumps(d)


def write_proj(tmp_path, lines, name="a.jsonl"):
    p = tmp_path / "projects" / "-x" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n")
    return p


def test_harvest_keeps_only_typed_human_turns(tmp_path, cfg):
    lines = [
        turn("please fix the build script for me"),
        turn("subagent brief text here", isSidechain=True),
        turn("<system-reminder>x</system-reminder>", isMeta=True),
        turn(content=[{"type": "tool_result", "tool_use_id": "t", "content": "out"}]),
        turn("<task-notification>done</task-notification>", origin={"kind": "task-notification"}),
        turn("Another Claude session sent a message", origin={"kind": "peer"}),
        turn("headless automation prompt words", entrypoint="sdk-cli"),
        turn("This session is being continued from a previous conversation"),
        turn("check this <pasted_content id=\"a1\">SECRET PASTED BLOCK\nmore</pasted_content> and tell me why"),
        turn("<command-message>effort</command-message><command-name>/effort</command-name><command-args></command-args>", origin={"kind": "human"}, promptSource=None),
        turn("<command-name>/pod</command-name><command-args>make a short episode about cats</command-args>", promptSource=None),
        turn(content=[{"type": "image", "source": {}}, {"type": "text", "text": "[Image #2] make the header like this"}]),
        json.dumps({"type": "assistant", "message": {"content": "hi"}}),
        "not json at all",
    ]
    write_proj(tmp_path, lines)
    sub = tmp_path / "projects" / "-x" / "s1" / "subagents"
    sub.mkdir(parents=True)
    (sub / "agent-1.jsonl").write_text(turn("subagent file prompt words") + "\n")
    rows, st = harvest.harvest_transcripts(cfg["paths"]["transcripts_glob"], cfg["harvest"])
    texts = sorted(r["text"] for r in rows)
    assert len(texts) == 4
    assert {"please fix the build script for me", "make a short episode about cats", "make the header like this"} <= set(texts)
    paste = [r for r in rows if r["text"].startswith("check this")][0]
    assert "SECRET PASTED" not in paste["text"] and paste["had_paste"] and paste["text"].endswith("tell me why")
    assert [r for r in rows if r["text"].startswith("make a short")][0]["slash"]
    assert st["files"] == 1


def test_unclosed_paste_is_cut_to_end():
    t, fl = harvest.turn_text({"message": {"content": "look at this <pasted_content id=x>tail with no close"}})
    assert t == "look at this" and fl["had_paste"]


CFG = {"min_words": 3, "max_chars": 4000, "max_lines": 40, "max_code_line_ratio": 0.35, "max_token_chars": 120, "near_dup_jaccard": 0.85}


def test_classify_filters():
    assert clean.classify("please make the popup smaller and faster", CFG) is None
    assert clean.classify("ok go", CFG) == "too_short"
    assert clean.classify("x" * 5000, CFG) == "too_long"
    code = "def f(x):\n    return x + 1\nimport os\nclass A:\n    pass\nprint(f(2));"
    assert clean.classify(code, CFG) == "code_dump"
    log = "12:00:01 INFO start\n12:00:02 ERROR failed to load\nTraceback (most recent call last):\n  File \"a.py\", line 3, in <module>"
    assert clean.classify(log, CFG) in ("tool_output", "code_dump")
    assert clean.classify("see this " + "A" * 200 + " please now", CFG) == "blob"
    assert clean.classify("```\nonly code here\n```", CFG) == "code_dump"
    many = "\n".join(f"line number {i} has words" for i in range(50))
    assert clean.classify(many, CFG) == "too_many_lines"
    assert clean.classify("run ~/cluster/bin/flux.py with the new seed please", CFG) is None


def fake(prefix, n, alphabet=string.ascii_letters + string.digits):
    return prefix + "".join(random.Random(n).choices(alphabet, k=n))


def test_regex_redaction():
    gh = fake("ghp_", 36)
    sk = fake("sk-ant-", 40)
    t, hits = clean.redact_regex(f"use token {gh} and key {sk} and api_key=abcd1234efgh5678 then https://user:pw123@host/x")
    assert gh not in t and sk not in t and "abcd1234efgh5678" not in t and "pw123" not in t
    assert {"github", "anthropic_openai", "kv_secret", "url_creds"} <= set(hits)
    t2, h2 = clean.redact_regex("please rename the file and push to main")
    assert t2 == "please rename the file and push to main" and not h2


GITLEAKS = pytest.mark.skipif(not os.path.exists(os.path.expanduser("~/.local/bin/gitleaks")), reason="gitleaks not installed at ~/.local/bin/gitleaks (optional)")


@GITLEAKS
def test_gitleaks_batch_redacts_and_nothing_left():
    slack = "xoxb-" + "".join(random.Random(3).choices(string.digits, k=12)) + "-" + "".join(random.Random(4).choices(string.digits, k=12)) + "-" + fake("", 24)
    texts = ["normal prompt about the build", f"slack bot {slack} please", "another normal line"]
    out, quar, st = clean.redact_batch(texts, "~/.local/bin/gitleaks")
    assert st["gitleaks"] == "ran"
    assert slack not in out[1] and out[0] == texts[0] and quar == []


def test_dedupe_exact_and_near_keeps_newest():
    rows = [
        {"ts": "2026-11-01", "text": "Please check why the clip render fails on the PC tonight"},
        {"ts": "2026-11-02", "text": "please check why the clip render fails on the PC tonight!"},
        {"ts": "2026-11-03", "text": "Please check why the clip render fails on the PC tonight again"},
        {"ts": "2026-11-04", "text": "Write a haiku about GPUs and fans"},
    ]
    kept, dropped = clean.dedupe(rows, 0.8)
    assert dropped == 2 and len(kept) == 2
    assert any(r["ts"] == "2026-11-03" for r in kept)


def test_clean_prompts_pipeline_counts(cfg):
    rows = [{"ts": f"2026-11-0{i}", "text": t} for i, t in enumerate(
        ["fix the deploy script please now", "fix the deploy script please now", "ok", "def a():\n  return 1\nimport x\nclass B:\n pass"], 1)]
    kept, st = clean.clean_prompts(rows, CFG, None)
    assert st["out"] == 1 and st["dupes"] == 1 and st["drop"]["too_short"] == 1 and len(kept[0]["pid"]) == 16


def ev(i, decision="approve", **kw):
    e = {"id": f"evt{i:06d}", "ts": f"2026-11-1{i % 9}T20:00:00+03:00", "source": "typed", "app": "com.google.Chrome",
         "original": f"pls fix build {i}", "rewrite": f"Please fix build {i}.", "decision": decision, "latency_ms": 200,
         "model_version": "qwen3-1.7b+base", "prompt_version": "v0"}
    e["final_text"] = {"approve": e["rewrite"], "edit": f"Fix build {i} now."}.get(decision, e["original"])
    e.update(kw)
    return e


def test_schema_validate_and_normalize(tmp_path):
    assert schema.validate(ev(1)) == []
    bad = ev(2)
    del bad["app"]
    assert "missing app" in schema.validate(bad)
    assert any("final_text" in x for x in schema.validate(ev(3, final_text="zzz")))
    assert any("source" in x for x in schema.validate(ev(4, source="paste")))
    assert any("ts" in x for x in schema.validate(ev(5, ts="2026-11-19T20:00:00")))
    assert schema.validate(ev(6, latency_ms=True))
    n = schema.normalize(ev(7, post_edit="Please fix build 7 today."))
    assert n["decision"] == "edit" and n["final_text"] == "Please fix build 7 today."
    p = tmp_path / "events-2026-11-19.jsonl"
    first = ev(8)
    later = ev(8, decision="deny", ts="2026-11-19T21:00:00+03:00")
    p.write_text("\n".join(json.dumps(x) for x in [first, later, bad]) + "\n{broken\n")
    evs, rej = schema.read_events([p])
    assert len(evs) == 1 and evs[0]["decision"] == "deny" and len(rej) == 2


@GITLEAKS
def test_gitleaks_catches_what_regex_misses():
    r = random.Random(9)
    stripe = "SG." + "".join(r.choices(string.ascii_letters + string.digits, k=22)) + "." + "".join(r.choices(string.ascii_letters + string.digits, k=43))
    texts = ["first normal\nmultiline prompt", f"mail with {stripe} today", "third"]
    assert stripe in clean.redact_regex(texts[1])[0]
    out, quar, st = clean.redact_batch(texts, "~/.local/bin/gitleaks")
    assert st["gitleaks_hits"] >= 1 and stripe not in out[1] and out[0] == texts[0] and out[2] == "third"


def test_exclude_cwd(cfg):
    d = json.loads(turn("prompt typed in a test scratch folder", cwd="/Users/z/phone-alarm/test-scratch"))
    assert not harvest.is_own_prompt(d, cfg["harvest"])
    d["cwd"] = "/Users/z/Desktop"
    assert harvest.is_own_prompt(d, cfg["harvest"])


def test_app_event_shape_is_valid(tmp_path):
    import uuid
    e = ev(1, decision="noop", id=str(uuid.uuid4()).upper(), ts="2026-11-19T20:15:03.120+03:00", trigger="pause", write_method="none")
    assert schema.validate(e) == []
    for d in ("error", "stale"):
        assert schema.validate(ev(2, decision=d)) == []
    single = tmp_path / "events.jsonl"
    single.write_text(json.dumps(e) + "\n")
    evs, rej = harvest.harvest_events(tmp_path / "missing", single)
    assert len(evs) == 1 and not rej
