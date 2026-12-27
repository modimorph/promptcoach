#!/usr/bin/env python3
import datetime as dt
import json
import os
import socket
import subprocess
import sys
import urllib.request

PC, PORT = "100.100.0.10", 8085
STATE = os.path.expanduser("~/.config/prompt-coach/alert-state.json")
DOWN_AFTER_S = 600
QUIET = (0, 8)
EXPECTED_DOWN = (23 * 60 + 55, 8 * 60 + 30)
EXPECTED_UP = 8 * 60


def probe(host=PC):
    pc = srv = False
    try:
        socket.create_connection((host, 22), 5).close()
        pc = True
    except OSError:
        pass
    try:
        with urllib.request.urlopen(f"http://{host}:{PORT}/health", timeout=6) as r:
            srv = r.status == 200
    except Exception:       # noqa: BLE001
        pass
    return pc, srv


def quiet(now: dt.datetime) -> bool:
    return QUIET[0] <= now.hour < QUIET[1]


def expected_down(now: dt.datetime) -> bool:
    m = now.hour * 60 + now.minute
    return m >= EXPECTED_DOWN[0] or m < EXPECTED_DOWN[1]


def load(path=STATE):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return {}


def save(st, path=STATE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    json.dump(st, open(tmp, "w"))
    os.replace(tmp, path)


def decide(st: dict, pc: bool, srv: bool, now: dt.datetime) -> tuple[dict, list[str]]:
    st = dict(st)
    msgs = []
    ok = pc and srv
    what = "PC unreachable" if not pc else f"coach server :{PORT} not answering"
    if not ok and expected_down(now):
        if not st.get("alerted"):
            st.pop("down_since", None)
            st["boot_wait"] = True
        if st.get("pending") == "down":
            st["pending"] = None
    elif not ok:
        if st.pop("boot_wait", False) and "down_since" not in st:
            what = "PC not up by 08:30 (expected 08:00)" if not pc else what
            st["down_since"] = now.replace(hour=EXPECTED_UP // 60, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")
        st.setdefault("down_since", now.isoformat(timespec="seconds"))
        st["what"] = what
        if st.get("pending") == "recovered":
            st["pending"] = None
        since = dt.datetime.fromisoformat(st["down_since"])
        if not st.get("alerted") and st.get("pending") != "down" and (now - since).total_seconds() >= DOWN_AFTER_S:
            st["pending"] = "down"
    else:
        st.pop("boot_wait", None)
        if st.get("pending") == "down":
            st["pending"] = None
            st.pop("down_since", None)
        elif st.get("alerted"):
            st["pending"] = "recovered"
        else:
            st.pop("down_since", None)
        st["what"] = ""
    if st.get("pending") and not quiet(now):
        since = dt.datetime.fromisoformat(st["down_since"]) if st.get("down_since") else now
        mins = int((now - since).total_seconds() // 60)
        if st["pending"] == "down":
            msgs.append(f"Prompt Coach: {st['what']} since {since:%H:%M} ({mins} min). The app cannot rewrite. Check the PC.")
            st["alerted"] = True
        else:
            msgs.append(f"Prompt Coach: recovered. PC and server :{PORT} answer again (down {mins} min).")
            st.update(alerted=False)
            st.pop("down_since", None)
        st["pending"] = None
    return st, msgs


def keychain(name):
    r = subprocess.run(["security", "find-generic-password", "-s", name, "-w"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def send(text: str) -> bool:
    tok, uid = keychain("telegram-bot-token"), keychain("telegram-bot-userid")
    if not tok or not uid:
        print("telegram: Keychain entry missing", file=sys.stderr)
        return False
    cfg = f'url = "https://api.telegram.org/bot{tok}/sendMessage"\n'
    r = subprocess.run(["curl", "-sS", "--max-time", "20", "-K", "-", "--form-string", f"chat_id={uid}",
                        "--form-string", f"text={text}", "-o", "/dev/null", "-w", "%{http_code}"],
                       input=cfg, capture_output=True, text=True)
    print("telegram http", r.stdout.strip() or r.stderr.strip()[:80].replace(tok, "***"))
    return r.stdout.strip() == "200"


def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    now = dt.datetime.now().astimezone()
    if "--test" in a:
        return 0 if send(f"Prompt Coach alert test {now:%H:%M}. This is the one test message; real alerts follow the 10 min rule.") else 1
    pc, srv = probe()
    st, msgs = decide(load(), pc, srv, now)
    print(f"{now:%F %T} pc={pc} server={srv} down_since={st.get('down_since')} alerted={st.get('alerted')} pending={st.get('pending')}")
    if "--status" in a:
        return 0
    for m in msgs:
        if "--dry" in a:
            print("would send:", m)
        elif not send(m):
            return 1
    if "--dry" not in a:
        save(st)
    return 0


if __name__ == "__main__":
    sys.exit(main())
