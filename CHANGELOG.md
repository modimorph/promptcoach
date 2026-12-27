# Changelog

All notable changes. Dates are in +03:00.

## [0.3.0] - 2026-12-27

### App
- The box opens next to the text field and never covers it; light and dark system material with text contrast of 4.5:1 or better.
- Three actions: Dismiss (Opt+Esc), Rewrite (Cmd+R, always a new version), Use it (Cmd+Return, the only action that changes your text). Diff, history and collapse are back in the box; version arrows appear with two or more versions.
- The box goes away on a click elsewhere, a scroll or an app change; Ctrl+Opt+B brings the last rewrite back.
- A thin line ("Listening", then "Ready") while you type in terminals and Slack; the full box after a 2 s pause.
- Automatic box only in terminals and Slack and only for English; menu switches per app and "everywhere (old behaviour)".
- Prompt recipes (`lab/recipes/`): per-type prompts for chat, request and long texts, invented few-shot examples, length lines, glossary hints. Default recipe `c2`.
- Glossary hints: a described concept gets its expert name (`lab/glossary/`, at most 2 per rewrite).
- Ordered failover between endpoints; an optional local server manager bound to 127.0.0.1 (off by default).
- Home-network-only address guard for every address the app can send text to, including redirects; a refused address blocks the rewrite and the box says so.
- Box extras menu: chat context, shortcut line, "box stays open" (all off by default).
- Ctrl+J fallback for Claude Code refuses rewrites that start with "/", "!" or "#".
- Fix: a repeated Cmd+Return after "Use it" no longer submits the prompt in Claude Code. In terminals it is held until another key, a click, an app change or a new box, at most 15 s; elsewhere for 1.5 s.
- Fix: History pressed twice while it loads cancels the load instead of staying open.
- Fix: the first "Use it" in a new Claude Code pane goes through the editor bridge and keeps line breaks.
- Address lock: a refused address is logged and blocks rewriting until the config is fixed.
- `box_end` events without text; `coach approval` reports approval per prompt version and app.
- `max_tokens` scales with the input; menu statistics no longer parse the event log on the main thread.

### Repository
- The repository copy has no default server address: the app's box says "Server not configured" and `tools/coach try` prints "server not configured" until `serverURL` is set. Builds installed before this change have the address compiled in and need no config file, so `~/.config/prompt-coach/config.json` may not exist: create it before you install a build from this repository over an older one.
- Notes, plans, status and live-test files, logs, run outputs and agent briefs removed; code comments and Python docstrings removed; the owner as a role in strings is "the user".
- Glossary triggers made again from each term's neutral definition (the original triggers were the owner's own phrasing); glossary tests use invented sentences.
- gitleaks and MLX tests skip with a clear reason when the tool or the model is missing.
- New layout: the app, lab, serving, dictation and voice code at the top level; generated logs, run states, results and backups removed (they stay in the local archive).
- README, architecture, privacy, evaluation and training docs; this changelog; "All rights reserved" licence.
- CI workflow (manual start only) for the Swift build and tests and the Python tests.
- Example config points at a home-network name; network addresses in code and tests are mapped into the same private class.
- `lab/tests/test_scheduler_specs.py` checks that the launchd scripts exist in the repository instead of at a fixed home path.

### Known limits
- Live model (recipe c2 on the 4B): 12 of 20 perfect on the first sealed exam, 8 of 20 on the second (bar: 18 and 16 of 20). The training trial (SFT LoRA) also got 8 of 20 and is not live.
- Enter pressed while a clipboard write runs can submit the old, cut text.
- The Ctrl+J fallback is off by default; its stop-midway test has not run.
- Needs a model server on another machine in the home network; no Mac-only model.
- Untested on this build: see the README.

## [original] - before 2026-12-27

The system as it was before 27 Dec 2026 (app 0.2, text lab, serving, dictation lab, voice experiments), cleaned of private content. Tag `original-2026-12-27`.
