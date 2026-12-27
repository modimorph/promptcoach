import asyncio, http.client, json, struct, sys, time, statistics as st
H, P, N = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
S = ["Hey, Alex, I have a question.", "So how would you say the performance is going this quarter?", "Are you there?",
     "I don't know how to say that we are using the right procedure.", "We're going to get it done by Friday, but it's a lot of work.",
     "Thanks everyone, let's move to the next topic.", "Could you share your screen, please?", "Okay, let me check and come back to you."]
res = {"http_fresh": [], "http_keep": [], "ws": []}
keep = http.client.HTTPConnection(H, P, timeout=10)
def http_once(c):
    t0 = time.perf_counter(); c.request("POST", "/tts", json.dumps({"text": txt}), {"Content-Type": "application/json"})
    r = c.getresponse(); first = None; n = 0
    while True:
        b = r.read1(65536) if hasattr(r, "read1") else r.read(4096)
        if not b: break
        if first is None: first = (time.perf_counter() - t0) * 1e3
        n += len(b)
    return first, (time.perf_counter() - t0) * 1e3, n
async def main():
    global txt
    import websockets
    ws = await websockets.connect(f"ws://{H}:{P}/ws", max_size=None)
    for i in range(N):
        txt = S[i % len(S)]
        c = http.client.HTTPConnection(H, P, timeout=10); res["http_fresh"].append(http_once(c)[0]); c.close()
        await asyncio.sleep(0.3)
        global keep
        try:
            res["http_keep"].append(http_once(keep)[0])
        except Exception as e:
            print("keep err", type(e).__name__); keep.close(); keep = http.client.HTTPConnection(H, P, timeout=10); res["http_keep"].append(http_once(keep)[0])
        await asyncio.sleep(0.3)
        t0 = time.perf_counter(); await ws.send(json.dumps({"id": i, "text": txt})); first = None
        while True:
            m = await ws.recv()
            if isinstance(m, bytes):
                if first is None: first = (time.perf_counter() - t0) * 1e3
            elif json.loads(m).get("done"): break
        res["ws"].append(first); await asyncio.sleep(0.3)
    await ws.close()
asyncio.run(main())
for k, v in res.items():
    v = sorted(x for x in v if x is not None)
    print(f"{k:11s} n={len(v)} first_ms p50={v[len(v)//2]:.0f} p90={v[int(len(v)*0.9)]:.0f} max={v[-1]:.0f}")
