import importlib.util, json, os, statistics, sys, time
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
H = os.path.dirname(os.path.abspath(__file__)); URL = os.environ.get("TTS_URL", "ws://100.100.0.10:8098/ws")
old = load("tts_old", H + "/tts_old.py").RemoteTTS(url=URL, ping_s=60)
new = load("tts_new", H + "/tts_new.py").RemoteTTS(url=URL, ping_s=60)
for t in (old, new):
    list(t.generate_audio_stream(None, "Ready."))
res = {"old": [], "new": []}; srv = {"old": [], "new": []}; err = {"old": [], "new": []}
N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
for i in range(N):
    for name, t, kw in (("old", old, {}), ("new", new, {"utt": f"v4bB-{i}", "src": "test"}))[:: 1 if i % 2 else -1]:
        try:
            for ch in t.generate_audio_stream(None, "Okay, I think that works for me.", **kw):
                pass
            e = t.log[-1]
            res[name].append(e["first_ms"]); srv[name].append(e["server_first_ms"])
        except Exception as ex:
            err[name].append(type(ex).__name__)
def q(v, p): v = sorted(v); return round(v[min(len(v) - 1, int(p * len(v)))], 1)
for k in res:
    print(k, json.dumps({"client_first_ms": {"n": len(res[k]), "p50": q(res[k], .5), "p90": q(res[k], .9)},
                         "server_first_ms": {"p50": q(srv[k], .5), "p90": q(srv[k], .9)}, "errors": err[k]}))
old.close(); new.close()
