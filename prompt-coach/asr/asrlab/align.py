from dataclasses import dataclass


@dataclass
class Op:
    op: str
    ref: str | None
    hyp: str | None


def align(ref: list, hyp: list) -> list[Op]:
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        ri = ref[i - 1]
        row, prev = d[i], d[i - 1]
        for j in range(1, m + 1):
            c = 0 if ri == hyp[j - 1] else 1
            row[j] = min(prev[j - 1] + c, prev[j] + 1, row[j - 1] + 1)
    ops, i, j = [], n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and d[i][j] == d[i - 1][j - 1] + (0 if ref[i - 1] == hyp[j - 1] else 1):
            ops.append(Op("eq" if ref[i - 1] == hyp[j - 1] else "sub", ref[i - 1], hyp[j - 1])); i -= 1; j -= 1
        elif i > 0 and d[i][j] == d[i - 1][j] + 1:
            ops.append(Op("del", ref[i - 1], None)); i -= 1
        else:
            ops.append(Op("ins", None, hyp[j - 1])); j -= 1
    return ops[::-1]


def edit_counts(ref: list, hyp: list) -> dict:
    c = {"sub": 0, "ins": 0, "del": 0, "eq": 0}
    for o in align(ref, hyp):
        c[o.op] += 1
    c["n_ref"] = len(ref)
    c["edits"] = c["sub"] + c["ins"] + c["del"]
    return c


@dataclass
class Span:
    a: list
    b: list
    a_start: int
    left: list
    right: list

    @property
    def kind(self) -> str:
        if self.a and self.b:
            return "sub"
        return "ins" if self.b else "del"


def diff_spans(a: list, b: list, ctx: int = 3, key=None) -> list[Span]:
    ka, kb = (a, b) if key is None else ([key(x) for x in a], [key(x) for x in b])
    ops = align(ka, kb)
    spans, cur, ai, bi = [], None, 0, 0
    for o in ops:
        if o.op == "eq":
            if cur is not None:
                spans.append(cur); cur = None
            ai += 1; bi += 1
            continue
        if cur is None:
            cur = Span([], [], ai, a[max(0, ai - ctx):ai], [])
        if o.ref is not None:
            cur.a.append(a[ai]); ai += 1
        if o.hyp is not None:
            cur.b.append(b[bi]); bi += 1
    if cur is not None:
        spans.append(cur)
    for s in spans:
        end = s.a_start + len(s.a)
        s.right = a[end:end + ctx]
    return spans
