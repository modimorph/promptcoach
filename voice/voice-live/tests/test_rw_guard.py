import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "live"))
import rw_guard  # noqa: E402

PASS = [("I don not where would you put", "I don't know where you would put"),
        ("but We're gonna um fixing it, but it's", "but we're going to, um, fix it, but it's"),
        ("that we are using the right uh method", "that we are using the right, uh, method"),
        ("So how do you feel that we are moving in terms of the how speed going?",
         "So how do you feel we are moving in terms of speed?"),
        ("Hey, Alex, I have a question.", "Hey, Alex, I have a question."),
        ("and the build was big problem", "and the build was a big problem"),
        ("So 1st we try the local option", "So first we tried the local option"),
        ("Everything waitates.", "Everything waits."),
        ("Like we are not doing any sound file amplification.", "Like we're not doing any sound-file amplification."),
        ("We try", "We tried"),
        ("is 40 million parame", "is 40 million parameters")]
FAIL = [("Hey, Alex, I have a question.", "Hey, Alex, I have a query.", "formal"),
        ("that we are using the right uh method", "that we are adhering to the proper method", "formal"),
        ("but We're gonna um fixing it, but it's", "but we are, however, in the middle of", "swap"),
        ("I don not where would you put", "I am not certain where you would place it.", "swap"),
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
