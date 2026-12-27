# PromptCoach

PromptCoach is a macOS menu-bar app that helps a non-native English writer send clearer prompts to AI coding agents. It watches the text field you type into (terminals, Slack, browsers), and when you pause it shows a small box with a cleaner rewrite. Nothing in your text changes until you press **Use it** (Cmd+Return). The rewrite comes from a small language model on your own network. The repository also holds the lab that trains and gates new versions of that model, the dictation (speech-to-text) lab and the voice experiments.

Version: **0.3.0** (27 Dec 2026). History of the project before this version: tag `original-2026-12-27`.

## Architecture

```mermaid
flowchart LR
  subgraph Mac["Mac (this repo: app/)"]
    F["Any text field<br/>(Terminal, Slack, browser)"] -->|Accessibility read,<br/>listen-only key tap| C["CaptureService<br/>trigger on pause"]
    C --> R["OpenAIRewriter<br/>recipe + prompt + glossary hints"]
    R --> G{"Address guard:<br/>home network only?"}
    G -->|no| X["refuse, text unchanged"]
    B["Box: Dismiss / Rewrite / Use it"] -->|Use it| F
    E["Event log<br/>(no text in box_end)"]
  end
  G -->|yes| P["coach_proxy :8085<br/>(serve/proxy)"]
  subgraph PC["GPU PC on the home network (serve/, lab/, pc/)"]
    P --> S1["llama-server slot A"]
    P --> S2["llama-server slot B"]
    N["Nightly lab: harvest, teacher, SFT LoRA,<br/>eval, gate, ledger"] -.->|only if the gate passes| P
  end
  P -->|streamed rewrite| B
  B --> E
  E -.->|harvest| N
```

More: [docs/architecture.md](docs/architecture.md).

## What is in the repo

| Path | What it is |
|---|---|
| `app/` | The macOS app (Swift package: `CoachCore` library, `PromptCoach` app, `coachdemo` CLI, 471 unit tests) |
| `lab/` | Text model lab: harvest, clean, datasets, teacher, LoRA training, evaluation, gate, promotion ledger, prompts, recipes, glossary |
| `serve/` | Serving on the PC: blue-green proxy, llama-server scripts, latency and failover tools |
| `ops/`, `tools/`, `download/` | Operations scripts, the `coach` command, PC download helpers |
| `asr/` | Dictation (speech-to-text) lab |
| `hammerspoon/` | Dictation hotkey and HUD for Hammerspoon |
| `voice/` | Voice experiments: live voice rewriter and TTS (`voice-live`), nightly voice training (`voice-improve`) |
| `pc/` | PC-only scripts that were not in the Mac tree |
| `docs/` | Architecture, privacy, evaluation, training |

## Set up the server address first

The repository ships with **no server address**. Until you set one, the app's box says "Server not configured: set serverURL in ~/.config/prompt-coach/config.json" and `tools/coach try` prints "server not configured". Nothing is sent anywhere.

```bash
git clone https://github.com/modimorph/promptcoach.git
cd promptcoach
mkdir -p ~/.config/prompt-coach
cp app/config.example.json ~/.config/prompt-coach/config.json
```

If you install over an older build, create this file first: older builds had the address compiled in, so the file may not exist, and a build from this repository rewrites nothing without it.

Then edit `serverURL` in that file: your model server on the home network (for example `http://gpu-pc.local:8085/v1`), or `http://127.0.0.1:8099/v1` for the mock server below. Every key is in `app/Sources/CoachCore/Config.swift`.

## Build (5 minutes)

Requirements: macOS 13 or later, Xcode 16 or the Swift 6 toolchain (`swift --version`), Python 3.11 or later for the lab tests.

```bash
cd app
swift build
```

The app reads its prompts, recipes and glossary from `~/cluster/prompt-coach/lab`. Either clone the repo to `~/cluster/prompt-coach`, or link it there:

```bash
mkdir -p ~/cluster && ln -s "$(cd .. && pwd)" ~/cluster/prompt-coach
```

## Test

```bash
swift test                         # in app/: 471 tests, 2 skipped (live-only)
```

If you did not link the repo to `~/cluster/prompt-coach`, point the tests at the clone instead (this is what the CI workflow does):

```bash
mkdir -p /tmp/pc-home/cluster && ln -sfn "$(cd .. && pwd)" /tmp/pc-home/cluster/prompt-coach
CFFIXED_USER_HOME=/tmp/pc-home swift test
```

Python tests (stdlib plus pytest only):

```bash
cd ..                              # repo root
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
(cd lab && ../.venv/bin/python -m pytest -q)                 # 170 passed (168 and 2 skipped without gitleaks)
(cd asr && ../.venv/bin/python -m pytest -q)                 # 33 passed, 2 skipped
(cd voice/voice-live && ../../.venv/bin/python -m pytest -q tests/test_guard.py tests/test_rw_guard.py)   # 6 passed
```

Optional tools for the skipped tests:

| Test | Needs | Without it |
|---|---|---|
| `lab/tests/test_harvest_clean.py`, two gitleaks tests | [gitleaks](https://github.com/gitleaks/gitleaks) at `~/.local/bin/gitleaks` | skipped: "gitleaks not installed" |
| `asr/tests/test_mlx_export.py` | the `mlx-audio` uv tool and the MLX base model `mlx-community/Qwen3-ASR-1.7B-8bit` in the Hugging Face cache | skipped: "MLX base model ... not in the Hugging Face cache" |
| `asr/tests/test_metrics.py`, one test | `jiwer` | skipped |

The rest of the Python code (`ops/`, `serve/`, `voice/voice-improve`) needs PyTorch, NumPy or a GPU PC and has no CI.

## Run without a model (2 minutes)

The mock server fixes a few typos and answers like an OpenAI-compatible server, so you can see the full flow without a GPU:

```bash
python3 app/tools/mock_server.py --port 8099 &
(cd app && swift run coachdemo)    # typed, pasted and approved scenarios against 127.0.0.1:8099
kill %1
```

## Run for real

1. Serve a model on a machine in your home network with an OpenAI-compatible API. The tested setup is `llama-server` (llama.cpp) with Qwen3.5-4B Q4_K_M on an RTX 4090, behind `serve/proxy/coach_proxy.py` on port 8085 (scripts in `serve/pc/`).
2. Point `serverURL` in `~/.config/prompt-coach/config.json` at it (see "Set up the server address first").
3. Build, sign and install: `app/build_app.sh --open`. The signing identity comes from `SIGN_IDENTITY` or `app/tools/make_signing_identity.sh` (Developer ID, then Apple Development, else a local self-signed one).
4. Grant Accessibility and Input Monitoring when the onboarding window asks.
5. Type in a terminal or Slack in English and pause for 2 s. Undo the install: `app/tools/rollback.sh`.

`tools/coach` wraps the daily commands (`coach status`, `coach try "text"`, `coach doctor`, `coach approval`, `coach rollback`). Each has `--help`.

## Configure

| Setting | Where | Default |
|---|---|---|
| Server, model, endpoints and failover | `serverURL`, `model`, `endpoints`, `failoverTimeoutSec` in `config.json` | no server (the box says "Server not configured"), model `coach`, failover after 2.5 s |
| Prompt recipe | `recipe` (`c2`, `v10`, `v9`, `v0`), files in `lab/recipes/` and `lab/prompts/` | `c2` |
| When the box opens | `trigger.pauseMs`, `trigger.minWords`; menu "Show automatically in <app>" | 2 s pause; automatic box only in terminals and Slack, English only |
| Box extras | menu "Box extras": chat context, shortcut line, box stays open | off |
| Glossary hints | `glossaryHints`, files in `lab/glossary/` | on, at most 2 hints |
| API key | environment variable only | none |

Addresses: the app sends text only to the home network: private IPv4 ranges (10/8, 127/8, 172.16/12, 192.168/16, 100.64/10) and the names `localhost`, `*.local`, `*.ts.net`. Any other address, including redirects, is refused and the box says so. No environment variable can set an address.

## Limits (stated honestly)

- **Quality:** the live model (recipe `c2` on the 4B) gave 12 of 20 rewrites that both judges call perfect (nothing lost, nothing invented) on the first sealed exam of real prompts, and 8 of 20 on a second, newer sealed exam. The bars were 18 and 16 of 20. A hybrid with a large cloud model reached 15 of 20 on the first exam but sends text off the home network, so it is not used. See [docs/evaluation.md](docs/evaluation.md).
- **No Mac-only model:** the app needs the model server on another machine. With that machine off or unreachable, there is no rewrite (the box says so). A local Mac server manager exists (`localServer` in `config.json`, bound to 127.0.0.1) but ships off and no Mac-only model passed a test.
- **Trained models:** no LoRA has passed the promotion gate; the served model is the base model. The training trial of 27 Dec 2026 (SFT LoRA) also got 8 of 20 on the second exam and is not live. See [docs/training.md](docs/training.md).
- **Install path:** the app reads prompts, recipes and glossary from `~/cluster/prompt-coach`.
- **Glossary:** the shipped glossary has neutral, generated triggers, because the original triggers were the owner's own phrasing. Build your own with `tools/glossary.py`.
- **Untested on this build (0.3.0):**
  - The Ctrl+J fallback (`claudeCodeFallbackLines`): off by default, because its stop-midway test has not run.
  - Lines starting with "/" or "!" inside a Claude Code rewrite with real keys (seen kept only in tmux tests).
  - The Orca terminal live; History, Diff and Collapse with a physical mouse click (tested by Accessibility press only); box extras in real use; how many of 50 rapid presses reached the model.
  - Not run live: fast double presses during a running rewrite, very long text, PC unreachable, a second display in the real app (covered only by the box test).
- **Tested live on this build:** a repeated Cmd+Return after Use it (0.1 to 8 s, short and long text, Terminal and Claude Code): nothing submitted, text inserted once.
- **Known issues:** Enter pressed while a clipboard write runs (about the first second after Use it) can submit the old, cut text; typing on turns the box into "listening" instead of hiding it; some new versions differ only slightly from the last one.

## Privacy

No typed or dictated text, test sets built from it, audio, model weights, keys or addresses are in this repository or its history. Text in tests and examples is invented. Details and the method used to check it: [docs/privacy.md](docs/privacy.md).

## Continuous integration

`.github/workflows/ci.yml` builds the app and runs the Swift and Python tests. It starts **only by hand** (Actions tab, "CI", Run workflow), because macOS runners on private repositories use paid minutes at a higher rate. Nothing runs on push or pull request.

## Licence

All rights reserved. See [LICENSE](LICENSE).
