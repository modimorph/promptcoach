# PromptCoach: the original system (archived 27 Dec 2026)

> Repository version: notes, plans, reports, status and live-test files, logs, run states and agent briefs were left out, code comments and Python docstrings were removed, and the owner appears as "the user". `MANIFEST.md` lists every left-out file. Paths below that point into `docs/`, `reports/`, `state/`, `runs/` or `logs/` refer to the local archive, not to this repository.

PromptCoach is a macOS app that watches what you type (or dictate) into any text field, sends it to a small language model, and shows a box with a cleaner rewrite that you can approve, deny or edit. Around the app sit three model tracks: the text rewriter, speech-to-text (STT) for dictation, and a voice track that rewrites spoken English and speaks it back in a cloned voice (TTS). Each track has a pipeline that collects data, cleans and splits it, trains a LoRA adapter overnight on the home PC (RTX 4090), evaluates it against the raw base model, and promotes it only if it wins.

This repository is the state of all of it before 27 Dec 2026, from the Mac and the PC. Files are the originals except the redacted copies listed in [MANIFEST.md](MANIFEST.md). Private data (typed prompts, recordings, transcripts, datasets built from them, adapters, weights, keys) is not here; the manifest gives its kind, size, record count and checksum so the flow stays readable.

## The flow

```mermaid
flowchart LR
  subgraph MAC["MacBook"]
    A["PromptCoach.app<br/>capture typed text (Accessibility)"] --> E["popup events<br/>approve / deny / edit"]
    D["Hammerspoon double-Shift<br/>dictation"] --> STTS["STT server"]
    T["Claude Code transcripts<br/>(typed part only)"] --> H["harvest.py"]
    E --> H
    H --> C["clean.py<br/>filters, regex + gitleaks redaction, MinHash dedupe"]
    MIC["voice-live mic sessions"] --> MP["mic_push.py (every 120 s)"]
  end
  subgraph PC["PC, RTX 4090, WSL"]
    C -->|push_to_pc.sh| DS["datasets.py<br/>train / dev / held-out, frozen golden set"]
    MP --> CAP["capture/collector.py<br/>speaker filter, sealed store"]
    CAP --> J["join.py, build_sets.py<br/>locked and gate splits"]
    DS --> TE["27B teacher rewrites<br/>(cold-start SFT targets)"]
    TE --> TR["LoRA training<br/>SFT (ran) / KTO, DPO (code only) / GRPO (never ran)"]
    J --> TR2["voice nightly: rw QLoRA SFT,<br/>Qwen3-ASR LoRA, VoxCPM2 LoRA"]
    TR --> EV["eval vs champion<br/>(champion = raw base model)"]
    TR2 --> EV
    EV --> G{"gate: every veto passes<br/>and teacher-free evidence says better?"}
    G -->|yes| P["promote: ledger + hook,<br/>serve the new LoRA"]
    G -->|no| R["reject: ledger entry,<br/>open reminder, label sheet"]
    P --> S["serve: llama-server Qwen3.5-4B<br/>slots :8086/:8087 behind proxy :8085"]
    R --> S
  end
  S -->|rewrite| A
  STTS -->|text| A
```

## The three models

Status as checked on 27 Dec 2026, 15:56-16:40 +03, read-only (no service or training started).

| Model | What it is | Training that actually ran | Last gate decision | Alive on 27 Dec 2026 |
|---|---|---|---|---|
| Text rewriter | Qwen3.5-4B Q4_K_M GGUF on the PC, llama-server slots :8086/:8087 behind `coach_proxy` :8085; LoRA lab in `prompt-coach/lab` | SFT LoRA (Unsloth/TRL): 3 trained challengers (19 Nov small q06 run, 19 Nov 4B run, 23 Nov 4B run); the 22 Nov run crashed (GPU memory). KTO/DPO coded, never had enough rows. GRPO not built. | 24 Nov 2026 01:01, `p00004` SFT **reject** (failing `approval`, `quality`). Champion is still `base` (`serve/arms.json`: `lora: null`). | **Yes, serving.** `:8085/health` = `ok`, model `coach`, 4.2 B params; app running on the Mac. **Training stopped**: PC task `cluster-coach-nightly` disabled; a GPU reservation from 25 Nov blocks the GPU guard. |
| STT (dictation) | Qwen3-ASR-1.7B: Mac mlx-audio server :8790 or the PC server :8790; asrlab in `prompt-coach/asr`; voice ASR LoRA in `voice/voice-improve/asr` | Qwen3-ASR LoRA once on the night of 23 Nov (96 pseudo-labelled segments, 48 steps): voxpopuli WER 0.0448 base vs 0.0448 LoRA. asrlab weekly LoRA never triggered. | asrlab: "none: no challenger" (24 Nov report). No ASR decision file. | **No.** Checked on the PC itself on 27 Dec 16:45: nothing listens on :8790 there, PC task `voice-live-asr` disabled since its last run on 25 Nov 14:34 (`asr_server.log` last written then). On the Mac, launchd `com.owner.mlx-audio-stt` is not loaded and the Hammerspoon hotkey points at the PC :8790, so dictation has no server. The Mac pull job crashed every night on Python 3.9 (`str | None`) until its last log on 24 Dec. A separate speech server from another project (not in this repo) runs in WSL on the PC, bound to 127.0.0.1 only. |
| TTS (voice) and voice rewriter | Kyutai Pocket TTS with a clone embedding, PC :8098; voice rewriter `voice-rw` :8097; code in `voice/voice-live`, training in `voice/voice-improve` | rw QLoRA SFT once (23 Nov, 22 steps, loss 0.539). VoxCPM2 TTS LoRA once (23 Nov): worse, ECAPA similarity 0.1598 vs base 0.2047. GRPO (`rw/grpo.py`) and self-distillation never ran. | 23 Nov `20261123-rw` = `would_not` (guard fail 0.0745 vs 0.0638, meaning kept 0.95 vs bar 0.97). No TTS decision file. | **TTS: running, but not reachable from this Mac. Voice rewriter: no.** On the PC (27 Dec 16:45), task `voice-live-tts` (Pocket TTS in WSL on 127.0.0.1:18098) and task `voice-live-fwd` (`tcp_fwd.py` on 0.0.0.0:8098) run since 09:47; `GET 127.0.0.1:8098/health` on the PC = `ok`. Its synth counter rises about once a minute, which matches the server's own 60 s keep-warm (`run_tts.sh --keepwarm-s 60`), so no real request is visible since 09:47; the last real use seen on the Mac side is 22 Nov (voice-live logs). From the Mac, `:8098` times out while `:8085` on the same PC answers. Likely reason: an enabled Windows Firewall inbound **Block** rule for that `python.exe` (uv CPython 3.12) on the Private and Public profiles (Tailscale is Private), and no allow rule for 8098. Nothing listens on :8097 (`voice-live-rw` disabled since 25 Nov). PC task `voice-improve-nightly` disabled since 25 Nov; Mac mic uploader last uploaded on 22 Nov. |

Proof sources: `prompt-coach/state/promote-ledger.jsonl`, `prompt-coach/reports/p00004-202611231900.md`, `prompt-coach/asr/reports/latest.json`, `docs/voice/logs/report-voice-training-20261124.md`, `docs/voice/logs/handover-voice-improve-20261124.md`, the PC task list and port probes in the archive report.

## GRPO: what is true

- Text rewriter: GRPO was **not built**. `prompt-coach/lab/ARMS.md` explains why (the popup gives one label per rewrite, so GRPO needs a reward model first) and defines an entry test (`gate.grpo_entry`: 300 labelled events, reward-model AUC >= 0.70, judge agreement >= 0.65). `config.toml` keeps GRPO out of `arm_rotation`.
- Voice rewriter: `voice/voice-improve/rw/grpo.py` (TRL GRPOTrainer, reward in `rw/reward.py`, reward-hack audit in `rw/reward_audit.py`) was **written on 29 Nov but never ran**. It refuses to start because `queue/arms.toml [arm.R3]` has no `group_size`, `kl_beta` or `learning_rate`. `goal23/arm-costs.md` lists "R3 GRPO probe" as pending. No run log on the Mac or the PC.
- STT: GRPO was **only planned** (arm R1 in `docs/prompt-coach/DICTATION-PLAN.md`: reward = 1 - WER plus hotword terms). A third-party GRPO fine-tune (Musci-ASR) was downloaded as a test arm and never evaluated.
- TTS: no GRPO.

## Where data lives and how it is processed

| Step | Text rewriter | STT | Voice (rw, TTS) |
|---|---|---|---|
| Capture | app popup events (`data/events.jsonl`, schema in `prompt-coach/lab/schema.md`); typed prompts from Claude Code transcripts (`lab/coachlab/harvest.py`) | dictation audio and STT log (`data/audio`, `asr/asrlab/store.py`) | `voice/voice-improve/capture/collector.py` on the PC (ECAPA speaker filter, AES-GCM sealed store); Mac `ops/mic_push.py` |
| Clean | `lab/coachlab/clean.py` (length and code filters, regex + gitleaks redaction, MinHash near-duplicates) | `asr/asrlab/splitter.py`, `verify.py`, `textnorm.py` | `capture/join.py`, `capture/purge.py` (audio 30 days, text 90 days) |
| Split | `lab/coachlab/datasets.py`: hash split 10 % dev, newest 3 days of events = held-out, golden set frozen with a sha256 lock | `asrlab/splitter.py`, gold and held-out in `data/audio-keep` | `eval/build_sets.py`: bucket = sha256(salt:id), locked sessions vs gate set |
| Teacher | Qwen3.8-27B writer on the PC (`lab/coachlab/teacher.py`, `lab/prompts/teacher_*.txt`) | faster-whisper agreement filter for pseudo-labels | the same 27B as teacher and judge (`rw/teacher_voice.py`, `rw/judge.py`) |

## How to train each model (from the real scripts)

Paths assume the original locations: `~/cluster/prompt-coach` on the Mac, `C:\cluster\...` = `/mnt/c/cluster/...` on the PC, WSL venvs `~/ft` (Unsloth/TRL) and `~/asr`, `~/tts`.

Text rewriter (`prompt-coach/lab`, runbook `lab/PC-RUNBOOK.md`):
1. Mac: `lab/scheduler/mac_daily.sh` harvests and cleans; `lab/scheduler/push_to_pc.sh` copies the lab, `data/clean/*.jsonl` and labels to the PC.
2. PC: `lab/scheduler/pc_nightly.sh` runs `python -m coachlab.nightly run --max-attempts 3` (stages: regate, teacher, datasets, choose arm, `train.py`, `evalrun.py`, judge, `gate.py`, promote hook, report). Arm per night: `lab/week_schedule.toml` (one-week experiment 20-27 Nov) or `config.toml [train] arm_rotation`. Settings: LoRA r 16, alpha 32, lr 1e-4 (1e-5 for KTO/DPO), max 300 steps, base `~/coach/base/qwen3.5-4b` (`lab/config.pc.toml`).
3. Mac: `lab/scheduler/mac_report.sh` pulls the report; label sheets come from `python -m coachlab.labels`.
4. Tests: `cd prompt-coach/lab && python -m pytest`.

STT (`prompt-coach/asr`):
- PC nightly: `lab/scheduler/pc_asr_nightly.sh` runs `asrlab.nightly run` then `gate` (21:30-23:45). LoRA (`asrlab/train_lora.py`) only on Sunday when >= 100 accepted spans and >= 30 min of audio exist; text decoder only, replay mixed with public speech, loaded-keys check.
- Voice ASR LoRA: `cd /mnt/c/cluster/prompt-coach/asr && ~/ft/bin/python /mnt/c/cluster/voice-improve/asr/train_asr.py --out DIR [--smoke]`.
- Mac biasing patch for mlx-audio 0.6.5: `asr/tools/patch_mlx_audio_context.py` (`--revert` to undo).

Voice (`voice/voice-improve`, rules in `queue/GOVERNANCE.md`, protocol in `eval/protocol.toml`):
- PC task runs `nightly.sh` -> `queue/run.py` (18:00-23:50): rw cycle (data -> 27B teacher -> `rw/train_cycle.py` QLoRA -> `rw/evalgen.py` -> `rw/judge.py` -> `rw/decision.py`), then coach rewriter, coach ASR and gate, `queue/voice_unload.py reload`.
- TTS LoRA: `~/tts/bin/python /mnt/c/cluster/voice-improve/tts/train_tts.py --out OUT [--smoke] [--steps 600]`.
- GRPO probe (never run): `rw/grpo.py --rows ... --sft-adapter ...` after filling `[arm.R3]` in `queue/arms.toml`.

## Promote or reject a new LoRA

- Text (`lab/coachlab/gate.py`, `evidence.py`): the challenger LoRA faces the current champion (the raw base model until something wins) on a frozen golden set. Hard gates: meaning-guard fail rate lower than the champion's and at most 0.15, keep items, length, grammar, popup approval AUC. Only teacher-independent evidence can say "better": 30+ human A/B labels (PPI), a judge calibrated on human labels, or approval AUC up. Otherwise reject, write a 30-item label sheet, and let `regate` replay the scores once labels exist. Every decision goes to `state/promote-ledger.jsonl`; a reject stays an open reminder until a later winner addresses it.
- Voice (`rw/decision.py`, `eval/gate.py`): any failed or missing veto = reject; the primary metric (blind A/B win rate, PPI 95 % lower bound > 0.5, 30 items) must beat the A/A noise gap. `promote_enabled` is hard-coded False.
- Result: LoRAs did beat their raw base on the teacher-scored checks, but none passed the gate. The fine-tuned Qwen3-0.6B (19 Nov, `p00000-202611192000-q06`) had meaning-guard failures 0.117 against 0.492 for the raw 0.6B, and the 27B writer judge preferred it 83 to 6; it still failed `meaning_guard` (above the absolute cap in force then) and `quality`. The 4B LoRAs had 0.078 (19 Nov) and 0.086 (24 Nov) against 0.164 for the raw 4B, writer judge 38 to 14 and 33 to 17. Every one failed `quality`, which accepts only teacher-independent evidence: at least 30 of the owner's A/B labels on the period's pairs (PPI), or a judge calibrated on at least 20 owner labels with at least 0.70 agreement (the writer judge is the teacher's family, so it did not count uncalibrated), or a higher popup-approval AUC on at least 30 held-out events. None of these existed, so every decision was reject and the served model is still the base (sources: `prompt-coach/state/promote-ledger.jsonl`, `prompt-coach/reports/p00000-202611192000-q06.md`, `prompt-coach/lab/config.toml`).

## Experiments in this repo

| Experiment | Where |
|---|---|
| Overnight text training, gate decisions and voids | `prompt-coach/state/promote-ledger.jsonl`, `prompt-coach/reports/`, `pc/win/cluster/prompt-coach/state/runs/` |
| One-week arm schedule, 20-27 Nov | `prompt-coach/lab/week_schedule.toml`, `docs/prompt-coach/WEEK-EXPERIMENT.md` |
| 7-night simulation of the loop (no model) | `prompt-coach/lab/sim/simulate.py`, `prompt-coach/lab/sim-out/simulation.log` |
| Prompt eval v0/v7/v8 (22 Nov) | `prompt-coach/lab/eval-20261122/RESULTS.md` |
| Serving lab, latency, failover | `prompt-coach/serve/`, `prompt-coach/serve/results/` |
| STT B0-B6 experiments | `prompt-coach/asr/runs/`, `prompt-coach/asr/reports/` |
| Voice arms, nightly queue and board | `voice/voice-improve/queue/arms.toml`, `voice/voice-improve/reports/V*.md`, `docs/voice/logs/` |
| Failure logs | `docs/prompt-coach/FAILURES.md`, `docs/voice/FAILURES.md` |

## Layout

| Folder | Contents |
|---|---|
| `prompt-coach/app` | Swift package: `CoachCore` library, `PromptCoach` app, tests, build scripts (`build_app.sh`, `make_dmg.sh`) |
| `prompt-coach/lab` | text-model lab: `coachlab` (harvest, clean, datasets, teacher, train, evalrun, gate, ledger, nightly, week), prompts, scheduler, tests |
| `prompt-coach/serve`, `ops`, `tools`, `download` | serving lab and proxy, PC bring-up chain, `coach` CLI, model download scripts |
| `prompt-coach/asr` | STT lab (`asrlab`), tools, tests, run results |
| `prompt-coach-hammerspoon` | dictation hotkey and HUD |
| `voice/voice-improve` | voice nightly: capture, eval, rw (rewriter training incl. GRPO and self-distill code), asr, tts, queue, autopilot, board, power |
| `voice/voice-live` | live voice app: stream, live, pc servers, bench, finetune, local-rw |
| `voice/voice-improve-stage`, `voice/voice-improve-land-20261124` | the staging copy and the never-merged fix set of 24 Nov (only files that differ from live) |
| `pc/` | files that existed only on the PC: run states, logs, PC-side scripts, adapter configs (no weights) |
| `docs/` | plans, research notes, reports |

Build the app (macOS 13+, Swift tools 6.0): `cd prompt-coach/app && swift build && swift test`, or `./build_app.sh` for a signed bundle.
