import dataclasses

from coachlab import datasets as D
from coachlab import train as TR


class FakeTok:
    def apply_chat_template(self, msgs, tokenize=False, add_generation_prompt=True, enable_thinking=None):
        assert enable_thinking is False
        return "".join(f"<{m['role']}>{m['content']}" for m in msgs) + "<assistant>"


def test_render_rows_all_arms():
    p = D.prompt_msgs("pls fix", "SYS")
    sft = TR.render_rows(FakeTok(), "sft", [{"prompt": p, "completion": D.asst("Please fix.")}])
    assert sft == [{"prompt": "<system>SYS<user>pls fix<assistant>", "completion": "Please fix."}]
    kto = TR.render_rows(FakeTok(), "kto", [{"prompt": p, "completion": D.asst("x"), "label": False}])
    assert kto[0]["label"] is False
    dpo = TR.render_rows(FakeTok(), "dpo", [{"prompt": p, "chosen": D.asst("a"), "rejected": D.asst("b")}])
    assert dpo[0]["chosen"] == "a" and dpo[0]["rejected"] == "b"


def test_kto_weights_keep_trl_ratio():
    for nd, nu in ((10, 90), (90, 10), (50, 50), (60, 40)):
        rows = [{"label": True}] * nd + [{"label": False}] * nu
        dw, uw = TR.kto_weights(rows)
        r = dw * nd / (uw * nu)
        assert 1 - 1e-6 <= r <= 4 / 3 + 1e-6, (nd, nu, r)


def test_pick_maps_renamed_kwargs():
    @dataclasses.dataclass
    class Old:
        max_seq_length: int = 0
        learning_rate: float = 0.0

    assert TR.pick(Old, max_length=512, learning_rate=1e-4, unknown=1) == {"max_seq_length": 512, "learning_rate": 1e-4}
