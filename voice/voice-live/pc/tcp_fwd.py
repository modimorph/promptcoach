#!/usr/bin/env python3
import asyncio, socket, sys


async def pipe(r, w):
    try:
        while True:
            b = await r.read(65536)
            if not b:
                break
            w.write(b)
            await w.drain()
    except Exception:
        pass
    finally:
        try:
            w.close()
        except Exception:
            pass


async def main(lh, lp, th, tp):
    async def handle(cr, cw):
        try:
            sr, sw = await asyncio.wait_for(asyncio.open_connection(th, tp), 3)
        except Exception:
            cw.close()
            return
        for w in (cw, sw):
            s = w.get_extra_info("socket")
            if s is not None:
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        await asyncio.gather(pipe(cr, sw), pipe(sr, cw))
    srv = await asyncio.start_server(handle, lh, lp)
    print(f"fwd {lh}:{lp} -> {th}:{tp}", flush=True)
    async with srv:
        await srv.serve_forever()


if __name__ == "__main__":
    (lh, lp), (th, tp) = (x.rsplit(":", 1) for x in sys.argv[1:3])
    asyncio.run(main(lh, int(lp), th, int(tp)))
