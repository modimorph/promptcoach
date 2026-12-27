# Privacy

PromptCoach reads everything the owner types. The rule for this repository is therefore strict: **no typed or captured text of the owner, in any commit.**

## What is never in the repository or its history

- Typed prompts, rewrites, popup events, dictation audio, transcripts and STT logs.
- Test sets, reference sets, exam files and training pairs built from those prompts, and model outputs on them.
- Databases, model weights, LoRA adapters, GGUF files, voice embeddings.
- Keys and tokens, the Apple signing identity and team ID, personal names and e-mail addresses, host names and real network addresses.
- Anything from the owner's employer or about colleagues.

They stay on the owner's machines. The first commit (tag `original-2026-12-27`) contains `MANIFEST.md`, which lists every left-out file of the original system by path, size and checksum, without content.

## What was changed in files that are in the repository

| Kind | Treatment |
|---|---|
| Sentences in tests, demos and few-shot lists that came from real use | Replaced by invented sentences of the same shape (length, line breaks, special characters), so the tests still test the same thing |
| Names and logins | `Owner`, `user`, `/Users/user`, `/home/user` |
| Network addresses | Mapped into the same class: Tailscale range to `100.100.x.y`, LAN to `192.168.200.x`, `10.x` to `10.200.x.y`, public to the documentation range `203.0.113.x`. The address guard behaves the same on them |
| Signing identity | `$SIGN_IDENTITY`, read from the environment by `app/tools/make_signing_identity.sh`. No built `.app` bundle is in the repository (its signature carries the identity) |
| Reading scripts | Scripts that were read aloud for STT tests were left out |
| Notes, plans, status and live-test files, logs, run outputs, agent briefs | Left out: they quote the owner or hold session history. `MANIFEST.md` in the first commit lists them by path |
| Code comments and Python docstrings | Removed, because they carried dated decisions and remarks. A script that prints its docstring keeps a one-line summary |
| The owner as a role in strings | "the user" |
| Glossary triggers | The original triggers were the owner's own phrasing. Every trigger was made again from the term's neutral definition; the glossary tests use invented sentences |

## How it was checked

1. **Secrets:** `gitleaks` on every commit. Known false positives: dataset keys in public ASR rows and a fake `api_key` fixture in `lab/tests/test_harvest_clean.py`.
2. **7-word runs, nothing excluded:** every text file of every commit was split into runs of 7 or more consecutive words and compared, as hashes, with:
   - the owner's full typed history of Claude Code (all of 2026, including the day of the check);
   - the app's captured text and logs (`data/`, `logs/` of the live app and of the archive);
   - dictation transcripts and STT logs;
   - the exam, reference, test and training sets of the prompt and domain tests;
   - user turns of the owner's Claude Code sessions since 15 Nov 2026.
   Every matching run was read by hand, whatever its source or kind. What remains is code and paths, the product's own prompt text and glossary definitions (they appear in data because the app sends them with each request), app log messages, and Claude Code's own interface text that the guard detects.
3. **Second method:** runs of 5 words against the typed history, read by hand, plus a search for attributed quotes (the owner's name, "Owner", "he said", "he wants", "his", dated remarks).
4. **Result:** no text of the owner in either commit by both methods.

## In the app

- `box_end` events and the approval report carry no text.
- Popup events with text stay in `~/cluster/prompt-coach/data/` on the Mac and on the home PC for training.
- The app sends text only to home-network addresses; see the README.
