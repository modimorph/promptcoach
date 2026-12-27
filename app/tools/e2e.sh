#!/bin/bash
set -e
APP="$(cd "$(dirname "$0")/.." && pwd)"
LAB="$APP/../lab"
PY="${PY:-/opt/homebrew/bin/python3.13}"
W="$(mktemp -d /tmp/pc-e2e.XXXXXX)"
trap 'kill $MOCK 2>/dev/null; rm -rf "$W"' EXIT
cd "$APP"; swift build -q
echo "== 0. release binary has no fixture text"
swift build -c release -q && tools/release_guard.sh .build/release/PromptCoach
python3 tools/mock_server.py --port 0 > "$W/mock.out" & MOCK=$!
for _ in $(seq 50); do grep -q PORT "$W/mock.out" && break; sleep 0.1; done
PORT=$(awk '/PORT/{print $2}' "$W/mock.out")
mkdir -p "$W/data" "$W/pcincoming" "$W/tx"
echo "== 0b. box never closes by itself (real PopupController)"
.build/debug/PromptCoach --box-test | tail -3 | grep -q "BOX PASS" || { echo "FAIL box-test"; exit 1; }
echo "box-test PASS"
echo "== 0c. history window + stale-state checks (real window, fixture log in /tmp)"
.build/debug/PromptCoach --history-test | tail -1 | grep -q "HISTORY PASS" || { echo "FAIL history-test"; exit 1; }
echo "history-test PASS"
echo "== 1. demo scenarios (stream:true) -> $W/data/events.jsonl"
.build/debug/coachdemo --url "http://127.0.0.1:$PORT/v1" --log "$W/data/events.jsonl" | grep -E "^==|trigger|rewrite :|presses|no popup"
N=$(wc -l < "$W/data/events.jsonl" | tr -d ' '); echo "events written: $N"
[ "$N" = 8 ] || { echo "FAIL expected 8 lines (7 events + 1 post_edit correction)"; exit 1; }
python3 - "$W/data/events.jsonl" <<'PY' || exit 1
import json, sys
L = [json.loads(l) for l in open(sys.argv[1])]
e = [x for x in L if x.get("trigger") == "selection"]
assert len(e) == 1, e
e = e[0]
assert e["original"] == "we also have the tool redo wording [Image #2] the text I chose", e["original"]
assert "[Image #2]" in e["rewrite"] and e["rewrite"].count("[Image #2]") == 1, e["rewrite"]
b = [s for s in e["spans"] if s["kind"] == "bracket"]
assert len(b) == 1 and e["original"][b[0]["start"]:b[0]["end"]] == "[Image #2]", e["spans"]
assert "Hello team" not in e["rewrite"] and "Thanks" not in e["rewrite"], "text outside the selection leaked into the rewrite"
assert e["segments"] and all("[Image" not in s["original"] for s in e["segments"]), e["segments"]
print("selection OK: only the selection rewritten, [Image #2] locked:", e["rewrite"])
PY
python3 - "$W/data/events.jsonl" <<'PY' || exit 1
import json, sys
L = [json.loads(l) for l in open(sys.argv[1])]
v = [x for x in L if x.get("versions")]
assert len(v) == 1, v
e = v[0]; vs = e["versions"]
assert len(vs) == 2 and e["approved_version"] == 1 and e["decision"] == "approve", e
assert vs[0]["text"] != vs[1]["text"] and vs[1]["text"].startswith("Alternatively"), vs   # the mock saw "different phrasing"
assert e["rewrite"] == vs[0]["text"] == e["final_text"] and vs[1]["temperature"] == 0.9 and isinstance(vs[1]["seed"], int) and [x["prompt_version"] for x in vs] == ["v9", "v9"] and e["prompt_version"] == "v9", e
pairs = [(vs[e["approved_version"] - 1]["text"], r["text"]) for i, r in enumerate(vs) if i != e["approved_version"] - 1]
assert len(pairs) == 1
print("versions OK: 2 versions logged, version 1 approved, preference pair chosen/rejected built:", pairs[0])
PY
python3 - "$W/data/events.jsonl" <<'PY' || exit 1
import json, sys
L = [json.loads(l) for l in open(sys.argv[1])]
d = [x for x in L if x["original"].startswith("check the render queue")]
assert len(d) == 1 and d[0]["source"] == "stt" and d[0]["decision"] == "approve" and not d[0].get("spans"), d
assert not any("stack trace" in x["original"] for x in L), "human paste during dictation was captured"
print("double-Shift dictation OK: source=stt, approved; human paste during recording not captured")
PY
python3 - "$W/data/events.jsonl" <<'PY' || exit 1
import json, sys
L = [json.loads(l) for l in open(sys.argv[1])]
e = [x for x in L if x.get("spans") and x.get("trigger") != "selection"][-1]
assert [s["kind"] for s in e["spans"]] == ["pasted", "typed"], e["spans"]
p = e["spans"][0]; assert e["rewrite"][p["start"]:p["end"]] == e["original"][p["start"]:p["end"]] == "pasted words here", e["rewrite"]
assert e["segments"] and e["segments"][0]["original"] == "and then I typed more words", e["segments"]
print("span provenance OK: pasted span verbatim in the rewrite, segments logged:", e["segments"][0]["rewrite"])
PY
N=7
echo "== 2. lab schema validate"
(cd "$LAB" && "$PY" -m coachlab.schema validate "$W/data/events.jsonl")
echo "== 2b. new fields present (time_to_action_ms, arm, explore on every line; post_edit on exactly one line)"
"$PY" - "$W/data/events.jsonl" <<'PYEOF'
import json, sys
L = [json.loads(l) for l in open(sys.argv[1])]
for e in L:
    assert isinstance(e.get("time_to_action_ms"), int) and e["time_to_action_ms"] > 0, ("time_to_action_ms", e["id"])
    assert e.get("arm") in ("champion", "challenger", "base"), ("arm", e.get("arm"))
    assert isinstance(e.get("explore"), bool), ("explore", e["id"])
pe = [e for e in L if "post_edit" in e]
assert len(pe) == 1 and pe[0]["decision"] == "approve" and pe[0]["post_edit"] != pe[0]["rewrite"], "post_edit line"
first = [e for e in L if e["id"] == pe[0]["id"]]
assert len(first) == 2 and first[1]["ts"] > first[0]["ts"], "correction has same id and later ts"
assert any(e["arm"] == "challenger" and e["explore"] is True for e in L), "arm/explore from server header not used"
assert any(e["arm"] == "champion" and e["explore"] is False for e in L), "config fallback not used"
print("new fields OK: tta on %d lines, post_edit on 1, header arm + config arm both seen" % len(L))
PYEOF
echo "== 3. sync_events.sh --dry-run"
bash tools/sync_events.sh --dry-run "$W/data/events.jsonl" "$W/pcincoming/events.jsonl"
[ ! -e "$W/pcincoming/events.jsonl" ] || { echo "FAIL dry-run wrote a file"; exit 1; }
bash tools/sync_events.sh "$W/data/events.jsonl" "$W/pcincoming/events.jsonl" && cmp "$W/data/events.jsonl" "$W/pcincoming/events.jsonl" && echo "local (non-dry) copy identical"
echo "== 4. lab harvest + clean (temp config, empty transcripts)"
cat > "$W/lab.toml" <<TOML
$(cat "$LAB/config.toml")
TOML
export COACH_CONFIG="$W/lab.toml" COACH_DATA_DIR="$W/data" COACH_STATE_DIR="$W/state" COACH_EVENTS_DIR="$W/data/events"
sed -i '' "s#^transcripts_glob.*#transcripts_glob = \"$W/tx/**/*.jsonl\"#" "$W/lab.toml"
(cd "$LAB" && "$PY" -m coachlab.harvest --config "$W/lab.toml" && "$PY" -m coachlab.clean --config "$W/lab.toml")
H=$(wc -l < "$W/data/harvest/events.jsonl" | tr -d ' '); C=$(wc -l < "$W/data/clean/events.jsonl" | tr -d ' ')
echo "events: written $N, harvested $H, cleaned $C"
grep -q '"decision": *"edit"' "$W/data/harvest/events.jsonl" && echo "lab turned approve + post_edit into an edit" || { echo "FAIL lab did not produce an edit"; exit 1; }
[ "$H" = "$N" ] && [ "$C" = "$N" ] && echo "E2E PASS" || { echo "E2E FAIL"; exit 1; }
