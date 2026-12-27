# Evaluation

Two kinds of evaluation exist: the **promotion gate** that decides whether a trained LoRA may replace the served model, and **prompt tests** that compare prompts and recipes on the same model. The test sets of both are made from the owner's real prompts, so they stay on his machines; this repository holds the code, the rules and the results in numbers.

## Promotion gate (`lab/coachlab/gate.py`, `evidence.py`, `lab/config.toml`)

A challenger LoRA faces the champion (the raw base model until something wins) on a frozen golden set of 128 prompts (sha256-locked).

| Gate | Rule |
|---|---|
| `golden_size` | at least the frozen 128 items |
| `meaning_guard` | fail rate (lost or invented content) lower than the champion's and at most 0.15 |
| `keep_items` | required items kept at least as often as the champion |
| `length` | length ratio inside the band |
| `grammar` | no more grammar errors per 100 words than the champion (when the checker is available) |
| `approval` | held-out popup approval: AUC of the challenger not worse (needs 30 held-out labels) |
| `human_ab` | owner's blind A/B labels: veto when the challenger clearly loses (needs 10) |
| `quality` | the only gate that can say "better", and only with teacher-independent evidence: 30 or more owner A/B labels on the period's pairs (they decide alone, PPI), or a judge calibrated on at least 20 owner labels with at least 0.70 agreement, or a higher popup approval AUC. The 27B writer judge is in the teacher's family and counts only after calibration |

Results (promotion ledger, Nov 2026):

| Run | Model | Meaning-guard fails, challenger vs base | Writer judge wins:losses | Decision |
|---|---|---|---|---|
| 19 Nov, q06 | Qwen3-0.6B LoRA | 0.117 vs 0.492 | 83:6 | reject: `meaning_guard` (over the absolute cap then), `quality` |
| 19 Nov | Qwen3.5-4B LoRA | 0.078 vs 0.164 | 38:14 | reject: `quality` |
| 22 Nov | Qwen3.5-4B | | | error: GPU memory |
| 24 Nov | Qwen3.5-4B LoRA | 0.086 vs 0.164 | 33:17 | reject: `approval`, `quality` |

Every LoRA beat its raw base on the teacher-scored checks. None passed, because no teacher-independent evidence existed.

## Prompt test of 27 Dec 2026 (the default recipe)

- Reference set: 64 of the owner's prompts (27 Nov to 27 Dec), 20 sealed for the final exam, 44 open for iteration. References written and checked by separate model writers and checkers.
- Judges: two blind Opus coverage judges (perfect = nothing lost, nothing invented; they agreed on every call), pairs judged by Opus and by Sonnet. On open rounds a judge's count moved by up to 4 of 40, so gaps under 4 count as ties.
- Pass rule for "good enough": 18 of 20 perfect, and 40% or more of rewrites picked or called equal against the references.

| Arm | Perfect (of 20) | Lost items | Tone | Picked or equal vs reference |
|---|---|---|---|---|
| v9 | 7 | 25 | 5.5 | n/a |
| v10 | 13 | 11 | 6.5 | n/a |
| **c2 (default)** | **12** | **9** | **6.5** | **15% / 26%** |
| c11 (bolder style) | 9 | 46 | 7.3 | n/a |
| hybrid (cloud model for long texts) | 15 | 4 | 7.2 | 30% / 58% |

No arm reached the pass rule. c2 was chosen because it ties v10 inside the noise, loses fewer items and fixes three named failures. The hybrid is not used: it sends text off the home network.

## Second sealed exam and training trial (27 Dec 2026, evening)

A new sealed exam of 20 real prompts (dates 1 Oct to 27 Dec, new seed, same mix; 0 shared runs of 7 or more words with any training input), same judges.

| Arm | Perfect (both judges, of 20) | Lost items j1/j2 | Invented j1/j2 | Tone j1/j2 | Picked or equal vs reference |
|---|---|---|---|---|---|
| c2 on the live 4B | 8 | 27/29 | 12/12 | 6.8/6.8 | 25% / 25% |
| SFT LoRA (same base and server) | 8 | 18/16 | 8/6 | 7.4/7.2 | 50% / 50% |

The bar was 16 of 20, so the trial failed and nothing went live. GRPO did not run, because SFT did not beat c2 on the dev set.

Speed for c2 on the PC: short rewrite median 302 ms (max 525 ms), first token at most 215 ms.

## App tests

- `swift test` in `app/`: 471 unit tests (2 skipped: live-only).
- `PromptCoach --box-test`: about 116 checks of the box on screen (placement, keys, contrast, history); needs a logged-in session with permissions.
- `app/tools/e2e.sh`, `term_*_test.sh`: end-to-end checks against the mock server and real terminals; `app/tools/release_guard.sh` keeps test fixtures out of release builds.
- `coach approval --days N`: approval rate per prompt version and app from the local event log.
