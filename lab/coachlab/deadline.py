from __future__ import annotations

import datetime as dt

from . import guard as G


class DeadlineExceeded(RuntimeError):
    pass


def make_check(ctx):
    now = getattr(ctx, "now", None) or (lambda: dt.datetime.now(G.tz()))

    def check():
        if now() >= ctx.deadline:
            raise DeadlineExceeded(f"window deadline {ctx.deadline.isoformat(timespec='minutes')} reached")
    return check
