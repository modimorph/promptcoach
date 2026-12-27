# Autopilot briefs (example)

Each brief in `briefs.toml` has a section here with the same id. Replace both files with your own.

## Rules block

> **Rules.** R1: edit only the files listed under "You own". R2: run the listed tests and checks before you report. R3: no network, no PC access, no git push. R4: mark every step that needs the PC as pending.

---

## E1. Example report script

You own: `eval/example_report.py`, `eval/tests/test_example_report.py`.
Write a script that reads a JSON lines file of results and prints one table row per arm. Add a test with three made-up rows.

---

## E2. Example design note

You own: `queue/example_design.md`.
Describe in at most one page how a new arm would be added to the queue, with one example.

---

## E3. Example brief that needs a decision

You own: `board/example_board.py`.
Waits for a human decision before it runs. Build a static page that lists the arms and their last result.

---
