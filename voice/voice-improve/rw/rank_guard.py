from __future__ import annotations

MIN_RANK = 8


def check_rank(rank, arm: str = "sft") -> int:
    try:
        r = int(rank)
    except (TypeError, ValueError):
        raise ValueError(f"arm {arm}: rank {rank!r} is not an integer") from None
    if r < MIN_RANK:
        raise ValueError(f"arm {arm}: LoRA rank {r} < {MIN_RANK}: refused")
    return r


def check_arms(arms: dict) -> dict:
    return {a: check_rank(r, a) for a, r in arms.items()}
