import datetime as dt
import pc_alert as A

T = lambda h, m=0: dt.datetime(2026, 11, 21 if h < 12 else 20, h, m)


def run(steps):
    st, out = {}, []
    for (h, m, pc, srv) in steps:
        st, msgs = A.decide(st, pc, srv, T(h, m)); out += [(h, m, x[:30]) for x in msgs]
    return st, out


def test_one_down_one_recovered():
    st, out = run([(14, 0, False, False), (14, 5, False, False), (14, 10, False, False), (14, 15, False, False), (14, 20, False, False),
                   (14, 25, True, True), (14, 30, True, True)])
    assert [o[:2] for o in out] == [(14, 10), (14, 25)] and out[0][2].startswith("Prompt Coach: PC unreachable") and "recovered" in out[1][2]


def test_short_blip_sends_nothing():
    assert run([(14, 0, False, False), (14, 5, False, False), (14, 9, True, True), (14, 14, True, True)])[1] == []


def test_server_only_down():
    out = run([(14, 0, True, False), (14, 10, True, False)])[1]
    assert len(out) == 1 and "server :8085" in out[0][2] or "coach server" in out[0][2]


def test_no_down_alert_in_expected_off_window():
    st, out = run([(23, 55, False, False), (0, 5, False, False), (0, 30, False, False), (3, 0, False, False), (8, 0, False, False), (8, 25, False, False)])
    assert out == [] and not st.get("down_since")


def test_not_up_by_0830_alerts_once_at_0830():
    st, out = run([(23, 55, False, False), (3, 0, False, False), (8, 25, False, False), (8, 30, False, False), (8, 35, False, False), (9, 0, False, False)])
    assert [o[:2] for o in out] == [(8, 30)]
    assert "not up by 08:30" in out[0][2] or out[0][2].startswith("Prompt Coach: PC not up")


def test_up_before_0830_sends_nothing():
    st, out = run([(23, 55, False, False), (3, 0, False, False), (8, 0, False, False), (8, 5, True, True), (8, 30, True, True), (9, 0, True, True)])
    assert out == [] and not st.get("down_since") and not st.get("boot_wait")


def test_drop_between_0830_and_2355_still_alerts_after_10_min():
    out = run([(9, 0, True, True), (10, 0, False, False), (10, 5, False, False), (10, 10, False, False), (10, 15, False, False), (10, 40, True, True)])[1]
    assert [o[:2] for o in out] == [(10, 10), (10, 40)]


def test_drop_just_before_2355_alerts_if_10_min_pass():
    out = run([(23, 30, True, True), (23, 40, False, False), (23, 45, False, False), (23, 50, False, False), (23, 55, False, False)])[1]
    assert [o[:2] for o in out] == [(23, 50)]


def test_shutdown_at_midnight_is_silent():
    out = run([(23, 50, True, True), (23, 55, False, False), (0, 5, False, False), (4, 0, False, False), (8, 5, True, True), (8, 35, True, True)])[1]
    assert out == []


def test_recovered_after_alert_waits_for_0800_if_quiet():
    st, out = run([(22, 0, False, False), (22, 10, False, False), (23, 50, False, False), (0, 5, True, True), (8, 0, True, True)])
    assert [o[:2] for o in out] == [(22, 10), (8, 0)]
