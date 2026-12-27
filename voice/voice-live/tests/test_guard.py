import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "live"))
import guard

PASS = [("Last week I was meet with the team and we decide the release is too much late.",
         "Last week I met with the team and we decided the release was too late."),
        ("So I think maybe we can to move the launch two days, but not more.",
         "So I think maybe we can move the launch by two days, but not more."),
        ("If all tests is green, we ship the update on Monday at nine o'clock.",
         "If all tests are green, we'll ship the update on Monday at nine."),
        ("Honestly, I don't like this layout, it make the page more busy.",
         "Honestly, I don't like this layout; it makes the page busier.")]
FAIL = [("We can give them ten percent discount.", "We can give them a fifteen percent discount.", "numbers"),
        ("I agree with this idea.", "I don't agree with this idea.", "negation"),
        ("Ahmed, can you send the report?", "Can you send the report?", "names"),
        ("Send the report.", "Sure, here is the rewritten phrase: Send the report.", "meta"),
        ("The demo is on Tuesday.", "The demo is on Tuesday, and our customers in Germany will love the new pricing model.", ""),
        ("Can you share the slides before Monday?", "Yes, I will share the slides by Monday.", "")]


def test_pass():
    for raw, out in PASS:
        ok, why = guard.check(raw, out)
        assert ok, (raw, out, why)


def test_fail():
    for raw, out, kind in FAIL:
        ok, why = guard.check(raw, out)
        assert not ok, (raw, out)
        assert kind in why, (why, kind)


def test_clean():
    assert guard.clean_raw("um so so we uh start the the demo") == "So we start the demo."
    assert guard.clean_raw("uh") == ""
