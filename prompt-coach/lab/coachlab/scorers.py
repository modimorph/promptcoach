from __future__ import annotations

import json
import re
import urllib.request

JUDGE_SYS = """You compare two rewrites of the same original text, written by a non-native English speaker for an AI coding agent.
Pick the rewrite that (1) keeps the original meaning, facts, paths, code and intent exactly, (2) is clearer and more correct English, (3) does not add content. Meaning comes first.
Return only JSON: {"winner": "A" | "B" | "tie"}"""


def judge_prompt(inp: str, a: str, b: str) -> str:
    return f"ORIGINAL:\n{inp}\n\nREWRITE A:\n{a}\n\nREWRITE B:\n{b}"


def parse_winner(txt: str) -> str:
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S)
    m = re.search(r"\{.*?\}", txt, re.S)
    try:
        w = json.loads(m.group(0))["winner"].strip().upper() if m else ""
    except Exception:
        w = ""
    return {"A": "A", "B": "B"}.get(w, "tie")


class RealScorers:
    def __init__(self, emb_model: str, nli_model: str, judge_url: str, judge_model: str = "writer", device: str = "cuda"):
        self.emb_name, self.nli_name, self.judge_url, self.judge_model, self.device = emb_model, nli_model, judge_url, judge_model, device
        self._emb = self._nli = None
        self._cache = {}

    def _load(self):
        if self._emb is None:
            from sentence_transformers import CrossEncoder, SentenceTransformer
            self._emb = SentenceTransformer(self.emb_name, device=self.device)
            self._nli = CrossEncoder(self.nli_name, device=self.device)
            labels = {v.lower(): int(k) for k, v in self._nli.model.config.id2label.items()}
            self._ent = labels.get("entailment", labels.get("entail", 1))

    def meaning(self, a: str, b: str) -> dict:
        key = (a, b)
        if key in self._cache:
            return self._cache[key]
        self._load()
        from sentence_transformers.util import cos_sim
        e = self._emb.encode([a, b], convert_to_tensor=True, normalize_embeddings=True)
        probs = self._nli.predict([(a, b), (b, a)], apply_softmax=True)
        out = {"emb": float(cos_sim(e[0], e[1])), "nli_fwd": float(probs[0][self._ent]), "nli_bwd": float(probs[1][self._ent])}
        self._cache[key] = out
        return out

    def judge(self, inp: str, a: str, b: str) -> str:
        return http_judge(self.judge_url, self.judge_model, inp, a, b)


def http_judge(url: str, model: str, inp: str, a: str, b: str) -> str:
    body = {"model": model, "temperature": 0.0, "max_tokens": 64, "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": JUDGE_SYS}, {"role": "user", "content": judge_prompt(inp, a, b)}]}
    req = urllib.request.Request(url.rstrip("/") + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    txt = json.loads(urllib.request.urlopen(req, timeout=300).read())["choices"][0]["message"]["content"]
    return parse_winner(txt)


def judge_panel(cfg: dict) -> dict:
    js = [j for j in cfg.get("judges", []) if j.get("enabled", True)]
    if not js:
        js = [{"name": "writer", "family": cfg["gate"].get("teacher_family", "qwen"), "url": cfg["teacher"]["base_url"], "model": cfg["teacher"]["model"]}]
    return {j["name"]: {"family": j["family"], "url": j["url"],
                        "fn": (lambda u, m: (lambda inp, a, b: http_judge(u, m, inp, a, b)))(j["url"], j.get("model", j["name"]))} for j in js}


class Recorder:
    def __init__(self, sc, panel: dict, grammar=None, check=None):
        self.sc, self.log = sc, {"meaning": {}, "grammar": {}, "judge": {}}
        self._check = check or (lambda: None)
        self.panel = {n: {**j, "fn": self._wrap(n, j["fn"])} for n, j in panel.items()}
        self._g = grammar
        if grammar is not None:
            self.grammar = self._grammar

    def _wrap(self, name, fn):
        def f(inp, a, b):
            self._check()
            v = fn(inp, a, b)
            self.log["judge"][json.dumps([name, inp, a, b])] = v
            return v
        return f

    def meaning(self, a, b):
        self._check()
        v = self.sc.meaning(a, b)
        self.log["meaning"][json.dumps([a, b])] = v
        return v

    def judge(self, inp, a, b):
        return next(iter(self.panel.values()))["fn"](inp, a, b)

    def _grammar(self, text):
        self._check()
        v = self._g.count(text)
        self.log["grammar"][text] = v
        return v


class Replay:
    def __init__(self, log: dict, panel_meta: dict):
        self.log = log
        self.panel = {n: {"family": m["family"], "fn": (lambda name: (lambda inp, a, b: self.log["judge"][json.dumps([name, inp, a, b])]))(n)}
                      for n, m in panel_meta.items()}
        if log.get("grammar"):
            self.grammar = lambda text: self.log["grammar"][text]

    def meaning(self, a, b):
        return self.log["meaning"][json.dumps([a, b])]

    def can_judge(self, inp: str, x: str, y: str) -> bool:
        return x.strip() == y.strip() or all(json.dumps([n, inp, a, b]) in self.log["judge"] for n in self.panel for a, b in ((x, y), (y, x)))

    def judge(self, inp, a, b):
        return next(iter(self.panel.values()))["fn"](inp, a, b)
