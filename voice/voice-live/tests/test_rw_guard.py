import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "live"))
import rw_guard  # noqa: E402

PASS = [("I don not where would you keep", "I don't know where you would keep"),
        ("but We're gonna um checking it, but it's", "but we're going to, um, check it, but it's"),
        ("that we are taking the short uh route", "that we are taking the short, uh, route"),
        ("So what you think about the how quality going in the new office?",
         "So what do you think about the quality in the new office?"),
        ("Hi, Sam, I have a question.", "Hi, Sam, I have a question."),
        ("and the build was big problem", "and the build was a big problem"),
        ("So 1st we try the small option", "So first we tried the small option"),
        ("Everything stoppes.", "Everything stops."),
        ("Like we are not doing any image file resizing.", "Like we're not doing any image-file resizing."),
        ("We try", "We tried"),
        ("is 12 million row", "is 12 million rows")]
FAIL = [("Hi, Sam, I have a question.", "Hi, Sam, I have a query.", "formal"),
        ("that we are taking the short uh route", "that we are taking the short route subsequently", "formal"),
        ("but We're gonna um checking it, but it's", "but we are, however, in the middle of", "swap"),
        ("I don not where would you keep", "I am not certain where you would store it.", "swap"),
        ("Want to give you short note about the build", "I hereby wish to furnish a concise note regarding the build.", "formal"),
        ("It is a big problem", "It is a huge problem", "swap"),
        ("Good thing", "It is a really good thing for us", "length"),
        ("Which is the right road to the going to stashun", "Which is the right road to the station going to", "swap")]


def test_pass():
    for src, out in PASS:
        ok, why, _ = rw_guard.check(src, out)
        assert ok, (src, out, why)


def test_fail():
    for src, out, kind in FAIL:
        ok, why, _ = rw_guard.check(src, out)
        assert not ok and why.startswith(kind), (src, out, why)


def test_length_cap():
    ok, why, _ = rw_guard.check("we need the numbers before Friday", "we really need the numbers before Friday")
    assert ok, why
    ok, why, _ = rw_guard.check("we need numbers", "we really need all of the numbers")
    assert not ok
