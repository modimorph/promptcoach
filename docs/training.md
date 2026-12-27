# Training

All training runs on the GPU PC (RTX 4090, WSL). Nothing trains on the Mac. Data never leaves the home network. Training data is built from the owner's own prompts, so none of it is in this repository: to train, you need your own harvested prompts and events.

## Text rewriter (`lab/`)

| Step | Code | Notes |
|---|---|---|
| Harvest | `lab/coachlab/harvest.py` | Prompts from Claude Code transcripts and popup events (`data/events.jsonl`, schema in `lab/coachlab/schema.py`) |
| Clean | `lab/coachlab/clean.py` | Secret patterns and gitleaks, near-duplicate removal (MinHash), leak check against the golden set |
| Teacher | `lab/coachlab/teacher.py`, `lab/prompts/teacher_json.txt` | A 27B writer model rewrites the prompts; rewrites that drop protected spans, change too much or add a preamble are rejected |
| Datasets | `lab/coachlab/datasets.py` | SFT pairs; KTO and DPO from approved and denied popups (never enough rows so far) |
| Train | `lab/coachlab/train.py` | LoRA SFT with Unsloth/TRL, r 16, alpha 32, learning rate 1e-4; deadline-aware |
| Evaluate and gate | `lab/coachlab/evalrun.py`, `gate.py`, `evidence.py` | See [evaluation.md](evaluation.md) |
| Promote | `lab/coachlab/ledger.py`, `promote_hook.py` | Every decision goes to the promotion ledger; the serving config changes only on "promote" |

Run it:

```bash
# Mac (launchd com.cluster.coach.harvest): harvest and clean, then push to the PC
lab/scheduler/mac_daily.sh
# PC (WSL, venv ~/ft with Unsloth/TRL; base model named in lab/config.pc.toml, train.base_model)
cd /mnt/c/cluster/prompt-coach/lab
COACH_OVERLAY=$PWD/config.pc.toml HF_HUB_OFFLINE=1 python -m coachlab.nightly run --max-attempts 3
# a test period that does not touch the real ledger
python -m coachlab.nightly run --period smoke-001
```

`lab/scheduler/pc_nightly.sh` is the scheduled wrapper (time window, skip dates, retries); `lab/scheduler/install_pc_tasks.ps1` registers the Windows tasks; `ops/` holds the chain and parity scripts used to bring a run up by hand.

What happened (Nov 2026): three LoRAs were trained (Qwen3-0.6B once, Qwen3.5-4B twice), one run failed on GPU memory. All three beat their raw base on the teacher-scored checks, none passed the gate, so the served model is still the base model. KTO and DPO are coded but never had enough labelled rows. GRPO was not built for text.

## Dictation (`asr/`)

- `asr/asrlab`: weekly LoRA for Qwen3-ASR-1.7B from the owner's dictation with pseudo-labels, evaluation on held-out clips, vote between candidates, swap only on a better word error rate (`asr/swap.py`).
- The weekly LoRA never triggered: no challenger.
- GRPO for dictation was only planned (reward 1 - WER plus hotword terms).

## Voice (`voice/voice-improve`)

- Nightly queue (`voice/voice-improve/queue/`) with arms in `voice/voice-improve/queue/arms.toml`: rewriter QLoRA SFT (ran once, 23 Nov 2026), TTS LoRA for VoxCPM2 (ran once, worse than base on speaker similarity), ASR LoRA (ran once, no change on the public voxpopuli set).
- `voice/voice-improve/rw/grpo.py` is written but never ran: arm R3 in `voice/voice-improve/queue/arms.toml` has no group size, KL weight or learning rate.
- Promotion is disabled in code (`promote_enabled = False`).

## Prompt recipes (no training)

Most of the quality in 0.3.0 comes from prompt work, not training. Recipes (`lab/recipes/*.json`) combine a prompt (`lab/prompts/rewrite_*.txt`), length lines, glossary hints and per-type settings. The prompt test of 27 Dec 2026 picked `c2` (v10 plus three rules) as the default. The examples inside prompts and recipes are invented.
