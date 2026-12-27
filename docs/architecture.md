# Architecture

PromptCoach has three parts: the Mac app that captures text and shows the box, a model server on a GPU PC in the home network, and a lab on that PC that tries to train a better model every night and promotes it only through a gate. Dictation (speech to text) and voice (text to speech) are separate experiments that share the PC.

## Runtime path of one rewrite

```mermaid
sequenceDiagram
  participant U as Writer
  participant F as Text field (any app)
  participant A as PromptCoach.app
  participant P as coach_proxy :8085 (PC)
  participant L as llama-server slot (PC)
  U->>F: types
  A->>F: reads value (Accessibility), listens to keys (no blocking)
  A->>A: pause of 2 s, enough words, app allowed, English
  A->>A: build request: recipe prompt, length line, glossary hints
  A->>A: address guard (home network only)
  A->>P: POST /v1/chat/completions (stream)
  P->>L: forward to the active slot
  L-->>A: tokens
  A->>U: box with the rewrite (diff, history, versions)
  U->>A: Use it (Cmd+Return)
  A->>F: replaces only the captured text, checks it again first
  A->>A: logs box_end (no text) and the event
```

## Mac app (`app/`)

| Module | Role |
|---|---|
| `CoachCore/InputTracker`, `Trigger`, `ListenMachine`, `AutoShow` | Decide when the box opens: pause, minimum words, per-app switch, English only, terminals and Slack by default |
| `CoachCore/Provenance`, `TerminalGuard`, `ClipboardGuard` | Know which part was typed, pasted or produced by the terminal; never rewrite screen output or pasted logs |
| `CoachCore/Recipe`, `PromptStore`, `RewriteOptions`, `Glossary` | Build the request: per-type prompt (chat, request, long), few-shot examples, length line, up to 2 glossary hints |
| `CoachCore/RewriteClient`, `Failover`, `LocalServer` | Stream from the first endpoint that answers; ordered failover; address guard; optional local server (off) |
| `CoachCore/Replace`, `EditorBridge`, `Selection` | Write the approved text back: Accessibility, editor bridge for Claude Code's Ctrl+G file, selection-only replace |
| `CoachCore/EventLog`, `History` | Event log for the lab and the approval report; `box_end` events carry no text |
| `PromptCoach/AppController`, `Popup`, `DiffRenderer` | Menu bar, box, keys, diff, history window |
| `PromptCoach/BoxTest`, `LiveDriver` | Self-tests (`--box-test`) and a live test driver |
| `coachdemo` | Headless demo and helpers for shell tests (`app/tools/*.sh`) |

Files the app reads and writes (paths are fixed in the code):

| Path | Content |
|---|---|
| `~/.config/prompt-coach/config.json` | Settings (`Config.swift`) |
| `~/cluster/prompt-coach/lab/{prompts,recipes,glossary}` | Prompt files, recipes, glossary (from this repo) |
| `~/cluster/prompt-coach/data/events.jsonl` | Popup events, including original and rewrite text: stays on the Mac, never in the repo |
| `~/cluster/prompt-coach/logs/` | Debug log, `spec-metrics.jsonl` (`box_end`, no text), bounded in size |

## Serving on the PC (`serve/`)

- Two `llama-server` slots (ports 8086 and 8087) serve the same GGUF model. `serve/proxy/coach_proxy.py` on port 8085 sends traffic to the active slot and switches when it fails (blue-green, `serve/pc/coach-bluegreen.ps1`).
- A watchdog task restarts a dead slot; `coach stop-server` frees the GPU and keeps it off.
- Speed on the RTX 4090 (quiet server, 27 short prompts, recipe c2): median 302 ms for a short rewrite, first token under 215 ms.

## Lab on the PC (`lab/`)

The nightly chain is `lab/coachlab/pc_stages.py`:

```mermaid
flowchart LR
  I[inputs: harvested prompts and popup events] --> RC[recal] --> RG[regate] --> T[teacher: 27B writer rewrites] --> D[datasets: SFT, KTO, DPO] --> CA[choose arm] --> TR[train LoRA] --> EG[eval_gen on the golden set] --> J[judge] --> DE[decide: gate] --> RP[report]
```

Details: [training.md](training.md) and [evaluation.md](evaluation.md).

## Dictation and voice

- `hammerspoon/init.lua`: double Shift starts and stops dictation; audio goes to a Qwen3-ASR-1.7B server (`asr/`, port 8790, Mac mlx-audio or the PC); the text is pasted into the focused field and can then go through PromptCoach.
- `voice/voice-live`: a live voice rewriter (`voice-rw`, port 8097) and Kyutai Pocket TTS with a voice embedding (port 8098) on the PC.
- `voice/voice-improve`: the nightly voice queue (rewriter QLoRA, TTS LoRA, ASR LoRA, evaluation and gates).
- State on 27 Dec 2026: dictation server not running; TTS running on the PC but not reachable from the Mac. These are experiments, not part of the 0.3.0 app.
