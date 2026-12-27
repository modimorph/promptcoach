import collections
import pathlib
import queue
import sys
import threading
import types

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "live"))
import live    # noqa: E402
import stream  # noqa: E402

SR = live.SR


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def tone(db, n=480, f=220.0):
    a = 10 ** (db / 20) * np.sqrt(2)
    return (a * np.sin(2 * np.pi * f * np.arange(n) / SR)).astype(np.float32)


def noise(db, n=480, rng=np.random.default_rng(0)):
    return (10 ** (db / 20) * rng.standard_normal(n)).astype(np.float32)


def make(monkeypatch, **kw):
    clk = Clock()
    monkeypatch.setattr(live, "now", clk)
    monkeypatch.setattr(stream, "now", clk)
    a = types.SimpleNamespace(play="turn", barge="rewind", turn_sil=0.9, turn_sil_mid=1.2, turn_sil_long=2.0,
                              bridge=0, seg="sentence", max_clause=30, **kw)
    pipe = types.SimpleNamespace(a=a, _cue="end", pending=[], text_q=queue.Queue(), tts_q=queue.Queue(), _tts_busy=False)
    stats = live.Stats("/dev/null")
    m = stream.StreamMixer(stats, "LIVE", pipe)
    m.trace = None
    pipe.mixer = m
    pipe.cue = lambda words=None: pipe._cue
    pipe.turn_end_now = lambda t=None, words=None: stream.StreamPipeline.turn_end_now(pipe, t, words)
    pipe.turn_silence = lambda t=None: stream.StreamPipeline.turn_silence(pipe, t)
    pipe.busy = lambda: False
    pipe.bridge_ok = lambda: False
    return clk, m, pipe, stats


def feed(clk, m, blocks, pull=True):
    out = []
    for b in blocks:
        clk.t += 0.01
        m.push_raw(b)
        if pull:
            out.append(m.pull(480, clk.t))
    return np.concatenate(out) if out else np.zeros(0, np.float32)


def test_adaptive_floor_hears_soft_macbook_voice(monkeypatch):
    clk, m, pipe, _ = make(monkeypatch)
    feed(clk, m, [noise(-54) for _ in range(300)], pull=False)
    assert -60 < m.floor_db < -50
    feed(clk, m, [tone(-41) for _ in range(20)], pull=False)
    assert m.voice_on
    assert m.gate_db() < -41 < -36.5


def test_queue_waits_while_he_speaks_then_plays_after_silence(monkeypatch):
    clk, m, pipe, stats = make(monkeypatch)
    feed(clk, m, [noise(-54) for _ in range(300)])
    feed(clk, m, [tone(-40) for _ in range(20)])
    pid = stats.new(t_start=0, t_end=0)
    m.push_tts(pid, np.full(SR, 0.1, np.float32))
    m.push_tts(pid, None)
    o = feed(clk, m, [tone(-40) for _ in range(200)])
    assert np.abs(o).max() == 0
    o = feed(clk, m, [noise(-54) for _ in range(85)])
    assert np.abs(o).max() == 0
    o = feed(clk, m, [noise(-54) for _ in range(30)])
    assert np.abs(o).max() > 0
    assert stats.ph[pid].get("t_out1") is not None


def test_unfinished_text_waits_longer(monkeypatch):
    clk, m, pipe, stats = make(monkeypatch)
    feed(clk, m, [noise(-54) for _ in range(300)])
    pipe._cue = "open"
    feed(clk, m, [tone(-40) for _ in range(20)])
    pid = stats.new(t_start=0, t_end=0)
    m.push_tts(pid, np.full(SR, 0.1, np.float32))
    feed(clk, m, [tone(-40) for _ in range(100)])
    o = feed(clk, m, [noise(-54) for _ in range(150)])
    assert np.abs(o).max() == 0
    o = feed(clk, m, [noise(-54) for _ in range(60)])
    assert np.abs(o).max() > 0


def test_bargein_stops_at_once_and_rewinds(monkeypatch):
    clk, m, pipe, stats = make(monkeypatch)
    feed(clk, m, [noise(-54) for _ in range(300)])
    feed(clk, m, [tone(-40) for _ in range(20)])
    pid = stats.new(t_start=0, t_end=0)
    for _ in range(4):
        m.push_tts(pid, np.full(SR // 2, 0.1, np.float32))
    m.push_tts(pid, None)
    feed(clk, m, [tone(-40) for _ in range(50)])
    o = feed(clk, m, [noise(-54) for _ in range(150)])
    assert np.abs(o).max() > 0
    o = feed(clk, m, [tone(-40) for _ in range(30)])
    k = np.nonzero(np.abs(o) > 0)[0]
    assert len(k) and k[-1] / SR <= 0.16
    assert m.backlog_s() == 2.0
    feed(clk, m, [tone(-40) for _ in range(100)])
    o = feed(clk, m, [noise(-54) for _ in range(300)])
    assert np.abs(o).max() > 0 and len(stats.ph[pid]["t_plays"]) == 2


def test_mute_mode_is_not_gated(monkeypatch):
    clk, m, pipe, stats = make(monkeypatch)
    m.mode = "MUTE"
    pid = stats.new(t_start=0, t_end=0)
    m.push_tts(pid, np.full(SR // 10, 0.1, np.float32))
    feed(clk, m, [tone(-40) for _ in range(20)])
    assert m.backlog_s() == 0


def _pipe_for_cut(monkeypatch, words, silence, last_commit_ago=1.0):
    clk = Clock()
    monkeypatch.setattr(stream, "now", clk)
    p = object.__new__(stream.StreamPipeline)
    p.a = types.SimpleNamespace(seg="sentence", max_clause=30, turn_sil=0.9, turn_sil_mid=1.2, turn_sil_long=2.0,
                                turn_precut=0.4, turn_precut_mid=0.0)
    p.pending = [[w, 0, 0, 0, i] for i, w in enumerate(words)]
    p.committed = [x[:3] for x in p.pending]
    p.seg_base = 0
    p.last_h = (0, list(words))
    p.prev_tail = []
    p.last_commit = clk.t - last_commit_ago
    p.mixer = types.SimpleNamespace(last_voice_t=clk.t - silence)
    return p


def test_sentence_cut_rules(monkeypatch):
    p = _pipe_for_cut(monkeypatch, ["I", "have", "a", "question.", "So", "how"], silence=0.0)
    assert p._sentence_cut() == 4
    p = _pipe_for_cut(monkeypatch, "we need the numbers that we can".split(), silence=0.7)
    assert p._sentence_cut() == 0
    p = _pipe_for_cut(monkeypatch, "we need the numbers and the".split(), silence=1.5)
    assert p._sentence_cut() == 0
    p = _pipe_for_cut(monkeypatch, "we need the numbers and the".split(), silence=2.05)
    assert p._sentence_cut() == 6
    p = _pipe_for_cut(monkeypatch, "we need the numbers".split(), silence=1.25)
    assert p._sentence_cut() == 4
    w = "we went to the office early in the morning and then we checked all the numbers again with the team and it was ok".split()
    p = _pipe_for_cut(monkeypatch, w + ["more"] * 10, silence=0.0)
    p.a.max_clause = 20
    n = p._sentence_cut()
    assert w[n] == "and" and n >= 8


def test_precut_on_complete_hypothesis(monkeypatch):
    p = _pipe_for_cut(monkeypatch, "so how is it".split(), silence=0.45)
    p.last_h = (0, "so how is it going?".split())
    p.first_seen = {}
    p.a.chunking = "clause"
    assert p._sentence_cut() == 5
    p = _pipe_for_cut(monkeypatch, "so how is it".split(), silence=0.45)
    p.last_h = (0, "so how is it going".split())
    assert p._sentence_cut() == 0


def test_short_click_does_not_barge(monkeypatch):
    clk, m, pipe, stats = make(monkeypatch)
    feed(clk, m, [noise(-54) for _ in range(300)])
    feed(clk, m, [tone(-40) for _ in range(20)])
    pid = stats.new(t_start=0, t_end=0)
    m.push_tts(pid, np.full(SR * 3, 0.1, np.float32))
    o = feed(clk, m, [noise(-54) for _ in range(120)])
    assert np.abs(o).max() > 0
    o = feed(clk, m, [tone(-38) for _ in range(9)] + [noise(-54) for _ in range(30)])
    assert np.abs(o[-480:]).max() > 0
