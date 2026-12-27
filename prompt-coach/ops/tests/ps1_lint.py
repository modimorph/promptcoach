#!/usr/bin/env python3
import re, sys

def scan(src: str):
    errs, stack, i, n, line = [], [], 0, len(src), 1
    pairs = {")": "(", "}": "{", "]": "["}
    while i < n:
        c = src[i]
        if c == "\n": line += 1; i += 1; continue
        if src.startswith("<#", i):
            j = src.find("#>", i)
            if j < 0: errs.append(f"{line}: unclosed block comment"); break
            line += src.count("\n", i, j); i = j + 2; continue
        if c == "#":
            j = src.find("\n", i); i = n if j < 0 else j; continue
        if src.startswith("@'", i) or src.startswith('@"', i):
            q = src[i + 1]; j = src.find("\n" + q + "@", i)
            if j < 0: errs.append(f"{line}: unclosed here-string"); break
            line += src.count("\n", i, j + 1); i = j + 3; continue
        if c in "'\"":
            j = i + 1
            while j < n:
                if src[j] == c:
                    if j + 1 < n and src[j + 1] == c: j += 2; continue
                    break
                if c == '"' and src[j] == "`": j += 2; continue
                j += 1
            if j >= n: errs.append(f"{line}: unclosed {c} string"); break
            line += src.count("\n", i, j); i = j + 1; continue
        if c == "`": i += 2; continue
        if c in "({[": stack.append((c, line))
        elif c in ")}]":
            if not stack or stack[-1][0] != pairs[c]: errs.append(f"{line}: unmatched {c}")
            else: stack.pop()
        i += 1
    errs += [f"{l}: unclosed {c}" for c, l in stack]
    names = {}
    for m in re.finditer(r"\$([A-Za-z_][A-Za-z0-9_]*)", src):
        v = m.group(1); names.setdefault(v.lower(), set()).add(v)
    errs += [f"variables differ only by case: {sorted(s)}" for s in names.values() if len(s) > 1]
    for m in re.finditer(r"@\(([^()]*)\)", src):
        if re.search(r",\s*[^,()]*\+", m.group(1)): errs.append(f"comma binds tighter than + in @({m.group(1)[:40]}): wrap elements in ( )")
    return errs

rc = 0
for f in sys.argv[1:]:
    e = scan(open(f, encoding="utf-8-sig").read())
    print(("ok   " if not e else "FAIL ") + f + ("" if not e else "\n  " + "\n  ".join(e)))
    rc |= bool(e)
sys.exit(rc)
