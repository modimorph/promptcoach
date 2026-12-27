# MANIFEST

What this repository holds, what was changed on the way in, and what was left out. Built on 27 Dec 2026 from the state of the system before that day.

## 1. Sources and layout

| Folder in this repo | Came from | Files | Size |
|---|---|---|---|
| `docs/` | research notes, plans and reports written while the system was built (`research/prompt-coach`, `research/voice-live`, voice logs) | 52 | 955.6 KB |
| `pc/` | files that existed only on the Windows PC (`C:\cluster\...` as `pc/win/cluster`, WSL home `~/coach` as `pc/wsl/coach`) | 321 | 1.0 MB |
| `prompt-coach/` | the PromptCoach code root on the Mac (`~/cluster/prompt-coach`): app, text model lab, serving, ops, STT lab | 516 | 9.5 MB |
| `prompt-coach-hammerspoon/` | the Hammerspoon dictation hotkey and HUD on the Mac (`~/.hammerspoon`) | 2 | 15.0 KB |
| `voice/` | the voice folders on the Mac (`~/cluster/voice-improve`, `-stage`, `-land-20261124`, `~/cluster/voice-live`) | 535 | 2.4 MB |
| `README.md`, `MANIFEST.md` | written for this repo | 2 | |

Every other file is the original, byte for byte, except the redacted copies listed in section 2. The untouched originals stay in a private local archive; their sha256 is in the table below.

## 2. Redacted copies

Applied by one script to every text file:

- `name`: the owner's first name, family name and login names became `Owner` / `owner` / `user` (also in launchd labels such as `com.owner.*` and in file names).
- `home-path`: home folders became `/Users/user`, `/home/user`, `C:\Users\user`.
- `ip`: IPv4 addresses were mapped into the same class: Tailscale range to `100.100.x.y` (the PC is `100.100.0.10`, the Mac mini `100.100.0.11`), LAN to `192.168.200.x`, `10.x` to `10.200.x.y`, `172.16/12` to `172.20.x.y`, public to the documentation range `203.0.113.x`. Loopback and a few generic test addresses (8.8.8.8, 10.0.0.1, 192.168.1.1) were kept.
- `email`: one personal address became `owner@example.invalid`.
- `old-project-name`: the name of an unrelated older project became `oldproj`.
- `quoted-prompt`: real typed or dictated sentences in tests, demos and few-shot lists were replaced with invented sentences of the same shape (tests that use them were re-run and pass), or with `[redacted ...]` placeholders. A colleague's first name in dictation examples became `Alex`.
- How the quoted-prompt check was done (27 Dec 2026, second pass): every text file at HEAD was compared, as runs of 7 or more consecutive words, with the owner's full typed history (`~/.claude/history.jsonl`), the app's prompt and event logs, the harvested training prompts, and the dictation transcripts and STT logs. Public dataset rows (voxpopuli, earnings22) and the invented reading scripts were removed from that corpus first. Result: 0 runs of the owner's own sentences remain. Runs that still match are of four kinds, all kept on purpose: code and path lines (for example `p.parent.mkdir(parents=True, exist_ok=True)`, pasted into prompts), the rewrite instructions the app sends to the model (they are the product), invented reading scripts that the owner read aloud for STT tests, and generic 7-word phrases such as `one heavy GPU job at a time`. Runs under 7 words are not counted, because short common phrases match any English text.
- Two files were left out in this pass instead of redacted, because nearly every line was a real typed prompt or an STT reading of one: `prompt-coach/docs/demo-base.md` and `prompt-coach/asr/runs/b5-synth-mac.json`.
- `signing-identity`: the Apple Development certificate name (personal email and team id) became `$SIGN_IDENTITY`; `app/tools/make_signing_identity.sh` already reads the identity from the `SIGN_IDENTITY` environment variable. No built `.app` bundle or DMG is in this repo, because the code signature carries that identity; the installed bundle (v0.2, 22 Nov 2026) stays in the private local archive.
- `employer-term`: one employer word in a phonetic test and one in a word list were replaced or removed.

Known effect: `prompt-coach/lab/tests/test_scheduler_specs.py::test_launchd_plists` checks that a home path exists on this machine, so it fails after the home path was redacted.

| File | Redacted | sha256 of the original |
|---|---|---|
| `docs/prompt-coach/BUILD-PLAN.md` | name, old-project-name | `83816b025a095ca40de9aa941bcfe09fc3ee0282d7f3f949e1c9ff5aad7f3322` |
| `docs/prompt-coach/DICTATION-PLAN.md` | name, old-project-name | `845ceae43806ae32f119b163e75a70a39eb0086d4eb20d3fd738d365390323ae` |
| `docs/prompt-coach/FAILURES.md` | ip, name, quoted-prompt | `ba2602dc7a46e6bfa23b24e2a7f84585f68493495a70008d94e100f3bfe1987a` |
| `docs/prompt-coach/FINAL-SUMMARY.md` | name | `5f64cf1402ea0536d8b034898be239de31c62a6ce4a51ca5053f23eda0658bfe` |
| `docs/prompt-coach/HANDOFF.md` | name | `3b113a7c611dccce2029d96a13949505772aa18037cc9c1257daac4a5463267a` |
| `docs/prompt-coach/READINESS-2026-11-20.md` | home-path, ip, name | `6c0b00e5e40c2ffa5b8603dba264b67b7731245ea77d08cb94a4f6f1c7be2aec` |
| `docs/prompt-coach/START-STATE.txt` | home-path | `a8042c54492aaf06a490fd4091dc64f55ea153aca9d8d2382108a988e93478a7` |
| `docs/prompt-coach/TECHNICAL-OVERVIEW.md` | name | `308e468dbde454c76048c5568df356004a78c135583f1b57993bf5424d9813d6` |
| `docs/prompt-coach/WEEK-EXPERIMENT.md` | name | `3f70bf5737e055edf7eb0f0ea5f330d8b2715f5736821678cb4f1d3bfe132a98` |
| `docs/prompt-coach/build-facts.md` | home-path, ip, name, old-project-name | `89af7eb85ad97c5e7780ec8a7e669cf06cba00ad2b0e1e6f8f000a3f670806b9` |
| `docs/prompt-coach/build-prior-art.md` | name | `7b360d86ec7b30651907161c1d7fa875257d54fc950aa4375fe38c9bc9ee42b8` |
| `docs/prompt-coach/claude-prompting-digest.md` | name | `d2f73e98599ad78001e1d93a4474b24b35d32d047b1237adb0bbd33a5127c313` |
| `docs/prompt-coach/dictation-research.md` | name | `4e78a50ae2c6e5a54db571ee594e449660ea59e366eb68e783e582440a5bb344` |
| `docs/prompt-coach/model-choice.md` | home-path | `6f725809588e4c9a60bf4b1ee59e1dbef6d6f5027db0dda88468a0e3ca8c8155` |
| `docs/prompt-coach/network-latency.md` | ip, name | `7315dc46ecbcba21281ce78d9430c24b882657347ef12ec1dc5deb6c89819ad9` |
| `docs/prompt-coach/plan-prompt-coach-context-20261128.md` | name | `3b39fa6894b23f46380873ad3ca3edbc84a1e2ba075961ee6ae473c856a00f2b` |
| `docs/prompt-coach/plan.md` | name | `3a751d6eddd84781cbd1067c3a6abfcb9f013bcb7e921fe1b1541c6e88bdb932` |
| `docs/prompt-coach/track-A.md` | name | `0f7ff675df32dbd0e8ef7d6b9911c96b6e8e1ce12540c1bb17a72c779f3725d1` |
| `docs/prompt-coach/track-B.md` | name | `f2875a6d5250a758c7dd107a6027bc9b9df725cb962b65b84996d06187126869` |
| `docs/prompt-coach/track-C.md` | name | `0053007708b57250d1f2840bcff1b9b2b6daf6d187b3bbef49c1b40002c36c0d` |
| `docs/voice/AUTOPILOT-plan.md` | name | `97ece0f702a7b223b79513055d9abf80b2928db5bec6e554a2ab406797229fae` |
| `docs/voice/FAILURES.md` | name, quoted-prompt | `1bc737278e918c6edf6b9f5bd2019f95a45a6b7f90b21d57f53359467c39fc3f` |
| `docs/voice/PLAN-voice-improve.md` | name, old-project-name | `9b74ad4b7e1a89d158bc56157920292baf33d41ebef6d564b2ad052eb710ebb9` |
| `docs/voice/VOICE-TEST.md` | ip, name | `b3a842d96782ea532e33f202b2bd87a84c037cfed6a9924112c5a208cffe0756` |
| `docs/voice/bench.md` | name, old-project-name | `4878a55d3ace71a6264765e50ff9f241b45737e917f764af540be2770648b9dc` |
| `docs/voice/build-briefs.md` | home-path, name, old-project-name | `955765f96c1cdae532f8b2a81b961c47b9744e304f37752f7b0634137f021f02` |
| `docs/voice/cloning.md` | name | `e3ca49e5c651786e905e933c32b4e41716fd3583c1f5458d8d2fba19461ca0cd` |
| `docs/voice/fix-plan.md` | ip, name | `6bd68a21851d6e6e1776266f0035d0b0cf82511fb4e7cc86854e3b9155106954` |
| `docs/voice/frontier-practice.md` | name | `7cb56b2727f170e58dc762fb77d2ccb4854cb44cb5c6958c681e6203a504b3c0` |
| `docs/voice/kernels-plan.md` | name | `a6c80b1a5ce57fce73f6963eec26dcdee2879b1bbe5f71b361bd7eb68b8fc164` |
| `docs/voice/landscape-2026.md` | name | `3dd46298f89f078afb731bbb1575788de1811b7cc9a94ea5ccd4fc973662cf38` |
| `docs/voice/logs/audit-0e2148e4-misses-20261123.md` | ip, name | `79af4cb8eff4da6bc34eeefcbcf65da9910d69dbb3ec86c756fa62106f896a49` |
| `docs/voice/logs/handover-voice-improve-20261124.md` | name | `e0f6f6a54b5d8e8ee9d9d7d23ace074a9ff304e61523d4bfdc413197dbb6060d` |
| `docs/voice/logs/plan-fixes-20261124.md` | name | `3a25a7fe73fe3b6f8b027ae02db0b9fb797e4934cd5022df9b95e0f13bdf90be` |
| `docs/voice/logs/plan-voice-improve-takeover-20261124.md` | name | `6dafea88cac8cb85657347a411baa4a2c03fe8d1e7abf75efa5c30d32d453499` |
| `docs/voice/logs/plan-voice-training-fix-20261123.md` | name | `791d20a8232182ad55c8045b42b574b16ccc9a7cf08009293dfc8eaf2b47ac3b` |
| `docs/voice/logs/report-voice-training-20261124.md` | home-path | `5f3d75ec5452af88474eaf36e433b80ee4ab6eec7e7a99ccb22555bade59ede0` |
| `docs/voice/logs/review-landing-20261124.md` | ip, name | `352923c569d27faa1bec989fbf3ddd92600f626e502dcd33e22a7e7128110641` |
| `docs/voice/logs/voice-training-fix-20261123-progress.md` | name | `6a6b7cfa7b0314cac2e714f687a08655fd080f35421d8cdd4a0851760666de18` |
| `docs/voice/mac-disk.md` | old-project-name | `6298f3fe5991ef519935dc4ae03b27f06a1f7e1ee45f8d4940b41a5c1c47054e` |
| `docs/voice/phone-tts.md` | name | `4a8b15111397c9677bf4369c7317b6a97f10d0a98fdb9c57b41ca16b9c57d26f` |
| `docs/voice/plan.md` | ip, name | `5bf2f42f4100ff02fbd0ddf5442e42344cf6fb2fddb3e551f6cd00caba6fefbc` |
| `docs/voice/research.md` | name | `0675a24ba42382cae87defa910597d300dd1d700ff11a3c8bc410215092917ec` |
| `docs/voice/results-log.md` | name | `e011ade45454635fe4b82ee6486c7eac80ebad1217604d9e37aac8af3e3f9ecf` |
| `docs/voice/stt-kyutai.md` | name | `289896d96ab5671adf77cc8c4e3e2f0c5a37b398e9eb1569719ef4fab92df358` |
| `pc/win/cluster/logs/pc-coach-dl.log` | ip | `af742361a3f1d1763ef7f07aea0b4a51c9a9c6aa51c357de5eb3a6efdd621d45` |
| `pc/win/cluster/prompt-coach/logs/asr-nightly-2026-11-20.log` | home-path | `aec776b7665d209f5f6b14149a83d3ec9e06cd27163ef92615d980fd63ac3a5f` |
| `pc/win/cluster/prompt-coach/logs/asr-nightly-2026-11-22.log` | home-path | `2ea42023aaf0a2a435383ac87442b75781c06f472d34d6f473e1562a0a5d7afe` |
| `pc/win/cluster/prompt-coach/logs/nightly-manual-2026-11-22.log` | home-path | `5418ca766f27533b070f5ff413052b9ebbe90c68dae012a50a0ca01fa24743cf` |
| `pc/win/cluster/prompt-coach/logs/nightly-manual2-2026-11-22.log` | home-path | `0d017b290b74605f5704e882bc45d3c413e9dec4ecdff88403b12261328d8f6e` |
| `pc/win/cluster/prompt-coach/ops/pc/apply-24x7.ps1` | name | `b98ed77896470a2b324f5a76ce682b5178bb330b64a8f63b75a86b4c5ffd8c0c` |
| `pc/win/cluster/prompt-coach/ops/pc/t2.sh` | ip | `f9bf2df8cdb4253eed15e2a0d89707801c51bce2e7e8e2fbc1a555a2574d2645` |
| `pc/win/cluster/prompt-coach/reservations/prompt-coach.json` | name | `172b54211faf7bf8aa355ee5ca088e1a76530eb954514c6f3e8b4d4ca5df1c5f` |
| `pc/win/cluster/prompt-coach/reservations/tom-g-lora.json` | name | `770f3fc89fbcefa2be62b30345e6f0e4375fd52422c567f56da12a4238ea28bf` |
| `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000-q06/gate.json` | name | `5c2d0c6d2025ef83333c4fc99d134ed4dca3a524f79da1f5fff5c1b2465c55d2` |
| `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000-q06/nightly.log` | home-path | `51315af86d7ab9549740c65a4c4b19327f04b3303e07f62476ab3ecdaf80c1d1` |
| `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/abs-cap-20261119-2355/gate.json` | name | `ddaaddd0c5b7effd4c1a073abcd4ca0a0dc858d2a9afd47c1f24da98af5deeb6` |
| `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/abs-cap-20261119-2355/state.json` | home-path | `34320ef6685322d5beb2312a2232c0d393f0b2963698de928c11e3162b79af87` |
| `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/gate.json` | name | `5134ae232f656cea529857cb314e442b16b0b442d7bfc23a50982939b6383c43` |
| `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/invalid-20261119-2337/gate.json` | name | `30a0f58171a80fe6ea81064fb8e300bb1d2206f67c67426bf86aa29dd55eb5ab` |
| `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/nightly.log` | home-path | `69a37a33af34e9a317330e4968bc03d5451a868540e69a572e2501ecdeec9bf2` |
| `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/state.json` | home-path | `f282e24a5b4b067497a847697b62989e91613013540934cd23ec3e6746343c5d` |
| `pc/win/cluster/prompt-coach/state/runs/p00003-202611221900/gate.json` | name | `c8f3e10099c05f677a9990d6456ebadf001a011295ed0a115ff3c8bd853f5637` |
| `pc/win/cluster/prompt-coach/state/runs/p00003-202611221900/nightly.log` | home-path | `39ce6df96d42bcfd4003df1a32b48270360adad915b4e3217bb0e093cb1e0251` |
| `pc/win/cluster/prompt-coach/state/runs/p00003-202611221900/state.json` | home-path | `04592c78594011dbc188930a11232ca886aa32c473bd18fe87981bc64e2d7c58` |
| `pc/win/cluster/prompt-coach/state/runs/p00004-202611231900/gate.json` | name | `45cf13554582d35f4ea99f3676fbdf976f7a17f7dd31d25b075f3bc7faf8edca` |
| `pc/win/cluster/prompt-coach/state/runs/p00004-202611231900/nightly.log` | home-path | `c9552a36b52da72d6195af17706007a06d7217c10433c8f1ca176512ba5275d1` |
| `pc/win/cluster/prompt-coach/state/runs/p00004-202611231900/state.json` | home-path | `908276b7a21c916eb1cc65b1bdc48189570ec9c0cb84a35a7810591f319b50ed` |
| `pc/win/cluster/prompt-coach/vendor/gpuguard.py` | home-path, name, old-project-name | `202beb821315352101571107a9ca892eda65ab5e2544b54074985fc897fc389d` |
| `pc/win/cluster/voice-improve/autopilot/runs/2026-11-23/autopilot.log` | home-path | `169c13df1dfb5664d26ffcedf5a05c081abafeea1a22d295ca88a593abc7a188` |
| `pc/win/cluster/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot.out` | home-path | `169c13df1dfb5664d26ffcedf5a05c081abafeea1a22d295ca88a593abc7a188` |
| `pc/win/cluster/voice-improve/board/baselines.json` | ip | `822fb0aca36e9c54977a806bf5185126bb3c5c3298aa63f7775244b7a7fd9f0f` |
| `pc/win/cluster/voice-improve/logs/night-20261123-dryrun.log` | home-path | `4bd0fa158329a4916570cfc8d6934181f2a4194bdd04e9b330ed3546c1e0a721` |
| `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/asr_train.out` | home-path | `417d8cbd46f4d8736120206a3fcb299c88a9ae7d5944533d21dec5201e797d21` |
| `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/coach_asr.out` | home-path | `8b326636492a05d06dc547d8c4d09334156e5eff4cdbb75f5a6f3a02c6e7028f` |
| `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/coach_asr_gate.out` | home-path | `cd448f3024595fb8bb7c0e63809f7d30759e2d7aab8715b0608b7e6b29a53fa0` |
| `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/coach_rw_p3.out` | home-path | `6940fa187cb9238b6d15d89af24edd913588a766aff78f4141009250a32e7329` |
| `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/rw_eval.out` | home-path | `dbf45627de2570b4ed00de2825efb0addb765cf385640285edaec1f4320cf5cb` |
| `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/tts_train.out` | home-path | `4756461394a0871876c6f0903157dd6f32f01d09c44954eb8cf2e9118e484eb6` |
| `pc/win/cluster/voice-improve/logs/night-20261123.log` | home-path | `16a9c16047adbd30a4af83a1ffc042d7ce9b9f62d6b95eb66c49ded4baeeef08` |
| `pc/win/cluster/voice-improve/logs/night-20261123/asr_train.out` | home-path | `8c493cac7aaa09d0dd1730d2ba40a8d4b13222166bcd33675ab07a39587e32d7` |
| `pc/win/cluster/voice-improve/logs/night-20261123/coach_asr.out` | home-path | `ab4a518f5181d0fef4be8cc6c87cdc40fe93124039b8db07f5653878e020a4dc` |
| `pc/win/cluster/voice-improve/logs/night-20261123/coach_asr_gate.out` | home-path | `75ce7763642650364f7db93cea0535953001fd3d3658532a5d1170b3a0f32fcb` |
| `pc/win/cluster/voice-improve/logs/night-20261123/coach_rw_p3.out` | home-path | `d8bcb37d133266a1c2735b46536a24df1ff7852939981082beb40c9ec55ceef0` |
| `pc/win/cluster/voice-improve/logs/night-20261123/rw_eval.out` | home-path | `b26ce4c2abdaac47124879dd6a8fbe2bac9273699856be55a28b6c318187f72c` |
| `pc/win/cluster/voice-improve/logs/night-20261123/tts_train.out` | home-path | `ea5979d1de55a0ba0ebe1a472930edac63748305c2380e8a0900f1c90b04152e` |
| `pc/win/cluster/voice-improve/logs/power-test-2026-11-21-2308.log` | home-path, name | `f315ea44bd130cdf2b3c917c2a9ba3423260d579031de78627a5d624aded56e6` |
| `pc/win/cluster/voice-improve/logs/power-test-2026-11-21-2309.log` | home-path, name | `ad08c508d6a2d7402528539170fcd17fefafcf78936eac86e17d6b801d1ecb55` |
| `pc/win/cluster/voice-improve/logs/power-test-2026-11-21-2310.log` | home-path, name | `862df6301ddf930e68ded9d1ce3f9b000890a27e8abfefc70616ce36f5a718c6` |
| `pc/win/cluster/voice-improve/logs/power-test-2026-11-21-2318.log` | name | `595c054e7c7f9b8467b8c2e8eb07bea992a0fad38bc491cc0ad5d61285fe80b0` |
| `pc/win/cluster/voice-improve/logs/queue-2026-11-22.log` | home-path | `94f9c0ae3b9b8260f050bbaa7e67df6c92cec861965c10af0925c601e2229cd2` |
| `pc/win/cluster/voice-improve/logs/queue-2026-11-24.log` | home-path | `8e18a606077197299e063c1ec9933a86e2ff8257b908976af9ef727267f5940e` |
| `pc/win/cluster/voice-improve/reports/report-voice-training-20261124.md` | home-path | `5f3d75ec5452af88474eaf36e433b80ee4ab6eec7e7a99ccb22555bade59ede0` |
| `pc/win/cluster/voice-improve/state/night/20261123/state-dryrun.json` | home-path | `338562ecd2f72b4afe463c18fd84d0924c61599953e45dd0cd87fe81c0a1d13f` |
| `pc/win/cluster/voice-improve/state/night/20261123/state.json` | home-path | `48d123be05967d746101e2716ff0212d87ebb11261422e519433727d6ba0dc2a` |
| `pc/win/cluster/voice-improve/state/queue/runs/20261122/queue.log` | home-path | `2a81750f32f27c26a529378100285c28bec0d6a274fd66dd4b5f46704e9f5723` |
| `pc/win/cluster/voice-improve/state/queue/runs/20261123/queue.log` | home-path | `0cbd24ea65e318e1fc0c1b63f8e86e8585904af7c8643135182ad9554bb31422` |
| `pc/win/cluster/voice-improve/state/queue/runs/20261124/queue.log` | home-path | `b400c8b60242da70e85e4dfb8ca8b020be8a7a2fdf3f964e6353bdc379340390` |
| `pc/win/cluster/voice-improve/state/rw/20261123/adapter/adapter_config.json` | home-path | `075e72b1fa4b27dcf0a23d38a1a866a43a6f120232f04dc3c39633e99a4b2229` |
| `pc/win/cluster/voice-improve/state/rw/20261123/trainer/checkpoint-22/adapter_config.json` | home-path | `075e72b1fa4b27dcf0a23d38a1a866a43a6f120232f04dc3c39633e99a4b2229` |
| `pc/win/cluster/voice-improve/state/rw/20261124/adapter/adapter_config.json` | home-path | `075e72b1fa4b27dcf0a23d38a1a866a43a6f120232f04dc3c39633e99a4b2229` |
| `pc/win/cluster/voice-improve/state/rw/20261124/trainer/checkpoint-50/adapter_config.json` | home-path | `075e72b1fa4b27dcf0a23d38a1a866a43a6f120232f04dc3c39633e99a4b2229` |
| `pc/win/cluster/voice-improve/state/rw/20261124/trainer/checkpoint-63/adapter_config.json` | home-path | `075e72b1fa4b27dcf0a23d38a1a866a43a6f120232f04dc3c39633e99a4b2229` |
| `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/latest/lora_config.json` | home-path | `096a743fd2d5ed4c14d69f73efc884b819eddf1de0e8f47db394df948fa5fa78` |
| `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/step_0000000/lora_config.json` | home-path | `096a743fd2d5ed4c14d69f73efc884b819eddf1de0e8f47db394df948fa5fa78` |
| `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/step_0000100/lora_config.json` | home-path | `096a743fd2d5ed4c14d69f73efc884b819eddf1de0e8f47db394df948fa5fa78` |
| `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/step_0000132/lora_config.json` | home-path | `096a743fd2d5ed4c14d69f73efc884b819eddf1de0e8f47db394df948fa5fa78` |
| `pc/win/cluster/voice-improve/state/tts/20261123/train.log` | home-path | `ce2c473375ac43567dd04174d51ac072b4f3bad9060c983198963d843704e724` |
| `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/latest/lora_config.json` | home-path | `096a743fd2d5ed4c14d69f73efc884b819eddf1de0e8f47db394df948fa5fa78` |
| `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/step_0000000/lora_config.json` | home-path | `096a743fd2d5ed4c14d69f73efc884b819eddf1de0e8f47db394df948fa5fa78` |
| `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/step_0000004/lora_config.json` | home-path | `096a743fd2d5ed4c14d69f73efc884b819eddf1de0e8f47db394df948fa5fa78` |
| `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/step_0000005/lora_config.json` | home-path | `096a743fd2d5ed4c14d69f73efc884b819eddf1de0e8f47db394df948fa5fa78` |
| `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/train.log` | quoted-prompt | `bd53c49919c1e5c03cfdb20d83735699031af655edda8fbecf88510ad4a42ee9` |
| `pc/win/cluster/voice-improve/state/tts/smoke-20261123/train.log` | home-path, quoted-prompt | `c6f12086d32a89b3786091c57f10fad377bd635aa53b8e0bf1f0d7b67cd26eb7` |
| `pc/win/cluster/voice-improve/state/v2/cheap-n99-a0-noreg_earnings22.jsonl` | name, old-project-name | `3a3d667e86f7157676a52e974cae0e05aa65fc0e72bdbfc30fd173f90bed96bc` |
| `pc/win/cluster/voice-improve/state/v2/dryrun-baseline-224910.json` | ip | `18972d77cb8b77a9aa771dbfe92cc754888073d75e084d50b75bffb1f3245f7b` |
| `pc/win/cluster/voice-improve/state/v2/dryrun-baseline-224935.json` | ip | `08aa6e29da715646e00f6fa784f8dee46ea70ea03c39c2da35063da3bd949fc5` |
| `pc/win/cluster/voice-improve/state/v2/dryrun-baseline-230330.json` | ip | `0f463c2dde36fd2921d8626d41be9d1259fc6aa35c523ed1d74b43f6ccc085aa` |
| `pc/win/cluster/voice-improve/state/v2/dryrun-baseline-230735.json` | ip | `3f48eec6355a8cf5dd847a5dcfb1e248f3b9f93412d768f9240988b398f86a25` |
| `pc/win/cluster/voice-improve/state/v2/dryrun-cheap-225629.json` | home-path, name | `2ccf7b06ddedfae8b6d6d7b4063451384733a38bfb01504b37a7164b67e8f7b2` |
| `pc/win/cluster/voice-live/o3_venv.ps1` | home-path | `802cae0a4a6a3802edb56adf9a77feee0af618055b680a9e127993048a668eee` |
| `pc/win/cluster/voice-live/o3_venv2.cmd` | home-path | `909219e5d39998b91ba3cff3ac33867c05673f594a267415821f3d947cfca845` |
| `pc/win/cluster/voice_dl.ps1` | name | `e80e89ea1be3b8d91ea712eef90bfaca03715d373bbbb9db1793654e2756b6ed` |
| `pc/wsl/coach/adapters/p00000-202611192000-q06/sft/adapter/adapter_config.json` | home-path | `01481fb21a83fd733a9f7a2549aae27031bd75c92cee615281d016b6f9f537af` |
| `pc/wsl/coach/adapters/p00000-202611192000-q06/sft/meta.json` | home-path | `8c7a4058806452366d6e155cbd1ed862d56fb1b12934419f3dd07f81791229bd` |
| `pc/wsl/coach/adapters/p00000-202611192000/sft/adapter/adapter_config.json` | home-path | `075e72b1fa4b27dcf0a23d38a1a866a43a6f120232f04dc3c39633e99a4b2229` |
| `pc/wsl/coach/adapters/p00000-202611192000/sft/meta.json` | home-path | `4ccd2635ed3333e22f8f275458b3b4fc8e4ca20a2139a6c7a9ba318f66838329` |
| `pc/wsl/coach/adapters/p00003-202611221900/sft/adapter/adapter_config.json` | home-path | `3f309aeaf36848b3199faa1bb28bffc95b1483782677339f1378f24418a1c2cb` |
| `pc/wsl/coach/adapters/p00003-202611221900/sft/meta.json` | home-path | `a121ad8a3018d6b1bb19dbcc26318201388492248f5433a1b66d30e159084fef` |
| `pc/wsl/coach/adapters/p00004-202611231900/sft/adapter/adapter_config.json` | home-path | `075e72b1fa4b27dcf0a23d38a1a866a43a6f120232f04dc3c39633e99a4b2229` |
| `pc/wsl/coach/adapters/p00004-202611231900/sft/meta.json` | home-path | `0b1fe522945dbc7a65d27552ea5a8cb356f86ad2671ad7ee7d09a28d5b6e48ca` |
| `pc/wsl/coach/diag/attempt1.log` | home-path | `d4c46812eb36530413a9b12a9065802701a9c8fb3ec35ed51ee8f7f381f86af9` |
| `pc/wsl/coach/diag/attempt2.log` | home-path | `8a6bdb6eadcb85e5ed8fe057cb805288b776d0b4063df38d08d1bd81eeb168ed` |
| `prompt-coach-hammerspoon/init.lua` | ip, name | `f691aa68bd4ef494271091ed467a4bdd594c1f821e5c5783f5767ea20867cda2` |
| `prompt-coach/FIX-20261122.md` | ip, name, quoted-prompt | `b1e87ca7c77936fe4184d1c952340e334793bacecd7441d087352d6043edfd42` |
| `prompt-coach/README.md` | home-path | `57286566e092898c081c008320bfbf5f4a26c12a0eb5633ae0673ecf19dff97f` |
| `prompt-coach/app/INTERFACE.md` | name | `b642d02d758e0f47286a2e5952359a36ff7110adc501e8b7ad6bcc01abd8fe37` |
| `prompt-coach/app/LIVE-TEST.md` | name | `1fa03397c6edaab74b3020e52dd1de2d428603898ca476651df97d0b6e73ae82` |
| `prompt-coach/app/STATUS.md` | ip, name, quoted-prompt, signing-identity | `aaadc9da51488aae656df9b0431a551a017db01f8f004a12453cb5f1b2e45070` |
| `prompt-coach/app/Sources/CoachCore/AudioStore.swift` | name | `b025abbdaed4db1c9eaa353b56a2db5b5c14933013a0bbb380afb19c7f4bb2b4` |
| `prompt-coach/app/Sources/CoachCore/BoxPolicy.swift` | name | `25398b882f040e335ae795b387fc12aaa778a59604ead24a9b1e7317ba1420b1` |
| `prompt-coach/app/Sources/CoachCore/CaptureSignals.swift` | name | `03386a74fe389186e44da7830c95155a9a93bd1d031530dcd744e5574508594b` |
| `prompt-coach/app/Sources/CoachCore/Config.swift` | ip, name | `66f497bb4141817a71ad38154b5071f13bbee12d78c7c292cfaff630fecc8cf2` |
| `prompt-coach/app/Sources/CoachCore/EditorBridge.swift` | name | `28fdadf5db7b2fc99bcef6677f8cb6070e23a3649e86aaebb1270acae44df20e` |
| `prompt-coach/app/Sources/CoachCore/EditorReadRetry.swift` | name | `babc4eb9030fb4ea1f68bd3026fbd49213663c2adb5e747bc2e334ced94338f7` |
| `prompt-coach/app/Sources/CoachCore/EventLog.swift` | name | `192078fb4007e22a8b4e61bbf5be13083eacaa561225e6a56a4d37c1ca2d8f45` |
| `prompt-coach/app/Sources/CoachCore/History.swift` | name | `9e7730a72ec1ff467b9c117b0df7b48e984e1afc018ce5f8f1b272af61551196` |
| `prompt-coach/app/Sources/CoachCore/ListenMachine.swift` | name | `101278a931fec5685be0095cde9d3ff6e6e85ca5892f0a2c52fbf33f16a68668` |
| `prompt-coach/app/Sources/CoachCore/PermissionGuide.swift` | name | `8abf27efd9cc5585fa2952ff403a29346a1ee5440a3431714e77dc044808d314` |
| `prompt-coach/app/Sources/CoachCore/PostEditWatcher.swift` | name | `993e2aaaa7247409d4bf7984d7f55f1819edd0da8a8d463878a7137ee985cd09` |
| `prompt-coach/app/Sources/CoachCore/PromptStore.swift` | name | `610e3a08bd791da5670862ff3093db5f40cec0991eadeed2049ff32e8fe0a022` |
| `prompt-coach/app/Sources/CoachCore/Provenance.swift` | name | `4d15fc6082b0dd8beb9450aa83d6a218f021703496c5cf5e66a2aa5e671b4e7d` |
| `prompt-coach/app/Sources/CoachCore/RewriteOptions.swift` | name | `14e6c076615175b247a2f1b134814fae615d895a18584b0fad197f4741b02500` |
| `prompt-coach/app/Sources/CoachCore/RewriteVersions.swift` | name | `7e440b2b5a2eddf6411f4b8e77ecfd81b930a8e88d631d851a98226a1c66477d` |
| `prompt-coach/app/Sources/CoachCore/Selection.swift` | name | `db02d9bfd776b7383df0015ebc804b6db767cd4fc6f62fff993047863100dce9` |
| `prompt-coach/app/Sources/CoachCore/SpeculativeEngine.swift` | name | `dfbca910b391f2c5f1f54591cb5cb80dccbd246c276baaf76c6f975e46af0ad8` |
| `prompt-coach/app/Sources/CoachCore/StaleRecovery.swift` | name | `57a5e1e777c2e751d5d0995c369f90d671afe563c53a735ad75353ece58ee571` |
| `prompt-coach/app/Sources/CoachCore/SubmitDetector.swift` | name | `4eea710988095dbd8eefc2035b2476f93a698629de2c31d8a608003058d9fb3c` |
| `prompt-coach/app/Sources/CoachCore/TerminalGuard.swift` | name | `3237122f59f4f28132a64327356905300f929c241e8e321fe45111b24f84971a` |
| `prompt-coach/app/Sources/PromptCoach/AXSelectionTest.swift` | quoted-prompt | `e00e330fb1b503607c72a97b1664f7df8fa3c1d707c41aa9d796e2ded57c7f7f` |
| `prompt-coach/app/Sources/PromptCoach/AppController.swift` | name | `4a2de0c13533ea1134cbdcfd5178d438f76f7a24c81874fe9c8a442b5eb5fc5f` |
| `prompt-coach/app/Sources/PromptCoach/BoxTest.swift` | name | `eb93fd02b119b9d5f04d32402b9533dbedf774f5004dcbe4c4930af4414e1737` |
| `prompt-coach/app/Sources/PromptCoach/CaptureService.swift` | name | `feb773887a46688cec053f3ac4779724c674344cde601a2ed57af242087eb9a9` |
| `prompt-coach/app/Sources/PromptCoach/HistoryWindow.swift` | name | `38bad763c49f3d6cd04bcee567e6b547c3b4e3dca4147767339a858b6db17860` |
| `prompt-coach/app/Sources/PromptCoach/Popup.swift` | name | `dc391a41b711599633dbd6b3f89cbfeb43e4b032eb443ad17406fe3777e84365` |
| `prompt-coach/app/Sources/coachdemo/main.swift` | name, quoted-prompt | `b90dbd37118efb91d36296584755e9792cbb513352de51e4ed4e9c23759c4c5e` |
| `prompt-coach/app/Tests/CoachCoreTests/BoxPolicyTests.swift` | name | `101eda9eda65216f09d53fb66db1865d6bea7c236b3c431da9fc52dd304f7f95` |
| `prompt-coach/app/Tests/CoachCoreTests/DictationShiftTests.swift` | name | `f7d153455fba21c9013f3109582913391ee69a1581271f9de138bffd908d86df` |
| `prompt-coach/app/Tests/CoachCoreTests/EditorBridgeTests.swift` | name, quoted-prompt | `8a834449d88696ba46994b0c8353de52aa624e5176eea54fd1df219b0a6a2f0c` |
| `prompt-coach/app/Tests/CoachCoreTests/Fix20261122Tests.swift` | name, quoted-prompt | `812ca1a40d7770476dfd97713da4942ee6e924ade1e565287a992790f4624d17` |
| `prompt-coach/app/Tests/CoachCoreTests/ListenMachineTests.swift` | name | `db89cbb8088dae2d6fc2646b60402d0ee4928e8ecf111d82aa373a470542a529` |
| `prompt-coach/app/Tests/CoachCoreTests/PromptVersionTests.swift` | name | `6e76710ac124562d17b6da0bd20c76e76fe0959b16c9538527ee63fec2f4db4f` |
| `prompt-coach/app/Tests/CoachCoreTests/RewriteOptionsTests.swift` | name | `272db0cd8787cd94a26bf8d1362454fe724f436d5ce4cf26984a3fb0d1c16cc7` |
| `prompt-coach/app/Tests/CoachCoreTests/SelectionTests.swift` | quoted-prompt | `dc315f488162c78803a34207dcd359cf907661777e229327a511d4723222191c` |
| `prompt-coach/app/Tests/CoachCoreTests/StaleRecoveryTests.swift` | name | `d74a2fa7826736a42e5e06f10e053d58e2dc2b17708ca004e9f19c6cf7f888a8` |
| `prompt-coach/app/Tests/CoachCoreTests/StuckBoxTests.swift` | name, quoted-prompt | `de3d2e7635bc702a993247eeccddbc6735fa5e7ec143ec88fa57bd7539a0d71a` |
| `prompt-coach/app/Tests/CoachCoreTests/SubmitDetectorTests.swift` | name | `302bc8b9b9ccbc309c8a0ad0f784f3ac66402fd6f573d538fe27e8e1f8b418d7` |
| `prompt-coach/app/Tests/CoachCoreTests/TerminalGuardTests.swift` | name, quoted-prompt | `29a1aad077b06589ea549c095dc7b46386d493f45bf3f56e5d1b5df8e448ce2a` |
| `prompt-coach/app/config.example.json` | ip | `75480f33abf9fbad75c9c2072476d6d6e8a799bb0f13af7802fb4266a801d737` |
| `prompt-coach/app/tools/e2e.sh` | quoted-prompt | `82503ad283d705d63fb48b1403f925231deceb1bf50051f1ec9998fcdb57b0d5` |
| `prompt-coach/app/tools/install_editor_bridge.sh` | name | `7b1e92c9503bfb74b2cfbee81f0aea8e6511b40722f640847d21cc589fbc496a` |
| `prompt-coach/app/tools/pc-editor` | name | `6100d13b131a249e99dcc12857b12be93f17ef7138df76f5168e525a25ab9d77` |
| `prompt-coach/app/tools/term_editor_test.sh` | name, quoted-prompt | `922c5d2429bce7df4738c4b1f7c35038635af2c6084027f7ec97b3f5ec869412` |
| `prompt-coach/app/tools/term_screen_guard_test.sh` | name, quoted-prompt | `2bf91d41cf9f7cf6e720522b52fb08cd5b25e4eff6c21e09a971fe7ad3437405` |
| `prompt-coach/app/tools/term_select_test.sh` | name, quoted-prompt | `e4a0a02e8bf78c29eda507d2a6a76ef1ba57d821a1352dffe4efc6300b846b3b` |
| `prompt-coach/app/tools/term_select_whole_test.sh` | name, quoted-prompt | `a02a9d5989104f604de94c8b1d0ed83917ff64cbfd9523c6cf772feaf84d1cc6` |
| `prompt-coach/asr/STATUS.md` | name | `4a264778b30a0aa9c6bf1cf77fc578c600e6a7dbbb8ec6baf3402d9dd8f7a5cd` |
| `prompt-coach/asr/asrlab/asrclient.py` | ip, name | `1d7d6b373d1e23f7b2b6effcd36c27dcf90dd4151fb384be86308543bbe2a360` |
| `prompt-coach/asr/asrlab/data/common_tokens.txt` | quoted-prompt | `6cdae0fe28abe6abb3d546f859b95bb912cbc9011fc2648482a9a95735506320` |
| `prompt-coach/asr/asrlab/evalrun.py` | name | `4573301057b949a3695ca1298887958dae91c3012b610173ac9a25674dc0c4f0` |
| `prompt-coach/asr/asrlab/hint.py` | ip, name | `5fb54d515ff45c0d718f910a0505c7948e44f19ad36daf9f7cc22ee882558e87` |
| `prompt-coach/asr/asrlab/label.py` | name | `ae66d5604a93bdfb16176088e850ec2b44d17dc1cfd1002c7b65f55639ae76dc` |
| `prompt-coach/asr/asrlab/nightly.py` | name | `f803e1d73db2a074098134b697a3a1da64bb7b606e34f673b48cb4e9e720c92e` |
| `prompt-coach/asr/asrlab/splitter.py` | name | `7257b9c01f6f43152d07bf9623834da3e3308c61b47c8ff7278fc5530a357601` |
| `prompt-coach/asr/asrlab/store.py` | name | `decfb8582efd3dbda4c33aa940a9a9861f2b458c7995fbac6ba99538d2ad5127` |
| `prompt-coach/asr/asrlab/swap.py` | name | `24995782c1383ca6649fd90a437185a2c0f8e85fce4164c5ecf16e6d2a1b118c` |
| `prompt-coach/asr/asrlab/synth.py` | name | `debed178d5168867688f56e2ab21f208eabe3ee063c80089e76b873b09fed876` |
| `prompt-coach/asr/asrlab/verify.py` | name | `e6285e9ba54d7b41c4487d78ff06242c4f67e388d37b580f2be0f07c56d07800` |
| `prompt-coach/asr/asrlab/vocab.py` | name | `d08baee51ccbe3896c1ca01969b960fe26daf723ef261f56471c8133a2dab20e` |
| `prompt-coach/asr/runs/b6-rehearsal/b6-report.json` | home-path | `080fc82ff17dd08562bb7af3fc6495234862300fe3d1d8ec81a655fa9241a8f1` |
| `prompt-coach/asr/tests/test_vocab_splitter.py` | employer-term | `0452fb66e64c8c2f8b2b2fa38e9d05bdd8361b4e66410538f54dd60d0bf32d40` |
| `prompt-coach/asr/tools/asr_smoke.py` | name | `ed8e927f8adba5a7a782dd1498be90a776e31ba70c696d1a46e7c7e7b06f228b` |
| `prompt-coach/asr/tools/cpu_smoke_pc.sh` | name | `e4233a9ac24bdfcc919783a476c4550f35279358db4c95f254106a14e6427e24` |
| `prompt-coach/download/pc-coach-dl.ps1` | name | `fd42584435894f64b2e7a37fa7692ab06f62b0ec9a07a46ecf430c483b56c559` |
| `prompt-coach/lab/ARMS.md` | name | `397350d1c08501dd66a183279004d95da53502d93e3a579331771bac1b62188c` |
| `prompt-coach/lab/PC-RUNBOOK.md` | ip, name, old-project-name | `b3c40da06d1022fac9d747eb358b78be3a1d1325e51bc049e0751ffb5acfc757` |
| `prompt-coach/lab/STATUS.md` | name | `3b95565d0151518a66473cf48cc7da13ca005c3033525aac091905c609b4d8de` |
| `prompt-coach/lab/coachlab/clean.py` | name | `77f64be1e5a12c1624f676f06b5dbc08b87cb5cf401d36bd09e85327143c96f7` |
| `prompt-coach/lab/coachlab/datasets.py` | name | `878fd4cfa4c945fb9e6c6f5837e3123637e3004933f5c2ebf6fc75aa2ec03b6b` |
| `prompt-coach/lab/coachlab/evidence.py` | name | `3098d400a09167d27939e7c26e6f9f48575ce6da51c0d7ff1bcb78f0637f21f8` |
| `prompt-coach/lab/coachlab/gate.py` | name | `4f6446c9e4ebfd13c74bcab7100ddb3318ed2da75878660c91239a71cba88f82` |
| `prompt-coach/lab/coachlab/grammar.py` | name | `2c8f018f4765d69bbc682c1c0e2f5db44a9dbabdae0757c7f4f335c20490f6cb` |
| `prompt-coach/lab/coachlab/harvest.py` | name | `7f9c50e48fe10b0c6e3881fc7dba53c8843337a2e67bc70f81fd7ac3d65d4832` |
| `prompt-coach/lab/coachlab/labels.py` | name | `94ee4df627776789e5cd060b816f10c41d62ae2300b5d95cf3bf400f75541cce` |
| `prompt-coach/lab/coachlab/pc_stages.py` | name | `a0c52badca87429b51ae1ee491e8447286439672dc4ea201e88a47a6790e2c5c` |
| `prompt-coach/lab/coachlab/promote_hook.py` | ip | `b1532e64e0fe4b8e57695da5899df4d849a93baad823b0e4590bbe39da257d2f` |
| `prompt-coach/lab/coachlab/prompts.py` | name | `83a738fc8230ad85fc89241c58da51158041af3e4a00b3224dba986bdf980d84` |
| `prompt-coach/lab/coachlab/recal.py` | name | `779636e172f763d4d7ea3965a46b8c2c7fa68f304b96ff0a824838d2a61c66c1` |
| `prompt-coach/lab/coachlab/scorers.py` | name | `29f7623bab2f629c5ff26eb3df91720e9063b8b2f3144c61c562d8f0ac8f5716` |
| `prompt-coach/lab/config.pc.toml` | home-path, ip, name | `47f94c942b6d2912cc512a26a19334604c30ef392bcf92a001961af6e8a87a44` |
| `prompt-coach/lab/config.toml` | name | `aa90941340d8ba1f8698f65f39c260e188ce24d26e86046fbeda14208be195f6` |
| `prompt-coach/lab/eval-20261122/build_set.py` | home-path | `cfd3d1b4c9092af7dd1b31cdbcabb8808bbf4eac4be2791d08790385dfd5f3ed` |
| `prompt-coach/lab/eval-20261122/run_eval.py` | ip | `79aac34293eef60353fa942f132ceb6271f645bc88395f7759dccf8a8c817a60` |
| `prompt-coach/lab/eval-20261122/score_similarity.py` | name | `38041da241b6ed5563a9689032526f4d2d3a3ec44ce085fc8cbf9df5bb1996a8` |
| `prompt-coach/lab/scheduler/audio_maint.sh` | name | `97129ccc3edaf6fd90c6deb340a1665bfa530b9234b65ba12adf5566cc87f304` |
| `prompt-coach/lab/scheduler/com.cluster.coach.asrb6.plist` | home-path | `dbb2c33331a98acfc77ff805760afd070028c9668bd25f158c431338f95bf5a2` |
| `prompt-coach/lab/scheduler/com.cluster.coach.asrpull.plist` | home-path | `e1648d21b84b96b5265f9b246352c6121c537f9681ba72031d374ae52931f1fb` |
| `prompt-coach/lab/scheduler/com.cluster.coach.harvest.plist` | home-path | `01b67f13a37949be86f30697704d71899515157445eebf0e973f4697b53319d5` |
| `prompt-coach/lab/scheduler/com.cluster.coach.report.plist` | home-path | `649996fe29e68a2e28d3a49ef1f69474d1466bd343f133ba622d73b5a86f0835` |
| `prompt-coach/lab/scheduler/com.cluster.coach.tgsummary.plist` | home-path | `43d1f32772f60817e7a2612cf948440c94a3f77f3f095e514efb86be26309f60` |
| `prompt-coach/lab/scheduler/install_pc_asr_task.ps1` | name | `ba829fe797cb69f75d2d837e3ad38193d8035317a4cd9f5ab77f6202b1a063a1` |
| `prompt-coach/lab/scheduler/install_pc_task.ps1` | name | `4922f33355ee569aa960beca85af5b50ee032d0d78164f6f6503a9acc1ee0d3d` |
| `prompt-coach/lab/scheduler/install_pc_tasks.ps1` | name | `17d629513dd53c664ab4111c3badaa8adaa4d3a1e1c991b6b37e83aae1810c4c` |
| `prompt-coach/lab/scheduler/mac_report.sh` | name | `715e1f16030c4b969a613b8c31d8899070db7a6266bd954a221289e16a40312e` |
| `prompt-coach/lab/scheduler/pc_asr_nightly.sh` | name | `cbe538d5a715fe46764d0e3753002b273600a1a5ab5ef3813731d044541e520a` |
| `prompt-coach/lab/scheduler/pc_nightly.sh` | name | `3216f705ccd3b4d7c7bd2341512583deb1f722500511a8ef5d2ede7f2b312bfb` |
| `prompt-coach/lab/scheduler/push_to_pc.sh` | name | `2a1ba7baf235b61be6072fe52acb52fa391c699fab8063ddea6e3862ecd39823` |
| `prompt-coach/lab/schema.md` | name | `3f64a76e7ddb1354da1b60f39e0a536f8c9e4e276a6d3ed537de8b7997e57721` |
| `prompt-coach/lab/sim-out/sim.toml` | home-path | `9a40c2dfb2a62d75ee4bb3e355977bdfe478b391b8116adc7f5d30eae42005b5` |
| `prompt-coach/lab/sim-out/simulation.log` | home-path, name, old-project-name | `859754a4408c2d1266a5a94a1fd47da81a61ec1c079dfd7a3eb1115180d67c7c` |
| `prompt-coach/lab/sim/simulate.py` | name, old-project-name | `5fa43cad4c273c6a616b7305ca0387ddb996081b27b2c5f7add9f0cc1962ec02` |
| `prompt-coach/lab/tests/test_dashboard.py` | old-project-name | `7a70742c55a0afb135c341d7d38b50fc160959a14ff564c4c691444cd5c018ea` |
| `prompt-coach/lab/tests/test_gate_evidence.py` | name | `5b6681fef35ef60df9ef7693704336b474866bffccfb55eeeea9a5c3428b9df1` |
| `prompt-coach/lab/tests/test_gate_ledger.py` | name | `47841cdb50051c8b50d0defc02a705ec4b724700168d63d877d93de2e8ca4a13` |
| `prompt-coach/lab/tests/test_meaning_guard_relative.py` | name | `03de7528fc115f81c67d9dfafa973b1e0d635bfa1b65284909bde8e7d022f3ed` |
| `prompt-coach/lab/tests/test_nightly_guard.py` | old-project-name | `7fe9dcadb2498959f9c23e23ce685f75ec6a74cd42bcf60cda785893da0905c9` |
| `prompt-coach/lab/tests/test_pc_stages_e2e.py` | name | `0142e04101d556c9447726a60deecbf581390767d6cdba1c34378ae4d2cb40fa` |
| `prompt-coach/lab/tests/test_review_fixes.py` | name | `dcef9df530b926387259da9a9f61b2996c84b62613e6127d2486c5daccbc50fe` |
| `prompt-coach/lab/tests/test_scheduler_specs.py` | name | `8d8aedf94957d573b3f2c320dcb4435bb8105fd2faf3a8145a68e54684ade774` |
| `prompt-coach/lab/week_schedule.toml` | ip, name | `48b6a3dce3fe3d66f96bacaca61bf11f23faa5564946c56a7922d398b0e52cd2` |
| `prompt-coach/ops/STATUS.md` | ip, name, old-project-name | `de6604a237cdc720d6c3c49d6b59eed1e90bc06570f809aabcf6dd9433bfd9e1` |
| `prompt-coach/ops/alert/com.cluster.coach.alert.plist` | home-path | `6173137897ac00658f8dc666a97e6c39a24b0d752ab4563643b430bd800bc25b` |
| `prompt-coach/ops/alert/pc_alert.py` | ip, name | `8660b6f37277eae3614b9c409d2b22209540034388c50d6fe19096085a044b2a` |
| `prompt-coach/ops/chain.log` | home-path, ip, name | `8214a7600d067a4a2f4f997a304586fc1b5eff50204d44ebe88cf069abdc5092` |
| `prompt-coach/ops/logs-small/convert.last` | home-path | `f892a2415426fd8d04407a799d77caf6cd4680f14d6564a70f37092592504192` |
| `prompt-coach/ops/logs-small/convert.log` | home-path | `d4b1ca513c2392fa378d5cfb4f898746d46bf0fcc9e4905dd9e1bab08c3eafed` |
| `prompt-coach/ops/logs-small/gate.last` | home-path | `d5cbce32c7c0dfcdb93551647b91302f354db30d5c67b37bceacdd862f328a44` |
| `prompt-coach/ops/logs-small/gate.log` | home-path | `09b45e1999b39f4d509ef50f738cf3243005df22b87ebc04985026a1badd8b29` |
| `prompt-coach/ops/logs-small/prep_base.last` | home-path | `bf4912081ca52190df58b48afc8e82c73e3924b8fbbecad55f678b5fbe140616` |
| `prompt-coach/ops/logs-small/prep_base.log` | home-path | `38cb9bbf1c324ea714236ce0d4473a92d5a3ee98374a637cf414b18fabe36c41` |
| `prompt-coach/ops/logs-small/report.log` | home-path | `070134db205d455ff36f18f941b15158d2ee37f2f9c9df1434df4f7e8df6c87a` |
| `prompt-coach/ops/logs-small/train.last` | home-path | `a6b3304fab8dcc32ce9b3b181ad137b26a2960071f5e96da31a448df0efab1f5` |
| `prompt-coach/ops/logs-small/train.log` | home-path | `26745d01512ef81258dd5b71e022db51067cba1d2d0cbf8e9fa2d3cf91e186c2` |
| `prompt-coach/ops/logs/convert.last` | home-path | `7c711a9cf38e345fdcccb7447cfaa21195792b4333fa96681519fe1a62962d05` |
| `prompt-coach/ops/logs/convert.log` | home-path | `cd64c74692546e6331ca6c26cf307be851313fd0455def638f7861b33e46c46d` |
| `prompt-coach/ops/logs/gate.last` | home-path | `6e37a72af5be23242d78c6d7e5347744a7ca979df8d5203ba1206a52d970d9f9` |
| `prompt-coach/ops/logs/gate.log` | home-path | `b8fd1adde42ba815ca650850e247f25b925ad9731df68bd45b9fa567e31e7782` |
| `prompt-coach/ops/logs/inventory.last` | home-path, ip, name | `53bb3274888aa99f2cf1ffd3bda80a811256e58f0cb210d555806b6e57b138f2` |
| `prompt-coach/ops/logs/inventory.log` | home-path, ip, name | `e5b4b6f5f30be61adb941e36eead0a816c6afe7699a8f25ab6dd032499e9eb6d` |
| `prompt-coach/ops/logs/prep_base.last` | home-path | `e8f2c0f2d614017c912ca3521cef666926438fc786be15f8441af6988cd3cb23` |
| `prompt-coach/ops/logs/prep_base.log` | home-path | `7bc7a6f9c4d222934a5885a25264579fc7dbd40efbda69aac96b15910402a9a1` |
| `prompt-coach/ops/logs/report.log` | home-path | `07209da7609c780071555c63a99c1ef5296b44c4142c8f246cccd548f0edba7d` |
| `prompt-coach/ops/logs/servelab.log` | ip | `6d2dc859e63a52eb62bd66da7aaa387fc2c8ee6b4c3621e7838ae10e206824a4` |
| `prompt-coach/ops/logs/stage_bound.log` | home-path | `fab9a7108514cf5492d9bd13643bb98fb788af8ad19f93d85e885f2585bbca67` |
| `prompt-coach/ops/logs/stage_bound2.log` | home-path | `ddeebfef0c681b7dfeb5bbc51e44b99ff73579403a7cece3cfc1c05e8706a5a2` |
| `prompt-coach/ops/logs/stage_bound3.log` | home-path | `8b88a230ea2d3ade6e84cf73463e3973932a7dfa0418f7bb91461b6ce8927de1` |
| `prompt-coach/ops/logs/train.last` | home-path | `199abf0f7e469784ae16f2729780841acae70feb6dc99247121eadeff16a5a4b` |
| `prompt-coach/ops/logs/train.log` | home-path | `d2343942b0b9e7c2ceebb883f56bd1b73cf08bfb0574784e18145449af8436ef` |
| `prompt-coach/ops/parity.py` | ip, name | `c27606cd1a7ce49b2ce82e07707e7c44d25bb82d3ef0b947795e78d5d2246f53` |
| `prompt-coach/ops/pc/apply-24x7.ps1` | name | `21ff26012ee774b3a609d0ac322eeb0490c41f3956683004aedb79e95dc2a6aa` |
| `prompt-coach/ops/pc/convert_one.sh` | home-path | `959dc2b19b628ef87a20c267d3c06453b8d4689ea1438f48e5a67fd2692119b3` |
| `prompt-coach/ops/pc/inv.sh` | ip | `80b711826d5f28a64b2b81eee1b34199fc6a1ab1841e1601c2b2c1cb780b36c8` |
| `prompt-coach/ops/pc/wifi6.ps1` | name | `33546fa594345b6e9f325be3a874d4a30aaf6bcfce3ddf66fae74d057bac2435` |
| `prompt-coach/ops/pc_up_chain.sh` | home-path, ip, name, old-project-name | `6164b859297e5e306e720e8c3d0ac5aa77d92ff98ca00ee63d00a1e63b4469a6` |
| `prompt-coach/ops/results-small/inventory.txt` | home-path, ip, name | `7b1482924c8225058e1cb4cfeafa79f03c2c041a8a39a55f70c118995f0db3fc` |
| `prompt-coach/ops/results-small/latency.jsonl` | ip | `4b10c665be4fb8fec15b4a503b20958199a1243ae60fe000dcf7838656ff98bb` |
| `prompt-coach/ops/results-small/state-p00000-202611192000-q06.json` | home-path | `55afcdeeea13de97ab0da1167e190fc49dfed31e7d2f1e2c752c0b59ef459183` |
| `prompt-coach/ops/results/first-gate.md` | name | `9ad550b4a73a4d5015507da9dded1713d7f0b8b5ba1a20df783657f691be632b` |
| `prompt-coach/ops/results/inventory.txt` | home-path, ip, name | `7b1482924c8225058e1cb4cfeafa79f03c2c041a8a39a55f70c118995f0db3fc` |
| `prompt-coach/ops/results/state-p00000-202611192000.json` | home-path | `d8c6b66f8b101b1cb41484eb34b64125b5cb9f0e4e58b50f3c54c132bb7efb50` |
| `prompt-coach/ops/state-small/base_dir` | home-path | `10def4f2fd75c603045630ecfdf53bb50d1ce9f300ee1df2ec5ce7606319f6e5` |
| `prompt-coach/ops/state/base_dir` | home-path | `d2a385e60770cfbd409cc4d2ed086059b6dc7c3fa892655140ed14ea0731455b` |
| `prompt-coach/ops/tests/test_stages_parity.py` | ip | `eaae358e6e4628e71ac841a899a80fe9102ea9488c4e98c1df46f2f0a587545c` |
| `prompt-coach/serve/STATUS.md` | ip, name | `e25aac5ff44347f5d00713b4f8e08a77447fbc853a409ac64d8db06072b17518` |
| `prompt-coach/serve/demo_run.py` | quoted-prompt | `c60b57f2ccad4c5a82e21624f2321f17682c0f378832785f1b86d87aa678f27a` |
| `prompt-coach/serve/lab.sh` | ip, name, old-project-name | `a994399b188018689ebd309b1fb7908315236fdbac1cd6d4204197b576d302aa` |
| `prompt-coach/serve/latency.py` | ip, name | `1bab7eea23d352f3e97cdcea0732fec15b3da93f6922f205637e381cfc07d275` |
| `prompt-coach/serve/pc/coach-watchdog.ps1` | name | `8498a8aefe90eb8c2287cc8534505cc97b7db565bfc43d77495df2f2daf4bb8b` |
| `prompt-coach/serve/pc/gpu-clock-lock.ps1` | name | `e26a742a2bc836682452a2aba089f682e65ddccafb042ac84e6001a0f4e8298d` |
| `prompt-coach/serve/pc/register-coach-task.ps1` | name | `8c7690222bec5c5314313fdde4c0dffe5fd6abf191ee717c6459227d9c4af27a` |
| `prompt-coach/serve/proxy/README.md` | ip, name | `d5190a5cbbddd9afdc849aa899e496b37a8096f84eccdcac197b04f515bf0bdd` |
| `prompt-coach/serve/results/latency.jsonl` | ip | `df22955095875f5a9d55255c92913712874c9b179c6ebf1c28f4ed7ccac78067` |
| `prompt-coach/serve/swap_test.py` | ip | `7cfd04a929cd5b9038210e49aa99c6a4e4480c0b6718eab4e838b8c0557746b3` |
| `prompt-coach/serve/tests/test_day_lab.py` | ip | `86e62b3459559be462c33d0972e64540ba429cba91d5e22bb816c5876a273bf5` |
| `prompt-coach/state/promote-ledger.jsonl` | name | `01d4b83089a3e12bc2523f4fc6ed2f22b8eee0f7f584c6d12b8897fc3a00ba5a` |
| `prompt-coach/tools/coach` | ip, name | `79d61c1c250685792a5db146088a9d0ac6198feb5463f93edf25e4d39253736e` |
| `prompt-coach/tools/resv_skip.py` | name | `7468539bb523abf49ea68f38f4428b4efd2d52813eef9531f1e0c3787dcba5ce` |
| `prompt-coach/tools/try.sh` | ip | `e89fbbcb03ad1dc43b762576da42af21ecdcd3ca259739d16bf8f203021884fc` |
| `voice/voice-improve-land-20261124/autopilot/morning_report.py` | name | `9a307050d99f02a5176abda4bf38f4c9f7982d8271489c3cfabce891141fe650` |
| `voice/voice-improve-land-20261124/queue/tests/test_voice_unload.py` | name | `00f46dd3c203ad2220f85efe18fb3891b6d39fd789c5ffc05aa5993f3eb7d2f2` |
| `voice/voice-improve-land-20261124/queue/voice_unload.py` | name | `97450492d1425fab0854a83a3849bcbd65d177a281a35f65bb76e2d96f870d26` |
| `voice/voice-improve-stage/autopilot/last_good/config.toml` | ip, name | `b600a0639a75717f10388bd4ed6c23da7ac9bfb0a3b89e83a20562157af1073a` |
| `voice/voice-improve-stage/autopilot/morning_report.py` | name | `9a307050d99f02a5176abda4bf38f4c9f7982d8271489c3cfabce891141fe650` |
| `voice/voice-improve-stage/autopilot/runs/launchd-com.owner.vi-autopilot-report.out` | name | `47edc2943d5c955284b0fc2bd0d010d6bc631d046783e0ed34e76a52d3127f4a` |
| `voice/voice-improve-stage/autopilot/runs/launchd-com.owner.vi-autopilot.out` | home-path | `4bf4c1e263a6492bd9e9e1ef0858031347cf9708f0ebf34539c11efdac53f292` |
| `voice/voice-improve-stage/config.merged.toml` | ip, name | `b600a0639a75717f10388bd4ed6c23da7ac9bfb0a3b89e83a20562157af1073a` |
| `voice/voice-improve-stage/config.night.toml` | name | `6f9ebcd7bb5c09e12d7443a2803e494617000ece57e2b9042ca86b744761cd76` |
| `voice/voice-improve-stage/config.toml` | ip, name | `b600a0639a75717f10388bd4ed6c23da7ac9bfb0a3b89e83a20562157af1073a` |
| `voice/voice-improve-stage/queue/night_pull.sh` | home-path | `e0e0246551282a4dc9c473a1044452f1dece167b0fcca719ea998c3b91a52c32` |
| `voice/voice-improve-stage/queue/night_run.py` | name | `be522469d34dd2db572cefe167ebe08683ef38e0ab890519554f08193c95a02e` |
| `voice/voice-improve-stage/queue/tests/test_voice_unload.py` | name | `495a64b387d70c8ea41c6dc11febea22b85c9e51a7624065c4e55be205643815` |
| `voice/voice-improve-stage/queue/voice_unload.py` | name | `76627763113016bcf0ee03ea66a35badfbcc41ca1180f627c270bead44bbfa8f` |
| `voice/voice-improve-stage/rw/ab.py` | name | `37ec15566054ab7b3aebb684752c2c471e35469ae994629305d36c36d23d4340` |
| `voice/voice-improve/asr/train_asr.py` | name | `1f6f664b07dc0b38a00b3c5fe664f06e4d41986d9d321fc53c7e8ec057a37408` |
| `voice/voice-improve/autopilot/briefs.toml` | name | `c7f716bac97137ec556a83d7c7ea8b2758830db0814d23e5b5327d36780306da` |
| `voice/voice-improve/autopilot/com.owner.vi-autopilot-gonogo.plist` | home-path, name | `84fba337c3e598777043f07d6b6bac21caf00236af346d01a11fa1fa32c5477e` |
| `voice/voice-improve/autopilot/com.owner.vi-autopilot-report.plist` | home-path, name | `53ec069783b20b4ec0d94168431d5a409e4bc566ec1824c45f0b39923e35ef7c` |
| `voice/voice-improve/autopilot/com.owner.vi-autopilot.plist` | home-path, name | `47924f8a195a54d117919a99cb71ac0ac563c192e6b055a98308af43fdc8c166` |
| `voice/voice-improve/autopilot/last_good/config.toml` | ip, name | `937711b2c8ed6bf3f8f9b47a84bd51885616517f7633627ff9f83a908278a3eb` |
| `voice/voice-improve/autopilot/morning_report.py` | name | `cd362db6c51466cc01b9df96b06435fa2efce51a2d295e7e3d12ef4a6ea74a84` |
| `voice/voice-improve/autopilot/runs/2026-11-23/V6-1-1/checks.json` | home-path | `aa99dcef1a2c136dd35bcc7274f40da72ed97773ba41c197b7d6cd8a8bba8fca` |
| `voice/voice-improve/autopilot/runs/2026-11-23/V6-2-1/checks.json` | home-path | `d02cc5c9c599e8680e4a1ef848c45bb62804f9e038321a4a2fefcc776040f45b` |
| `voice/voice-improve/autopilot/runs/2026-11-23/autopilot.log` | home-path | `d738ab3e640ff735f9ec9f9b54b4580345ebaf5d3cdcbabe042ca074449b29b1` |
| `voice/voice-improve/autopilot/runs/2026-11-24/autopilot.log` | home-path | `edde1fd81a2d9da802d8d4bda798477b4aca14db00ebbda0ca3b813c16ee481c` |
| `voice/voice-improve/autopilot/runs/2026-11-25/autopilot.log` | home-path | `c5c621426993cec5f691ef076a5e14e533f075e6cd47b4f6f4bad1d01e4591b9` |
| `voice/voice-improve/autopilot/runs/2026-11-26/autopilot.log` | home-path | `09770c084d899a887ca9c7cb3d441ed7e7d67a891893d6185a71868d1a8a1500` |
| `voice/voice-improve/autopilot/runs/2026-11-27/autopilot.log` | home-path | `60dc07d2b142fb2d8ae6096e50a8e40b2f37fb8a4a9d3a5b9ea71f2842ef746a` |
| `voice/voice-improve/autopilot/runs/2026-11-28/autopilot.log` | home-path | `adeca7301976c4868254389a9fb68c3057bbd304eee493db9fe838ed091cbef2` |
| `voice/voice-improve/autopilot/runs/2026-11-29/autopilot.log` | home-path, name | `47ce6ee74437d8e700a9e326e7a461cd836af8cc5d8c1e25a5e7524f4ee35f68` |
| `voice/voice-improve/autopilot/runs/2026-11-30/autopilot.log` | name | `795683e969615d36031a74ebe822e755a37d789c34876f773005039a295be69a` |
| `voice/voice-improve/autopilot/runs/2026-12-01/autopilot.log` | name | `d411b766b3e3f8504dda3e338bb5b17c1023bb4727ed2065e48807e562ee6d86` |
| `voice/voice-improve/autopilot/runs/2026-12-02/autopilot.log` | name | `bbd58f6c4d047115a009e36bb616ae1e8f49bb0f04ff5ef59953246d098e4476` |
| `voice/voice-improve/autopilot/runs/2026-12-03/autopilot.log` | name | `d4db289189458d3da2fc912e9caa49adde8ff77f7256e0bcba6e4a619b61ebbe` |
| `voice/voice-improve/autopilot/runs/2026-12-04/autopilot.log` | name | `39809100e463920bcf63dee57f9842c92642a88495a3902a02ede53155c439a1` |
| `voice/voice-improve/autopilot/runs/2026-12-05/autopilot.log` | name | `7a8cb5035aaed244910dabf610cd7408a795dcaae89452563f3a2163c11e7af0` |
| `voice/voice-improve/autopilot/runs/2026-12-06/autopilot.log` | name | `986c75e955e3d09464d64d9e6c4e7e479c3f9159533b288ef3575d6b3636989a` |
| `voice/voice-improve/autopilot/runs/2026-12-07/autopilot.log` | name | `612ab386e8ac754cf7775c753921ed6a8008d9ca6c4d7a956ef257ebb33e067e` |
| `voice/voice-improve/autopilot/runs/2026-12-08/autopilot.log` | name | `f41ab00fa0ffe7a84a522f408f1225439a18d5fdc88444b3c368b5f7b566e0a2` |
| `voice/voice-improve/autopilot/runs/2026-12-09/autopilot.log` | name | `4018c5c91b4f6880001c3b9186a895ba13832b5d711bc489053b65a71c517865` |
| `voice/voice-improve/autopilot/runs/2026-12-10/autopilot.log` | name | `d5a688ad600d075b23d1d5224c914da8b288721fa72cdb263e47ad4ba2ea2167` |
| `voice/voice-improve/autopilot/runs/2026-12-11/autopilot.log` | name | `c035c4d985b72c4835b6307dff7850718267f0fa6d02ccc5f595fc9359cadde6` |
| `voice/voice-improve/autopilot/runs/2026-12-12/autopilot.log` | name | `6a75b82fc50d3d86dbcf279c4a91bc0e47e7457512f85d3a2ac0bfefca8fec36` |
| `voice/voice-improve/autopilot/runs/2026-12-13/autopilot.log` | name | `2fcb0901e3f1365613734c53b927644eb8526dc3e865138fd0e6e02bd704d110` |
| `voice/voice-improve/autopilot/runs/2026-12-14/autopilot.log` | name | `0d856d65372003ab0ec062e5c3652b998f7fa9c4826d3ec73da21c8809715a67` |
| `voice/voice-improve/autopilot/runs/2026-12-15/autopilot.log` | name | `3c4ea33a0ffddf97c543e8e3b874710c8e61daff4e1cda1dbba97c55360dab88` |
| `voice/voice-improve/autopilot/runs/2026-12-16/autopilot.log` | name | `1cc54810080beb3e52d79ece5653b8c0d879350644ed7b3bcc56051219154e8b` |
| `voice/voice-improve/autopilot/runs/2026-12-17/autopilot.log` | name | `8c0f56f890692166fa9c0830f7fc1035f713bfa29c403967e7ed31383d7ba5f6` |
| `voice/voice-improve/autopilot/runs/2026-12-18/autopilot.log` | name | `cdaa2f6b0239d553d1b0f75b92064d069f7208f9579ce5d944425894f7f91e08` |
| `voice/voice-improve/autopilot/runs/2026-12-19/autopilot.log` | name | `03fc7f4c0bcd03c118127c279fee33a9747cae65c84237041684b0a2be14d8de` |
| `voice/voice-improve/autopilot/runs/2026-12-20/autopilot.log` | name | `4cff3f847d9cf06e71367c924b03722785adba3a34f709416f31f929bb128f82` |
| `voice/voice-improve/autopilot/runs/2026-12-21/autopilot.log` | name | `5b68809c8bed847f93e6d4808de9a07961688e916c260e72fbb64dd187476291` |
| `voice/voice-improve/autopilot/runs/2026-12-22/autopilot.log` | name | `c40320167399479433fafadf1451067fcd9803989cba290d6c6b27077806a4ca` |
| `voice/voice-improve/autopilot/runs/2026-12-23/autopilot.log` | name | `6231d23774fd0689049e002806d7f3fcf834a8b552ee6500ee2810c7baf3d33c` |
| `voice/voice-improve/autopilot/runs/2026-12-24/autopilot.log` | name | `9bdf1627a00fb55cdd34294b9506230bdf968c99be7d012d7f5f28f5e9c43b22` |
| `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot-gonogo.err` | home-path | `c71ba80e79ca902ff487c1385d56a56b8ca2818e8198ffb5a4d103b527fc53bb` |
| `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot-report.err` | home-path | `0437e3f737d5fc8dd826a374eb77325e3a9b77e0f5c1d2e2431c397ee7924ad8` |
| `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot-report.out` | name | `d0022dc3c197130047c3f0f745b81cc3a12261b0f8d7468746c00d4d2003b737` |
| `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot.err` | home-path | `bd379ce9145a7b97380b96f3df2611166792986c1f444afb8ea0a9cac36e1f1c` |
| `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot.out` | home-path, name | `fb58adbd7df1546bece2338336970309162bcc03f38c8c994954320d04ae3876` |
| `voice/voice-improve/autopilot/tests/test_autopilot.py` | name | `704e6e4a786af627299d9f5a01957bf74f76cff7c5f142448773049bdf57b3f1` |
| `voice/voice-improve/autopilot/vi_autopilot.py` | home-path, name | `d095c463e375f7dd93183cfbf7207c01f31bc097043b83b309cdfd5890fd5450` |
| `voice/voice-improve/capture/bench_v4b/tts_ab.py` | ip | `f9c63289819e3d2350df6ed13214f8161ec06ab631968e151b1c3804e813918f` |
| `voice/voice-improve/capture/bench_v4b/tts_new.py` | ip | `9cb42648b2c47a015738d3ec7a559bcc1a7b09abb6ac70eda82bf46dd1ff3556` |
| `voice/voice-improve/capture/bench_v4b/tts_old.py` | ip | `4a47079ac3d88058252776c3ac7269692e755d1806f873fe80ab01d1579cae13` |
| `voice/voice-improve/capture/dbg.sh` | home-path | `2bce87b90c970dc5583437acb16c526facb9c91e29de22c79549a19eabc252ba` |
| `voice/voice-improve/capture/deploy_v4b.sh` | name | `02ad8f75538c370044f3e5351bd125f3dc6b49a3fe69a11641b615f85963dd01` |
| `voice/voice-improve/capture/e2e_mixed.sh` | home-path | `34301d018c1e87fec92c17c32198fc5b5c564b6a8123757306b86fef600c3359` |
| `voice/voice-improve/capture/probe2.sh` | name | `9cb3ac92afe916153f9e5a782c5fd3127509c56007bc8f0aadae5c5bfe57ec59` |
| `voice/voice-improve/capture/purge.py` | name | `f9e5337fd5cbf12a3266c02a616d904e35622bbb5b7f48d6f291be99dc018d86` |
| `voice/voice-improve/capture/s4u_read.sh` | home-path | `68b4a8b2a24dce0f6a4de7744f85905249cfda7985c085ce9a3b1afb8445e3b7` |
| `voice/voice-improve/capture/size_probe.sh` | home-path | `835520d3032a39d37015e9defa88ce694a90c666b060dd37e948bb03248f238b` |
| `voice/voice-improve/capture/stage_bench_tts.sh` | name | `7c1f25ee7b5d7bf567ddfa7e5de50fe3ce4a2dfee7d3d19ffe7c7ef8f1b146d7` |
| `voice/voice-improve/capture/stage_tts.sh` | name | `e333519a4d40c28023d17bc23abe94bdb7ff19625d3b57ff4c32ddf385d8c37a` |
| `voice/voice-improve/capture/v4b_replay.sh` | home-path | `3b45c0b0722620833fe4c23c6e0d22470cc0246d72ab89e089eeb41a3f92b110` |
| `voice/voice-improve/config.merged.toml` | ip, name | `937711b2c8ed6bf3f8f9b47a84bd51885616517f7633627ff9f83a908278a3eb` |
| `voice/voice-improve/config.night.toml` | name | `5583bd28dedf61c57ebcd9e4e292ed559016a83e4f7ae2e26ec2ca2827a279f3` |
| `voice/voice-improve/config.toml` | ip, name | `937711b2c8ed6bf3f8f9b47a84bd51885616517f7633627ff9f83a908278a3eb` |
| `voice/voice-improve/eval/aa.py` | name | `19b2f3536107e445215e003bbd36f25d060d24ea658f1fdf9029759545b5f01f` |
| `voice/voice-improve/eval/baseline.py` | ip, name | `614a3f94aceff690eafa3c00eec89ad3844a8eb231b2da69ccb8522440b424dc` |
| `voice/voice-improve/eval/build_sets.py` | name | `7ba958115028252b931c79ab8f8e6d0ada4a6435f41195a294304f6edc0a588a` |
| `voice/voice-improve/eval/cheap.py` | name | `ca5b869dfc08ee1c7e468fc9af949c752fe94105814918a3fa0313aee87da851` |
| `voice/voice-improve/eval/locked/MANIFEST.json` | name | `ab460d0d7850259d6317e9201d78d69590b201d53058553862f517644bb5eaf8` |
| `voice/voice-improve/eval/protocol.toml` | name | `00de884c23925eaedd1d92a93dd258e54cf12889d491828ddd13c54569c3e7a8` |
| `voice/voice-improve/eval/sets/asr_gate_dictation.json` | name | `350ca3e71066011d656326c8a0597505f1c1c9382c5de9c5d07d2b0f642bc1c5` |
| `voice/voice-improve/eval/sets/grader/rw_guard.py` | quoted-prompt | `a9326b1bae74dc98a04a4e4ee37d9af91c5934e5a935c3d127b4ac5a637c82c5` |
| `voice/voice-improve/eval/sets/grader/stream_light_v1.txt` | quoted-prompt | `5836d5d81ee91e4ad3b8d5a81446454d7aabef35416470673d70a2a1dfc8fdd9` |
| `voice/voice-improve/goal23/existing.md` | home-path | `26a793b42726e23c4959efd50b081a6bff10928920036e69014d6bec4a587fe7` |
| `voice/voice-improve/ops/live_check.py` | name | `ef167d630219393fa5f105b5f0849656ad493704dfcf98fd6b193897e7069aab` |
| `voice/voice-improve/ops/mic_push.plist` | home-path, name | `429d2faa9f3d0740aa1595f3d1328b8c317c941d14831a3d144531d8bc758b62` |
| `voice/voice-improve/ops/mic_push.py` | home-path | `7c0184ca1669ce0aa3f8fbc80e7939ef091270f0b4165304835732817af21560` |
| `voice/voice-improve/ops/mic_push.sh` | home-path | `6a4355803e71f12c693d61f68add8ff928803fe3284f7d691adda39e74a792d1` |
| `voice/voice-improve/ops/watchdog.py` | name | `6bbf0b7a4ca7f69d32e37b1266b88c422a28fc3d06b66e8d62fc0c818c61679e` |
| `voice/voice-improve/pc/install_autopilot.ps1` | name | `6af4976e56fe4ae7c5ff844a82bcb4a67ce16cb737573d555275ed58fbc9f115` |
| `voice/voice-improve/pc/install_nightly.ps1` | name | `55a08cea5c372d474f4b036871cae23641cd25277058f507762074cd4f03a4ed` |
| `voice/voice-improve/pc/install_power.ps1` | name | `5ac79643ef9408325ca17a7a94c1334836b263ab16983e724228a00a36353fa5` |
| `voice/voice-improve/pc/lock_eval.sh` | name | `a24ac6fb2917d29b00b6313ede4be37dd9fcadf834b86002f3b513d9ddc11026` |
| `voice/voice-improve/power/SUPERVISED-TEST.md` | name | `312549769b57dd2ecd6362a379c502ff58b4a0135d7f240433fe2346a644a405` |
| `voice/voice-improve/power/after_run.py` | name | `c1c2d52488c5e6dcbe822194c1f0873a92fca5450500ae83a9bab29ee95f2076` |
| `voice/voice-improve/power/checks.py` | name | `1ad302983a12e5dfd4e9de25a1406d0dcf767f3ef965b91027e6ec6f71fc1713` |
| `voice/voice-improve/power/idle_writer.ps1` | name | `96cd0a779dc6110cdd21dbe6d379ae131edaeadda7978685a60856ac9eb08173` |
| `voice/voice-improve/power/pc_test.sh` | name | `e8fc91a784b448139b6bc0a4a4d2423a79a22f621a9e103dc17c1e4466e89257` |
| `voice/voice-improve/power/place_token.sh` | name | `b8f093636bec435b00603b6157a327554162ed9a7a67b3740f4192bd91353a0f` |
| `voice/voice-improve/power/power.toml` | name | `4a07a4e773637d8a834be2912b29b5e8d046166170dcd536e04427739ec670a1` |
| `voice/voice-improve/power/tests/test_power.py` | name, old-project-name | `2caf7d94a2da495f12d3980fd269e1897fb89aba0c18a2bb862d852e41d802fe` |
| `voice/voice-improve/power/tg_send.py` | name | `be689dbbecbf5862572aaed5651afe0ea4905e80f4dd1bca965675115768fd26` |
| `voice/voice-improve/power/tg_target.json` | quoted-prompt | `9e31a2ff2335a1e25eb910c4882badb8360f880cb1af55a8314c0479a2f3e513` |
| `voice/voice-improve/queue/night_pull.sh` | home-path | `9be9df276680bdcece72a366a10424ba24afa1a999396ff0c302c412ba5240a7` |
| `voice/voice-improve/queue/night_run.py` | name | `feb9eb1ac7443a65fae4d5487e2d94e653385092b49ca2089295d4814a78ccda` |
| `voice/voice-improve/queue/night_run.sh` | name | `0bcbb75c8cd56ca26a75a0c91917ccb994d33d4058c3c9969610fc7b01f1e5bc` |
| `voice/voice-improve/queue/run.py` | name | `817414f28a75a541ff56cb7ee126a8c90f513ae70df5424c4dc5b3f05ff84005` |
| `voice/voice-improve/queue/tests/config.fixed.toml` | ip, name | `9abc8985f35c55c98a94130d482941b298bebfd62c10fc1079762403a2cfed87` |
| `voice/voice-improve/queue/tests/test_voice_unload.py` | name | `6f38fc9b1d836c0d6c1751307f68fedeefe0f066ab53db57f9a7ea56e35173ca` |
| `voice/voice-improve/queue/voice_unload.py` | name | `1d9c16bc80d3be6cc0d434232f065d5a81e54c934870a6e5051072960b6fd41d` |
| `voice/voice-improve/reports/V11a.md` | name | `a91f31959e6713e314240aef8f60f0a990887591a6810866f994375095e6c79c` |
| `voice/voice-improve/reports/V12.md` | home-path | `674ad30e7b2ac84d9bbf60a8a5ed7a12b65c42a6aa707bf5c1eb2f6830097a07` |
| `voice/voice-improve/reports/V2.md` | name | `fc3aa343badbc71a7aa56a4ff4a4bf90eb9568d8bd65d43c0107d3fffe420128` |
| `voice/voice-improve/reports/V4-review.md` | name | `c60709086356d26b6bbb3b543edce57538ad1d8204fca9c97106ac1f4c281d7d` |
| `voice/voice-improve/reports/V4-serving-reviewed.diff` | name | `d38f58eca264eb8d8a7af7a403b9c6bd5bc721cd619bee01beb2666c519be8b8` |
| `voice/voice-improve/reports/V4-serving.diff` | home-path, name | `dd309e884ec7f98050c54321e7778feff1228bc2dc82cceafc17971d9e1aed0f` |
| `voice/voice-improve/reports/V4.md` | name | `b37cb9651d69a60031f5e96504528402266ebb70f6ad8ad73141f69284d4c682` |
| `voice/voice-improve/reports/V4b-early-text.md` | name | `30c07cadbd45bd1d7da4d8137b37069693c0a443af7a60e3abd2891bdd91e8bd` |
| `voice/voice-improve/reports/V5.md` | name | `d5ca0943684790693b667fa1b2f208546c92a4adf108a1d1db2f035aabe33d90` |
| `voice/voice-improve/reports/V6.md` | home-path | `04a8a492a794c3915616c7db55e3d1ecb34854821148eabf7933cb8a7b26191a` |
| `voice/voice-improve/reports/V7.md` | home-path, name | `7e16565288b6b0da15e157d742990af1b7cad122cd60ab4863de800f81d38c63` |
| `voice/voice-improve/reports/V7b.md` | name | `7f68314561a89c4a270e30f37ab22d89c7c257e49b98a98523885cb08754ea3d` |
| `voice/voice-improve/reports/V7c.md` | home-path | `ac7f871f33f336cc7644c306a6f0fe3ae1e099e4139473ab2fce81fd4a412688` |
| `voice/voice-improve/reports/V8.md` | home-path | `ba46d277e6c14ef5968904712dd7813636adf309b16325cc8816096933dd6dee` |
| `voice/voice-improve/reports/V8b.md` | home-path | `f3ff5d1c07735db596177932bc70ea47671273fc7d914a04635d08cc8ae7a851` |
| `voice/voice-improve/reports/V9.md` | home-path | `52a1ea109c3849d110a39f1200413419f00d88b9669f418b22311ae47ad9701b` |
| `voice/voice-improve/rw/common.py` | name | `58c381338043ea15483d456575e9d20ca2303f6c4b9de45975f8a897d1b07e11` |
| `voice/voice-improve/tts/speaker.py` | name | `191067e1da3b439b9c122c04675e6d3252ce50558b25502b38b302f833fd835c` |
| `voice/voice-improve/tts/train_tts.py` | name | `e862375910fa2dd2a79ef89030dd2ce0050bb9ba1517c42c2a8782b13e7d4f1c` |
| `voice/voice-live/bench/kgen.py` | name | `20c808cd0445fb6a893d0ae792800d1cdc4341bb2a793ff52d679a64d97fd47a` |
| `voice/voice-live/bench/replay.py` | name | `521779adc140f6e4d3c91123dcfd4f6ecaf49d18f03fa44041032466f5ee32ec` |
| `voice/voice-live/finetune/ft_prep.py` | name | `93fc98f50f6fa2534e4e0d18da837ece3c068eec3cd4791bebcd8e418ecf7913` |
| `voice/voice-live/finetune/run_vox_lora.sh` | name, old-project-name | `efdb2a00866b1082c8c9cbf078f1734cdf97daf72570d25709a831334c3f521e` |
| `voice/voice-live/finetune/vox_lora.yaml` | name | `c433dfc3952590c26c3f330ebe2ca54754cc8e5894e7b6a0e5b5d6174217bb81` |
| `voice/voice-live/live/INTERFACE.md` | name | `fb283aee97261e5d7c12533ea0ab53e51e94f1480e810dbd3b5a3a4189cbeb89` |
| `voice/voice-live/live/hosting.py` | ip, name | `fc0412603c1b0cf7e3a5003b4a54ff50991942c144dcf21c94cfa65cedf98d2c` |
| `voice/voice-live/live/live.py` | ip, name | `d42c98d97651ce945b036f62c14460ddf6b70548b387e85a20e17d3913069384` |
| `voice/voice-live/live/practice.py` | ip, name | `bd567882875e01b05b90d39eb8bdc185cb3be8c6bf04ea3a76ca0cd66a99bcb4` |
| `voice/voice-live/live/prompts/stream_light_v1.txt` | quoted-prompt | `5836d5d81ee91e4ad3b8d5a81446454d7aabef35416470673d70a2a1dfc8fdd9` |
| `voice/voice-live/live/prompts/stream_light_v2short.txt` | quoted-prompt | `f5f8996bf66584beccf3d17d52073f496117b92e7adb0c108ad74589db5610d1` |
| `voice/voice-live/live/rewrite.py` | ip | `d6ef3e246628db695841967453b7e1adf26299e5f9e4b082939e353786fa0721` |
| `voice/voice-live/live/rw_guard.py` | quoted-prompt | `a9326b1bae74dc98a04a4e4ee37d9af91c5934e5a935c3d127b4ac5a637c82c5` |
| `voice/voice-live/live/stream.py` | name | `f25b6b3b34427169338a2394fdc898cd7a4683a09f11278056ccfaf402c62b2e` |
| `voice/voice-live/live/tts_remote.py` | ip | `9cb42648b2c47a015738d3ec7a559bcc1a7b09abb6ac70eda82bf46dd1ff3556` |
| `voice/voice-live/local-rw/fetch_kyutai.sh` | name | `b50179aa7be51bd18b3666c7f0b28e6938b010aa4cff0d9e00a68894d1811175` |
| `voice/voice-live/local-rw/probe.py` | quoted-prompt | `f34261e6c64e0ce492f0ffb9b122c711b7f94ef906a85b854935b24a1d89c312` |
| `voice/voice-live/local-rw/run_server.sh` | name | `ad658c431794e2fefe48d7e6de4942700c1a76f71c6c5d45475cc9471020d7fe` |
| `voice/voice-live/local-rw/swap_watch.sh` | name | `9183662c7f26fe35167fb81bc679e578b253897c604cb5db4a30caf50b759d5d` |
| `voice/voice-live/newtts/dl/dl_all.sh` | old-project-name | `d23274b2bd0aa09cdee7dd5debdb58f1db53b7a25fe48236226770bb61ae256d` |
| `voice/voice-live/newtts/dl/dl_audio8.sh` | home-path | `c930aa6971049b8224b7c39b905785ce95df16d8c518b3ec17b00395d8a04e42` |
| `voice/voice-live/newtts/dl/dl_tontaube.sh` | home-path | `ec74635642c55fb8eb0c73a59adf7d9d0cbd57ffa1d4acf72e9a26b374d8139c` |
| `voice/voice-live/newtts/dl/dl_voxmel.sh` | home-path | `002e202102ffd0e1973bfdfd73a12ed736d9a33aa6c40985e794f8718b160fde` |
| `voice/voice-live/newtts/gen_audio8.py` | home-path | `d5edb742533c462c39364effaf84e026939736fb94e6dda68ea9c6ba3ab189e6` |
| `voice/voice-live/newtts/mktask.ps1` | name, old-project-name | `9915cae67866bd8bdbad50c5e2a41ac3ddb03362908691f5401e8030ca0dfa41` |
| `voice/voice-live/newtts/pocket_clone.py` | home-path, name | `2880fad53717726fe269f1ee8e1f4b2142621cfd0e16f3c6b990def128418d7a` |
| `voice/voice-live/newtts/pocket_ecapa.json` | name | `f22c054498473bb342a8d3a437279f6ebb418be6d3d494667b981a14cdcf1364` |
| `voice/voice-live/newtts/sc1.sh` | name | `88f8914ab172252a209a5bdd68416b59f9652875b241717673d469a7cc1427db` |
| `voice/voice-live/newtts/t1_pocket.py` | home-path | `ae00dfdc4fc15ef1cc09be92f8b2dc888be0ad10d956acb6c74c92c7b8751ac7` |
| `voice/voice-live/newtts/t1_score.py` | name | `4f81bb6c99eb7dd969dea62ae316e6bc33593652b2df48392942208e331d5f69` |
| `voice/voice-live/newtts/t1_vox2.py` | name | `cb6e2acb83489d8947dace266e77ac96aa7c3d6faa68c86f065652705cc1dd55` |
| `voice/voice-live/newtts/tg.py` | home-path, name | `d55ff2860ce811a9fc32fcff8103fe18f659eb1dda73f6a9f76aa266b4742842` |
| `voice/voice-live/pc/HOSTING.md` | ip, name | `bdcc4b3858044259fb2a6b1d690541f6e27d319f6af7dd708e722529afab1599` |
| `voice/voice-live/pc/bench_engine.py` | name, quoted-prompt | `f51e5aabf3413626afcb1d6fa759e09899b9b29822abc213fff76ab493b07d03` |
| `voice/voice-live/pc/bench_net.py` | quoted-prompt | `2cb5f36fa93c3f761e78a653c9d10a347e652bf85f814deeb27cbf85ad8728ca` |
| `voice/voice-live/pc/run_tts.sh` | name | `0836ac21c8fb07188ae783ed599193efa51ab77d1a1d7e04336c4b01dfc77f40` |
| `voice/voice-live/pc/vl_tts_server.py` | name | `9373c1c8d2da59db28892aff5ecff78656e4f1d70df1432c61497c128b5c21da` |
| `voice/voice-live/record.sh` | name | `4361a1f450361ed2f1ef219ddd3dc12ae75d95dfa13584ed414cc8d6c4e4dfa7` |
| `voice/voice-live/samples/build_index.py` | home-path | `cbb871fba5469f6b805ed479c1c58c5497d258127aa5b720c8f8849c36b80ca6` |
| `voice/voice-live/samples/gen_pocket.py` | home-path | `becdf0254eed304abb8dc149a951231eee23630b96d62a6317be619ef859bf8b` |
| `voice/voice-live/samples/index.html` | name | `e931893ccc26995bc273612933303f4ada6fbc49fd2b07a7b6de99080de6f966` |
| `voice/voice-live/stream/pocket_rate.py` | quoted-prompt | `fcdbc508868943af9660e84f1356d279daf266377238a3e547d341e4b8d9253c` |
| `voice/voice-live/stream/replay.sh` | name | `a58d076e9711a8b2fd45d21a3cfa7b57aa48b43034accc491c87cb5eceac896e` |
| `voice/voice-live/stream/replay_score.py` | ip | `831b197d31401481a310b560bf3b6c29cd5fad384c2b55f8ae49c6b5a86b85aa` |
| `voice/voice-live/stream/rubric.py` | quoted-prompt | `12079889165ad628857014988f80f12669994d2b358c023fe46b39d259469e9b` |
| `voice/voice-live/stream/run_presets.sh` | ip | `4df6d033757775dcee7582ed090de0d742e52a980132dcfee51b66477f7272c7` |
| `voice/voice-live/stream/rw_build_evalset.py` | name, quoted-prompt | `e59018c8e9ab86cd4fdbffb1a0360e116aed2f636143ba0cb658f7e9a95fd934` |
| `voice/voice-live/stream/rw_eval.py` | ip | `b48d456ec680ae6a902c1e65347493b2f7710c36ed483d61f83da20ae8beebbd` |
| `voice/voice-live/stream/rw_light_eval.py` | ip, name | `13f3e83f69e8fe0ff0f5580551fcb9bb38eb2a101ce7da56a8f7126909553e89` |
| `voice/voice-live/stream/rw_probe_stream.py` | ip, name, quoted-prompt | `d12d9c99fedd5cfc7df48c33edec6987d13e493cd68d446ed595a5a4970816c4` |
| `voice/voice-live/stream/score.py` | home-path, ip | `aef2d5e1ddcf71c2e830b849bba2852882403d584f52ccf9b2e194cb266c7652` |
| `voice/voice-live/test/rw_probe.py` | ip | `86ef6a86c5ce2d209a8562c62c3066d485af72e9328954ae82fcbab01f7bc08c` |
| `voice/voice-live/tests/test_guard.py` | quoted-prompt | `eaeb30e306ee7e0e54422c34a3dc55ff68f73f730d248f88a1953dd34bdaaeca` |
| `voice/voice-live/tests/test_rw_guard.py` | quoted-prompt | `7fcbfa20fb36ed59b69822018a7e0a681afdedbdf9cf31bd1c6743c4f42010c1` |
| `voice/voice-live/tests/test_voice_conf.py` | name | `3950bdcc0f57325d9b6c2824699ec8c09fa089323fb461d3030389bc37950543` |
| `voice/voice-live/vl` | ip, name | `3c10181f892d5fcd2bb6ccef2a4a4b41780ae227200cf23ba9802e28bbe6a1bb` |
| `voice/voice-live/voice.conf` | home-path, name | `a7d86537c87e5e0a2b86fc648a1c949ce07c2b53972b618d341ef421cc754067` |

## 3. Left out of this repository

Rule: no raw prompts or rewrites the owner typed or dictated, no voice recordings or transcripts, no databases, no training or eval sets built from them, no model weights or LoRA adapters, no tokens or keys, no private addresses, nothing from an employer, no copies of third-party code that was not changed. Duplicate undo copies (`.bak-*`) and caches are left out too, because the file they copy is included.

### 3a. Summary (files on the Mac and copied PC files)

| Kind | Entries | Files | Size |
|---|---|---|---|
| audio | 284 | 284 | 452.6 MB |
| other | 13 | 897 | 183.2 MB |
| private text data | 477 | 1554 | 115.4 MB |
| model weights | 1 | 1 | 15.0 MB |
| duplicate or undo copy | 340 | 340 | 10.0 MB |
| runtime log | 15 | 15 | 97.9 KB |
| other project | 20 | 20 | 29.1 KB |
| cache or environment | 1 | 1 | 6.8 KB |
| **total** | 1151 | 3112 | 776.3 MB |

### 3b. Large data that stays on the PC (not copied, sizes from a read-only listing on 27 Dec 2026)

| Path on the PC | Size | What it is |
|---|---|---|
| `C:\cluster\voice-improve\state\tts\20261123\train.jsonl` | 7.7 KB | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\voice-improve\state\tts\20261123\val.jsonl` | 638 B | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\voice-improve\state\tts\smoke-20261123\train.jsonl` | 2.6 KB | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\voice-improve\state\tts\smoke-20261123\val.jsonl` | 643 B | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\voice-improve\state\v2\baseline-n1-rw.jsonl` | 21.2 KB | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\voice-improve\state\v2\baseline-n98-rw.jsonl` | 25.6 KB | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\voice-improve\state\v2\baseline-n99-rw.jsonl` | 614 B | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\voice-improve\state\v2\cheap-n98-r0.jsonl` | 24.5 KB | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\voice-improve\state\v2\cheap-n99-a0-probe_en_dictation.jsonl` | 623 B | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\voice-improve\state\v2\cheap-n99-a0base-probe_en_dictation.jsonl` | 623 B | withheld: contains the user own dictation or transcript text; not copied |
| `C:\cluster\ft\data_test\*` | 3.4 MB | 11 files not copied latest mtime 2026-11-21; ext .wav:9,.jsonl:2 |
| `C:\cluster\ft\rec_test\*` | 10.3 MB | 3 files not copied latest mtime 2026-11-21; ext .wav:3 |
| `C:\cluster\prompt-coach\(files in root)\*` | 3.9 MB | 6 files not copied latest mtime 2026-12-23; ext .tgz:5,._lab:1 |
| `C:\cluster\prompt-coach\asr\*` | 0 B | 1 files not copied latest mtime 2026-11-20; ext .lock:1 |
| `C:\cluster\prompt-coach\asr-data\*` | 9.9 MB | 402 files not copied latest mtime 2026-11-20; ext .opus:400,.tgz:1,.jsonl:1 |
| `C:\cluster\prompt-coach\asr\asrlab\*` | 2.6 MB | 33 files not copied latest mtime 2026-11-26; ext .pyc:27,.bak-20261123-asr:2,.txt:2,.bak-20261121-asr:1 |
| `C:\cluster\prompt-coach\asr\backup\*` | 137.7 MB | 2 files not copied latest mtime 2026-11-20; ext .tgz:1,.orig:1 |
| `C:\cluster\prompt-coach\asr\queue\*` | 0 B | 2 files not copied latest mtime 2026-11-20; ext .todo:2 |
| `C:\cluster\prompt-coach\asr\runs\*` | 104.2 MB | 83 files not copied latest mtime 2026-11-20; ext .opus:60,.json:11,.jsonl:9,.safetensors:2 |
| `C:\cluster\prompt-coach\asr\vocab\*` | 79.3 KB | 4 files not copied latest mtime 2026-11-24; ext .json:4 |
| `C:\cluster\prompt-coach\data\*` | 17.6 MB | 58 files not copied latest mtime 2026-12-23; ext .jsonl:39,.opus:12,.json:4,.html:2 |
| `C:\cluster\prompt-coach\lab\*` | 2.2 KB | 14 files not copied latest mtime 2026-11-19; ext .md:4,.toml:3,._coachlab:1,._prompts:1 |
| `C:\cluster\prompt-coach\lab\coachlab\*` | 381.5 KB | 54 files not copied latest mtime 2026-11-26; ext .pyc:30,.py:22,.bak-20261123-rw:2 |
| `C:\cluster\prompt-coach\lab\eval-20261122\*` | 339.0 KB | 4 files not copied latest mtime 2026-11-22; ext .json:4 |
| `C:\cluster\prompt-coach\lab\prompts\*` | 329 B | 3 files not copied latest mtime 2026-11-20; ext .txt:2,(none):1 |
| `C:\cluster\prompt-coach\lab\scheduler\*` | 1.4 KB | 9 files not copied latest mtime 2026-11-19; ext .sh:5,.plist:2,.ps1:2 |
| `C:\cluster\prompt-coach\lab\sim\*` | 163 B | 1 files not copied latest mtime 2026-11-19; ext .py:1 |
| `C:\cluster\prompt-coach\lab\sim-out\*` | 14.9 MB | 213 files not copied latest mtime 2026-11-19; ext .jsonl:101,.json:51,.log:8,.md:7 |
| `C:\cluster\prompt-coach\lab\tests\*` | 437.5 KB | 30 files not copied latest mtime 2026-11-20; ext .py:15,.pyc:15 |
| `C:\cluster\prompt-coach\lab\unsloth_compiled_cache\*` | 2.5 MB | 75 files not copied latest mtime 2026-11-19; ext .py:75 |
| `C:\cluster\prompt-coach\ops\*` | 2.8 KB | 18 files not copied latest mtime 2026-11-20; ext .sh:10,.ps1:3,.py:3,._pc:1 |
| `C:\cluster\prompt-coach\serve\*` | 81.1 MB | 17 files not copied latest mtime 2026-11-25; ext .json:5,.prev:3,.gguf:2,.out:2 |
| `C:\cluster\prompt-coach\stage\*` | 86.2 MB | 21 files not copied latest mtime 2026-11-19; ext .json:10,.whl:8,.tree:2,.gz:1 |
| `C:\cluster\prompt-coach\state\*` | 1.3 MB | 11 files not copied latest mtime 2026-11-24; ext .json:10,(none):1 |
| `C:\cluster\prompt-coach\vendor\*` | 44.1 KB | 2 files not copied latest mtime 2026-12-01; ext .pyc:2 |
| `C:\cluster\promptv1\(files in root)\*` | 290.1 KB | 19 files not copied latest mtime 2026-11-20; ext .jsonl:19 |
| `C:\cluster\voice-improve\(files in root)\*` | 23.8 KB | 5 files not copied latest mtime 2026-11-23; ext .bak-20261123-win:2,.bak-20261122-guard:1,.bak-20261122-n1:1,.bak-20261122-tts:1 |
| `C:\cluster\voice-improve\asr\*` | 13.2 KB | 1 files not copied latest mtime 2026-11-23; ext .bak-20261123-fix:1 |
| `C:\cluster\voice-improve\autopilot\*` | 2.3 MB | 6 files not copied latest mtime 2026-11-23; ext .err:3,.lock:1,.json:1,.tgz:1 |
| `C:\cluster\voice-improve\capture\*` | 145.3 KB | 12 files not copied latest mtime 2026-11-23; ext .pyc:10,.bak-20261122-early:1,.bak-20261122-privacy:1 |
| `C:\cluster\voice-improve\eval\*` | 2.8 MB | 66 files not copied latest mtime 2026-11-24; ext .json:18,.pyc:14,.py:13,.sha256:7 |
| `C:\cluster\voice-improve\inbox\*` | 541.6 KB | 1 files not copied latest mtime 2026-11-22; ext .part:1 |
| `C:\cluster\voice-improve\ops\*` | 7.1 KB | 5 files not copied latest mtime 2026-11-23; ext .sh:1,.log:1,.err:1,.out:1 |
| `C:\cluster\voice-improve\power\*` | 30.0 KB | 3 files not copied latest mtime 2026-11-21; ext .pyc:2,.json:1 |
| `C:\cluster\voice-improve\queue\*` | 139.0 KB | 6 files not copied latest mtime 2026-11-24; ext .pyc:3,.bak-20261123-fix:2,._tests:1 |
| `C:\cluster\voice-improve\rw\*` | 93.6 KB | 13 files not copied latest mtime 2026-11-24; ext .pyc:10,.bak-20261123-fix:1,.new-check:1,.py:1 |
| `C:\cluster\voice-improve\state\*` | 5.6 KB | 6 files not copied latest mtime 2026-12-03; ext .toml:1,.bin:1,.flag:1,.dpapi:1 |
| `C:\cluster\voice-improve\state\asr\*` | 250.6 MB | 144 files not copied latest mtime 2026-11-23; ext .wav:130,.json:6,.safetensors:4,.jsonl:2 |
| `C:\cluster\voice-improve\state\decisions\*` | 2.9 KB | 1 files not copied latest mtime 2026-11-23; ext .bak-20261123-fix:1 |
| `C:\cluster\voice-improve\state\night\*` | 0 B | 2 files not copied latest mtime 2026-11-23; ext .lock:2 |
| `C:\cluster\voice-improve\state\queue\*` | 6 B | 1 files not copied latest mtime 2026-11-23; ext (none):1 |
| `C:\cluster\voice-improve\state\rw\*` | 625.8 MB | 56 files not copied latest mtime 2026-11-24; ext .json:15,.jsonl:8,.md:7,.pt:6 |
| `C:\cluster\voice-improve\state\tts\*` | 1.6 GB | 92 files not copied latest mtime 2026-11-24; ext .wav:62,.pth:16,.safetensors:8,.py:2 |
| `C:\cluster\voice-improve\synth\*` | 0 B | 1 files not copied latest mtime 2026-11-27; ext .py:1 |
| `C:\cluster\voice-improve\tts\*` | 19.5 KB | 1 files not copied latest mtime 2026-11-23; ext .bak-20261123-fix:1 |
| `C:\cluster\voice-improve\unsloth_compiled_cache\*` | 2.5 MB | 75 files not copied latest mtime 2026-11-23; ext .py:75 |
| `C:\cluster\voice-live\(files in root)\*` | 16.2 KB | 3 files not copied latest mtime 2026-11-21; ext .bak-20261122-capture:3 |
| `C:\cluster\voice-live\__pycache__\*` | 16.4 KB | 1 files not copied latest mtime 2026-11-21; ext .pyc:1 |
| `C:\cluster\voice-live\logs\*` | 3.0 MB | 4 files not copied latest mtime 2026-12-27; ext .log:4 |
| `C:\cluster\voice-live\staged-v4\*` | 44.1 KB | 3 files not copied latest mtime 2026-11-21; ext .pyc:3 |
| `C:\cluster\voice-live\venv\*` | 3.2 GB | 21177 files not copied latest mtime 2026-12-08; ext .h:9184,.py:7572,.pyc:2382,(none):399 |
| `C:\cluster\voice-live\voice\*` | 15.0 MB | 1 files not copied latest mtime 2026-11-21; ext .safetensors:1 |
| `C:\models\prompt-coach` | 33.9 GB | 46 files not copied; latest mtime 2026-11-19; base GGUFs, merged and LoRA gguf, adapter safetensors; converter logs |
| `C:\models\asr` | 16.7 GB | 921 files not copied; latest mtime 2026-12-09; ASR model weights |
| (one more speech model folder) | 12.8 GB | belongs to a separate speech project, not part of PromptCoach; left out on purpose |
| `C:\models\voice` | 5.8 GB | 691 files not copied; latest mtime 2026-11-26; voice/TTS model weights |
| `C:\models\tts` | 215.1 MB | 3 files not copied; latest mtime 2026-11-21; TTS weights |
| `C:\cluster\logs\* (other than 5 coach small logs)` | 44.1 MB | 176 files not copied; latest mtime 2026-12-27; 181 files total; serve logs coach-serve-8087.log 27 MB, coach-proxy-8085.log 3.2 MB, coach-serve-8086.log 1.4 MB hold raw request text; st-train logs belong to SimpleTuner |
| `wsl:/home/user/coach/base` | 10.1 GB | 21 files not copied; latest mtime 2026-11-19; base weights Qwen3.5-4B and Qwen3-0.6B |
| `wsl:/home/user/coach/adapters (weights, tokenizers)` | 430.8 MB | 31 files not copied; latest mtime 2026-11-24; 31 files total; 8 small config/meta files copied; rest safetensors/tokenizer |
| `wsl:/home/user/coach/llama.cpp-src` | 4.2 MB | 243 files not copied; latest mtime 2026-11-19; third-party llama.cpp converter sources |
| `wsl:/home/user/coach/asr` | 186.8 KB | 1 files not copied; latest mtime 2026-11-20; smoke audio/data |
| `wsl:/home/user/ft` | 6.0 GB | 38614 files not copied; latest mtime 2026-12-20; Unsloth venv (python3.13), third-party |
| `wsl:/home/user/asr` | 6.1 GB | 47867 files not copied; latest mtime 2026-11-30; ASR venv, third-party |

### 3c. Every entry left out

`files` = files in the entry, `records` = JSONL lines or JSON items where that applies, `sha256` = of the file, or `dir:` + sha256 of the sorted list of file sha256 values for a folder.

| Path (repo-relative) | Kind | Files | Size | Records | sha256 | Why |
|---|---|---|---|---|---|---|
| `docs/prompt-coach/FAILURES.md.bak-20261121-fix` | private text data | 1 | 83.7 KB |  | `3c499f77e8c0f1f578df8fd7de8f3f735caa7aa65a177f31e4d6e0764000a752` | dated undo copy |
| `docs/prompt-coach/FAILURES.md.bak-20261122` | private text data | 1 | 85.2 KB |  | `a8ef3bf761d3680bced077c4755e22faf7d0b9c6cbc5692a6d2c7340a366acec` | dated undo copy |
| `docs/prompt-coach/magazine-shots/r5-a1-playing.png` | private text data | 1 | 438.3 KB |  | `d1e26267c88c3cdbe177de6cccfe8d1bc95f048909ae35a32d836975086d222f` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-a1-stopped.png` | private text data | 1 | 388.4 KB |  | `83808925f114d2c917d5b6ad459d666b3f5d9401cd6a66cb65de960e14601b46` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-a2-playing.png` | private text data | 1 | 461.7 KB |  | `5cd7fe74ea6567189f18aff2e777141d742d0764435e4f09c42d25dc45900b18` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-a2-stopped.png` | private text data | 1 | 96.1 KB |  | `12b4ed6054f009925251f35eba85dc466d721b26cd98855dcef57cfce3610f83` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-a3-playing.png` | private text data | 1 | 473.2 KB |  | `7b5d9a9bfdc1959cdd6c1a02d406efd4a6ef2856b760b4db3db5bf6ff8f57dcb` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-a3-stopped.png` | private text data | 1 | 324.6 KB |  | `d100bcc8056e7a90d7f12e6e265166c06a2580c37840513725c339c1e0c0b504` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-a4-playing.png` | private text data | 1 | 535.9 KB |  | `836c3130f35a8fc18464ff7ace59b0240c451ebed98c03313cfa5a6bd99fa6b0` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-a4-stopped.png` | private text data | 1 | 434.1 KB |  | `480dc34e63cea5b429e45d40a400eb302b846f1b15b0ae3cecb35f4f8984eff0` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-cover.png` | private text data | 1 | 917.0 KB |  | `01ef82786e7af386b783257ce837f84d8272f32e0e01ad5c35c656dfbdac4224` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-desktop-a1-playing.png` | private text data | 1 | 142.4 KB |  | `ad082ca6570e44c68e50eb60016b011ff525551cc49beac925ca09ad65cb24b0` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-desktop-a3-playing.png` | private text data | 1 | 138.8 KB |  | `58a950b0bd11197215998762a5642e1920dcae725d2c9292cfc0daeb2faced95` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-desktop-cover.png` | private text data | 1 | 278.4 KB |  | `7b24c8a1df69bcafdacd1342365270c34b5030cc7283dc8b01ecf875584e812b` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-s2.png` | private text data | 1 | 572.5 KB |  | `282f474fee4ab3b5fae88e10add193024b65149cee4d141cca3a477e300e0020` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-s3.png` | private text data | 1 | 625.7 KB |  | `ab6eabe9292b80edb8dbee4c5d5b6658c4d109ac4f99036558027cfb27e7bbcc` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-s4.png` | private text data | 1 | 508.1 KB |  | `9abf231891eeae5481d529ad49e065149ad4a85975bc2cdbda486590b5624e34` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-s5.png` | private text data | 1 | 522.0 KB |  | `1f0dad86c257eee925df315113393b8df49f8c0381e10dce4667c0970645662c` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-s6.png` | private text data | 1 | 583.9 KB |  | `610631309add035b9bbb328f7163bf21b9a8e6a71678aa451f71873a21edf0fa` | screenshots of the app with text on screen |
| `docs/prompt-coach/magazine-shots/r5-s7.png` | private text data | 1 | 615.2 KB |  | `79c999a3a58dffc70cbc92c4412f137fb6fc9086115ce2e6a91852b2471d0a23` | screenshots of the app with text on screen |
| `docs/prompt-coach/samples-20261128-ctx-final.txt` | private text data | 1 | 2.6 KB | 21 lines | `f56bbd4ad8bdaaac1a1c5dcdd0f13bd3d5042d9cbc14de31bd45b79f3b2b1ba4` | sample rewrites of real prompts |
| `docs/prompt-coach/samples-20261128-ctx-slack.txt` | private text data | 1 | 2.2 KB | 24 lines | `fa908b538e6efecdd322ab41b1637800d055ce0818b53ce80ddf7b3db14d8a7b` | sample rewrites of real prompts |
| `docs/voice/AUTOPILOT-plan.md.bak-20261122-ap` | duplicate or undo copy | 1 | 14.5 KB |  | `d64bb90fb94dd0ac6e4a2bb7d664544bc1c6fec755ccf646c598a08e909453aa` | bak: backup duplicate of AUTOPILOT-plan.md, 14891 bytes |
| `docs/voice/PLAN-voice-improve.md.bak-20261121-rev` | duplicate or undo copy | 1 | 36.3 KB |  | `74d28cf4d09fda014d2b2ada6b075973eb585c8c25191c1efb196b4d448aa1a9` | bak: backup duplicate of PLAN-voice-improve.md, 37124 bytes |
| `docs/voice/PLAN-voice-improve.md.bak-20261122-asr2` | duplicate or undo copy | 1 | 84.0 KB |  | `40552ada7232a54b88d97707fcedc54c6db7812b4d5ddfef4f9d3b94cff99745` | bak: backup duplicate of PLAN-voice-improve.md, 85985 bytes |
| `docs/voice/PLAN-voice-improve.md.bak-20261122-research` | duplicate or undo copy | 1 | 52.3 KB |  | `e11731b2ce4466b6d89dbcaf01e56c45d4c54e5e1ed6e8f081e09af12259816a` | bak: backup duplicate of PLAN-voice-improve.md, 53578 bytes |
| `docs/voice/PLAN-voice-improve.md.bak-20261122-v2done` | duplicate or undo copy | 1 | 85.2 KB |  | `26f082b9ae6d527092ee9ba9b0ed2955bdb10d50353a22164b3101b8d5c76240` | bak: backup duplicate of PLAN-voice-improve.md, 87273 bytes |
| `docs/voice/PLAN-voice-improve.md.bak-20261122-y9` | duplicate or undo copy | 1 | 84.5 KB |  | `96040f6055e7217997af742681b830c06c9a688c61001a044dc621255c62098a` | bak: backup duplicate of PLAN-voice-improve.md, 86508 bytes |
| `docs/voice/PLAN-voice-improve.md.bak-20261123-n2` | duplicate or undo copy | 1 | 87.1 KB |  | `fa1696a698a55fbec7525579f0a5c870b5424e07c0c926026ab058ccc14f2bee` | bak: backup duplicate of PLAN-voice-improve.md, 89149 bytes |
| `docs/voice/PLAN-voice-improve.md.bak-20261123-order` | duplicate or undo copy | 1 | 86.3 KB |  | `6cdd9d742eb48ce073f39b0eda2611da358fa305f2709e829c2f1eedb52244bd` | bak: backup duplicate of PLAN-voice-improve.md, 88332 bytes |
| `docs/voice/_not-voice/harness-2027/` | other | 257 | 36.6 MB | 3796 jsonl lines | `dir:a084ffdd401cdca5930e833a96b37e8e744128a5d5d14384addefec9c3295af8` | dir: harness study data; voice-improve appears only as paths in dependency tables; 257 files, 38399663 bytes |
| `docs/voice/_not-voice/live-stream/` | other | 11 | 62.2 KB |  | `dir:49ad6f740834f4403a2c1f6506ecaf9e0659256bb5c01322b57e3da194d925d8` | dir: different topic (live talking-video streaming research, 28-30 Nov 2026); mentions voice-live only in passing; 11 files, 63743 bytes |
| `docs/voice/_not-voice/prompt-coach/` | private text data | 994 | 32.2 MB | 6931 jsonl lines | `dir:e92eeb258e005009c5c65b202609e87c84ddef5905313caf6931bd8e4f9b40bc` | dir: PromptCoach core notes (not voice); belongs to the main PromptCoach staging, not this voice inventory; 188 files, 13860516 bytes |
| `docs/voice/_not-voice/prompt-patterns-20261227/` | private text data | 85 | 19.4 MB | 21282 jsonl lines | `dir:1dc1c812580cf35daaa93fd5941f845ebfb4931873a10bee2b5fe8ee11f061ca` | dir: different topic (prompt pattern corpus of his prompts); incidental mention, holds his typed prompts; 85 files, 20382722 bytes |
| `docs/voice/_not-voice/speedup-research/` | other | 581 | 130.7 MB |  | `dir:0248cf5f5c0f7fea3d235c51a7a5771fed88679906262a816cadcb0ae2b16107` | dir: different topic (inference speedup research); incidental voice-live mention; 581 files, 137049491 bytes |
| `docs/voice/_not-voice/telegram-audit-2026-11-21/` | other | 39 | 391.5 KB |  | `dir:3c5923178ec9a62ed621b7a951949bc42745c2979d28cf07dfa9b20fb588d82d` | dir: Telegram topic audit; voice-improve appears as a topic name; 39 files, 400883 bytes |
| `docs/voice/build-briefs.md.bak-20261122-asr2` | duplicate or undo copy | 1 | 72.5 KB |  | `459963d479384ad68ba295629ad6ba9af7cc734b6d371900201d93b5dfd0e1cd` | bak: backup duplicate of build-briefs.md, 74202 bytes |
| `docs/voice/build-briefs.md.bak-20261122-research` | duplicate or undo copy | 1 | 41.9 KB |  | `5429b64b48b8e26da98f18f46d654b664526639594e9fee831af5c96a1f0b892` | bak: backup duplicate of build-briefs.md, 42865 bytes |
| `docs/voice/build-briefs.md.bak-20261122-y9` | duplicate or undo copy | 1 | 72.7 KB |  | `6c7d0d2c69f2eba7743e9ce6bfa38be7b0c1593960eaf704ec1b824ce9e8ee27` | bak: backup duplicate of build-briefs.md, 74440 bytes |
| `docs/voice/build-briefs.md.bak-20261123-order` | duplicate or undo copy | 1 | 73.0 KB |  | `698ef02f94d77dcc0545fced36f2b88b27de94abbc5c7d78ec6fba519c3ff5b8` | bak: backup duplicate of build-briefs.md, 74794 bytes |
| `docs/voice/fix-plan.md.bak-20261121-asr` | duplicate or undo copy | 1 | 19.3 KB |  | `3f0324102fa27332a6da4fd4d77e11fbafaff8b51bbb838016316fd37df3490d` | bak: backup duplicate of fix-plan.md, 19766 bytes |
| `docs/voice/interruption-fix.md` | private text data | 1 | 21.2 KB |  | `fbacf37df6b6be50f8a76cdcb9eb73aed9f84297c6cd0158f2bc194f40ffe49e` | doc: research note quoting his real speech (his quoted message (line 18) and a table of his real utterances (lines 48-57, li) |
| `docs/voice/logs/report-voice-training-20261124.auto.md` | duplicate or undo copy | 1 | 7.9 KB |  | `5f3d75ec5452af88474eaf36e433b80ee4ab6eec7e7a99ccb22555bade59ede0` | dup: byte-identical to report-voice-training-20261124.md (cmp) |
| `docs/voice/selftest.md` | private text data | 1 | 12.9 KB |  | `5ce9a6f2e014f78dc1dbf28b808aae4c90f22247db1c63fdd8f8b4df815aa56c` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `docs/voice/owner-sessions-review.md` | private text data | 1 | 17.5 KB |  | `1ee4de49e0a77c104b5a98949cd453fbca96281d43cf338387430e8f1654cdcc` | doc: research note quoting his real speech (quoted fragments of his real 21 Nov session speech and ASR outputs (lines 33-35,) |
| `pc/win/cluster/asr-apt.log` | runtime log | 1 | 472 B | 5 lines | `1468a83bf1cc16a6903b6d5ef0c57780076da4e907adec375c3aef26d635354a` | UTF-16 install or run log (not scanned as text) |
| `pc/win/cluster/asr-smoke.log` | runtime log | 1 | 5.8 KB | 41 lines | `f7487875dcdb833ac479869e48b9e6d739c37dcb4d93ff804aa7cbb0ad04bb78` | UTF-16 install or run log (not scanned as text) |
| `pc/win/cluster/asr-venv.log` | cache or environment | 1 | 6.8 KB | 16 lines | `0634b743225b567573e55ead29022525940662d6a4f96447861ddadbb9bea095` | UTF-16 install or run log (not scanned as text) |
| `pc/win/cluster/asr-verify.log` | runtime log | 1 | 596 B | 6 lines | `697fbe01b4fb84afc8e69326d9c7db2265d47f5e02a79d2ea67ebc32bcc81b1c` | UTF-16 install or run log (not scanned as text) |
| `pc/win/cluster/asr.py` | other project | 1 | 1.8 KB |  | `f3c8f7ab858bde846c8dbb9754db01d58d6ce297b1e398eb90c425f76c3331ec` | belongs to another project |
| `pc/win/cluster/asr_r2.sh` | other project | 1 | 1.0 KB |  | `2061d03cdcb969d390b9b65f86b4a233415e90c11519c3a21d4ac6b2f6a9868f` | belongs to another project |
| `pc/win/cluster/cluster-voice-dl.xml` | runtime log | 1 | 1.3 KB |  | `b4afee7957e276a6d51d2b2243ce794d31a9008c3119c8f34722f1c3c3c37e7b` | UTF-16 install or run log (not scanned as text) |
| `pc/win/cluster/v2tts/beats.json` | other project | 1 | 3.9 KB | 34 items | `1ce4f76432615dfa276bb8d55c5f7e42bec0faf0d14a79b30baa16f7393d03d3` | belongs to another project |
| `pc/win/cluster/v2tts/gated.sh` | other project | 1 | 878 B |  | `ed1d127f53bd8601a2838d1ea8c446dc3e40a14cfa84fe7a845725bef83fde03` | belongs to another project |
| `pc/win/cluster/v2tts/inv.sh` | other project | 1 | 300 B |  | `fcdeff2bcf44880e3c88b67de0b4283953ba81115029008c8f73a77040bded4e` | belongs to another project |
| `pc/win/cluster/v2tts/inv2.sh` | other project | 1 | 363 B |  | `f59bf9fa36cad0c0e2a835ca4865521a4782d8aeda40403ea80aee00be861339` | belongs to another project |
| `pc/win/cluster/v2tts/inv3.sh` | other project | 1 | 466 B |  | `fbc5b13b484a28d64f02c74b2d9199dd42cf127953f28d753874e85caeafb84a` | belongs to another project |
| `pc/win/cluster/v2tts/inv4.sh` | other project | 1 | 245 B |  | `0892a62adc3288fadbe96af5f9f82b317fc9b63a68a5ff2c6385be9162ec6d5e` | belongs to another project |
| `pc/win/cluster/v2tts/k.sh` | other project | 1 | 433 B |  | `0efc417b6557af73306181e5c850e2f52c8923fdd4d5d4719c0a08a6884a92ea` | belongs to another project |
| `pc/win/cluster/v2tts/pk.sh` | other project | 1 | 261 B |  | `d56e779fb3a47cfd3da3e0ba9673090a367ddcbf4ed27d152146b357cc2e074e` | belongs to another project |
| `pc/win/cluster/v2tts/pk2.sh` | other project | 1 | 249 B |  | `4cec77c22ac04593248df673a6aa9291c247cd0e4d4f2acf63d553d9a38b8d0a` | belongs to another project |
| `pc/win/cluster/v2tts/ps.sh` | other project | 1 | 80 B |  | `1dbc7d16b3726aeedb7545959af5addcf858193ba7c252b49f05a026a0de08dd` | belongs to another project |
| `pc/win/cluster/v2tts/run.sh` | other project | 1 | 165 B |  | `ed4ab4e710d6b0f40d51175a1fc84dd3bb2794bd46ee4544f7336a55b6673268` | belongs to another project |
| `pc/win/cluster/v2tts/tts_pc.py` | other project | 1 | 8.5 KB |  | `cca43a1c4cee25196633b7d29b2b34b574f0456f5de6d8a7b75b202430f69a1b` | belongs to another project |
| `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/coach_rewriter.out` | runtime log | 1 | 105 B |  | `1d200b70c3e6844305f57095f7e8103e4f8809ce012cf6518064d365511b166d` | UTF-16 install or run log (not scanned as text) |
| `pc/win/cluster/voice-improve/logs/night-20261123/coach_rewriter.out` | runtime log | 1 | 20.1 KB |  | `6b4f5795e40862bef4462898904946342c4999b1e97affc4d28235f79e076f26` | UTF-16 install or run log (not scanned as text) |
| `pc/win/cluster/voice-improve/logs/power-test-2026-11-21-2306.log` | runtime log | 1 | 5.6 KB | 29 lines | `e658cb3ab097bf1ca1f990a8e92b109dec2a4afdc12414f2acfb606515ab52e1` | UTF-16 install or run log (not scanned as text) |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-16-23-12.json` | private text data | 1 | 280 B | 4 items | `b044d351106c8330c97051bff27a83564425555d0672b77545511f5f42621494` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-16-29-58.json` | private text data | 1 | 370 B | 3 items | `d9003d8d49ea3368fc0eb5ef03588afb22ebc974fd0754a1a6d8327751266b7a` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-18-03-32.json` | private text data | 1 | 67 B | 1 items | `0e89437b9f51a432e0008601ae66d95b8a82892b788d2602bff1f46c75f742d9` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-18-04-08.json` | private text data | 1 | 200 B | 2 items | `face3d30259d5792a029498b70a262406f75fb85d70990fd382d8679617e9d9d` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-18-05-03.json` | private text data | 1 | 64 B | 1 items | `58a6d158a3bcda6bcbd285429faf36f55a2bfadf27de0364499eba096879bc80` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-18-46-53.json` | private text data | 1 | 113 B | 1 items | `03e01f8159736a24622156bb8a7c4ee6dc56a537d6feedc4ba047a46bd0b9eed` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-18-48-33.json` | private text data | 1 | 570 B | 2 items | `233f33202cac5a99bc1a18a87ef45be20197402592ef0541aa9444e558f73ebc` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-18-50-07.json` | private text data | 1 | 551 B | 5 items | `a8600a908f265ad32d6fdc5070a33a367fda847be9ef1c277ecb68fce2fca848` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-18-51-06.json` | private text data | 1 | 881 B | 9 items | `6d1c3ac397a65668712a7790c849216c9cc9ce19c1abe1eb7aad31d9c1110b44` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-18-59-55.json` | private text data | 1 | 244 B | 6 items | `6d6b546a23d1ac7ca92e4466352d6083d746bca7c48195e731ce42fa7f897557` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-19-02-36.json` | private text data | 1 | 32 B | 1 items | `193ac08f3f9350b95cbc98e165bfc48a3c557655c53d33fa93ff6e48da3d2977` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-19-59-06.json` | private text data | 1 | 380 B | 3 items | `8ce38f4c0bcd052a271b7b6167978820d73a4e3371a55e6394523cba660166ad` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-20-00-04.json` | private text data | 1 | 223 B | 3 items | `a27f00e9dd2dabce2ba8266f316ca1a29ad2663b6da79e1edb719b43e35aa71d` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-20-00-40.json` | private text data | 1 | 180 B | 2 items | `6d7a684d69958a938e80f4cf4cd8b4b53d786be7b79ba10ce49f76723d6c9650` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-20-01-04.json` | private text data | 1 | 104 B | 1 items | `3060691dbe53327bae19cda98a2472c820f38ed11d2e9c70e1a5d26b92ebed9d` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/20261123/whisper/s-20-01-57.json` | private text data | 1 | 351 B | 3 items | `869a99cbc56ce2e0bd45177b41327c03dc7696acd0209676676863030bd1aa5f` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/smoke-20261123/whisper/s-16-29-58.json` | private text data | 1 | 370 B | 3 items | `d9003d8d49ea3368fc0eb5ef03588afb22ebc974fd0754a1a6d8327751266b7a` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/voice-improve/state/tts/smoke-20261123/whisper/s-18-59-55.json` | private text data | 1 | 758 B | 15 items | `3ed4be2a0c172623ef3a987d937c9b67beeed68d9e48b8e0882b4b80505ce901` | whisper transcripts of his recorded session clips and renders |
| `pc/win/cluster/wp13_cpu.sh` | other project | 1 | 1.8 KB |  | `77dbc84a130977dde0a283e1199408ee63f97bf583363437dfb9350238cdb00c` | belongs to another project |
| `pc/win/cluster/wp13_cpu2.sh` | other project | 1 | 1.6 KB |  | `15fb69ffe26e22c944c1a44b61ad99cb347f09ba886b487ea5911e97b0de2c08` | belongs to another project |
| `pc/win/cluster/wp13_cpu3.sh` | other project | 1 | 2.9 KB |  | `a5b4c58f0b6a35b3309ff3c9b52abe9960a4c8d320db94a1b1abf36a2bac23b2` | belongs to another project |
| `pc/win/cluster/wp13_probe.sh` | other project | 1 | 1.2 KB |  | `9ab77557996e9715ad7de5d3c2003781f3f4c6fcf7749765fb434f18f841fbe0` | belongs to another project |
| `pc/win/cluster/wp13_roll.sh` | other project | 1 | 653 B |  | `efaf9d5caa4588659aecb2c6d50bdf63835c904df48d4565413b33710e54a99b` | belongs to another project |
| `pc/win/cluster/wp13_sft.sh` | other project | 1 | 2.5 KB |  | `e883dc4d700f08960c7e0a0553c0626d094def0ed7766e95359dbda033076af0` | belongs to another project |
| `pc/wsl/coach/diag/attempt2.pid` | other | 1 | 6 B |  | `24d7bef1d00dbe0f722c373cd2a091b6584c8436285fae4ccba38f9d0b63cad4` | pid file |
| `pc/wsl/coach/run_now.pid` | other | 1 | 6 B |  | `e9b9d977e2bf1ccd2d6aa378cd7031107fc4948236c6d58ea00780fe7c9f6cc1` | pid file |
| `pc/wsl/coach/run_now2.pid` | other | 1 | 6 B |  | `d5355db818a714be596e1e4b7f7cda87942f619af915dbfd112fe23d248b68cb` | pid file |
| `prompt-coach/.DS_Store` | private text data | 1 | 8.0 KB |  | `72e83cd4d95493500ade518f5d9c26ee4bebb8583bf07353a4a2137c76995c1f` | os or python cache |
| `prompt-coach/app/Sources/CoachCore/Config.swift.bak-20261128-ctx` | private text data | 1 | 10.1 KB |  | `e782585483a7fce27008c8c5b0c153f8573227a7813feb0605015a63a30975c2` | dated undo copy of a file that is included |
| `prompt-coach/app/Sources/CoachCore/EventLog.swift.bak-20261128-ctx` | private text data | 1 | 6.7 KB |  | `6bcec42db7f7f10921d415da5b5b08853d673dc4c4c2d0e35b0be2e88e65550a` | dated undo copy of a file that is included |
| `prompt-coach/app/Sources/CoachCore/PromptStore.swift.bak-20261128-ctx` | private text data | 1 | 1.5 KB |  | `a3095120332904be07ce95e13adddc107ca4fff96b8370cb4afd6872d929f17d` | dated undo copy of a file that is included |
| `prompt-coach/app/Sources/CoachCore/RewriteClient.swift.bak-20261128-ctx` | private text data | 1 | 15.0 KB |  | `9cb4edab7fd2ae0a5944c1c67b6e46e4cf15965a370b993c350cee1179f8b50d` | dated undo copy of a file that is included |
| `prompt-coach/app/Sources/CoachCore/SpeculativeEngine.swift.bak-20261128-ctx` | private text data | 1 | 9.5 KB |  | `811c86483ca87c40146e2def0021c4958693d254f2ba89dafa1d1cf74c929f87` | dated undo copy of a file that is included |
| `prompt-coach/app/Sources/PromptCoach/AppController.swift.bak-20261128-ctx` | private text data | 1 | 57.7 KB |  | `d66e97bd751ea881321dc239e07179d07fab46326214cd22239dbaa7fab6e1c5` | dated undo copy of a file that is included |
| `prompt-coach/app/Sources/PromptCoach/Popup.swift.bak-20261128-ctx` | private text data | 1 | 30.3 KB |  | `605cb647a2c2197fb000f6aaf8650da69d88ad0c2b3d10fecc8ba0ba3f400e42` | dated undo copy of a file that is included |
| `prompt-coach/app/Sources/PromptCoach/PopupShot.swift.bak-20261128-ctx` | private text data | 1 | 7.9 KB |  | `8e942494511c4d52c58427aee9ce2743c0e48619e822192da44d187992bbec99` | dated undo copy of a file that is included |
| `prompt-coach/app/Tests/CoachCoreTests/PromptVersionTests.swift.bak-20261128-ctx` | private text data | 1 | 4.4 KB |  | `11db89c057b12c25eb46125078777b60f29c0c5bd139e3cda1eb804f10dfcefe` | dated undo copy of a file that is included |
| `prompt-coach/app/backup-20261121-fix/CoachCore/BoxPolicy.swift.bak-20261121-fix` | private text data | 1 | 5.1 KB |  | `d8d586dc897bf7e56900525c271c1fe8bf91ab1e915ef048bac36f2fb20fabf5` | dated undo copies of app sources |
| `prompt-coach/app/backup-20261121-fix/CoachCore/Config.swift.bak-20261121-fix` | private text data | 1 | 9.7 KB |  | `1d67902259c45efd0cf6047fec543970ef20eec26de7b6b54cb454ab4d26a008` | dated undo copies of app sources |
| `prompt-coach/app/backup-20261121-fix/CoachCore/ListenMachine.swift.bak-20261121-fix` | private text data | 1 | 3.6 KB |  | `3d238018c90ddc12792f34f3af485408619ca28888cbbb550eee4d1a00330bf7` | dated undo copies of app sources |
| `prompt-coach/app/backup-20261121-fix/PromptCoach/AppController.swift.bak-20261121-fix` | private text data | 1 | 55.0 KB |  | `459c4e4faf3081ac52b28ec8b3f26180bf2bff970bd080e16e9d674f9e9ae98b` | dated undo copies of app sources |
| `prompt-coach/app/backup-20261121-fix/PromptCoach/BoxTest.swift.bak-20261121-fix` | private text data | 1 | 14.3 KB |  | `b92df95a7429209734d8de3e80010725595a95bbf6e576d26e1d0238ac400057` | dated undo copies of app sources |
| `prompt-coach/app/backup-20261121-fix/PromptCoach/CaptureService.swift.bak-20261121-fix` | private text data | 1 | 45.8 KB |  | `18712097b2f9735e106a0c66762ce0f09c396f747e7b89efaa5904c46c60974f` | dated undo copies of app sources |
| `prompt-coach/app/backup-20261121-fix/PromptCoach/Popup.swift.bak-20261121-fix` | private text data | 1 | 29.8 KB |  | `23a4b20851871c6817bca48b0ca149bef91d7bf7332e0327af115e33579f312e` | dated undo copies of app sources |
| `prompt-coach/app/backup-20261122-fix/PromptCoach/AppController.swift.bak-20261122-fix` | private text data | 1 | 56.9 KB |  | `6794d65df8e44ed758dfac44fc1bf83661bfe0fbea7b47cafaa5d6219d4ef8e9` | dated undo copies of app sources |
| `prompt-coach/app/backup-20261122-fix/PromptCoach/CaptureService.swift.bak-20261122-fix` | private text data | 1 | 47.1 KB |  | `f458f50dd24ea2110670d93ab7b254d4baa2bfaf04ff6aac649a6b02c99a80cd` | dated undo copies of app sources |
| `prompt-coach/app/dist/PromptCoach.app/Contents/Info.plist` | private text data | 1 | 718 B |  | `158c045a5db5dc48c699665d0ec48d378bee73003651e924a9b37ea6e8291a3f` | built app bundle and dmg (binary build output) |
| `prompt-coach/app/dist/PromptCoach.app/Contents/MacOS/PromptCoach` | private text data | 1 | 2.7 MB |  | `debf796ac363d608b45153fbcf07c857282b425b5980f787afabea9bc6619255` | built app bundle and dmg (binary build output) |
| `prompt-coach/app/dist/PromptCoach.app/Contents/Resources/AppIcon.icns` | private text data | 1 | 787.7 KB |  | `3bd1c13c70c7c2938671e7aca679a5502fdcadd3172a8a73520c5cb98ceb164a` | built app bundle and dmg (binary build output) |
| `prompt-coach/app/dist/PromptCoach.app/Contents/_CodeSignature/CodeResources` | private text data | 1 | 2.4 KB |  | `9ac859f30b2cab41bad576dd591327965ef0adf76730d029e78f16bcfcb4f9cf` | built app bundle and dmg (binary build output) |
| `prompt-coach/app/dist/PromptCoach.dmg` | private text data | 1 | 413.2 KB |  | `f96da658617e0c4014a64ed86624e3829a54fc7ebf6677210488515ad203ceec` | built app bundle and dmg (binary build output) |
| `prompt-coach/app/docs/guide-2-input-monitoring-on-switch.png` | private text data | 1 | 428.4 KB |  | `617263e00f09215b17e118e415883ed671bfc129723f54e90966167a3b728ec3` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/live-cc-1-box.png` | private text data | 1 | 1.1 MB |  | `4a04d0b965d5481d22ed3496a98c795698531f70e02f3cfb7539aad71d1de626` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/onboarding-1-accessibility.png` | private text data | 1 | 171.6 KB |  | `17c9808ab0df98ba4cdcf25f3ebc4aa93a68c04227b246fe5b9084efad261195` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/onboarding-2-input-monitoring.png` | private text data | 1 | 166.2 KB |  | `04423c28fbd1f77a5560e8248970d3068f0f30815a1bcf1e880849338d1cb2c5` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/onboarding-3-relaunch.png` | private text data | 1 | 166.1 KB |  | `8ce7644cde57f32b07b5321803155a4280641c1782236405a6f9dbd555548aff` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/onboarding-4-server-login.png` | private text data | 1 | 165.4 KB |  | `5eb277b020b588838ed1bae0a7c64f5755912a33b1c7f18403260378098bff6d` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/onboarding-5-try-it-box.OLD-canned-bug.png` | private text data | 1 | 46.5 KB |  | `8fd6fc11b0f3bf9d559cfd82566f1816494335a471d7a8f72ed1113de59c82cf` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/onboarding-5-try-it.png` | private text data | 1 | 161.3 KB |  | `9eb400ae51cafef7165743b5187e3ee6698a5b3e1a3c9a1c7295a95cc794d880` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/onboarding-6-old-build.png` | private text data | 1 | 196.1 KB |  | `66774ec0c5c8a158ea4d29b5c3081251bd118438b9398ab296f56fe76ade02d7` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/onboarding-7-try-it-offline.png` | private text data | 1 | 168.4 KB |  | `ab5cb674d349b606d91df5897a020d74151ca0c53733416adae53cdbabd4e5f7` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/popup-collapsed.png` | private text data | 1 | 5.9 KB |  | `7b9917d7d07f5cca3e8d80205614a5371a8676c33222b28b0b8627b133db82f8` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/docs/popup.png` | private text data | 1 | 62.0 KB |  | `5c9b879e9c6dbb3d3a9a46338529be00c5975905e6760bdd3b895692a5cca6fc` | app screenshots (screen text, permission lists) |
| `prompt-coach/app/tools/e2e.sh.bak-20261128-ctx` | private text data | 1 | 7.4 KB |  | `f25ce06ae5bbc9dbd66c840fd7e71812a0c95bebf49580b7a96eee2594bf89eb` | dated undo copy of a file that is included |
| `prompt-coach/asr/asrlab/__pycache__/__init__.cpython-313.pyc` | private text data | 1 | 382 B |  | `7ced6974671a394de9ae7f8e28b65ea59bf0c67d4c0035fa1b454df62ad8c5f1` | os or python cache |
| `prompt-coach/asr/asrlab/__pycache__/linkrate.cpython-313.pyc` | private text data | 1 | 12.2 KB |  | `4a7340ad40669c1674c583e1daaf370b1f964d21f1f4f45d5d24b77df92bf090` | os or python cache |
| `prompt-coach/asr/asrlab/__pycache__/report.cpython-313.pyc` | private text data | 1 | 4.8 KB |  | `923b0943a3adae1df0876d83c7680c2fb5d136b2e9ce182d618789e7814953e0` | os or python cache |
| `prompt-coach/asr/asrlab/__pycache__/store.cpython-313.pyc` | private text data | 1 | 9.5 KB |  | `fde7261ac71163270144e4f36393c4ffbce21c5c85a7a6858d3ada8d287cd79a` | os or python cache |
| `prompt-coach/asr/asrlab/__pycache__/verify.cpython-313.pyc` | private text data | 1 | 12.9 KB |  | `8be44e571e5a5670da15e1ab612b5ddd2de6b558fe721e6c4ff87bf9eab4ffd7` | os or python cache |
| `prompt-coach/asr/asrlab/asrclient.py.bak-20261121-asr` | private text data | 1 | 3.6 KB |  | `b5f867d719749f0e4e7a188dccacd1993a78f2d7c332d9248b246218ab0f7560` | dated undo copy of a file that is included |
| `prompt-coach/asr/asrlab/hfasr.py.bak-20261123-fix` | private text data | 1 | 3.9 KB |  | `a495f5f90ad7d4769dfa1d5aee01b62313c65cfc1eea91593a45a0b8030c32e9` | dated undo copy of a file that is included |
| `prompt-coach/asr/asrlab/nightly.py.bak-20261123-asr` | private text data | 1 | 8.0 KB |  | `ccc55a14cd553f09d84004c4f44fcd4e87405f1ecbea625967357515a89f7187` | dated undo copy of a file that is included |
| `prompt-coach/asr/asrlab/train_lora.py.bak-20261123-asr` | private text data | 1 | 7.7 KB |  | `cf310c2e7641da8d91500d86cb43338a3ca7331e1166e7bd39dd92ac6a74e23d` | dated undo copy of a file that is included |
| `prompt-coach/asr/backup/mlx-audio-tool-0.6.5-20261120.tgz` | audio | 1 | 137.6 MB |  | `4a4418a6aecb547a86259398223efa00d3bc4c4eab444001af2bc1db1325337c` | third-party mlx-audio 0.6.5 tool backup (upstream: pypi mlx-audio 0.6.5) |
| `prompt-coach/asr/backup/server.py.0.6.5.orig` | audio | 1 | 79.4 KB |  | `09380283ef78548a10ae78a62bc3e3cb3277a72f00acda493005c4d797cdbfd5` | third-party mlx-audio 0.6.5 tool backup (upstream: pypi mlx-audio 0.6.5) |
| `prompt-coach/asr/runs/b5-synth-mac.json` | private text data | 1 | 4.2 KB | 8 keys | `e689da5afdf1e4ac1926f67603879b12d26ec7f55979051fe643bb5381fe9659` | demo or synthetic STT sentences that match the owner's typed prompts or app events |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/manifest.jsonl` | audio | 1 | 3.4 KB | 30 lines | `3ffe9055edc198af95976548fd8b3a0dc4c5eb893cefdb33abad1e3a236b6cc5` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p004.opus` | audio | 1 | 7.0 KB |  | `6aab057c545c7d6536985ec3a5c1828935186730fbe1db46d65fb0cd69e78fbd` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p006.opus` | audio | 1 | 7.1 KB |  | `ccdf8d77bf8c8d85ac5ef66dbbe019c78c993f35124b45ef2c5e4b5c95dae3c3` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p010.opus` | audio | 1 | 6.9 KB |  | `faf212baac9c98f9fbc66711d216bcdcad7b15814197d9e92c1a7cc27f3b8f14` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p014.opus` | audio | 1 | 6.8 KB |  | `c555cd1ca3232d98af90c52767357c1d61e0d38db34abfe17aebceb2273ec017` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p017.opus` | audio | 1 | 6.9 KB |  | `f0ba203a626f66f565e584dba176287d461320f4476dcf412fd8e3a793b4a126` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p018.opus` | audio | 1 | 6.8 KB |  | `82db798645fbc4ecf21371333d81cd2795b19ae7c339e5367d0e9328abd3e9ee` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p020.opus` | audio | 1 | 7.4 KB |  | `e28b214499e251ff693a70ca47be77971ea6f90f6e53650634745d5acf085abf` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p022.opus` | audio | 1 | 6.9 KB |  | `1e2da98c08e18e5f5826e2b854205c3727eb6c1336329fe6c078d82bfd43b401` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p030.opus` | audio | 1 | 7.2 KB |  | `8f3db700428cfef056dfbe8e662e4f4c0d2f2c07cf402f0baad4c06a2583b6d9` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p033.opus` | audio | 1 | 7.3 KB |  | `ca6356893ddafaf07640af163a716e49ecf3313cb7002b3bd7809a9eefaadbdb` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p038.opus` | audio | 1 | 7.1 KB |  | `01db17427ffe762bf393f7cbd515645547eca1865bd94262613a3d74c815b4ee` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p049.opus` | audio | 1 | 6.1 KB |  | `a78bd1c28326d13a30bf00a47c6d3da6b3e7bfa7c2292dca6e044342947a15d1` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p052.opus` | audio | 1 | 6.7 KB |  | `2465ec4ea958989d625a173998dc02808e81a0577b69810793f2c7c28f4a2606` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p062.opus` | audio | 1 | 7.6 KB |  | `1088d86cf6ef1da8c3596fc9c032801c1b6e4c1d0245408df76c8f7752dc7732` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p066.opus` | audio | 1 | 7.1 KB |  | `27555a4204b8651998cff0abc6d715e565b9ea8fea90315a5884e04257be61d2` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p068.opus` | audio | 1 | 7.2 KB |  | `84ec369b404d8dc6cb3ec8b2a86da85d1843f0712412a0a2f3f1e8a6a9d2b6ef` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p074.opus` | audio | 1 | 6.8 KB |  | `b1fbe0e34e7fad0bcdc1a52c3572a6fd7d4343b6f95d26be530a5c08d4540770` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p076.opus` | audio | 1 | 7.0 KB |  | `98613f3d1167a73953ee75485dd3dff30e6e0b570410fc4d5f6e6c8760421587` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p081.opus` | audio | 1 | 6.7 KB |  | `18dbd0249bd5de848a49009e699c276b6e5ba93d16eef02248621666ec08f458` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p082.opus` | audio | 1 | 6.6 KB |  | `86b84f37aa12cecd751f097c8734d72db2cdf674bf8f52d06bc7794b3df1bff4` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p084.opus` | audio | 1 | 7.3 KB |  | `2f68c4678ccbe2f8dfd7be797e8ff30d140dadd49b2bc9f7ab569366c570251c` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p089.opus` | audio | 1 | 7.4 KB |  | `f6ef1612318d17b59577bb3e52d0469db889eab182b3395cc4c0651d368f2345` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p097.opus` | audio | 1 | 6.4 KB |  | `6ed8388d7c1167ce938a8b7fd796e6215902824e6f9407282bf22c5dbc4e86ac` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p098.opus` | audio | 1 | 6.9 KB |  | `3d33223906565dc384a6e843d1281aa4328552faf4e373b4f10a7991e7faf3b2` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p105.opus` | audio | 1 | 7.3 KB |  | `29f037895af8eb034e962ca6d134faefa90cb83b3849a9fca37205cec8ed04a1` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p106.opus` | audio | 1 | 6.3 KB |  | `0416623332a0c8a5152f07271a9bc7e5e7addae622a726f5c132db9b18156f0f` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p108.opus` | audio | 1 | 7.9 KB |  | `b1d8a603d7b9d65cbea0b671711928c07a9e4c0ef78024acd0cff4fd719f07b2` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p110.opus` | audio | 1 | 6.5 KB |  | `1c9527399d83050f4eb1ef4ca917b3ca22a45c96e239c484a1734595517b8eb5` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p118.opus` | audio | 1 | 6.7 KB |  | `2a65d17e3805a351f6383896bbb2deb2572843cff1a1c5778a121d84b4649b93` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/runs/b6-rehearsal/eval-opus/p121.opus` | audio | 1 | 6.8 KB |  | `a4e5e8891746b4d16143ddb020fc23c200cf1a829c97269aa4627c6d59049be2` | audio clips and manifest used in the B6 rehearsal |
| `prompt-coach/asr/test/t1.wav` | audio | 1 | 186.8 KB |  | `2481098a30f1fbef1a446b2bb343eae29c2f892d73345396a20647dddb7a4889` | audio |
| `prompt-coach/asr/vocab/current.json` | private text data | 1 | 20.4 KB | 4 keys | `8f22a3482b164c3a3b0f3994247e1bf4cdfba865891261fcf10f8b3fe8245b31` | STT vocabulary mined from typed prompts (terms and counts) |
| `prompt-coach/asr/vocab/vocab-20261120.json` | private text data | 1 | 18.3 KB | 5 keys | `1f55efbde9af206a79296810e91fbed73441e713469e2e1baedb5ca044ca4dc9` | STT vocabulary mined from typed prompts (terms and counts) |
| `prompt-coach/data/asr/b0-latest.json` | audio | 1 | 269 B | 13 keys | `3ad71d29464ec7bec95d229b4a7517b32bde675ee201a1b5ee37c8a958338f70` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/base.jsonl` | audio | 1 | 9.0 KB | 60 lines | `29951e2a73fb762b30c73e67209af64fcbb38b02330ec9d68288d9aa3e8683e0` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/bias_k100_alpha.jsonl` | audio | 1 | 4.5 KB | 30 lines | `379ff27e1e612163cde7723972af67ad8ea76d97bef2cbf2705f2d0283e115fc` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/bias_k100_rank.jsonl` | audio | 1 | 9.0 KB | 60 lines | `38c565fd7efa3c482bd97e997bda93edeaadbe306954b2454cc197b129db0665` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/bias_k20_alpha.jsonl` | audio | 1 | 4.5 KB | 30 lines | `4656f54e7ba8d3a48733f61f0414b45a128735d66d7c4a5dc840c48049d278b6` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/bias_k20_rank.jsonl` | audio | 1 | 9.0 KB | 60 lines | `db4952e4f873919f78e1935a9d99501cd707d8cf2d579b9e67f2a1d0c0b71689` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/bias_k50_alpha.jsonl` | audio | 1 | 9.0 KB | 60 lines | `d27f62f2583570162ba511810c6946e5c29fdd9342c3fb17825f61be700eb809` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/bias_k50_rank.jsonl` | audio | 1 | 9.0 KB | 60 lines | `93727ca8fcd9940b41d61b139c128082b1e5de858a605343a9fdbf82629d2862` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/lang_auto.jsonl` | audio | 1 | 4.5 KB | 30 lines | `9ffaa68575820494ab97a7b9216b77651245ba8ee03e680ec9b8c1e9c20ad09b` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/lang_en.jsonl` | audio | 1 | 4.5 KB | 30 lines | `3a90ac9f2df9e06f6ae184a43e4d401daa44b3f9228630e0f11c49ad9d56399a` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/evals/synth/report.json` | audio | 1 | 3.4 KB | 5 keys | `4c48293c80c90e6c3c85124c2f4fe8eb4176a4570b446532625c6a6f35b65043` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/hs-stt-lines.jsonl` | audio | 1 | 2.2 KB | 33 lines | `d7122de7bdf40b8f1edb834e6363530d8c397f76f3c7e76e6d765409bee4f48e` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/spans/latest.jsonl` | audio | 1 | 133.7 KB | 278 lines | `84089f1b014eea5a59601c6523eae862089db02083481a5a536f1f8639849b1e` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/manifest.jsonl` | audio | 1 | 3.5 KB | 30 lines | `3f83e2457b286462dd64290048e15b2d230d8378e360ce6543ba78850f62b391` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s000.wav` | audio | 1 | 74.2 KB |  | `5d34e108ce13351c322dbfe63efe2187d8cd859cb9c768a44a3f8f03345b55cd` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s001.wav` | audio | 1 | 64.6 KB |  | `76818b65e6f1aa12c3c9f7af7da06c0350d53ef13f234394095d073245de16f6` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s002.wav` | audio | 1 | 91.1 KB |  | `774548d0853e25114dc9168c05c87859efc0e76b9d1a4994ae51f9515e3ac3d9` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s003.wav` | audio | 1 | 58.4 KB |  | `b78d3ca17b54cafccf43fea3af706cf273ad4bd6f7b50aa80b777b86839a18c5` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s004.wav` | audio | 1 | 71.6 KB |  | `1e9776dfd8c9a1f036a7a005999fccc8371a0c1ca4bc3d1ebdc8349cc97cf51e` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s005.wav` | audio | 1 | 69.5 KB |  | `dff5a213896ab32995e65a528bf433e9930031ee89e1d8a8f2b90b14953ae1b3` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s006.wav` | audio | 1 | 87.7 KB |  | `8464757a48e46882676ecb2d1f4a8b24fe0c2448b21c536d254cc97a35f39399` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s007.wav` | audio | 1 | 63.6 KB |  | `9e874edfd361e3cf042f54c6b9d2ce7317fee549eae761c14cbfb7718d1c1bb6` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s008.wav` | audio | 1 | 102.7 KB |  | `b0483f640cec69c9809ce7b6afcdd78d4b4b5e056a915592a7b668c9dec312df` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s009.wav` | audio | 1 | 59.5 KB |  | `c7e77a151e0ec13235bed7d286e7fa23a5438c7483dc3babd97dcfe8365c9baf` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s010.wav` | audio | 1 | 86.9 KB |  | `aadff377e8c40dcb137e5bcc25c4ed242fc365a382599f324cb82a60380744b6` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s011.wav` | audio | 1 | 86.9 KB |  | `d6ec83ea8d1ac100f7cee5066d52e70660a404519288fe185c17a42f8418f1e7` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s012.wav` | audio | 1 | 75.0 KB |  | `66a5f2e5be51efaed510708bb7f1b5d3415cd344974387adf24f97d639d9d42e` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s013.wav` | audio | 1 | 67.6 KB |  | `15d10bd6ad1eaa8f5c22bd048879b467e78f4eec85c4473f33062539905ab4ea` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s014.wav` | audio | 1 | 153.9 KB |  | `6aafaaa2451fd4a318302225e0f31452eafe5500999da407f9f44309cc0d2c65` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s015.wav` | audio | 1 | 59.5 KB |  | `5c111d85def89a5438eb38a7dce59b6efcd8b8743fc2266b2c93df2e8764ffde` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s016.wav` | audio | 1 | 73.4 KB |  | `3d67b3d90dabd292252040255bdfff7ff8af1a6eabc7f885bef04efeb1185264` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s017.wav` | audio | 1 | 73.1 KB |  | `e9a1e4775f08f648f2ad16fae9676cd6d4047bfc817a2617906dfbb24d683e19` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s018.wav` | audio | 1 | 72.1 KB |  | `6105a2bd30b0a9a9c084b646faeda30b899d31a8b08305f455694b03dc7980f0` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s019.wav` | audio | 1 | 75.2 KB |  | `3361141ff271b17d98d5b3a6646f8f2cea5d57ba75dea279b83a688e8c4d2c78` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s020.wav` | audio | 1 | 106.7 KB |  | `6b8bda32bfa013824845dd6161df84a85bdc969049b9fd05f7c230002fb44d3b` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s021.wav` | audio | 1 | 61.0 KB |  | `e59c96d163a25a8180bd6623aedc215bf66e74b7b9606b98475b286a5ded8d18` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s022.wav` | audio | 1 | 84.0 KB |  | `f9ad73d279b17823ca7530c16736babed5e0c74e009e2c17062d89692ba3fe08` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s023.wav` | audio | 1 | 87.3 KB |  | `cee85a27f191944516ff3849f62da8136d4a4fc1926099cada3e9853da6b48c7` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s024.wav` | audio | 1 | 68.1 KB |  | `58fcede4ae9f8e66d7e3f86bfacea7a85512d6bda8a1819bf347035af55b074d` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s025.wav` | audio | 1 | 79.9 KB |  | `9619663c66b278d6bab9fe8ac50d1da22f654fc8abf6d3c69d5ed3d957061448` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s026.wav` | audio | 1 | 102.0 KB |  | `51c94c1f50f5af5c54675b01a9a00b628ef769b281fadb492c40fd97562c5600` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s027.wav` | audio | 1 | 63.9 KB |  | `3b6506f98797adb0d7833740c718d3896dd0e037ef41083c601c9df38a81b15d` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s028.wav` | audio | 1 | 80.3 KB |  | `0752228f0ced89497f76e4613f09cf8c22d4f55913295fa43fb23787c8cf799f` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/asr/synth/s029.wav` | audio | 1 | 81.1 KB |  | `5b3e759024eb0de935f1e1661954eecbe0d7e91ec9ba50ee0fa8aa0b90157b27` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio-keep/README.md` | audio | 1 | 438 B |  | `7d18e4cfdca487e5b068d89369f1703399c4ca818890d4112b3572cc81f3a43d` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/.last_sync` | audio | 1 | 25 B |  | `f34f7a9c03f0eef0de3268ab7fc9a9f076f92f33cfce05c35b2346a746cb40ce` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-24/B76A1D0C-3DAA-4B25-A6AB-7CFAA2DD8823.opus` | audio | 1 | 198.1 KB |  | `ff72f6595a8153bda00036a6fd71e8806ab828696f0a942dff147d6d7a86f146` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-24/CA104283-72BE-4E34-A4CA-2486CFBD22DF.opus` | audio | 1 | 140.8 KB |  | `7e8b2f5d5c17a7f4f0e135322efa752fd6302ee04602fd74a0e4efbebda2cedf` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-24/CFC15ED6-A6A0-4320-ACF1-03C5F8D748FD.opus` | audio | 1 | 109.7 KB |  | `5400087df9488fd97a5797f7b4919f215cd8736698cd29077ff5ed89c016a413` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-24/u-2477893c-380b-4af9-aff8-7e3e3ccb6bf5.opus` | audio | 1 | 172.6 KB |  | `2349c72c803154218b98141fa1c5595e2fb0416bc7c39c82ebb7b3a15dfd6460` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-24/u-acf77eb7-2ffb-426a-8b9a-b6ea3aeabe3f.opus` | audio | 1 | 21.4 KB |  | `1c96533d2b22239f4b5ab00ad217befa0b4f62cfb580410d7a8506732de0a938` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-24/u-e7e18ad7-310c-4683-91ff-712d53cfa4f5.opus` | audio | 1 | 4.1 KB |  | `cbe600a06db867bb31a2c3fa15533a897e0e96d0faaf1aea170c75fc7de5e004` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-25/7564B092-2D45-48FB-83BE-3EBB2201840C.opus` | audio | 1 | 270.4 KB |  | `e7d59f976286fdcae4c086f378e0b1c8dae956704c66875c4398ad8abb77a287` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-25/u-a9a31581-0d70-4546-922b-208cccab0b61.opus` | audio | 1 | 32.6 KB |  | `3e960f181f1d3c6aca3f22be9388526e7f1bc7d8c44d96fea20f65e4a57c2afe` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-26/u-b08790a3-5844-4891-8bba-8792482812a0.opus` | audio | 1 | 992 B |  | `f0150dcf1ee2257ce16d191d0506dfc0c0d55f03665991e31b49b2ac60d89876` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-11-27/CE4D463E-CE70-406B-A50C-C456DD54727E.opus` | audio | 1 | 905 B |  | `f62659c44fc16ca3f5527296b7b36edf589c83e0e915793acdf00d6392da2307` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-12-05/u-94d1b238-5a1f-4674-b640-11024e603cf0.opus` | audio | 1 | 13.0 KB |  | `9cd7479e354a657fa6549075744ab96490f664e27baf83180e54e1d2821f1c83` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/2026-12-22/u-d47d897d-ea9e-4b75-b70d-d5d172685f63.opus` | audio | 1 | 1.1 KB |  | `21c92e005eb90a4e6ad448bf91bdacf4dab31d8d5bdadd5713bc8db2c92ad92f` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/audio/stt-log.jsonl` | audio | 1 | 22.1 KB | 113 lines | `bcb6dfdbc4f5668c356f4c5fadf24a0d5345b7d52f678812778b753a7c24a4c2` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/clean/clean_stats.json` | audio | 1 | 406 B | 2 keys | `d18a857c78369717c1eb32831bdb0e3a89d51d24c38f5d45c86a2bab98a74045` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/clean/events.jsonl` | audio | 1 | 8.3 MB | 6195 lines | `b96fe2bf087fc3a26baa5386e67a1aeabbe77055d3701fa6e7dc78fbcaeb2508` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/clean/prompts.jsonl` | audio | 1 | 2.3 MB | 4162 lines | `0accc905a355304b915ac08989c8401c0dfe4a5d885732ba654db39b763941c4` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/datasets/mac-dryrun/dpo.jsonl` | audio | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/datasets/mac-dryrun/heldout.jsonl` | audio | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/datasets/mac-dryrun/kto.jsonl` | audio | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/datasets/mac-dryrun/manifest.json` | audio | 1 | 268 B | 3 keys | `3036253b329e81be66321a7139b7b05a4e39b5a839ea3384854bf172abb038cc` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/datasets/mac-dryrun/sft.jsonl` | audio | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/datasets/mac-dryrun/teacher_todo.jsonl` | audio | 1 | 1.1 MB | 1945 lines | `ddbe19b01edbb04c4246a0e93c520eec74bc14bf6ddaecb4ce99aaebe7563d05` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/events.jsonl` | audio | 1 | 8.1 MB | 6258 lines | `5ef592dc8e849af9200d57cea28da37762f1683c47a0ec44e85eda3793fcf197` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/harvest/events.jsonl` | audio | 1 | 8.3 MB | 6195 lines | `449b1f658c5b206dd568133c15b58dde59afb1e4cbf43f2c4f58ecc43bff09cf` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/harvest/harvest_stats.json` | audio | 1 | 129 B | 7 keys | `9a4d813cb0a7eae8798be061af8eb799b2f40d0c201b7b369206bf8c29de5ba9` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/harvest/prompts.jsonl` | audio | 1 | 2.7 MB | 5308 lines | `6c48ce673c829b9c3ffde9f1519c517b44617d0aed8fcad465468a2664f76e05` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels-pc/p00000-202611192000-q06/items.jsonl` | audio | 1 | 19.6 KB | 30 lines | `db0d6957cedf6b56287f2b4f53f7275e9cde146c245df3827acdbe2dd5353bf1` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels-pc/p00000-202611192000-q06/key.jsonl` | audio | 1 | 1.4 KB | 30 lines | `f86597095053523138d431ebc61562e84efaf953687ddd8a9cbd72a3d0ca80e4` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels-pc/p00000-202611192000-q06/sheet.html` | audio | 1 | 22.7 KB |  | `386afefd8f8c5d0030ce61bf8ab8b7cf641c3d9e9d7a0110008df0bb92d7f405` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels-pc/p00000-202611192000/items.jsonl` | audio | 1 | 19.0 KB | 30 lines | `b4f4ea7da27fdf31af6f70b287a531aaadfeca8917bafa488c27f60395d1007a` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels-pc/p00000-202611192000/key.jsonl` | audio | 1 | 1.3 KB | 30 lines | `9dbe94231fc5cf7ca18d74048a38ab3897ab2a94220586c871b88daafd7109ac` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels-pc/p00000-202611192000/sheet.html` | audio | 1 | 22.0 KB |  | `2ff3e6a6e0f79c54bd1df2f141c0df43dca4e85a024828a775c852704a02f1a7` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/p00000-202611192000-q06/items.jsonl` | audio | 1 | 19.6 KB | 30 lines | `db0d6957cedf6b56287f2b4f53f7275e9cde146c245df3827acdbe2dd5353bf1` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/p00000-202611192000-q06/key.jsonl` | audio | 1 | 1.4 KB | 30 lines | `f86597095053523138d431ebc61562e84efaf953687ddd8a9cbd72a3d0ca80e4` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/p00000-202611192000-q06/sheet.html` | audio | 1 | 22.7 KB |  | `386afefd8f8c5d0030ce61bf8ab8b7cf641c3d9e9d7a0110008df0bb92d7f405` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/p00000-202611192000/items.jsonl` | audio | 1 | 19.0 KB | 30 lines | `b4f4ea7da27fdf31af6f70b287a531aaadfeca8917bafa488c27f60395d1007a` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/p00000-202611192000/key.jsonl` | audio | 1 | 1.3 KB | 30 lines | `9dbe94231fc5cf7ca18d74048a38ab3897ab2a94220586c871b88daafd7109ac` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/p00000-202611192000/sheet.html` | audio | 1 | 22.0 KB |  | `2ff3e6a6e0f79c54bd1df2f141c0df43dca4e85a024828a775c852704a02f1a7` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/seed-001/items.jsonl` | audio | 1 | 13.4 KB | 30 lines | `082113bf31c561062730560df3deb8c0ff638269630b8436d81c54e284c970e2` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/seed-001/key.jsonl` | audio | 1 | 1020 B | 30 lines | `001a67391261f931e562b62cfb61d500832383626b39cdd4169fa2c9dc0d9afd` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/seed-001/pairs.jsonl` | audio | 1 | 12.7 KB | 30 lines | `65ebf35fd0fd08a8dfe741f73378ad3a60c01bb7c7e9557f673406812710290d` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/labels/seed-001/sheet.html` | audio | 1 | 16.0 KB |  | `ee178127343715e20cde133f53430092e6c58755f8def5fdf39702ebf62d92d2` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/en_50k.txt` | audio | 1 | 608.2 KB | 50000 lines | `5351ff405b1126ef555791dd4d9798a48e3e9a501a9fc481a9da957752cfb458` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/meaning_old_lab.json` | audio | 1 | 6.9 KB | 40 items | `f1cf7d5d4fa4385eaf8887302ae113be02cdbcd1b9a5455ea01f6eb185ab70b0` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/meaning_pc.py` | audio | 1 | 1.2 KB |  | `17ffe869848820c1fbb3015022425206c631076ade37bb65390642cc006196a1` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/meaning_reps.txt` | audio | 1 | 1.7 KB | 36 lines | `1fedf55e40241422ccc190b500514fe929925de8425a44e87452500923ed31a7` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/meaning_v3.json` | audio | 1 | 6.9 KB | 40 items | `cf6a572381e498d4fee4edb3b6674764942c96eec7b8b23971c366a5cd78ba73` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_old_app.jsonl` | audio | 1 | 14.4 KB | 40 lines | `63806a52daac45c3365709d1764a39af7534c64c061ccbd2b141df8b2ec72c81` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_old_lab.jsonl` | audio | 1 | 14.5 KB | 40 lines | `16bbbb07d1d2e6dc419d4fa288c9e73c7498c7807f6520d0799e262d5c81e17a` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_old_lab_r0.jsonl` | audio | 1 | 14.6 KB | 40 lines | `df87c734ebe7f7d59b1cac48bd57b886e557e43f457e953af1534a91eb240549` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_old_lab_r1.jsonl` | audio | 1 | 14.5 KB | 40 lines | `4ecaa0fd547353e76eed5b573060b3b2e4304d9166912860be7898bd797e5443` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_old_lab_r2.jsonl` | audio | 1 | 14.6 KB | 40 lines | `c1e4c13165564c17c971e1ea61a67f59d2bfb61353a7c7e1ca837eaba88332dd` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v1.jsonl` | audio | 1 | 15.6 KB | 40 lines | `e7e200281d0d70c8347e90da9da3a292325dcb907eb6ae68902a7d8d77d79e76` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v1fs.jsonl` | audio | 1 | 15.2 KB | 40 lines | `2a0ea310bafe13e48393a942c11bbcf2635e0c5c69a6a2284097f026347d8d09` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v2.jsonl` | audio | 1 | 15.8 KB | 40 lines | `f8834c6f9dbdccd4201a17941064eec2873eff4052210c1507a9aee0e855be87` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v2n.jsonl` | audio | 1 | 15.8 KB | 40 lines | `aba0b118a6fe6cde4fae351895841d601f52592fca2e9d04d17eb05394bf9b17` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v3.jsonl` | audio | 1 | 15.4 KB | 40 lines | `1884e19ae7a9f2e08a79961b34120925e773cf057136b798013db28fa2e81529` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v3_r0.jsonl` | audio | 1 | 15.5 KB | 40 lines | `e9f85e2339fa203547c225aec28dbfc05ef1b84edb271387468a1b543ce44934` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v3_r1.jsonl` | audio | 1 | 15.4 KB | 40 lines | `77fa5030f0ce419b29238837537137b38b00b29f4a5cbd0419f12e5e6b92751b` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v3_r2.jsonl` | audio | 1 | 15.5 KB | 40 lines | `3ddffab10c48765c9603b3ec048524a920e9c2e93f277c68e677acf977746584` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v4.jsonl` | audio | 1 | 15.7 KB | 40 lines | `40f62769b95300a14be284489f5923d7db8dc431a452d9ecff435c41ca11681a` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v5.jsonl` | audio | 1 | 15.6 KB | 40 lines | `4434ba0face742efbd36e7a1b7bd440d328c431a52734d623e7959aafbb209bf` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v6.jsonl` | audio | 1 | 15.6 KB | 40 lines | `39d0d5b11bf7731110e31ee16d0b6842ab8487b9d98bdeefa937fdd6bbf143c6` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v6_r0.jsonl` | audio | 1 | 15.6 KB | 40 lines | `5eea1f73fbd8644f20428a6ea9e206b0f9dc7256e2dd515ff89042fd21dad617` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v6_r1.jsonl` | audio | 1 | 15.6 KB | 40 lines | `ef0c0147c99bc9500a5b53d05dd5402214441b081c2a5447d66bde6b64da4def` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/out_v6_r2.jsonl` | audio | 1 | 15.5 KB | 40 lines | `6a42d75bed0aaa910b27e949357a524b2247be2be6aecfe2a82102e3efb218ba` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/old_app.txt` | audio | 1 | 115 B | 1 lines | `d253fd260b4eead0e340ff4bf74f689b36b7a4597247cbb6096a12d368f5ed22` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/old_lab.txt` | audio | 1 | 514 B | 6 lines | `e7673619b3b3ff00222bf5378d7c49be1ae72ce1a961ae96fcfd543b431cced4` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/v1.txt` | audio | 1 | 1.6 KB | 18 lines | `5a38f312ad1f84cbf7cd3b0f2525a39dc6c65b1e343fcdbe8fdb7779cce4434a` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/v1fs.txt` | audio | 1 | 2.2 KB | 30 lines | `8e8b07a8459dad66667d220a13d97be77dd4c8500c238298e59a18ab972ab980` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/v2.txt` | audio | 1 | 2.9 KB | 38 lines | `c7417e8a9db418a0a85eb0cc54d1d2722fe6c81f1dccac14c10379f70e7cb1a9` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/v2n.txt` | audio | 1 | 2.0 KB | 23 lines | `fdaf70418729eb2776d01e0fe9e47c9d789a251578aa455111e53f99921a9b16` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/v3.txt` | audio | 1 | 3.2 KB | 44 lines | `2605994ed9c516f92774b3bc1581f4deee6d2284a79bbcdb7b4487eceffee5f9` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/v4.txt` | audio | 1 | 3.6 KB | 48 lines | `b41884bb1b20f353a03beccb570628e29b0be9b7e7442320493235c5898516b7` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/v5.txt` | audio | 1 | 3.7 KB | 53 lines | `4ab9900cc4f8aa41136121d13bed5d43eafc6a4818de4c2ee973b51282297b1b` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/prompts/v6.txt` | audio | 1 | 3.8 KB | 56 lines | `5fdf785f67a06f49ed2be168266e1905c81f5d8d697e6491f04e3c6641a4a121` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/reps.log` | audio | 1 | 33 B | 3 lines | `54f4018d821cfda2b038a8c651498cd88e81d24b2be1b4552bb251a934f7ce66` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/run.py` | audio | 1 | 2.0 KB |  | `d8a81521bf1fa5ba1a0450f11cee2621e333be444d02fd534152e682b2548c54` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/score_local.py` | audio | 1 | 4.8 KB |  | `3330313ac7dde06211558c5afb64f4d05eaebb6519bceb78d8595ff53a60fc61` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_old_app.json` | audio | 1 | 30.4 KB | 40 items | `b1d5bc50abd6e36179fa3203d3fffaa411d2756a25838bfb8373617c383aa1cb` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_old_lab.json` | audio | 1 | 30.4 KB | 40 items | `4aa792d10b02e67b441c16ace066857bd56d8200529ca08b99655a132e3ca039` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_old_lab_r0.json` | audio | 1 | 30.4 KB | 40 items | `6913a93d4ad2bc285377fd2b1f35d012029f29f130dce4f5c16fd9c55e8a9ce7` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_old_lab_r1.json` | audio | 1 | 30.3 KB | 40 items | `fa088611f89a099f3bc1353d0dce3325b05cd4309fbc12977e8ed22fa33d494a` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_old_lab_r2.json` | audio | 1 | 30.4 KB | 40 items | `b0dc6d353222c0b5076f68617bff657a17295c6b6f1df3286a0d1ccd5918af26` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v1.json` | audio | 1 | 31.5 KB | 40 items | `3ad2624260c9ed4600d3ceb03641ca21047db2dd32dffb0917418a9e975d84bc` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v1fs.json` | audio | 1 | 31.1 KB | 40 items | `5d9894cb62d0b8703fa29c0db505eb8e5dbf269364db3277b89af4c2a9154121` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v2.json` | audio | 1 | 31.5 KB | 40 items | `a193107a68a0d244fda6c7203e36e2fc36420f1e21cbf8ac58a350646fc4edbf` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v2n.json` | audio | 1 | 31.7 KB | 40 items | `8efa24782800c6cdd9fed30007b52a25fed09a323203a9dfead3565c78861bec` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v3.json` | audio | 1 | 31.2 KB | 40 items | `55af883a1b9b79736927d8369509f9ddaffa32d838127663ab4631caf52d93bb` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v3_r0.json` | audio | 1 | 31.3 KB | 40 items | `c808eeabd4b902a1b69827f184db70424f7bda8d1a8ce6d2821aeaa24588a95a` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v3_r1.json` | audio | 1 | 31.3 KB | 40 items | `9f1b0f6667fc7393184eaca3d0cec8c05213426d0b36f34a254e85e7d5e8a5da` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v3_r2.json` | audio | 1 | 31.3 KB | 40 items | `a6014a0323b11e4dd210251bbcbbba4cc39f55d9ec75ced56b6794cfc7556cc1` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v4.json` | audio | 1 | 31.7 KB | 40 items | `924cf30f6fb2d32cdafd3b8ecc84bef74642797ec95a891ea0f0b903f260583c` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v5.json` | audio | 1 | 31.5 KB | 40 items | `5221679ca97e6467f6ea4feb19311e9a6e9471a1dad2d788284caa7db1728d16` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v6.json` | audio | 1 | 31.5 KB | 40 items | `f81032d8bef4708041737882d4f18c6dc2623bb87daecef7a29285a0dd6cf17d` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v6_r0.json` | audio | 1 | 31.5 KB | 40 items | `ad25a6b2307bcce5a078d6f8d86902b6f2add825aab54d264f11c0e03ffcbe6e` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v6_r1.json` | audio | 1 | 31.5 KB | 40 items | `7dec7ba7d025cee43a88df300c945a1c3d0f2601480a12cea736cd352f7b0412` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/scored_v6_r2.json` | audio | 1 | 31.4 KB | 40 items | `178e76edb890f30b2c8f8405c1f0aad3cc64a7566ce1a091a23029fc8a30e267` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/data/promptv1/set.jsonl` | audio | 1 | 7.6 KB | 40 lines | `1606501d7b640da270c2466461e76213aeb0914e9a1f4d7b734c74eebb895aee` | runtime data: harvested prompts, popup events, audio, labels, datasets |
| `prompt-coach/docs/demo-base.md` | private text data | 1 | 8.3 KB |  | `945c6a6c9f96b86bb758c05bb1f60cd9a5e9cd01707b447d3bdbd8585c3f8767` | demo or synthetic STT sentences that match the owner's typed prompts or app events |
| `prompt-coach/lab/coachlab/__pycache__/__init__.cpython-313.pyc` | private text data | 1 | 402 B |  | `728e240dc351f0ee94fa5f599506e26f1bb05e1139677f3655363e069f4c1b84` | os or python cache |
| `prompt-coach/lab/coachlab/__pycache__/clean.cpython-313.pyc` | private text data | 1 | 19.8 KB |  | `8bdbc1e98696db9d2a7a3b2e1fd97f1975c0e410234096dad542d3611e8f5281` | os or python cache |
| `prompt-coach/lab/coachlab/__pycache__/config.cpython-313.pyc` | private text data | 1 | 4.0 KB |  | `3e7c924e5dbabacf67efe2fd9a047563fcf852872e27ee3e6b80d40b353911b1` | os or python cache |
| `prompt-coach/lab/coachlab/__pycache__/harvest.cpython-313.pyc` | private text data | 1 | 12.5 KB |  | `2e0ed3ec89bf28d6c608ee4195d0c00fc4607d37c45734bc1372ec6df4294f3c` | os or python cache |
| `prompt-coach/lab/coachlab/__pycache__/prompts.cpython-313.pyc` | private text data | 1 | 7.3 KB |  | `b6ea1a28a232cc3fb4640e019f65363aa6acba31c48c85a0713392d5fdeeaedf` | os or python cache |
| `prompt-coach/lab/coachlab/__pycache__/schema.cpython-313.pyc` | private text data | 1 | 7.4 KB |  | `43cc7a27708ee05655e58f37b1de25a88b3cb88faaf02f15f216e99dff6f4e70` | os or python cache |
| `prompt-coach/lab/coachlab/__pycache__/week.cpython-313.pyc` | private text data | 1 | 9.7 KB |  | `e9438815ac15f8b4c9a9b6da42d3f42ffe7298d839c00fa9754ba9614c37c3c1` | os or python cache |
| `prompt-coach/lab/coachlab/datasets.py.bak-20261123-rw` | private text data | 1 | 14.6 KB |  | `878fd4cfa4c945fb9e6c6f5837e3123637e3004933f5c2ebf6fc75aa2ec03b6b` | dated undo copy of a file that is included |
| `prompt-coach/lab/coachlab/pc_stages.py.bak-20261123-rw` | private text data | 1 | 19.9 KB |  | `a0c52badca87429b51ae1ee491e8447286439672dc4ea201e88a47a6790e2c5c` | dated undo copy of a file that is included |
| `prompt-coach/lab/eval-20261122/cases.json` | private text data | 1 | 160.7 KB | 62 items | `1837597ceb285162c680c4461e539999c4300e49a52770bfbe9cc56e7cf223e3` | eval cases: real typed prompts |
| `prompt-coach/lab/eval-20261122/outputs_v0.json` | private text data | 1 | 58.5 KB | 62 keys | `52563c4051d91d7648264b656afa38030955a9783c9f2646df008c5e502934cb` | model rewrites of real prompts |
| `prompt-coach/lab/eval-20261122/outputs_v7.json` | private text data | 1 | 60.3 KB | 62 keys | `167251e82f20eb727c5fe9e929b7b882515de31d9bf4e8ab8cd3ee7d1b868e98` | model rewrites of real prompts |
| `prompt-coach/lab/eval-20261122/outputs_v8.json` | private text data | 1 | 59.5 KB | 62 keys | `293d14c121578f2fc4340da02e99d9ff7a3cb0d12d523fed209e0c8c0a021da6` | model rewrites of real prompts |
| `prompt-coach/lab/eval-20261122/verdicts.json` | private text data | 1 | 1.6 KB | 2 keys | `61b6f277d4d3a3432630708ff57dbe734a22eb26ecfd0eb217ef072ff4e504bc` | per-case verdicts tied to real prompts |
| `prompt-coach/lab/sim-out/data/clean/clean_stats.json` | private text data | 1 | 358 B | 2 keys | `24b4510e687e60f0e98274d7a124dc627bd468733950c10a698e2c4fc3390478` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/clean/events.jsonl` | private text data | 1 | 227.7 KB | 660 lines | `c17f5661ef4a1bffb67e29a603f0f7517875c75c321ae73223f617c3e905cb71` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/clean/prompts.jsonl` | private text data | 1 | 1.1 MB | 1925 lines | `331ebb056229feea1f3c75b9059d3aa6fbd9d701ce9b5220cd1bb7768ef6f220` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00000-202611132000/dpo.jsonl` | private text data | 1 | 30.8 KB | 39 lines | `9284785eafce1d51a5565ae9f5ffddcb72a3ffcee8b7d0a8c4edc41c93bfd7ee` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00000-202611132000/heldout.jsonl` | private text data | 1 | 22.6 KB | 170 lines | `9d7b68cecd60eda2cf80498b54f15ba3f96759c62f80f349a914c64e3c9dcf3f` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00000-202611132000/kto.jsonl` | private text data | 1 | 83.0 KB | 115 lines | `9b29934544c5812dc3c307f31b9ddcf195240e4a2534c68ae2f65b49d9f1beb9` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00000-202611132000/manifest.json` | private text data | 1 | 353 B | 3 keys | `52af5d02a1ee12b562c62cb35511ea18d954b8641321687d5083353049d48a3c` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00000-202611132000/sft.jsonl` | private text data | 1 | 323.2 KB | 331 lines | `b80c140dcb07422b4a4dbff4e6c5d51f4fda5103f90c92379a7bf263ca388a8f` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00000-202611132000/teacher_todo.jsonl` | private text data | 1 | 650.7 KB | 1145 lines | `710ebeb2d7df397bc7f983034262696a2cf1abb923789222400a076e74e86bff` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00001-202611142000/dpo.jsonl` | private text data | 1 | 49.7 KB | 63 lines | `fab837de091625251731390cd1ead2912e210200d06b5744addb93c2821c97f9` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00001-202611142000/heldout.jsonl` | private text data | 1 | 23.0 KB | 173 lines | `ca4e0fb0d40191ab18db5ab3c9255fec8b53b45688e7930c126abc949cdad7db` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00001-202611142000/kto.jsonl` | private text data | 1 | 126.3 KB | 175 lines | `3cde4db01c52df5ceb21c1b26b9e41e9ea241aab6dcd94373ae4b3dc8ec5a15c` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00001-202611142000/manifest.json` | private text data | 1 | 352 B | 3 keys | `6d4ab0e914b5916b6e1ef6e520b92884f54cfbbc12d457edcc46e7cb7946a853` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00001-202611142000/sft.jsonl` | private text data | 1 | 762.6 KB | 747 lines | `8ad5e9fa6b7249d672bebdc5ce39e6c0c376dceabfd3bfcbe08358a911769967` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00001-202611142000/teacher_todo.jsonl` | private text data | 1 | 463.4 KB | 825 lines | `096ba6579efaf25bd1a5195406ab59f865fe346b67e18e8634d49117af383d51` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00003-202611162000/dpo.jsonl` | private text data | 1 | 84.5 KB | 107 lines | `ce1989df73dccb7bde98c93735d4745178fae577cd1444efba0790d0c7206d83` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00003-202611162000/heldout.jsonl` | private text data | 1 | 23.0 KB | 173 lines | `172cc9fbdf17b4737b708e4b1a344fff291848ae0211c6ab62c61ccaf95d8ca8` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00003-202611162000/kto.jsonl` | private text data | 1 | 222.4 KB | 308 lines | `f9ce3f8041e69194cc785f56be242d599586b5c90eaaa2c2edf9d5245f962f58` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00003-202611162000/manifest.json` | private text data | 1 | 355 B | 3 keys | `0c34e56c3e8a081dd8166cadcbcdefdbcf5795dfcad3736aeb9cf7e1f7bfbb58` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00003-202611162000/sft.jsonl` | private text data | 1 | 1.2 MB | 1243 lines | `424624831a7b9d3cc93269fff5c53e8f70c8242a2c34f99456ebc13573aec257` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00003-202611162000/teacher_todo.jsonl` | private text data | 1 | 271.4 KB | 484 lines | `671a311433d35efa0b23fedba04dfa2e7a2b7a49df330c2f87160c54f271744f` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00004-202611172000/dpo.jsonl` | private text data | 1 | 97.9 KB | 124 lines | `11226ddbe3074ef0119862eeff86f926d9dfe8b15cb6ec87bc3b90649e866783` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00004-202611172000/heldout.jsonl` | private text data | 1 | 22.7 KB | 171 lines | `9d0c57951d92ab255f2a0a636e35bc8a48444a41648b3b88fc055cc4e64c46fe` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00004-202611172000/kto.jsonl` | private text data | 1 | 266.4 KB | 369 lines | `8dc1db9cf7c9feb874546fad1fcc62cb2a7bd479766305ee0bf66b020687284a` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00004-202611172000/manifest.json` | private text data | 1 | 355 B | 3 keys | `d07a4c5255853223390573986fde1cbdeb9c1c524cef3f76be28177bfa61a0d3` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00004-202611172000/sft.jsonl` | private text data | 1 | 1.7 MB | 1675 lines | `f601c2ebfe2c1a3b4d222eae920acbd4006fa9c86960526934aa4f7879e2f18b` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00004-202611172000/teacher_todo.jsonl` | private text data | 1 | 75.5 KB | 142 lines | `b3f518c9ab9232d0cce2a7d7943f739636fc7aabd560502f239e4d28c767edcf` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00005-202611182000/dpo.jsonl` | private text data | 1 | 108.9 KB | 138 lines | `fced1880e029aa4db4758760570bd530c50b99b3ac0e49a6f358db7b6fcbbd1e` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00005-202611182000/heldout.jsonl` | private text data | 1 | 22.7 KB | 171 lines | `564958ffef251c88b8781ab63eff55b2b746d66dcd4a7e2e19fffabbfcb789ee` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00005-202611182000/kto.jsonl` | private text data | 1 | 310.4 KB | 430 lines | `081febb1e5d93f7dc8636b3006a58ab9e0d41fd23bf88b445780af24cc036876` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00005-202611182000/manifest.json` | private text data | 1 | 353 B | 3 keys | `3ffd3ea1f80341068dc3544709bac88d26ab5536eff797972cd694a7946ccb03` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00005-202611182000/sft.jsonl` | private text data | 1 | 1.9 MB | 1951 lines | `396affa2570f6f295c53c8f01d6cf17f975ee9902451f902489d6490d92b6a56` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00005-202611182000/teacher_todo.jsonl` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00006-202611192000/dpo.jsonl` | private text data | 1 | 119.2 KB | 151 lines | `740fb2c8b7d44e95c3986e14768ffd2be0621fc373cbedd5f28c521477315569` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00006-202611192000/heldout.jsonl` | private text data | 1 | 22.1 KB | 166 lines | `5ab68464435f6fa18148ca72a57eefbb7d659fb22121742d14ab149d2b129122` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00006-202611192000/kto.jsonl` | private text data | 1 | 353.0 KB | 489 lines | `259ac01b5427af4dc8e6acb543f1df20ebdf75f42d0587c0cab2cff7e3d6aee6` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00006-202611192000/manifest.json` | private text data | 1 | 354 B | 3 keys | `e32d7e839bbd323f3415e38613e45978c159e5d9a18d206359967c1fc4f3b851` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00006-202611192000/sft.jsonl` | private text data | 1 | 2.1 MB | 2084 lines | `b059e1b84c46bcf8c3790ef432bb94166a2f00eaedd95e192da855200aa5fe79` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/datasets/p00006-202611192000/teacher_todo.jsonl` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/golden/golden.jsonl` | private text data | 1 | 62.6 KB | 145 lines | `8fd8a402ef97d3b1211f660754dbfd2ea60a1dcafc267490781703848253c826` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/golden/golden.lock` | private text data | 1 | 216 B |  | `eeae5968f1611a6092d8f2971490342b09d7aa1b79d1517b5b04eb0dff565cb9` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/harvest/events.jsonl` | private text data | 1 | 227.7 KB | 660 lines | `c17f5661ef4a1bffb67e29a603f0f7517875c75c321ae73223f617c3e905cb71` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/harvest/harvest_stats.json` | private text data | 1 | 127 B | 7 keys | `137f5b2c86494ed7954faa943c8ada6ea11faae48f064036f8f17824d5ba6234` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/harvest/prompts.jsonl` | private text data | 1 | 1.1 MB | 2141 lines | `77b9104674139e21a604cc81472ad1b88884c1966c409d03edfe180b5156eea9` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/labels/p00000-202611132000-labels.json` | private text data | 1 | 974 B | 2 keys | `ec94beb27d655bd6f90514952f31c60c5fd3d552ac31ce954d1c4f7e5078d9af` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/labels/p00000-202611132000/items.jsonl` | private text data | 1 | 15.5 KB | 30 lines | `0b825b836907bcfbcc19d4164cbca95005af8f425b7a6ec648ee5f3cfe27ecbe` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/labels/p00000-202611132000/key.jsonl` | private text data | 1 | 1.3 KB | 30 lines | `d7341ab02b337c420bb4065db6f43993650e34b9bc0f622862f8b3c5c7bd36df` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/labels/p00000-202611132000/labels.jsonl` | private text data | 1 | 15.9 KB | 30 lines | `9a23d0323d1688357d78a53bdb913b59b50b1527378fecbe2df564399b0b1a13` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/labels/p00000-202611132000/sheet.html` | private text data | 1 | 18.5 KB |  | `f4ef735f42279fec40d5c87658a3b7090c7d2a1443c770fdd92489623c899d7b` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/data/teacher/cache.jsonl` | private text data | 1 | 631.9 KB | 1925 lines | `b5aef30224bf29c2cf131b7f8725f60387da581100332c2e7160eb81537bed2e` | simulation copy of harvested real prompts |
| `prompt-coach/lab/sim-out/events/events-2026-11-09.jsonl` | private text data | 1 | 19.8 KB | 60 lines | `a4119b8d64bc9d0b7b56f186beb66668d55197115bd6eb61cb4fdaa46b0da23d` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-10.jsonl` | private text data | 1 | 19.8 KB | 60 lines | `0221eafba82606ea5b6883ca9f232822d5b57cd884b0c0def07baa90caaecce4` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-11.jsonl` | private text data | 1 | 19.8 KB | 60 lines | `2c314c10ac76574b64ba319c7702eb20958f14b8462a7e43cf518b28909ea96f` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-12.jsonl` | private text data | 1 | 19.9 KB | 60 lines | `b038c7dae65154353691dc22b5caeb68e472fc5f8925419aeeaccddec6b06ac3` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-13.jsonl` | private text data | 1 | 19.9 KB | 60 lines | `2f4036588b6d16b31969697e5d77ac0649636f57e946dd207eb16a6ef00fdda0` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-14.jsonl` | private text data | 1 | 19.9 KB | 60 lines | `7e73ea565484cba4f9d74d60073f244a310e80a55369f6193bd401149bc12798` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-15.jsonl` | private text data | 1 | 21.7 KB | 60 lines | `b466a8dc10af62cdf41fa898ce9bbd0458d955c45e3d57b4f6232866d87afb9f` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-16.jsonl` | private text data | 1 | 21.7 KB | 60 lines | `b92cf5966396833b1eaeb6d67d5ff58976c7d5d4a8ffe52217f731b9625cf4e4` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-17.jsonl` | private text data | 1 | 21.7 KB | 60 lines | `722df5a65e0a0db41d82da9203c478dc3ffdf6d07b7cfecc1a3d4a4230b4103a` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-18.jsonl` | private text data | 1 | 21.7 KB | 60 lines | `04105dfabf15bf76069b5e987cbebf448b4c525017bc9dee3d8aea9d07aed9f8` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/events/events-2026-11-19.jsonl` | private text data | 1 | 21.8 KB | 60 lines | `fe7e6f87f9d3326123e92cb28690c159978d6dd1ead9f450df9099395b8660d4` | simulation popup events tied to real prompt ids |
| `prompt-coach/lab/sim-out/state/champion.json` | private text data | 1 | 974 B | 7 keys | `186ce9e0fda63c7f8c0700fa2c2479269b58d98bbaad832083e1b62dd31af394` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/promote-ledger.jsonl` | private text data | 1 | 9.0 KB | 13 lines | `57e5a46145bb6d90cb15910f13491fdc0a481f336519a48a073b473530271725` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/reports/p00000-202611132000.md` | private text data | 1 | 1.6 KB |  | `5d6cc472862ac96ad348722ca781287e6d4f02a427faa4ebbb8eeb2ded2d53a4` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/reports/p00001-202611142000.md` | private text data | 1 | 1.5 KB |  | `620ad89de160f6b756c6ab5fed6643765403454cbce10cc0096060fbe79b4f5e` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/reports/p00002-202611152000.md` | private text data | 1 | 485 B |  | `d65ca9867de71fc9c9063312aabae43782479160ea083e37cbcb1b03a0f007cb` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/reports/p00003-202611162000.md` | private text data | 1 | 1.3 KB |  | `b6d6d5cd90f679c95a814aca770aeea00c81f368ddc1cbf9aaa443addfa05148` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/reports/p00004-202611172000.md` | private text data | 1 | 1.4 KB |  | `c1ae20e9024d1d2714ab2f8d86b80456e998e50b6bf430cb23832317778c9aad` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/reports/p00005-202611182000.md` | private text data | 1 | 1.3 KB |  | `c05ede6881f73a6776e9bcaf79d6ae6be303d3af98498fdb0be5ac268cf9351a` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/reports/p00006-202611192000.md` | private text data | 1 | 1.4 KB |  | `36c4b13799df58d989d0a8b1913b239d099f10045d540223686a089c6da7f1e2` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00000-202611132000/calibration.json` | private text data | 1 | 2 B |  | `44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00000-202611132000/eval_outputs.json` | private text data | 1 | 133.5 KB | 2 keys | `7538398c14e26ef10e88d032be1b75f3330c8360e4e8916fed73c6a06a5594d1` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00000-202611132000/gate-regate.json` | private text data | 1 | 1.2 KB | 3 keys | `48ed7d4aa3e410e1e895da671f5d8d90c9939264be54ba9df012ff785b014328` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00000-202611132000/gate.json` | private text data | 1 | 1.2 KB | 3 keys | `4b126c985f2f97828e1e210f55ed76832a34d351adace5e667b924c1ce5ea917` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00000-202611132000/nightly.log` | private text data | 1 | 2.2 KB | 22 lines | `a9ef863c9e8cfde2ac914682a514fed9fc6e3ab0ebbe06653891fc9784950d8b` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00000-202611132000/scorer_log.json` | private text data | 1 | 183.5 KB | 2 keys | `371133d34bb663f7c7e935839e53ba5d216cf984520d7c3a1e4b3877395566c1` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00000-202611132000/state.json` | private text data | 1 | 2.0 KB | 5 keys | `f45ba54b65c0f37bd8aabfdcd0b5b2a51436f80882f130d9a53409513b706db5` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00001-202611142000/calibration.json` | private text data | 1 | 106 B | 1 keys | `e782e118dadf0f78235fadfa90cd523c0aef278312475857134c1ebcc237af5c` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00001-202611142000/eval_outputs.json` | private text data | 1 | 134.0 KB | 2 keys | `1617164c53dae51acde617ecd2a8c7d96c6cd4a2ef5f6a14c9e198aab08283e8` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00001-202611142000/gate.json` | private text data | 1 | 1.1 KB | 3 keys | `b2f43eaeabc45e6dcc225aac8c29cf383eaa8ecb78fe6d3b1efcb4fa6459f98d` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00001-202611142000/nightly.log` | private text data | 1 | 3.5 KB | 43 lines | `b44735034221d666f1089ecac33fb862d40be2fc5c3cebc32e4cc07ff6d05969` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00001-202611142000/scorer_log.json` | private text data | 1 | 72.5 KB | 2 keys | `710874fb33f5ffd763020b764a6843c43a63d5043cab216e282e491c1bb08133` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00001-202611142000/state.json` | private text data | 1 | 2.0 KB | 6 keys | `aed732d933f5de8b6ca20c7dc23dd579b9e58f2d6d254a8f95600e0083a7614b` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00002-202611152000/nightly.log` | private text data | 1 | 2.0 KB | 33 lines | `1d1b5223937017db30b2960e30d37fa6e87f05579e7190e83862b68938433800` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00002-202611152000/state.json` | private text data | 1 | 476 B | 5 keys | `15c19ecf61b73d6383254a0765a08dd5fd6eba13ae6fc46bec57f9fdaf48a42c` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00003-202611162000/calibration.json` | private text data | 1 | 106 B | 1 keys | `e782e118dadf0f78235fadfa90cd523c0aef278312475857134c1ebcc237af5c` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00003-202611162000/eval_outputs.json` | private text data | 1 | 134.0 KB | 2 keys | `879a6627dcb485fe2b35568df68d73118a2eb5e3d9ce9ae5d1431afa24a20f53` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00003-202611162000/gate.json` | private text data | 1 | 1.1 KB | 3 keys | `40a356bc34754c71beaee859722c53d9c82453d4f63b72617551c3faeb3f033e` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00003-202611162000/nightly.log` | private text data | 1 | 2.1 KB | 23 lines | `2ba782346c3a892e0c4e91efdac4693108d035f71d366f02c32c9b88de4cb999` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00003-202611162000/scorer_log.json` | private text data | 1 | 72.5 KB | 2 keys | `710874fb33f5ffd763020b764a6843c43a63d5043cab216e282e491c1bb08133` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00003-202611162000/state.json` | private text data | 1 | 1.7 KB | 5 keys | `788c1d0e87878f94ae759043b1673c85f228c4fef54fed7326ed1e7c50ad4683` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00004-202611172000/calibration.json` | private text data | 1 | 106 B | 1 keys | `e782e118dadf0f78235fadfa90cd523c0aef278312475857134c1ebcc237af5c` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00004-202611172000/eval_outputs.json` | private text data | 1 | 134.2 KB | 2 keys | `e64a95da5d1db90fa991851e3527123345855a0c80f10eaa1f9dc11b2ace50e8` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00004-202611172000/gate.json` | private text data | 1 | 1.1 KB | 3 keys | `ecf4dfc2b8e7c3f9716f1878a9c33ec0e37c88782ab053821165ad2a6913d14d` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00004-202611172000/nightly.log` | private text data | 1 | 2.1 KB | 22 lines | `c967bb24d0604452e277dfa1a71167b8fc3268fed54d274730c1536f3477dee3` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00004-202611172000/scorer_log.json` | private text data | 1 | 265.2 KB | 2 keys | `5504974bc050b7cee2a7a45cc35cf88adcec7ac94412750c5fbf0b6ff168b26d` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00004-202611172000/state.json` | private text data | 1 | 1.7 KB | 5 keys | `ca6bfa980b8d7e31bc6b1746a513e52b569873f70685211da4c032a94d46fb79` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00005-202611182000/calibration.json` | private text data | 1 | 106 B | 1 keys | `e782e118dadf0f78235fadfa90cd523c0aef278312475857134c1ebcc237af5c` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00005-202611182000/eval_outputs.json` | private text data | 1 | 133.7 KB | 2 keys | `13675dfef08255523faa9ffbc3359b86fec723b8f63ca8d216f915ddd4091b1b` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00005-202611182000/gate.json` | private text data | 1 | 1.1 KB | 3 keys | `9a21369c005629c2b91066ef0c2ee9eebf289ef4bea627b325e50731e088530e` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00005-202611182000/nightly.log` | private text data | 1 | 2.2 KB | 23 lines | `99e8283d6b1234e7a861c6ff6d7e0430ef3958b5a639594deafaafd3891edec3` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00005-202611182000/scorer_log.json` | private text data | 1 | 72.5 KB | 2 keys | `710874fb33f5ffd763020b764a6843c43a63d5043cab216e282e491c1bb08133` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00005-202611182000/state.json` | private text data | 1 | 1.8 KB | 5 keys | `9677be05e9a329a36b490dd54811eac934d3c1c66fb4429c00559676105011d9` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00006-202611192000/calibration.json` | private text data | 1 | 106 B | 1 keys | `e782e118dadf0f78235fadfa90cd523c0aef278312475857134c1ebcc237af5c` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00006-202611192000/eval_outputs.json` | private text data | 1 | 133.2 KB | 2 keys | `cf6d694b078f80974a259f232c56184fbd7170b40b569ce734795580f2693d62` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00006-202611192000/gate.json` | private text data | 1 | 1.1 KB | 3 keys | `213e4b7878da6c1779d5d5594b400b1ba61d6da6294ab4b599bd7b42027f7015` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00006-202611192000/nightly.log` | private text data | 1 | 2.0 KB | 22 lines | `a5f12a8b5001c1c0795ccdc4a6b497d5524c6bf8f1ad2824dbcdc1991c4ec4d0` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00006-202611192000/scorer_log.json` | private text data | 1 | 72.5 KB | 2 keys | `710874fb33f5ffd763020b764a6843c43a63d5043cab216e282e491c1bb08133` | simulation run state with model outputs |
| `prompt-coach/lab/sim-out/state/runs/p00006-202611192000/state.json` | private text data | 1 | 1.6 KB | 5 keys | `01007ca1c17c56c4e212e0948def95566cce1ac11778dc38d8727ed9f606c223` | simulation run state with model outputs |
| `prompt-coach/logs/app-debug.log` | private text data | 1 | 3.1 MB | 25878 lines | `7a705506885f58c50ba2813853ed600aea893a84c38650fe590170fded78a14f` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/app-debug.log.1` | private text data | 1 | 4.9 MB |  | `5aa5d5eb8bb98b4933bedee6afc0d752c4d945c533256d4dd6d37273e868f0e0` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-20.log` | private text data | 1 | 168 B | 4 lines | `67dc17b8c4d5d98ac9032faafda08d93a9c3584d1cafaf866cc59b90cbb3d6f6` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-21.log` | private text data | 1 | 168 B | 4 lines | `d3a757fc9b97823c88a1d809ba5a307813e0cca704fc275106061cb7283e1458` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-22.log` | private text data | 1 | 168 B | 4 lines | `ee1eaebc76c5aa9f93d6b35ab1624b861965c6ef05724f1f5e8e47d9308c640f` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-23.log` | private text data | 1 | 168 B | 4 lines | `adee734234cca6adcda292566ddc0980fe6ca2adbaf30fb0617da2603713bb2e` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-24.log` | private text data | 1 | 168 B | 4 lines | `34aecf9260262829013c1a7f3d3df2d05d2d39612697ab50107910c004a374f9` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-25.log` | private text data | 1 | 168 B | 4 lines | `797b90287782b555cfb74f88c2108e944b7d9dc1c5fa14663c520e340dcff089` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-26.log` | private text data | 1 | 168 B | 4 lines | `b9cbd64c4ce6d96d3d6ad4a35d2a8a385d8c70b4eb2d4cf7b5a51e8294a23534` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-27.log` | private text data | 1 | 168 B | 4 lines | `fe637c33b073d9e2f1ae3dc8853f20a42984cc34ac6cd81625e8940238e259df` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-28.log` | private text data | 1 | 168 B | 4 lines | `fa158d863d1754c22d32265d6a52312d5329bae62baa464cc83594172baebc12` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-29.log` | private text data | 1 | 168 B | 4 lines | `69e9fa4aa671cddd7ed66ca425073b5a352ab7fee6c308a78b70d55030f02ee6` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-11-30.log` | private text data | 1 | 168 B | 4 lines | `da6a96ea03d25148885f942ea44e3239c0252a3ab6742e82ab6c36e371125d97` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-01.log` | private text data | 1 | 168 B | 4 lines | `ab06b4523dd194c0783bffd7634fa31490516e0187c669541b961b17ef023f96` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-02.log` | private text data | 1 | 168 B | 4 lines | `b8c9797f8335ec0c49acd6ed11e168d30fb88212108de6dc9ef5e68ef8e16e1d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-03.log` | private text data | 1 | 116 B | 4 lines | `a3fb08f1be35010ebb575bff1cc28b57b81d8dae3b12a74b7730386c1d7cce83` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-04.log` | private text data | 1 | 168 B | 4 lines | `77e2938eaee1532d60d6f95d78692f30222c512e93f24de68efa5826cc756cfe` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-05.log` | private text data | 1 | 168 B | 4 lines | `c0929ebedcb3bfe8eb11ab44052210b5753d40b3442fc3dadf2c6952af96aeb8` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-06.log` | private text data | 1 | 168 B | 4 lines | `e83dfa659e448116ce1f1c33b03dc6eae37c20760073ea651ee5c9f844b8f41e` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-07.log` | private text data | 1 | 116 B | 4 lines | `dff7e6553dfea70e869ebe15d52020cd4ba6bdd9fb703bff038c535fa2279c6f` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-08.log` | private text data | 1 | 116 B | 4 lines | `959926d273c472806a1dc0e901352dd9c4f94e56597d4f9867dd679458f3df04` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-09.log` | private text data | 1 | 168 B | 4 lines | `35e9389ff08d949e9c75b7613d73cdcd1007d05565acd49ff1c950ddefa001bc` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-10.log` | private text data | 1 | 142 B | 4 lines | `da745a0925eb4a7564ac5288e037d604a1ff56fd00cd9c1dfafe15aa8f27eaee` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-11.log` | private text data | 1 | 168 B | 4 lines | `7cb2813acfc514ab6ba00bffd24069e3175434aff3c1f9c457821766a7d331b9` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-12.log` | private text data | 1 | 168 B | 4 lines | `fcdc3ace0407199a4edb8c490f546cc897e8725fa1130d95c949005bdbbe7150` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-13.log` | private text data | 1 | 116 B | 4 lines | `66a3b48544f551c10ff4379e0d82c876c7da5e01efcf83ddb7afce24d5eee76c` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-14.log` | private text data | 1 | 142 B | 4 lines | `fc2754a1447d4632a74389a4ce1d6dda093a693537f1ca0d3d962a3578a4912a` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-15.log` | private text data | 1 | 168 B | 4 lines | `030a0e6002254c36be2a40d55b8737b555c15b44d0bd4fbb2f745b4972a0049c` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-16.log` | private text data | 1 | 168 B | 4 lines | `a4485d653f1534130fbba873ac470c999d91b853db67b22cf0a4b6cb0fccf003` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-17.log` | private text data | 1 | 168 B | 4 lines | `19779d2214b11b5f05128f523f5936d6da350798c0f8e1012d4f7cbff793445c` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-18.log` | private text data | 1 | 168 B | 4 lines | `382a6f0fdcfe1d01bef4a50b635d8e04ff051324cdf2dfe2387f89e006edae77` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-19.log` | private text data | 1 | 168 B | 4 lines | `df817c25f6ec594311883168d0b90802bc2f0e866612240ef5db8b4ba08b4bfe` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-20.log` | private text data | 1 | 168 B | 4 lines | `c795df1c1265b59fdd39775da4d35d424f44a0d24a0637ea3d1bc9515406b0df` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-21.log` | private text data | 1 | 168 B | 4 lines | `e0469a689203a4a59f19e3cbba3c66c97a8747fbecdca18d2981354a34197a3a` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-22.log` | private text data | 1 | 168 B | 4 lines | `3a6a6d111a829f061716dddea720e25d08d0f5709da14798d694ba8159ef03d9` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-23.log` | private text data | 1 | 168 B | 4 lines | `ee8fa84003b3a50225436fabc931dc56ba73e4252874ac6e99d0ecd127a8441d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-pull-2026-12-24.log` | private text data | 1 | 116 B | 4 lines | `4dd591aa8c0c0b800f0bddd8b0c888d86d9d8cf750b67d416d161b35a13b79ae` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-b6-rehearsal.log` | private text data | 1 | 2.1 KB | 105 lines | `500fda182109ffb485861e2ca0e262c5e750a104849b9376728eb8f759af214b` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-20.log` | private text data | 1 | 1.4 KB | 22 lines | `9aa5d3356ba2f36def4452c94fc63f237944bff853caaa1a7581b06406bea20a` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-21.log` | private text data | 1 | 814 B | 12 lines | `69a1a3daa40ca7da93cab6a3995b95f1c2822219bb9bc92f2c4f604d9670cad5` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-22.log` | private text data | 1 | 814 B | 12 lines | `9605cb4ec6e128103463133d669a303f697fe2cefa6528e683eb3777b1ff6322` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-23.log` | private text data | 1 | 813 B | 12 lines | `ae0ec95f08ed37f8940111a04c2f5ca40e92bd08a293bd95056fe763235c93b0` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-24.log` | private text data | 1 | 813 B | 12 lines | `f768b8e6aa66236f1c0a11356b67c53ad7598f0ae04fb15d4f29dbf80fdb152d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-25.log` | private text data | 1 | 813 B | 12 lines | `f335697476b37a1e69daa2f9ef02eb96762cbdda16c44a915d67fd5cae0a5ad8` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-26.log` | private text data | 1 | 68 B | 2 lines | `0d621d6724c67442d48badf567a19c5f60cb132f071e2d65a8fc02d4487cde88` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-27.log` | private text data | 1 | 814 B | 12 lines | `036df1f56b702f35e3a59687136e131b63b1a4f8320b799a2af23d5bb6d194d1` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-28.log` | private text data | 1 | 814 B | 12 lines | `bbcbb14c393bc0a380be4be3082aac802ff343f41f99bda9f0460eecfdb0a268` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-29.log` | private text data | 1 | 814 B | 12 lines | `6dbd1289051d7b3c8e69ad74b4d03bb090ffe983950e8ed53b47c51d6f482f8f` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-11-30.log` | private text data | 1 | 814 B | 12 lines | `159f839455bc464a31132dac802e8818bca080764046221d31cbb40949971610` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-02.log` | private text data | 1 | 814 B | 12 lines | `9b092de480dcb04cd539cbfccc75ec42d53a1299f466016b42147befaa29e499` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-03.log` | private text data | 1 | 68 B | 2 lines | `72850c6126a58f8e88c60e4890ca8a2fb0a5a8af3abb00fe0323f5863a476070` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-04.log` | private text data | 1 | 814 B | 12 lines | `5e061019d7088bb30aaa02ed196bd96bd388d452e467985d8a662a14d2817e95` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-05.log` | private text data | 1 | 814 B | 12 lines | `eee2aba1265af487118655f0a2cc94b66ca72d5c11fb1c963de7878df7f6f91b` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-06.log` | private text data | 1 | 814 B | 12 lines | `f601fca2c183eb90c5aede01e0ec6f5dec54cca8b2d3744de4e3dd35fc737ca2` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-07.log` | private text data | 1 | 68 B | 2 lines | `0c6449c035001119186893750f75f2c340b129f6013fab5e712c7c6f838920e7` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-08.log` | private text data | 1 | 68 B | 2 lines | `c4fc14402e75d88ed171044e617019927828b0735b5d30776fb27fe91e2d355c` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-09.log` | private text data | 1 | 68 B | 2 lines | `54a22f8230123e1d7d4d9f6097acea310d83ab1349737aeea6233156c356f79a` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-10.log` | private text data | 1 | 68 B | 2 lines | `d5d5198863048d787e53809d97b5031004aa20d5e6c48985fd7a4f443dbb5952` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-11.log` | private text data | 1 | 814 B | 12 lines | `5fc19a97c29bcb9c70e5267b607ab3f68ca1fe8cf95113dc8dcb0fad334aaea5` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-12.log` | private text data | 1 | 814 B | 12 lines | `937790a64bf38a708554469d542f136db23bbeca8589323e3a22d293b5bc3ac5` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-13.log` | private text data | 1 | 68 B | 2 lines | `ba8ac0fbd217a57af3b46bf701da05a1095e37b99d57bbdcf7a1ee6a45db50d1` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-14.log` | private text data | 1 | 68 B | 2 lines | `862f91eebf8a37b023b0527c63c879ad2f7d30807b72eb70b3bc15c05555da83` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-15.log` | private text data | 1 | 814 B | 12 lines | `263c97b5f8e0a0dd6c3a3b93d8a3013ffb9f1010c67080e334078ea047c11acc` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-16.log` | private text data | 1 | 814 B | 12 lines | `2ecfd414540a7ca38fb3481aab7d83ed2144b42c7bbce8af9ad6c4b0d16fc9ec` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-17.log` | private text data | 1 | 814 B | 12 lines | `628d878a91dde60e7a80ece525685a70f05cd10fb7af7c920b5a4986d5fcefb2` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-18.log` | private text data | 1 | 814 B | 12 lines | `24f0eedd29e63ce7f0c5438150938dcea4b8f3d7f94c68cf1217294d3a10ffcd` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-19.log` | private text data | 1 | 814 B | 12 lines | `aeda8a974596f5c2a8d8feeb17f6d730a7c01e504109225c23ce050e002fc8e9` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-20.log` | private text data | 1 | 814 B | 12 lines | `446898aca562fd1d3570c45904b7690e7d2ad5a0bc0e4c8d32d3490e107e60d3` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-21.log` | private text data | 1 | 814 B | 12 lines | `1b2b2e1fbf81ff7a6ead642a902a91f206210340077c31e598dc49b57c609f1a` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-22.log` | private text data | 1 | 814 B | 12 lines | `3e803efd2862d91e8f82f67b19f4a88f97a75987cda0fab3f85cb1fc18a7ed73` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-23.log` | private text data | 1 | 814 B | 12 lines | `44b1d7715613ad35df66be00a756f8c466700aa6109b1d90e729577d56a7cbaa` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-pull-2026-12-24.log` | private text data | 1 | 68 B | 2 lines | `41ae8f4c5660f90f35be9f19c192a6348b0b2c38d7aaf802b769781cf29a9dfe` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/asr-swap.log` | private text data | 1 | 65 B | 1 lines | `d41390a39b0a5ef3e0cc8c2f2368d631b49e7f9c41a85decbc1615fa0a8b5e39` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/coach-watchdog.log` | private text data | 1 | 253 B | 5 lines | `e0a264feb285d59aa5fef3a9ab1f4ae22d912afac724a46521caa895b8d6bcd1` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/launchd-app.log` | private text data | 1 | 3.5 MB | 19420 lines | `7cb44c2295f7a26a53cae7a27e914cc88979993399818025697dcc5a4c53458d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/launchd-asrb6.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/launchd-asrpull.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/launchd-harvest.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/launchd-report.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/launchd-tgsummary.log` | private text data | 1 | 630 B | 37 lines | `5c2b623cf620d3398eab7b25f7fc1ba281c33daf64cbc3e5b73a3fa157d78957` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-20.log` | private text data | 1 | 589 B | 6 lines | `6d9f6515d13e7dfe1e2ee24eda0d369dc81c9494767ff3f33b1cd9d18ba929f7` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-21.log` | private text data | 1 | 600 B | 7 lines | `0f17859bef0f84149312954749f868e49716d17c253e800fab3ecd9f3c57d37b` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-22.log` | private text data | 1 | 627 B | 7 lines | `203ca545ca85cda611b3063c55df50d551894a270382782b3e16de5fc6271ca4` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-23.log` | private text data | 1 | 626 B | 7 lines | `3debc91141c016303b160bf61623b3f718066f8a4eecef2e6985abeba345e60d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-24.log` | private text data | 1 | 626 B | 7 lines | `e9c0b9cb897df2745ea41642d3c8055e3f7d5e77ad3c0b5f2b4d953c18bdda72` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-25.log` | private text data | 1 | 1.5 KB | 16 lines | `e294b9c5fca47a406aa16224e3eaa6ee2b037ea8287ed171c33f8843dc7b97d5` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-26.log` | private text data | 1 | 1.5 KB | 16 lines | `56ece36316ad91b19fa4872efab07c28937120f9b01933a3cac7160e33b39607` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-27.log` | private text data | 1 | 1.5 KB | 16 lines | `11ed73a404d6dc0a7dba3cc6f92d31b1273013b7494d161bd40b425480d4fa70` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-28.log` | private text data | 1 | 1.5 KB | 16 lines | `9e8c459b0ad280cf526cdd05e359310219b15109c596650b455b7020ec220f09` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-29.log` | private text data | 1 | 1.5 KB | 16 lines | `b77025849400200bf23359abe9d137ae966986ea5516ed4529e13ec0af5913fc` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-11-30.log` | private text data | 1 | 1.5 KB | 16 lines | `ce21493110b068a19571a91818790450115f00b38614347354f37a0fff8f0f4a` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-01.log` | private text data | 1 | 1.5 KB | 16 lines | `11d2bdc4c71e7c5a9319c885391fa033c691f1da405ae46487be53ba96c380ab` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-02.log` | private text data | 1 | 1.5 KB | 16 lines | `a7c2cb32b36bae71e4c2b1a92a03adc15c82c5d8de0f7b0c309e71f092bfac30` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-03.log` | private text data | 1 | 1.5 KB | 16 lines | `d124dd630c2a558f708414b08b73daac3ea9d7a16d3c8c608cc82bf6cf83be04` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-04.log` | private text data | 1 | 1.6 KB | 17 lines | `4909e65d892a161e4cf9f664aab5742a30a4df41ea81ff16a20532358dc6c330` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-05.log` | private text data | 1 | 1.6 KB | 18 lines | `065cb9c05994f9508a05ba40ebc51e8a9e8534d162101a7a1e3afeb7772a7236` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-06.log` | private text data | 1 | 1.5 KB | 16 lines | `1900f68e46efa13412ca793d2fbc02f41f834d0dc5313e3e04056f3c9953928d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-07.log` | private text data | 1 | 1.5 KB | 16 lines | `0158d85d39f66f311d8c2fd366ed80784d7c9ec22ef112822da55faeb984c769` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-08.log` | private text data | 1 | 1.5 KB | 16 lines | `a141512327fd17f8f4bc5905c1f191fc564e89176e99f1c2a927b869242864d3` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-09.log` | private text data | 1 | 1.5 KB | 16 lines | `f3188420da28fdb0487cc2379c22479858eba9e277ed7dca2019710470a22af8` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-10.log` | private text data | 1 | 1.5 KB | 16 lines | `d24297403fc135b8beaa0cf8355f0a10da4d31c74098d608443eb6aed1318265` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-11.log` | private text data | 1 | 1.6 KB | 17 lines | `16ab67e7367fe39fcb43ae2a3fdb8e53eadcbb584ef1277af517ada605eaacd3` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-12.log` | private text data | 1 | 1.5 KB | 16 lines | `466720678e6a58accb075e60f11b68fead8aa253426d6230c109ae1abaaaffa7` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-13.log` | private text data | 1 | 1.6 KB | 17 lines | `201c2fab5062d63629b912dcd3a3a4b25f46ef6ddab5b69e4db7532ac5aec78e` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-14.log` | private text data | 1 | 1.5 KB | 16 lines | `b082c9187b475744fa20f1970d803b4ecae1d931f1c6016e7013ea709f79e2ce` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-15.log` | private text data | 1 | 1.5 KB | 16 lines | `fa1c198f7541c1ff575d46efeccacab39493c67dc675e5a7b3269f7b13c2cb6d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-16.log` | private text data | 1 | 1.5 KB | 16 lines | `c442f5a0c453446264e580e71bc1857c64d25621be3e94821640e3331ee7ead8` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-17.log` | private text data | 1 | 1.5 KB | 16 lines | `34653e5ed1923a6963dfc43edfeab88abc67b3f532941cafa859396ce05eb7d6` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-18.log` | private text data | 1 | 1.5 KB | 16 lines | `5b4cb059c794db922579586d5e30af20af9c8839de655b4cf5b96c64ddc666e1` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-19.log` | private text data | 1 | 1.5 KB | 16 lines | `d82e73aa5554559f5685d165c6335cf579007736e173da75c448392df4ddd428` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-20.log` | private text data | 1 | 1.5 KB | 16 lines | `34d381b976249ca65a339bc395021ddf7e676a9c6418b2ff0280c17fa99f7d89` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-21.log` | private text data | 1 | 1.5 KB | 16 lines | `318549e1249488af6a09db71dd1b58f4ae8599a76065fac4a64db48f3c1c3e2d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-22.log` | private text data | 1 | 1.5 KB | 16 lines | `e7a6688680db09867b403410fd4e8453f1f2c875cdaacce767795649817da768` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-23.log` | private text data | 1 | 1.5 KB | 16 lines | `83da507493bb2ce43afc44c655485cef2455ac555af338ae2082ee10165c2dad` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-daily-2026-12-24.log` | private text data | 1 | 1.6 KB | 17 lines | `8e65078ea4dddb3c868ccd1f3656af808fbf1b9476fa3323a5f1520d28e7b9fc` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-20.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-21.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-22.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-23.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-24.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-25.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-26.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-27.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-28.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-29.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-11-30.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-01.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-03.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-04.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-05.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-06.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-07.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-08.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-09.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-10.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-11.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-12.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-13.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-14.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-15.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-16.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-17.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-18.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-19.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-20.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-21.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-22.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-23.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/mac-report-2026-12-24.log` | private text data | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/pc-alert.log` | private text data | 1 | 904.4 KB | 10400 lines | `650eed909d83ad6fcd93d15ae3bfb2380ed34f3d04cce074e1fcab995049d484` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/skipped-nights.log` | private text data | 1 | 1.3 KB | 13 lines | `8aa00524177e998ce7fa145eb9b9f4897a748439ce58b20fa24c6741ca59ef33` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/spec-metrics.jsonl` | private text data | 1 | 847.6 KB | 6294 lines | `6eb12d458d739e9f3790ad13208809678e1179764c2d01a62ffd25c05443ed55` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-20.log` | private text data | 1 | 48 B | 1 lines | `f299dbb37bf8e1531255723ebe58b59d716cfdb26a15238108f30749cde66e6d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-21.log` | private text data | 1 | 96 B | 2 lines | `373bb5cd701bc72490fad3d9fbdd3f38185ea84396b57af1ccb47a8378befaec` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-22.log` | private text data | 1 | 48 B | 1 lines | `14f3f8e3945b1c642fa7e81ca336a877fdfbc0d4a8b158fdb9e2bbf31627055e` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-23.log` | private text data | 1 | 48 B | 1 lines | `d807840740236770c970eb28a556ac01e3ef096b973251c9765eaeeb86b0cb6e` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-24.log` | private text data | 1 | 48 B | 1 lines | `36554988e077f5b378df9f222657e7e58532d34990fdca097f30c5565e6dad4e` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-25.log` | private text data | 1 | 48 B | 1 lines | `127aae0ea4ca7340cb688c3d6159ddff63749ac6eef91417482ac5cb607e2c49` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-26.log` | private text data | 1 | 48 B | 1 lines | `3e14dffcf32f03ece380ece162f55f7350dd6c57f0e8ed0e0d5afb06d05c44bc` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-27.log` | private text data | 1 | 48 B | 1 lines | `fbf4c864ff624fdb9141579abe48842821508b6d15cc3856068955e9e13e659f` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-28.log` | private text data | 1 | 48 B | 1 lines | `ea20ff2f4a34759bd35584ae03059d9460e33ae78a6acbeb88e41f3b748ad6e2` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-29.log` | private text data | 1 | 48 B | 1 lines | `1862305dbd77bddc998b22e92f17eb81187a6964e73b624cc16887c68f60b2f3` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-11-30.log` | private text data | 1 | 48 B | 1 lines | `df364aea55339ec5d832cd5fa4d08cb9dca8b6e9668357cdb183ec727de24d7e` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-01.log` | private text data | 1 | 48 B | 1 lines | `0d5e18a342be1ffa0bf3f44cf62a81572c702791cdc9c9d4205e1d8cc1365d0d` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-03.log` | private text data | 1 | 48 B | 1 lines | `53137ead79b1663792e25384103d3c19d957f15deae486821c3ada0ee0a1af1f` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-04.log` | private text data | 1 | 48 B | 1 lines | `50e78458e04e08997eaf316a24d00ee54f64c9f445716ec3310ddc8ea61a90f0` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-05.log` | private text data | 1 | 48 B | 1 lines | `32937247ba0ac0ab547ca44148cdae7f7241bcfa3dd5b0c6b1dae11a4cad34da` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-06.log` | private text data | 1 | 48 B | 1 lines | `cf4a7c41968c3f0480d3cabce00a3b3cf545ed918c3ccfbdacaac17ccf2dddb1` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-07.log` | private text data | 1 | 48 B | 1 lines | `a2ac4e03cbb61b44aea545726c9c3a790d26e8f258d1d55fd7dc97e683c722f3` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-08.log` | private text data | 1 | 48 B | 1 lines | `9023de895ed63978da9b77e2adcfea40cc97001e587a6266584b1c4f6920e352` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-09.log` | private text data | 1 | 48 B | 1 lines | `2078fa7ae6524394a963b6a3d959b3a130975dd23b3e6e2479ceb2a21570effe` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-10.log` | private text data | 1 | 48 B | 1 lines | `2c645ad4f62e656595748c07865eac0b41f04cdf42680e91ccd53779813db7ec` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-11.log` | private text data | 1 | 48 B | 1 lines | `94a8cfe6c57b74e410135d8faed1d36d16ddf04ffb7d907e861dc34a7d1b9a8c` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-12.log` | private text data | 1 | 48 B | 1 lines | `8fdb0e753c2c893f7b7914be0ded25e464802684d6b2d36013b89c4cd909167b` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-13.log` | private text data | 1 | 55 B | 1 lines | `81b5f021c1171120db723fdf934fe9b15a44acedf6ab2f1883daa4e38d446418` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-14.log` | private text data | 1 | 48 B | 1 lines | `654c814fda97f767337e7b97bbe6bb1d4d6a5775c5e8d6c100cac9aa80f5d48a` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-15.log` | private text data | 1 | 48 B | 1 lines | `33b32abe20335f57b05a4359a6555af1556771a992e676268093efbfe87063c3` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-16.log` | private text data | 1 | 48 B | 1 lines | `6bfc97680c12204c2e9c00fbe1730c21760ccc93991326f485e64b9722e92774` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-17.log` | private text data | 1 | 48 B | 1 lines | `baf3bb40f2a38e178ab2c8491a4267036feaebf9f9b049dd0a868316166629e9` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-18.log` | private text data | 1 | 48 B | 1 lines | `73a5727723d85b963baaf98612f1b967fb45a605d39507462ba3c93275254d59` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-19.log` | private text data | 1 | 48 B | 1 lines | `1b40c9de47feb15924d539b26cff43c5fb33684f67998bd17665be964a5553d3` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-20.log` | private text data | 1 | 48 B | 1 lines | `3a9ecee48244029452cdc2e3bad7d650033e19a0a321a78994e03dc3cdf81379` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-21.log` | private text data | 1 | 48 B | 1 lines | `cf8630a1c3a65516499495ca8e2946cb9e9cfb445b0cdcb05ccef87957b7f450` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-22.log` | private text data | 1 | 48 B | 1 lines | `f8de371da0ef8c169248bd44efeb73263b35df829f0f1c2379c65a2892c80380` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-23.log` | private text data | 1 | 48 B | 1 lines | `0dea614ea061a354c3c0faaaf8f73cfd5c5b3f364d49e4d2ad3379929f9686c3` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-24.log` | private text data | 1 | 48 B | 1 lines | `5e8bdc4aad1d6c5c28855d493bb1c2b125e80a3f864b3138ba646de93f1b2e59` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-25.log` | private text data | 1 | 48 B | 1 lines | `94ae2bc7a37de4a4c376678db7d11945fd6a5406805fadee9d1381b2a7372845` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-26.log` | private text data | 1 | 48 B | 1 lines | `12a98e42db3b0354c0e1fea994d14ca719ffcb3e5fce9e11792b43cca97b2a70` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/logs/tg-summary-2026-12-27.log` | private text data | 1 | 48 B | 1 lines | `3a60b6fe7351cdcfb6917645209374ef173d968bd3347ef961a9b7befbefb564` | runtime logs of the app and jobs (hold app names, field lengths, run lines) |
| `prompt-coach/ops/results-small/parity-p00000-202611192000-q06/base.json` | private text data | 1 | 2.7 KB | 2 keys | `d2935703a1363955537a1c61ff3f8e97d3cbc3ca5516d5a2e3e10bfbb0b9c4b4` | base/LoRA/merged outputs on golden prompts (real typed prompts) |
| `prompt-coach/ops/results-small/parity-p00000-202611192000-q06/lora.json` | private text data | 1 | 2.8 KB | 2 keys | `37c382bbfe4e5aae2a419160fe0c9311abfdeaa96b4b33d631f4dd0ae0d2fbce` | base/LoRA/merged outputs on golden prompts (real typed prompts) |
| `prompt-coach/ops/results-small/parity-p00000-202611192000-q06/merged.json` | private text data | 1 | 2.8 KB | 2 keys | `7bf4fd7b68267be4308e8f3870f8f5a74bbea43b725c9761bef9f3809b293d4d` | base/LoRA/merged outputs on golden prompts (real typed prompts) |
| `prompt-coach/ops/results-small/parity-p00000-202611192000-q06/parity.json` | private text data | 1 | 380 B | 7 keys | `c19ad18b760ac43fc04ceda19fba1d1f78670f7354ab7b8d1c47cfd966f833c8` | base/LoRA/merged outputs on golden prompts (real typed prompts) |
| `prompt-coach/ops/results/parity-p00000-202611192000/base.json` | private text data | 1 | 2.7 KB | 2 keys | `1f0f0398c7ede629bd180ceace506f1ea86c110528b830ec06886291be1a447d` | base/LoRA/merged outputs on golden prompts (real typed prompts) |
| `prompt-coach/ops/results/parity-p00000-202611192000/lora.json` | private text data | 1 | 2.8 KB | 2 keys | `b23dc708085ca158a8e8a71475db350b801e106428803360daf6d0487a88f68e` | base/LoRA/merged outputs on golden prompts (real typed prompts) |
| `prompt-coach/ops/results/parity-p00000-202611192000/merged.json` | private text data | 1 | 2.8 KB | 2 keys | `64ec7e545778a5a1022452ca39d618fa8ce433a3b44e2acabe24f7fa1feb8a8e` | base/LoRA/merged outputs on golden prompts (real typed prompts) |
| `prompt-coach/ops/results/parity-p00000-202611192000/parity.json` | private text data | 1 | 380 B | 7 keys | `d742fba14041646398583dd90f7844dea180ba37f43662d7b63fc79ff76bc4ad` | base/LoRA/merged outputs on golden prompts (real typed prompts) |
| `prompt-coach/serve/results/demo/rows06.json` | private text data | 1 | 4.5 KB | 12 items | `a16b45576043a2847dbd18604dc4ed386fefca10b36ee715a7a5269df36aca51` | demo rewrites, half of the rows are real typed prompts |
| `prompt-coach/serve/results/demo/rows06g.json` | private text data | 1 | 5.8 KB | 12 items | `0078e85fb4d73f2c97e930622ee129be0c81ecbe90ccab684781f1ecb67fc778` | demo rewrites, half of the rows are real typed prompts |
| `prompt-coach/serve/results/demo/rows4b.json` | private text data | 1 | 4.2 KB | 12 items | `d48b277e23ba71cf647e385860d373329f8e42c592ef318f388fe96abe64245d` | demo rewrites, half of the rows are real typed prompts |
| `prompt-coach/serve/results/demo/rows4bg.json` | private text data | 1 | 5.6 KB | 12 items | `0682f2faa284106dc17dd7d2bf5dc07912739224cabb58387d557a2599537f4c` | demo rewrites, half of the rows are real typed prompts |
| `prompt-coach/tools/try.sh.bak-20261128-ctx` | private text data | 1 | 3.4 KB |  | `1dcc524297ff42d43ac2af81211ed4493531b96e29de7bc1a4a23856351b120f` | dated undo copy of a file that is included |
| `voice/voice-improve-stage/asr/seg_whisper.py` | duplicate or undo copy | 1 | 1.5 KB |  | `4c8d86524c2ce8a787df8cffc4037ce5903003a7dfc1aa5f8a143680889a78cc` | dup: identical to voice-improve/asr/seg_whisper.py (sha256 match), 1584 bytes |
| `voice/voice-improve-stage/asr/train_asr.py` | duplicate or undo copy | 1 | 13.3 KB |  | `1f6f664b07dc0b38a00b3c5fe664f06e4d41986d9d321fc53c7e8ec057a37408` | dup: identical to voice-improve/asr/train_asr.py (sha256 match), 13611 bytes |
| `voice/voice-improve-stage/asr/train_asr.py.bak-20261123-fix` | duplicate or undo copy | 1 | 13.2 KB |  | `89279ba26b8996ce6567a4e3a2cd5a2a5bbe0de208f42c9b9cdb84c9b10f5a2a` | dup: identical to voice-improve/asr/train_asr.py.bak-20261123-fix (sha256 match), 13564 bytes |
| `voice/voice-improve-stage/autopilot/.lock` | duplicate or undo copy | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | dup: identical to voice-improve/autopilot/.lock (sha256 match), 0 bytes |
| `voice/voice-improve-stage/autopilot/briefs.toml` | duplicate or undo copy | 1 | 8.5 KB |  | `c7f716bac97137ec556a83d7c7ea8b2758830db0814d23e5b5327d36780306da` | dup: identical to voice-improve/autopilot/briefs.toml (sha256 match), 8680 bytes |
| `voice/voice-improve-stage/autopilot/briefs.toml.bak-20261122-rev` | duplicate or undo copy | 1 | 4.1 KB |  | `9c9c32519e53f9defe8dbc91550cc18763911a51d69a23b870caec8d9c68b8cd` | dup: identical to voice-improve/autopilot/briefs.toml.bak-20261122-rev (sha256 match), 4170 bytes |
| `voice/voice-improve-stage/autopilot/briefs.toml.bak-20261123-order` | duplicate or undo copy | 1 | 4.1 KB |  | `cbfd8a16f0a5b6aec016a4e7f5dcd107092d5cc28b9800a371f5e7f722d81d09` | dup: identical to voice-improve/autopilot/briefs.toml.bak-20261123-order (sha256 match), 4201 bytes |
| `voice/voice-improve-stage/autopilot/checks/merged_dry.sh` | duplicate or undo copy | 1 | 623 B |  | `08848c5a9b039ac8a87289af12684a84758b474759b54cb43a29ba4402278ffa` | dup: identical to voice-improve/autopilot/checks/merged_dry.sh (sha256 match), 623 bytes |
| `voice/voice-improve-stage/autopilot/com.owner.vi-autopilot-gonogo.plist` | duplicate or undo copy | 1 | 1.2 KB |  | `84fba337c3e598777043f07d6b6bac21caf00236af346d01a11fa1fa32c5477e` | dup: identical to voice-improve/autopilot/com.owner.vi-autopilot-gonogo.plist (sha256 match), 1222 bytes |
| `voice/voice-improve-stage/autopilot/com.owner.vi-autopilot-report.plist` | duplicate or undo copy | 1 | 1.2 KB |  | `53ec069783b20b4ec0d94168431d5a409e4bc566ec1824c45f0b39923e35ef7c` | dup: identical to voice-improve/autopilot/com.owner.vi-autopilot-report.plist (sha256 match), 1194 bytes |
| `voice/voice-improve-stage/autopilot/com.owner.vi-autopilot.plist` | duplicate or undo copy | 1 | 1.4 KB |  | `47924f8a195a54d117919a99cb71ac0ac563c192e6b055a98308af43fdc8c166` | dup: identical to voice-improve/autopilot/com.owner.vi-autopilot.plist (sha256 match), 1440 bytes |
| `voice/voice-improve-stage/autopilot/morning_report.py.bak-20261122-rev` | duplicate or undo copy | 1 | 3.4 KB |  | `9b5406a5583cdb1d71add9089bae2bda8d2a1b60c9208afafb7b9b05a8e0f526` | dup: identical to voice-improve/autopilot/morning_report.py.bak-20261122-rev (sha256 match), 3517 bytes |
| `voice/voice-improve-stage/autopilot/morning_report.py.bak-20261123-order` | duplicate or undo copy | 1 | 3.6 KB |  | `9ceac027f85b4e3ff5c9c6b9a6abac631f16ce1e71707097fc0111a64b7944e3` | dup: identical to voice-improve/autopilot/morning_report.py.bak-20261123-order (sha256 match), 3727 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/V3b-1-1/checks.json` | duplicate or undo copy | 1 | 404 B | 4 keys | `acae5018106fb2c0ecbf8e42ea77d952786e831772f38ee6a053075b323aee6d` | dup: identical to voice-improve/autopilot/runs/2026-11-23/V3b-1-1/checks.json (sha256 match), 404 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/V3b-1-1/worker.err` | duplicate or undo copy | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | dup: identical to voice-improve/autopilot/runs/2026-11-23/V3b-1-1/worker.err (sha256 match), 0 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/V3b-1-1/worker.json` | duplicate or undo copy | 1 | 728.4 KB | 288 items | `6033a061e3ab948b294d6f48a948c352bfe362a89bbc45bb1711c2fa663a3650` | dup: identical to voice-improve/autopilot/runs/2026-11-23/V3b-1-1/worker.json (sha256 match), 745869 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/V6-1-1/checks.json` | duplicate or undo copy | 1 | 477 B | 4 keys | `aa99dcef1a2c136dd35bcc7274f40da72ed97773ba41c197b7d6cd8a8bba8fca` | dup: identical to voice-improve/autopilot/runs/2026-11-23/V6-1-1/checks.json (sha256 match), 477 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/V6-1-1/worker.err` | duplicate or undo copy | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | dup: identical to voice-improve/autopilot/runs/2026-11-23/V6-1-1/worker.err (sha256 match), 0 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/V6-1-1/worker.json` | duplicate or undo copy | 1 | 635.7 KB | 182 items | `cde4ae343a940ddd79f5c689033374509dae5dd4dae55a957fca284ae5349676` | dup: identical to voice-improve/autopilot/runs/2026-11-23/V6-1-1/worker.json (sha256 match), 650945 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/V6-2-1/checks.json` | duplicate or undo copy | 1 | 469 B | 4 keys | `d02cc5c9c599e8680e4a1ef848c45bb62804f9e038321a4a2fefcc776040f45b` | dup: identical to voice-improve/autopilot/runs/2026-11-23/V6-2-1/checks.json (sha256 match), 469 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/V6-2-1/worker.err` | duplicate or undo copy | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | dup: identical to voice-improve/autopilot/runs/2026-11-23/V6-2-1/worker.err (sha256 match), 0 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/V6-2-1/worker.json` | duplicate or undo copy | 1 | 497.1 KB | 175 items | `400a5e2b2dbd121f9b986691951cf88511c099b88bc3620e503f08a04dc369ae` | dup: identical to voice-improve/autopilot/runs/2026-11-23/V6-2-1/worker.json (sha256 match), 509008 bytes |
| `voice/voice-improve-stage/autopilot/runs/2026-11-23/autopilot.log` | duplicate or undo copy | 1 | 7.1 KB | 44 lines | `d738ab3e640ff735f9ec9f9b54b4580345ebaf5d3cdcbabe042ca074449b29b1` | dup: identical to voice-improve/autopilot/runs/2026-11-23/autopilot.log (sha256 match), 7270 bytes |
| `voice/voice-improve-stage/autopilot/tests/test_autopilot.py` | duplicate or undo copy | 1 | 17.6 KB |  | `704e6e4a786af627299d9f5a01957bf74f76cff7c5f142448773049bdf57b3f1` | dup: identical to voice-improve/autopilot/tests/test_autopilot.py (sha256 match), 18000 bytes |
| `voice/voice-improve-stage/autopilot/tests/test_autopilot.py.bak-20261122-rev` | duplicate or undo copy | 1 | 11.5 KB |  | `36f1ee03fdc4c1f96a845271444afd11a5a3355c8789b78161e959ccd26c4fba` | dup: identical to voice-improve/autopilot/tests/test_autopilot.py.bak-20261122-rev (sha256 match), 11789 bytes |
| `voice/voice-improve-stage/autopilot/tests/test_autopilot.py.bak-20261123-n2` | duplicate or undo copy | 1 | 16.4 KB |  | `4a66e7b2c2a32663f15b68f032b7139eea453b1e6523291d272d66d6beed9729` | dup: identical to voice-improve/autopilot/tests/test_autopilot.py.bak-20261123-n2 (sha256 match), 16809 bytes |
| `voice/voice-improve-stage/autopilot/vi_autopilot.py` | duplicate or undo copy | 1 | 29.5 KB |  | `d095c463e375f7dd93183cfbf7207c01f31bc097043b83b309cdfd5890fd5450` | dup: identical to voice-improve/autopilot/vi_autopilot.py (sha256 match), 30238 bytes |
| `voice/voice-improve-stage/autopilot/vi_autopilot.py.bak-20261122-rev` | duplicate or undo copy | 1 | 22.7 KB |  | `ea2a231477623c568326c21177723f067610f032ae8ed5ffbf7c05f16160b915` | dup: identical to voice-improve/autopilot/vi_autopilot.py.bak-20261122-rev (sha256 match), 23216 bytes |
| `voice/voice-improve-stage/autopilot/vi_autopilot.py.bak-20261123-n2` | duplicate or undo copy | 1 | 28.7 KB |  | `b554a7fa8b33f9f56961c69116b5792dbbbf91f0a61474e28dbf3b420058a03f` | dup: identical to voice-improve/autopilot/vi_autopilot.py.bak-20261123-n2 (sha256 match), 29383 bytes |
| `voice/voice-improve-stage/board/mini_board.py` | duplicate or undo copy | 1 | 4.7 KB |  | `5a6ad71917904caf7f053d06688c4509d627ec5620502c675f50edb3608c2162` | dup: identical to voice-improve/board/mini_board.py (sha256 match), 4861 bytes |
| `voice/voice-improve-stage/capture/after_deploy_check.sh` | duplicate or undo copy | 1 | 550 B |  | `c78b6d8d53e0f34697dab771753194eebf4468107071aa3835bc73bd6b7f866f` | dup: identical to voice-improve/capture/after_deploy_check.sh (sha256 match), 550 bytes |
| `voice/voice-improve-stage/capture/bench_v4b/tts_ab.py` | duplicate or undo copy | 1 | 1.7 KB |  | `f9c63289819e3d2350df6ed13214f8161ec06ab631968e151b1c3804e813918f` | dup: identical to voice-improve/capture/bench_v4b/tts_ab.py (sha256 match), 1742 bytes |
| `voice/voice-improve-stage/capture/bench_v4b/tts_new.py` | duplicate or undo copy | 1 | 12.7 KB |  | `9cb42648b2c47a015738d3ec7a559bcc1a7b09abb6ac70eda82bf46dd1ff3556` | dup: identical to voice-improve/capture/bench_v4b/tts_new.py (sha256 match), 12974 bytes |
| `voice/voice-improve-stage/capture/bench_v4b/tts_old.py` | duplicate or undo copy | 1 | 12.2 KB |  | `4a47079ac3d88058252776c3ac7269692e755d1806f873fe80ab01d1579cae13` | dup: identical to voice-improve/capture/bench_v4b/tts_old.py (sha256 match), 12515 bytes |
| `voice/voice-improve-stage/capture/cal_run.sh` | duplicate or undo copy | 1 | 161 B |  | `7c5d6c68891f4ed40dda39803d3b70ca8fb29e12c168651f69c1c99f4384cb3f` | dup: identical to voice-improve/capture/cal_run.sh (sha256 match), 161 bytes |
| `voice/voice-improve-stage/capture/calibrate.py` | duplicate or undo copy | 1 | 3.7 KB |  | `ccde1ac8e67d8808637487cef8e6671e5b86c44c9290b0a388543b205a08f232` | dup: identical to voice-improve/capture/calibrate.py (sha256 match), 3768 bytes |
| `voice/voice-improve-stage/capture/clean_test.sh` | duplicate or undo copy | 1 | 71 B |  | `6f24107b794d7af52a8addd4c4d57f729d7b51d61cf7d771370a19b015984c32` | dup: identical to voice-improve/capture/clean_test.sh (sha256 match), 71 bytes |
| `voice/voice-improve-stage/capture/collector.py` | duplicate or undo copy | 1 | 13.2 KB |  | `1c40ab54a8245e4853e19ab04877660f75a95494d095dcd4eca939ab7031e5b4` | dup: identical to voice-improve/capture/collector.py (sha256 match), 13544 bytes |
| `voice/voice-improve-stage/capture/collector.py.bak-20261121-review` | duplicate or undo copy | 1 | 9.4 KB |  | `39b80773ee344288560ad2bc8ed1e641d60ed8f9342e98fbdad7903ea930b4e7` | dup: identical to voice-improve/capture/collector.py.bak-20261121-review (sha256 match), 9624 bytes |
| `voice/voice-improve-stage/capture/collector.py.bak-20261122-early` | duplicate or undo copy | 1 | 10.5 KB |  | `f32c21b811d840a8cf9d401325484a8f9235844d6bd85d0b81631ff7637ced77` | dup: identical to voice-improve/capture/collector.py.bak-20261122-early (sha256 match), 10765 bytes |
| `voice/voice-improve-stage/capture/collector.py.bak-20261122-privacy` | duplicate or undo copy | 1 | 9.7 KB |  | `1449ef77c1efcc4ec8f7ad6ff7b9652b68510eb36e0befb9ce3934fd95286532` | dup: identical to voice-improve/capture/collector.py.bak-20261122-privacy (sha256 match), 9962 bytes |
| `voice/voice-improve-stage/capture/compile_chk.sh` | duplicate or undo copy | 1 | 451 B |  | `e0cd8085c7da39113d6c7fae9be28c100246bc2f09ff1afe908fd2785ea3466c` | dup: identical to voice-improve/capture/compile_chk.sh (sha256 match), 451 bytes |
| `voice/voice-improve-stage/capture/dbg.sh` | duplicate or undo copy | 1 | 782 B |  | `2bce87b90c970dc5583437acb16c526facb9c91e29de22c79549a19eabc252ba` | dup: identical to voice-improve/capture/dbg.sh (sha256 match), 782 bytes |
| `voice/voice-improve-stage/capture/deploy_v4b.sh` | duplicate or undo copy | 1 | 1.8 KB |  | `02ad8f75538c370044f3e5351bd125f3dc6b49a3fe69a11641b615f85963dd01` | dup: identical to voice-improve/capture/deploy_v4b.sh (sha256 match), 1892 bytes |
| `voice/voice-improve-stage/capture/e2e_mixed.sh` | duplicate or undo copy | 1 | 2.1 KB |  | `34301d018c1e87fec92c17c32198fc5b5c564b6a8123757306b86fef600c3359` | dup: identical to voice-improve/capture/e2e_mixed.sh (sha256 match), 2198 bytes |
| `voice/voice-improve-stage/capture/flag_pc_test.sh` | duplicate or undo copy | 1 | 156 B |  | `f19677b88634c4938dd53fc4dae6a630ef046b4c8f8333f0072db3132f22b9f7` | dup: identical to voice-improve/capture/flag_pc_test.sh (sha256 match), 156 bytes |
| `voice/voice-improve-stage/capture/join.py` | duplicate or undo copy | 1 | 5.0 KB |  | `b40ad19f99502cd9c6006d738b8088c3d2de779eb54b80791a4dd2bdcb86a61d` | dup: identical to voice-improve/capture/join.py (sha256 match), 5144 bytes |
| `voice/voice-improve-stage/capture/join_pc_test.sh` | duplicate or undo copy | 1 | 1.1 KB |  | `70807fee792a97b13c6378fde5e6a559bd1493e4d4c640f3e8482c4501fc2047` | dup: identical to voice-improve/capture/join_pc_test.sh (sha256 match), 1153 bytes |
| `voice/voice-improve-stage/capture/lineage.py` | duplicate or undo copy | 1 | 2.5 KB |  | `6afdcf3682e45a60236bd88decdcf809a07d5cfc67c01b4ecae0a2614dc203c1` | dup: identical to voice-improve/capture/lineage.py (sha256 match), 2524 bytes |
| `voice/voice-improve-stage/capture/pcwsl.sh` | duplicate or undo copy | 1 | 351 B |  | `a2044a931b7c8ef610a2483ffa0e624d4eaa873dfbe903ec79a8eb28cd181b5d` | dup: identical to voice-improve/capture/pcwsl.sh (sha256 match), 351 bytes |
| `voice/voice-improve-stage/capture/private.sh` | duplicate or undo copy | 1 | 935 B |  | `57c9b5d8fc142dd2e2257f57f008a547d42e85868f01baab3b0b1031ddb0695f` | dup: identical to voice-improve/capture/private.sh (sha256 match), 935 bytes |
| `voice/voice-improve-stage/capture/probe.sh` | duplicate or undo copy | 1 | 446 B |  | `1756a41563ec3384e047383f4d70cc234d4df6a12f5e90f734b19f52baee57dd` | dup: identical to voice-improve/capture/probe.sh (sha256 match), 446 bytes |
| `voice/voice-improve-stage/capture/probe2.sh` | duplicate or undo copy | 1 | 234 B |  | `9cb3ac92afe916153f9e5a782c5fd3127509c56007bc8f0aadae5c5bfe57ec59` | dup: identical to voice-improve/capture/probe2.sh (sha256 match), 234 bytes |
| `voice/voice-improve-stage/capture/probe3.sh` | duplicate or undo copy | 1 | 95 B |  | `b3aeacd0210f451f130a080e5c1a914886b6aafe1ed603a65174c3c2794cb795` | dup: identical to voice-improve/capture/probe3.sh (sha256 match), 95 bytes |
| `voice/voice-improve-stage/capture/probe4.sh` | duplicate or undo copy | 1 | 66 B |  | `0982d09f91f648ddf410588e4f7f602a781e676fb1a5e2689ff19c6d6fa6987d` | dup: identical to voice-improve/capture/probe4.sh (sha256 match), 66 bytes |
| `voice/voice-improve-stage/capture/purge.py` | duplicate or undo copy | 1 | 2.6 KB |  | `f9e5337fd5cbf12a3266c02a616d904e35622bbb5b7f48d6f291be99dc018d86` | dup: identical to voice-improve/capture/purge.py (sha256 match), 2678 bytes |
| `voice/voice-improve-stage/capture/push_signals.sh` | duplicate or undo copy | 1 | 666 B |  | `0506ba09da7834431649e1d3557268ae1d6d5a509557506bbf4850f0619cca01` | dup: identical to voice-improve/capture/push_signals.sh (sha256 match), 666 bytes |
| `voice/voice-improve-stage/capture/restart_collector_v4b.sh` | duplicate or undo copy | 1 | 522 B |  | `e5794f2852849e379d73b38528640c3cab85bc342254ad9405ad4c71149b7f06` | dup: identical to voice-improve/capture/restart_collector_v4b.sh (sha256 match), 522 bytes |
| `voice/voice-improve-stage/capture/run_collector.sh` | duplicate or undo copy | 1 | 509 B |  | `43e6dc78999a0eac00762c26a325b50bc8263a56fe1ef1abd6d00acf750d13b5` | dup: identical to voice-improve/capture/run_collector.sh (sha256 match), 509 bytes |
| `voice/voice-improve-stage/capture/run_purge.sh` | duplicate or undo copy | 1 | 233 B |  | `99f90744852bcd7c7fadda3659d6ff0e0cc7cf8892d1c960c9042e38bf9abb41` | dup: identical to voice-improve/capture/run_purge.sh (sha256 match), 233 bytes |
| `voice/voice-improve-stage/capture/rw_bench.py` | duplicate or undo copy | 1 | 2.2 KB |  | `e50b59da06ffe5357d073e5453a5084229a50873630e0f011e4c9727c3c7fdd0` | dup: identical to voice-improve/capture/rw_bench.py (sha256 match), 2287 bytes |
| `voice/voice-improve-stage/capture/s4u_read.sh` | duplicate or undo copy | 1 | 724 B |  | `68b4a8b2a24dce0f6a4de7744f85905249cfda7985c085ce9a3b1afb8445e3b7` | dup: identical to voice-improve/capture/s4u_read.sh (sha256 match), 724 bytes |
| `voice/voice-improve-stage/capture/s4u_task.ps1` | duplicate or undo copy | 1 | 621 B |  | `3c3979b500110ab4426bdf175410012f6e7aca81f123fabe70238c9745de9e7a` | dup: identical to voice-improve/capture/s4u_task.ps1 (sha256 match), 621 bytes |
| `voice/voice-improve-stage/capture/setup_pc.sh` | duplicate or undo copy | 1 | 405 B |  | `1ee66c8e5315df9d664d6be6db4c2204f498356283323481334f397afddb426c` | dup: identical to voice-improve/capture/setup_pc.sh (sha256 match), 405 bytes |
| `voice/voice-improve-stage/capture/size_probe.sh` | duplicate or undo copy | 1 | 895 B |  | `835520d3032a39d37015e9defa88ce694a90c666b060dd37e948bb03248f238b` | dup: identical to voice-improve/capture/size_probe.sh (sha256 match), 895 bytes |
| `voice/voice-improve-stage/capture/stage_bench_tts.sh` | duplicate or undo copy | 1 | 2.8 KB |  | `7c1f25ee7b5d7bf567ddfa7e5de50fe3ce4a2dfee7d3d19ffe7c7ef8f1b146d7` | dup: identical to voice-improve/capture/stage_bench_tts.sh (sha256 match), 2844 bytes |
| `voice/voice-improve-stage/capture/stage_tts.sh` | duplicate or undo copy | 1 | 605 B |  | `e333519a4d40c28023d17bc23abe94bdb7ff19625d3b57ff4c32ddf385d8c37a` | dup: identical to voice-improve/capture/stage_tts.sh (sha256 match), 605 bytes |
| `voice/voice-improve-stage/capture/tests/test_v4_capture.py` | duplicate or undo copy | 1 | 8.8 KB |  | `9125a6710915676ed157f597986e76f5edb47d2c6a7370ce6e482fc1593df8ea` | dup: identical to voice-improve/capture/tests/test_v4_capture.py (sha256 match), 8965 bytes |
| `voice/voice-improve-stage/capture/tests/test_v4_capture.py.bak-20261122-privacy` | duplicate or undo copy | 1 | 8.6 KB |  | `e372828ec0ca227204c4d61a68ca384a717d6d0dda13cb80aeec17bf92874e7b` | dup: identical to voice-improve/capture/tests/test_v4_capture.py.bak-20261122-privacy (sha256 match), 8774 bytes |
| `voice/voice-improve-stage/capture/tests/test_v4_live_flag.py` | duplicate or undo copy | 1 | 4.9 KB |  | `6bef7001fe0f7396610214b2b027d5a1a5ac5430962a9ccf234ab64bf78d7eea` | dup: identical to voice-improve/capture/tests/test_v4_live_flag.py (sha256 match), 4984 bytes |
| `voice/voice-improve-stage/capture/tests/test_v4_review.py` | duplicate or undo copy | 1 | 3.0 KB |  | `dfe5fcfe5cc40b0d6442a7273925579fde339b11258d61ef96be961cbe06ac45` | dup: identical to voice-improve/capture/tests/test_v4_review.py (sha256 match), 3106 bytes |
| `voice/voice-improve-stage/capture/tests/test_v4_review.py.bak-20261122-early` | duplicate or undo copy | 1 | 2.9 KB |  | `59579e0ab9c185f839e1a0bc32b893f4ee0409d9dee22a87bdc9e8748d26661f` | dup: identical to voice-improve/capture/tests/test_v4_review.py.bak-20261122-early (sha256 match), 2985 bytes |
| `voice/voice-improve-stage/capture/tests/test_v4_review.py.bak-20261122-privacy` | duplicate or undo copy | 1 | 2.8 KB |  | `7e5e5149ac6ccaca0cde8bb3f83fb437fec0cfe847c94d44528012ea4767fd80` | dup: identical to voice-improve/capture/tests/test_v4_review.py.bak-20261122-privacy (sha256 match), 2847 bytes |
| `voice/voice-improve-stage/capture/tests/test_v4b_early.py` | duplicate or undo copy | 1 | 3.7 KB |  | `24604885028bf25d2df0aa3b18ed8560d58026f9039aefcad00be0d3a254e251` | dup: identical to voice-improve/capture/tests/test_v4b_early.py (sha256 match), 3777 bytes |
| `voice/voice-improve-stage/capture/v4b_replay.sh` | duplicate or undo copy | 1 | 4.6 KB |  | `3b45c0b0722620833fe4c23c6e0d22470cc0246d72ab89e089eeb41a3f92b110` | dup: identical to voice-improve/capture/v4b_replay.sh (sha256 match), 4712 bytes |
| `voice/voice-improve-stage/capture/vi_client.py` | duplicate or undo copy | 1 | 3.8 KB |  | `dda554ab09221fcc8a182abfb6d6327b3f89d1193f390ab4a9d251a8757bd803` | dup: identical to voice-improve/capture/vi_client.py (sha256 match), 3873 bytes |
| `voice/voice-improve-stage/capture/vi_client.py.bak-20261121-review` | duplicate or undo copy | 1 | 3.0 KB |  | `0fc058ae5088e8f358afdb08a0ecfd0553e843f5106b4fb2069ec6a7d8ee6a0f` | dup: identical to voice-improve/capture/vi_client.py.bak-20261121-review (sha256 match), 3120 bytes |
| `voice/voice-improve-stage/capture/vi_crypto.py` | duplicate or undo copy | 1 | 3.0 KB |  | `ed31a173907c67bc184b1a5d9ee8f58f700bdc31152f81c8ea8c0685aee9b3d8` | dup: identical to voice-improve/capture/vi_crypto.py (sha256 match), 3029 bytes |
| `voice/voice-improve-stage/capture/vi_mac.py` | duplicate or undo copy | 1 | 720 B |  | `28aad2aa5616c8c635952eda6304fa86e9f348fb1b357eaa69dcc999abf55cd9` | dup: identical to voice-improve/capture/vi_mac.py (sha256 match), 720 bytes |
| `voice/voice-improve-stage/capture/win_client_test.py` | duplicate or undo copy | 1 | 243 B |  | `303696d5b1476a2c233becf71828f5d695e9d9c827be60c14b0aa38facb8503a` | dup: identical to voice-improve/capture/win_client_test.py (sha256 match), 243 bytes |
| `voice/voice-improve-stage/config.merged.toml.bak-20261123-merged` | duplicate or undo copy | 1 | 3.8 KB |  | `444b6b13f31749a054e6e3c492bb67c19b4d7ee8c47a9e198f2baa7329a7d73a` | dup: identical to voice-improve/config.merged.toml.bak-20261123-merged (sha256 match), 3927 bytes |
| `voice/voice-improve-stage/config.merged.toml.bak-20261123-n2` | duplicate or undo copy | 1 | 6.2 KB |  | `5376143c385583212c2d2ece515371f0da16a1187bf8bb1d94e8c6ea4a2e15a2` | dup: identical to voice-improve/config.merged.toml.bak-20261123-n2 (sha256 match), 6368 bytes |
| `voice/voice-improve-stage/config.merged.toml.bak-20261123-rwc` | duplicate or undo copy | 1 | 4.7 KB |  | `33e25dc8675c23d9a7a6a36a73ef2c0cd19bf609477fa42d9ebcfe0b61421861` | dup: identical to voice-improve/config.merged.toml.bak-20261123-rwc (sha256 match), 4851 bytes |
| `voice/voice-improve-stage/config.merged.toml.bak-20261123-v3b1` | duplicate or undo copy | 1 | 5.3 KB |  | `d2fdfcc4c901e0087c9b69ffe49120c45afadc828cfe87355a0af08a7bb78d2f` | dup: identical to voice-improve/config.merged.toml.bak-20261123-v3b1 (sha256 match), 5414 bytes |
| `voice/voice-improve-stage/config.merged.toml.bak-20261123-win` | duplicate or undo copy | 1 | 7.4 KB |  | `f52a0aa49eec1ab3d75c3b5089a79ed03de5db6f73503c4fdfd4ef246f4acdf8` | dup: identical to voice-improve/config.merged.toml.bak-20261123-win (sha256 match), 7579 bytes |
| `voice/voice-improve-stage/config.toml.bak-20261122-guard` | duplicate or undo copy | 1 | 3.0 KB |  | `6a0ad38b8c6f67a27cf8b2a255410e143655af4387c9c96c505ca31df3e6cceb` | dup: identical to voice-improve/config.toml.bak-20261122-guard (sha256 match), 3029 bytes |
| `voice/voice-improve-stage/config.toml.bak-20261122-n1` | duplicate or undo copy | 1 | 3.0 KB |  | `5c5b3fe396c32a7f8b1a3ff54780961e04e398e1d8ca2a080a94b00e2d1c0416` | dup: identical to voice-improve/config.toml.bak-20261122-n1 (sha256 match), 3104 bytes |
| `voice/voice-improve-stage/config.toml.bak-20261122-tts` | duplicate or undo copy | 1 | 3.0 KB |  | `90166828184b7a200598ca23dbaf06a06b82cc5f1c0562013f6eafdc1f7b85e3` | dup: identical to voice-improve/config.toml.bak-20261122-tts (sha256 match), 3104 bytes |
| `voice/voice-improve-stage/config.toml.bak-20261123-aa` | duplicate or undo copy | 1 | 3.1 KB |  | `16c983dac03fac2018d174402cf2e18109631efabc9683b7b178247d5f0d237d` | dup: identical to voice-improve/config.toml.bak-20261123-aa (sha256 match), 3153 bytes |
| `voice/voice-improve-stage/config.toml.bak-20261123-merged` | duplicate or undo copy | 1 | 3.0 KB |  | `9abc8985f35c55c98a94130d482941b298bebfd62c10fc1079762403a2cfed87` | dup: identical to voice-improve/config.toml.bak-20261123-merged (sha256 match), 3099 bytes |
| `voice/voice-improve-stage/config.toml.bak-20261123-n2` | duplicate or undo copy | 1 | 5.3 KB |  | `d2fdfcc4c901e0087c9b69ffe49120c45afadc828cfe87355a0af08a7bb78d2f` | dup: identical to voice-improve/config.toml.bak-20261123-n2 (sha256 match), 5414 bytes |
| `voice/voice-improve-stage/config.toml.bak-20261123-rwc` | duplicate or undo copy | 1 | 4.7 KB |  | `33e25dc8675c23d9a7a6a36a73ef2c0cd19bf609477fa42d9ebcfe0b61421861` | dup: identical to voice-improve/config.toml.bak-20261123-rwc (sha256 match), 4851 bytes |
| `voice/voice-improve-stage/config.toml.bak-20261123-win` | duplicate or undo copy | 1 | 7.4 KB |  | `f52a0aa49eec1ab3d75c3b5089a79ed03de5db6f73503c4fdfd4ef246f4acdf8` | dup: identical to voice-improve/config.toml.bak-20261123-win (sha256 match), 7579 bytes |
| `voice/voice-improve-stage/config.toml.bak-merged` | duplicate or undo copy | 1 | 3.0 KB |  | `9abc8985f35c55c98a94130d482941b298bebfd62c10fc1079762403a2cfed87` | dup: identical to voice-improve/config.toml.bak-merged (sha256 match), 3099 bytes |
| `voice/voice-improve-stage/eval/__init__.py` | duplicate or undo copy | 1 | 87 B |  | `1c8b89f9aa465642f1e8b21108cf54cacd369415fc8cba391b45bc65aff43f21` | dup: identical to voice-improve/eval/__init__.py (sha256 match), 87 bytes |
| `voice/voice-improve-stage/eval/aa.py` | duplicate or undo copy | 1 | 12.4 KB |  | `19b2f3536107e445215e003bbd36f25d060d24ea658f1fdf9029759545b5f01f` | dup: identical to voice-improve/eval/aa.py (sha256 match), 12727 bytes |
| `voice/voice-improve-stage/eval/baseline.py` | duplicate or undo copy | 1 | 25.0 KB |  | `614a3f94aceff690eafa3c00eec89ad3844a8eb231b2da69ccb8522440b424dc` | dup: identical to voice-improve/eval/baseline.py (sha256 match), 25600 bytes |
| `voice/voice-improve-stage/eval/baseline.py.bak-20261122-hdr` | duplicate or undo copy | 1 | 24.8 KB |  | `5ffb4415e53984a42a8a08e7aa78a2dbe8be961897bd460d73184713ab6a3443` | dup: identical to voice-improve/eval/baseline.py.bak-20261122-hdr (sha256 match), 25445 bytes |
| `voice/voice-improve-stage/eval/build_sets.py` | duplicate or undo copy | 1 | 24.8 KB |  | `7ba958115028252b931c79ab8f8e6d0ada4a6435f41195a294304f6edc0a588a` | dup: identical to voice-improve/eval/build_sets.py (sha256 match), 25429 bytes |
| `voice/voice-improve-stage/eval/cheap.py` | duplicate or undo copy | 1 | 10.9 KB |  | `ca5b869dfc08ee1c7e468fc9af949c752fe94105814918a3fa0313aee87da851` | dup: identical to voice-improve/eval/cheap.py (sha256 match), 11156 bytes |
| `voice/voice-improve-stage/eval/final.py` | duplicate or undo copy | 1 | 4.6 KB |  | `4fbed6064845ae255ead0847d3dd87c486ff6ac174997ac6a688d00137b59a76` | dup: identical to voice-improve/eval/final.py (sha256 match), 4693 bytes |
| `voice/voice-improve-stage/eval/locked/MANIFEST.json` | duplicate or undo copy | 1 | 13.3 KB | 6 keys | `ab460d0d7850259d6317e9201d78d69590b201d53058553862f517644bb5eaf8` | dup: identical to voice-improve/eval/locked/MANIFEST.json (sha256 match), 13653 bytes |
| `voice/voice-improve-stage/eval/locked/MANIFEST.sha256` | duplicate or undo copy | 1 | 65 B |  | `27cf3972973838333a1488fbbffde3891f1aa21674b14aafe2eef5df5a5e5111` | dup: identical to voice-improve/eval/locked/MANIFEST.sha256 (sha256 match), 65 bytes |
| `voice/voice-improve-stage/eval/locked/content/l_rw.jsonl` | duplicate or undo copy | 1 | 23.5 KB | 81 lines | `ee8ec8c86bf6b29dbdea2393d48eaf5148b3782653da224ce95de8815c342f80` | dup: identical to voice-improve/eval/locked/content/l_rw.jsonl (sha256 match), 24107 bytes |
| `voice/voice-improve-stage/eval/locked/content/l_tts_texts.jsonl` | duplicate or undo copy | 1 | 2.7 KB | 20 lines | `ac8002a4dd6b1f1dbe5ed15057e19eb6ec97adaedf3b87084f57a5a1a6790c99` | dup: identical to voice-improve/eval/locked/content/l_tts_texts.jsonl (sha256 match), 2790 bytes |
| `voice/voice-improve-stage/eval/protocol.sha256` | duplicate or undo copy | 1 | 80 B |  | `9f83d79720c342b28bc1fd24086bec82f55c2ec1ab2c7039e983e3a578365722` | dup: identical to voice-improve/eval/protocol.sha256 (sha256 match), 80 bytes |
| `voice/voice-improve-stage/eval/protocol.toml` | duplicate or undo copy | 1 | 8.6 KB |  | `00de884c23925eaedd1d92a93dd258e54cf12889d491828ddd13c54569c3e7a8` | dup: identical to voice-improve/eval/protocol.toml (sha256 match), 8826 bytes |
| `voice/voice-improve-stage/eval/sets/SETS.json` | duplicate or undo copy | 1 | 788 B | 2 keys | `379b84148d9bb79af364a7dea2728549dd07a096f6ff17c35754841262867f23` | dup: identical to voice-improve/eval/sets/SETS.json (sha256 match), 788 bytes |
| `voice/voice-improve-stage/eval/sets/SETS.sha256` | duplicate or undo copy | 1 | 65 B |  | `f46ad81ab21bbb24165dcc2bc848b60692ef56e6fc8a91eabc451d119c1ba802` | dup: identical to voice-improve/eval/sets/SETS.sha256 (sha256 match), 65 bytes |
| `voice/voice-improve-stage/eval/sets/asr_gate_dictation.json` | private text data | 1 | 397 B | 8 keys | `350ca3e71066011d656326c8a0597505f1c1c9382c5de9c5d07d2b0f642bc1c5` | dup: identical to voice-improve/eval/sets/asr_gate_dictation.json (sha256 match), 397 bytes |
| `voice/voice-improve-stage/eval/sets/asr_noreg_earnings22.json` | duplicate or undo copy | 1 | 23.4 KB | 6 keys | `40f325d2f512e13e5199a3112a88d24d26496c41866d08a40f95c3a26ac173f4` | dup: identical to voice-improve/eval/sets/asr_noreg_earnings22.json (sha256 match), 23949 bytes |
| `voice/voice-improve-stage/eval/sets/asr_noreg_voxpopuli.json` | duplicate or undo copy | 1 | 22.9 KB | 6 keys | `2f3f3a83b209a06b9099a9f4e6e50b8f680d93fb4def1e589bafa811491634df` | dup: identical to voice-improve/eval/sets/asr_noreg_voxpopuli.json (sha256 match), 23465 bytes |
| `voice/voice-improve-stage/eval/sets/asr_probe_dictation.json` | private text data | 1 | 14.5 KB | 6 keys | `56fe5a7769c90b68d6b9f80ecbe51f108723e9b9e66275ee1339a2f737f1b1f2` | dup: identical to voice-improve/eval/sets/asr_probe_dictation.json (sha256 match), 14866 bytes |
| `voice/voice-improve-stage/eval/sets/day0_audio.json` | audio | 1 | 4.5 KB | 7 keys | `f96e754f5b08917917e3ecf48df59511b248b4f97a28aabda1da98bf3ef74c64` | dup: identical to voice-improve/eval/sets/day0_audio.json (sha256 match), 4559 bytes |
| `voice/voice-improve-stage/eval/sets/grader.sha256.json` | duplicate or undo copy | 1 | 426 B | 5 keys | `6647e7093a18a810501a93fa3a88616f5bfc5d0aa956ab05c06787b98f077c1d` | dup: identical to voice-improve/eval/sets/grader.sha256.json (sha256 match), 426 bytes |
| `voice/voice-improve-stage/eval/sets/grader/guard.py` | duplicate or undo copy | 1 | 5.1 KB |  | `dc173d68049e3fd9af9726ae718a25d510d463de2d6e300b7f938978926d3e17` | dup: identical to voice-improve/eval/sets/grader/guard.py (sha256 match), 5256 bytes |
| `voice/voice-improve-stage/eval/sets/grader/rw_guard.py` | duplicate or undo copy | 1 | 9.0 KB |  | `a9326b1bae74dc98a04a4e4ee37d9af91c5934e5a935c3d127b4ac5a637c82c5` | dup: identical to voice-improve/eval/sets/grader/rw_guard.py (sha256 match), 9258 bytes |
| `voice/voice-improve-stage/eval/sets/grader/stream_guard.py` | duplicate or undo copy | 1 | 3.5 KB |  | `39fe302c43a2cc23f16e8773ea3a6152020229d05f4849df7200f1e2a10def92` | dup: identical to voice-improve/eval/sets/grader/stream_guard.py (sha256 match), 3609 bytes |
| `voice/voice-improve-stage/eval/sets/grader/stream_light_v1.txt` | duplicate or undo copy | 1 | 1.6 KB | 28 lines | `5836d5d81ee91e4ad3b8d5a81446454d7aabef35416470673d70a2a1dfc8fdd9` | dup: identical to voice-improve/eval/sets/grader/stream_light_v1.txt (sha256 match), 1655 bytes |
| `voice/voice-improve-stage/eval/sets/grader/words` | duplicate or undo copy | 1 | 2.4 MB |  | `be41ad97963bf8dabedd5871d5d691596175269d540956b0f9965a885c2bbab9` | dup: identical to voice-improve/eval/sets/grader/words (sha256 match), 2493885 bytes |
| `voice/voice-improve-stage/eval/sets/nr_coach_golden.json` | duplicate or undo copy | 1 | 323 B | 6 keys | `2f05c38a65ad0c3dd535b560990a964e94eebfab41624b441dd6698e9fcd3050` | dup: identical to voice-improve/eval/sets/nr_coach_golden.json (sha256 match), 323 bytes |
| `voice/voice-improve-stage/eval/sets/rw_gate.json` | duplicate or undo copy | 1 | 32.6 KB | 6 keys | `1770d946e8756c625b7cd5ac0796a83d462f254f344c3c7f6753019e5b42d57c` | dup: identical to voice-improve/eval/sets/rw_gate.json (sha256 match), 33388 bytes |
| `voice/voice-improve-stage/eval/sets/tts_gate.json` | duplicate or undo copy | 1 | 5.8 KB | 8 keys | `c07cb17e2ce8995b12009f3c6b09ffcd15c3c811021dd3982d48ce048bd9a723` | dup: identical to voice-improve/eval/sets/tts_gate.json (sha256 match), 5944 bytes |
| `voice/voice-improve-stage/eval/sets/tts_texts.py` | duplicate or undo copy | 1 | 5.3 KB |  | `759199e369535ea66bce730fb4101592564652e984a86fd4433bf32025203efc` | dup: identical to voice-improve/eval/sets/tts_texts.py (sha256 match), 5399 bytes |
| `voice/voice-improve-stage/eval/stats.py` | duplicate or undo copy | 1 | 8.6 KB |  | `97a71f1df3b76badb60e8aa0d1f1535fed2af1b74c6ca56eba328a7814b0c483` | dup: identical to voice-improve/eval/stats.py (sha256 match), 8844 bytes |
| `voice/voice-improve-stage/eval/tests/test_v1_final.py` | duplicate or undo copy | 1 | 2.4 KB |  | `9128177bd882a9df2f5c8ce71fd0786283942de7d72b564db42caee610ca7f07` | dup: identical to voice-improve/eval/tests/test_v1_final.py (sha256 match), 2437 bytes |
| `voice/voice-improve-stage/eval/tests/test_v1_gate.py` | duplicate or undo copy | 1 | 10.9 KB |  | `8b6bf0fe309c7baff4472c3a3d1fe9ed215842a2236293b684caf4bbdbefb89c` | dup: identical to voice-improve/eval/tests/test_v1_gate.py (sha256 match), 11154 bytes |
| `voice/voice-improve-stage/eval/tests/test_v1_stats.py` | duplicate or undo copy | 1 | 3.3 KB |  | `4ba12ec48781caf27bc52ce31426e194d94ecfac13490e5e19876cfb124f9a39` | dup: identical to voice-improve/eval/tests/test_v1_stats.py (sha256 match), 3399 bytes |
| `voice/voice-improve-stage/eval/tests/test_v2_aa_cheap.py` | duplicate or undo copy | 1 | 5.6 KB |  | `bada223421608f35d2bc5a3bdeae0a8b1400be206f5a070ab3ef9ea903ea18a5` | dup: identical to voice-improve/eval/tests/test_v2_aa_cheap.py (sha256 match), 5714 bytes |
| `voice/voice-improve-stage/eval/tests/test_v2_baseline.py` | duplicate or undo copy | 1 | 5.2 KB |  | `f72e28aeec647e6e5c208e3dc3961632214dae438fecb412f7d8286037f62869` | dup: identical to voice-improve/eval/tests/test_v2_baseline.py (sha256 match), 5291 bytes |
| `voice/voice-improve-stage/eval/tests/test_v2_baseline.py.bak-20261122-hdr` | duplicate or undo copy | 1 | 3.9 KB |  | `ac2d7beb793932da3f1350eda12d9b4e1c8eb214c03dc15e31283bcfb4f574bb` | dup: identical to voice-improve/eval/tests/test_v2_baseline.py.bak-20261122-hdr (sha256 match), 4012 bytes |
| `voice/voice-improve-stage/eval/tests/test_v2_sets.py` | duplicate or undo copy | 1 | 5.1 KB |  | `d87dde096a6108122602c00cb489b01e2a84c5da518007e6990acac5f1cba067` | dup: identical to voice-improve/eval/tests/test_v2_sets.py (sha256 match), 5176 bytes |
| `voice/voice-improve-stage/nightly.sh` | duplicate or undo copy | 1 | 2.9 KB |  | `a81488701376f9417b3ebff7d61f7ae89bf0d3a108b1e9003da79c3d8e848f9d` | dup: identical to voice-improve/nightly.sh (sha256 match), 2929 bytes |
| `voice/voice-improve-stage/nightly.sh.bak-20261122-v5hook` | duplicate or undo copy | 1 | 1.9 KB |  | `f21796c99e5d47ffdfbb0ac81d2628db99dfc227aa1084dba0a5bc5a058980e5` | dup: identical to voice-improve/nightly.sh.bak-20261122-v5hook (sha256 match), 1912 bytes |
| `voice/voice-improve-stage/nightly.sh.bak-20261123-n2` | duplicate or undo copy | 1 | 2.3 KB |  | `c919276c5520b51d866e0f583aacb5a151405b22eace985a70d2b98817652abd` | dup: identical to voice-improve/nightly.sh.bak-20261123-n2 (sha256 match), 2364 bytes |
| `voice/voice-improve-stage/ops/enable_merged.sh` | duplicate or undo copy | 1 | 833 B |  | `f1b7f48ad6353664e7422a3b1fa2fbb8a0e8c7f2e83ce77419bec095ccaca803` | dup: identical to voice-improve/ops/enable_merged.sh (sha256 match), 833 bytes |
| `voice/voice-improve-stage/ops/live_check.py` | duplicate or undo copy | 1 | 4.2 KB |  | `ef167d630219393fa5f105b5f0849656ad493704dfcf98fd6b193897e7069aab` | dup: identical to voice-improve/ops/live_check.py (sha256 match), 4339 bytes |
| `voice/voice-improve-stage/ops/mic_ingest.py` | duplicate or undo copy | 1 | 6.0 KB |  | `aee4e18025275c930c635b695cb00f46d7bf6ee2b60e9cd1be0190597f6a2b6f` | dup: identical to voice-improve/ops/mic_ingest.py (sha256 match), 6189 bytes |
| `voice/voice-improve-stage/ops/mic_push.log` | duplicate or undo copy | 1 | 7.0 KB | 54 lines | `d56db8cfd098b410c0d9db2c2e501ee72e369493c8256d94ea060df001ac54e7` | dup: identical to voice-improve/ops/mic_push.log (sha256 match), 7126 bytes |
| `voice/voice-improve-stage/ops/mic_push.plist` | duplicate or undo copy | 1 | 832 B |  | `429d2faa9f3d0740aa1595f3d1328b8c317c941d14831a3d144531d8bc758b62` | dup: identical to voice-improve/ops/mic_push.plist (sha256 match), 832 bytes |
| `voice/voice-improve-stage/ops/mic_push.py` | duplicate or undo copy | 1 | 14.4 KB |  | `7c0184ca1669ce0aa3f8fbc80e7939ef091270f0b4165304835732817af21560` | dup: identical to voice-improve/ops/mic_push.py (sha256 match), 14795 bytes |
| `voice/voice-improve-stage/ops/mic_push.sh` | duplicate or undo copy | 1 | 378 B |  | `6a4355803e71f12c693d61f68add8ff928803fe3284f7d691adda39e74a792d1` | dup: identical to voice-improve/ops/mic_push.sh (sha256 match), 378 bytes |
| `voice/voice-improve-stage/ops/push.sh` | duplicate or undo copy | 1 | 1.3 KB |  | `7063750efa7bbe690b31eccd4f6925518742524633938b90e19477c8f5f4d4fb` | dup: identical to voice-improve/ops/push.sh (sha256 match), 1363 bytes |
| `voice/voice-improve-stage/ops/push.sh.bak-20261122-rev` | duplicate or undo copy | 1 | 1.0 KB |  | `8eb4ecfff6971c5ecbdca822785ff2a9d059660a861df67d6765061cf7382dd9` | dup: identical to voice-improve/ops/push.sh.bak-20261122-rev (sha256 match), 1036 bytes |
| `voice/voice-improve-stage/ops/t0_build_states.py` | duplicate or undo copy | 1 | 2.1 KB |  | `3edc1edc6d2e01f6e1645d709a825e5c6237c5a41f1d2160da7a7b40f8ccd714` | dup: identical to voice-improve/ops/t0_build_states.py (sha256 match), 2184 bytes |
| `voice/voice-improve-stage/ops/tests/test_v11a.py` | duplicate or undo copy | 1 | 10.1 KB |  | `98c2d1f59a40abc4ea473ab37af0ab686a7d38b9d699734aa5db7cf379cfa845` | dup: identical to voice-improve/ops/tests/test_v11a.py (sha256 match), 10321 bytes |
| `voice/voice-improve-stage/ops/watchdog.py` | duplicate or undo copy | 1 | 3.9 KB |  | `6bbf0b7a4ca7f69d32e37b1266b88c422a28fc3d06b66e8d62fc0c818c61679e` | dup: identical to voice-improve/ops/watchdog.py (sha256 match), 4029 bytes |
| `voice/voice-improve-stage/pc/coach_tasks.ps1` | duplicate or undo copy | 1 | 2.9 KB |  | `acafbd43e6a20d446d5f292ea117fc7f727f1d66a43513b79db4f32e53189845` | dup: identical to voice-improve/pc/coach_tasks.ps1 (sha256 match), 2956 bytes |
| `voice/voice-improve-stage/pc/coach_tasks.ps1.bak-20261123-v3b1` | duplicate or undo copy | 1 | 800 B |  | `2f9413cd361cbe185532ff4f762b2356c1adab14589b5b393303ec8218cba2a7` | dup: identical to voice-improve/pc/coach_tasks.ps1.bak-20261123-v3b1 (sha256 match), 800 bytes |
| `voice/voice-improve-stage/pc/deploy_v4.ps1` | duplicate or undo copy | 1 | 2.3 KB |  | `6f00e37be8d786fcebbed5f8a29f89d28ca3777eb3ed5cadbe18c6b3361f95a0` | dup: identical to voice-improve/pc/deploy_v4.ps1 (sha256 match), 2347 bytes |
| `voice/voice-improve-stage/pc/install_autopilot.ps1` | duplicate or undo copy | 1 | 2.0 KB |  | `6af4976e56fe4ae7c5ff844a82bcb4a67ce16cb737573d555275ed58fbc9f115` | dup: identical to voice-improve/pc/install_autopilot.ps1 (sha256 match), 2083 bytes |
| `voice/voice-improve-stage/pc/install_capture.ps1` | duplicate or undo copy | 1 | 1.5 KB |  | `5f38122793f9049e57a3f73538b259fac64fcadd0985ae528dc5bb2dc442c67d` | dup: identical to voice-improve/pc/install_capture.ps1 (sha256 match), 1579 bytes |
| `voice/voice-improve-stage/pc/install_nightly.ps1` | duplicate or undo copy | 1 | 1.1 KB |  | `55a08cea5c372d474f4b036871cae23641cd25277058f507762074cd4f03a4ed` | dup: identical to voice-improve/pc/install_nightly.ps1 (sha256 match), 1140 bytes |
| `voice/voice-improve-stage/pc/install_power.ps1` | duplicate or undo copy | 1 | 2.2 KB |  | `5ac79643ef9408325ca17a7a94c1334836b263ab16983e724228a00a36353fa5` | dup: identical to voice-improve/pc/install_power.ps1 (sha256 match), 2289 bytes |
| `voice/voice-improve-stage/power/SUPERVISED-TEST.md` | duplicate or undo copy | 1 | 1.9 KB |  | `312549769b57dd2ecd6362a379c502ff58b4a0135d7f240433fe2346a644a405` | dup: identical to voice-improve/power/SUPERVISED-TEST.md (sha256 match), 1928 bytes |
| `voice/voice-improve-stage/power/after_run.py` | duplicate or undo copy | 1 | 6.0 KB |  | `c1c2d52488c5e6dcbe822194c1f0873a92fca5450500ae83a9bab29ee95f2076` | dup: identical to voice-improve/power/after_run.py (sha256 match), 6152 bytes |
| `voice/voice-improve-stage/power/checks.py` | duplicate or undo copy | 1 | 11.5 KB |  | `1ad302983a12e5dfd4e9de25a1406d0dcf767f3ef965b91027e6ec6f71fc1713` | dup: identical to voice-improve/power/checks.py (sha256 match), 11776 bytes |
| `voice/voice-improve-stage/power/idle.vbs` | duplicate or undo copy | 1 | 236 B |  | `1e1e14603c7c038a2d8f3b65724e8a6876b4541e8a8a83b7e45efbd348858c8b` | dup: identical to voice-improve/power/idle.vbs (sha256 match), 236 bytes |
| `voice/voice-improve-stage/power/idle_writer.ps1` | duplicate or undo copy | 1 | 1.1 KB |  | `96cd0a779dc6110cdd21dbe6d379ae131edaeadda7978685a60856ac9eb08173` | dup: identical to voice-improve/power/idle_writer.ps1 (sha256 match), 1085 bytes |
| `voice/voice-improve-stage/power/overrun.py` | duplicate or undo copy | 1 | 4.6 KB |  | `bcc7ec983f940f9a8392eabb7e47e8e83aa6f9c91233beb172a68913c1f86578` | dup: identical to voice-improve/power/overrun.py (sha256 match), 4739 bytes |
| `voice/voice-improve-stage/power/pc_test.ps1` | duplicate or undo copy | 1 | 1.5 KB |  | `025bd6d60125257263af2eea054fafd58711dcbc157720548793d9804b926a54` | dup: identical to voice-improve/power/pc_test.ps1 (sha256 match), 1512 bytes |
| `voice/voice-improve-stage/power/pc_test.sh` | duplicate or undo copy | 1 | 1.7 KB |  | `e8fc91a784b448139b6bc0a4a4d2423a79a22f621a9e103dc17c1e4466e89257` | dup: identical to voice-improve/power/pc_test.sh (sha256 match), 1755 bytes |
| `voice/voice-improve-stage/power/place_token.sh` | duplicate or undo copy | 1 | 1.5 KB |  | `b8f093636bec435b00603b6157a327554162ed9a7a67b3740f4192bd91353a0f` | dup: identical to voice-improve/power/place_token.sh (sha256 match), 1542 bytes |
| `voice/voice-improve-stage/power/power.toml` | duplicate or undo copy | 1 | 1.9 KB |  | `4a07a4e773637d8a834be2912b29b5e8d046166170dcd536e04427739ec670a1` | dup: identical to voice-improve/power/power.toml (sha256 match), 1901 bytes |
| `voice/voice-improve-stage/power/tests/test_power.py` | duplicate or undo copy | 1 | 11.4 KB |  | `2caf7d94a2da495f12d3980fd269e1897fb89aba0c18a2bb862d852e41d802fe` | dup: identical to voice-improve/power/tests/test_power.py (sha256 match), 11647 bytes |
| `voice/voice-improve-stage/power/tg_send.py` | duplicate or undo copy | 1 | 5.4 KB |  | `be689dbbecbf5862572aaed5651afe0ea4905e80f4dd1bca965675115768fd26` | dup: identical to voice-improve/power/tg_send.py (sha256 match), 5506 bytes |
| `voice/voice-improve-stage/power/tg_target.json` | duplicate or undo copy | 1 | 128 B | 4 keys | `9e31a2ff2335a1e25eb910c4882badb8360f880cb1af55a8314c0479a2f3e513` | dup: identical to voice-improve/power/tg_target.json (sha256 match), 128 bytes |
| `voice/voice-improve-stage/power/win_facts.ps1` | duplicate or undo copy | 1 | 2.5 KB |  | `632ee260efc6ec60f2cacd30d663439c1d6a0be4449707ee2e225931845b1977` | dup: identical to voice-improve/power/win_facts.ps1 (sha256 match), 2535 bytes |
| `voice/voice-improve-stage/pytest.ini` | duplicate or undo copy | 1 | 24 B |  | `07e12af78809b103a9e003b9bf24f9718928fa263046b37bf3ebc9ebbf802ceb` | dup: identical to voice-improve/pytest.ini (sha256 match), 24 bytes |
| `voice/voice-improve-stage/queue/MERGED.md` | duplicate or undo copy | 1 | 6.1 KB |  | `483c4c981b9605d79bf171af6cd2c934253ef23fb5319ee27c7adc91ce35d6b0` | dup: identical to voice-improve/queue/MERGED.md (sha256 match), 6232 bytes |
| `voice/voice-improve-stage/queue/coach_merged_overlay.toml` | duplicate or undo copy | 1 | 455 B |  | `e9cb1245b0439f06f72f8863d667cedcb719fabe08662bd9227cf137c2390828` | dup: identical to voice-improve/queue/coach_merged_overlay.toml (sha256 match), 455 bytes |
| `voice/voice-improve-stage/queue/coach_night_overlay.toml` | duplicate or undo copy | 1 | 438 B |  | `bee5a5b9c3e987f3e1b9777b8f8f3da31d212f0aebe04e2a28d43abd5bc4e703` | dup: identical to voice-improve/queue/coach_night_overlay.toml (sha256 match), 438 bytes |
| `voice/voice-improve-stage/queue/run.py` | duplicate or undo copy | 1 | 34.8 KB |  | `817414f28a75a541ff56cb7ee126a8c90f513ae70df5424c4dc5b3f05ff84005` | dup: identical to voice-improve/queue/run.py (sha256 match), 35591 bytes |
| `voice/voice-improve-stage/queue/run.py.bak-20261122-ap` | duplicate or undo copy | 1 | 25.3 KB |  | `f5e6793d3724202f4d59856c4ae4b747aaf3dd1f426087fa3af6692a7b90707a` | dup: identical to voice-improve/queue/run.py.bak-20261122-ap (sha256 match), 25862 bytes |
| `voice/voice-improve-stage/queue/run.py.bak-20261122-v5hook` | duplicate or undo copy | 1 | 22.5 KB |  | `c16d18435df905fd9ae3ddcc4638c5ee0e429b002af423ff62a6239a16110889` | dup: identical to voice-improve/queue/run.py.bak-20261122-v5hook (sha256 match), 23063 bytes |
| `voice/voice-improve-stage/queue/run.py.bak-20261123-n2` | duplicate or undo copy | 1 | 29.5 KB |  | `5403b71a38041dc18e38e8983fb246c3b76b47cf6ad9c1b4fb1af93c3e57accc` | dup: identical to voice-improve/queue/run.py.bak-20261123-n2 (sha256 match), 30181 bytes |
| `voice/voice-improve-stage/queue/run.py.bak-20261123-n2b` | duplicate or undo copy | 1 | 32.6 KB |  | `186e0e7b684086ce76c6692556e97d66492a70735fed5ab2591abcaa56fca752` | dup: identical to voice-improve/queue/run.py.bak-20261123-n2b (sha256 match), 33351 bytes |
| `voice/voice-improve-stage/queue/run.py.bak-20261123-v3b1` | duplicate or undo copy | 1 | 29.9 KB |  | `412a91acae11b061ce1ce517d7baacdf99efd64fc250681358928e7e7f31cd72` | dup: identical to voice-improve/queue/run.py.bak-20261123-v3b1 (sha256 match), 30641 bytes |
| `voice/voice-improve-stage/queue/tests/config.fixed.toml` | duplicate or undo copy | 1 | 3.0 KB |  | `9abc8985f35c55c98a94130d482941b298bebfd62c10fc1079762403a2cfed87` | dup: identical to voice-improve/queue/tests/config.fixed.toml (sha256 match), 3099 bytes |
| `voice/voice-improve-stage/queue/tests/conftest.py` | duplicate or undo copy | 1 | 161 B |  | `04cc98feadd0e8769bb2af597a5863046197b0c615cf7e171a765b81c5b2362a` | dup: identical to voice-improve/queue/tests/conftest.py (sha256 match), 161 bytes |
| `voice/voice-improve-stage/queue/tests/test_merged.py` | duplicate or undo copy | 1 | 9.6 KB |  | `a8c9a6947a0f26f9ea4da158c65aa878a3605e441e9f0259dbd309db7647a059` | dup: identical to voice-improve/queue/tests/test_merged.py (sha256 match), 9857 bytes |
| `voice/voice-improve-stage/queue/tests/test_merged.py.bak-20261123-merged` | duplicate or undo copy | 1 | 4.0 KB |  | `b311cd7e52d3c2a91a492807dca15f0e72262de002f04aaa1d39d0966c502dfc` | dup: identical to voice-improve/queue/tests/test_merged.py.bak-20261123-merged (sha256 match), 4091 bytes |
| `voice/voice-improve-stage/queue/tests/test_merged.py.bak-20261123-rwc` | duplicate or undo copy | 1 | 4.0 KB |  | `94f07bfbfec281e0f81964fc72ccdc0dc67b250ecffd9f08f2b49c6c15faf749` | dup: identical to voice-improve/queue/tests/test_merged.py.bak-20261123-rwc (sha256 match), 4096 bytes |
| `voice/voice-improve-stage/queue/tests/test_merged.py.bak-20261123-v3b1` | duplicate or undo copy | 1 | 4.1 KB |  | `9373b2e019e6bb2339af83a1c0f3ecaf1040e20019b3bb4f44d80fd7c75edfd7` | dup: identical to voice-improve/queue/tests/test_merged.py.bak-20261123-v3b1 (sha256 match), 4244 bytes |
| `voice/voice-improve-stage/queue/tests/test_merged.py.bak-20261123-win` | duplicate or undo copy | 1 | 9.5 KB |  | `2a96f78a4ce87a34961d5d0a94f9c09d5f3025ef835b69f818093c9ec992487e` | dup: identical to voice-improve/queue/tests/test_merged.py.bak-20261123-win (sha256 match), 9759 bytes |
| `voice/voice-improve-stage/queue/tests/test_run.py` | duplicate or undo copy | 1 | 10.6 KB |  | `1ea4568eb25af7b0f3e415f46a9f4276e893b6690c3b739878936ee58372f202` | dup: identical to voice-improve/queue/tests/test_run.py (sha256 match), 10884 bytes |
| `voice/voice-improve-stage/queue/tests/test_run.py.bak-20261122-ap` | duplicate or undo copy | 1 | 9.7 KB |  | `8da430af8fd7a879982b01b1753388eb8a191e75c0516b002072126ec6a0ecb0` | dup: identical to voice-improve/queue/tests/test_run.py.bak-20261122-ap (sha256 match), 9910 bytes |
| `voice/voice-improve-stage/queue/tests/test_run.py.bak-20261123-merged` | duplicate or undo copy | 1 | 9.8 KB |  | `ca97f87ef3da2bd4fd400750979faf43c63d5bfb6018a34954e19324f3da1704` | dup: identical to voice-improve/queue/tests/test_run.py.bak-20261123-merged (sha256 match), 10027 bytes |
| `voice/voice-improve-stage/queue/tests/test_stage_cmds_parse.py` | duplicate or undo copy | 1 | 2.7 KB |  | `c5f3c987bcfc00541404538c28150bd0af62f9e1c8c36da686a1355d97bf7f12` | dup: identical to voice-improve/queue/tests/test_stage_cmds_parse.py (sha256 match), 2731 bytes |
| `voice/voice-improve-stage/queue/tests/test_voice_unload.py.bak-20261123-fix` | duplicate or undo copy | 1 | 5.9 KB |  | `4899b9b8427ce60e585f7a083152c33db480de70a5d56aac9211003b9f1691db` | dup: identical to voice-improve/queue/tests/test_voice_unload.py.bak-20261123-fix (sha256 match), 6006 bytes |
| `voice/voice-improve-stage/queue/voice_unload.py.bak-20261123-fix` | duplicate or undo copy | 1 | 13.2 KB |  | `7f883d781643c7a15be2968427b0493d250ff6bab19ae95a2358b6d2916bae24` | dup: identical to voice-improve/queue/voice_unload.py.bak-20261123-fix (sha256 match), 13554 bytes |
| `voice/voice-improve-stage/reports/AUTOPILOT-build.md` | duplicate or undo copy | 1 | 7.7 KB |  | `0bf16d8f8487f0713cfe6299ef9b3192610f461c046a94f487b6ee3283ac7de1` | dup: identical to voice-improve/reports/AUTOPILOT-build.md (sha256 match), 7898 bytes |
| `voice/voice-improve-stage/reports/V1.md` | duplicate or undo copy | 1 | 3.1 KB |  | `cf29169179676e74a971145474c10cfd4ae950398bfb6dc0bae8362d369bb2b8` | dup: identical to voice-improve/reports/V1.md (sha256 match), 3215 bytes |
| `voice/voice-improve-stage/reports/V11a.md` | duplicate or undo copy | 1 | 3.2 KB |  | `a91f31959e6713e314240aef8f60f0a990887591a6810866f994375095e6c79c` | dup: identical to voice-improve/reports/V11a.md (sha256 match), 3235 bytes |
| `voice/voice-improve-stage/reports/V2.md` | duplicate or undo copy | 1 | 4.8 KB |  | `fc3aa343badbc71a7aa56a4ff4a4bf90eb9568d8bd65d43c0107d3fffe420128` | dup: identical to voice-improve/reports/V2.md (sha256 match), 4924 bytes |
| `voice/voice-improve-stage/reports/V3a.md` | duplicate or undo copy | 1 | 1.0 KB |  | `cb97e447f7e49bf02848a5ba16b5c0d4986e3f31afcbf83fa6951d2853ac22b8` | dup: identical to voice-improve/reports/V3a.md (sha256 match), 1031 bytes |
| `voice/voice-improve-stage/reports/V4-review.md` | duplicate or undo copy | 1 | 8.5 KB |  | `c60709086356d26b6bbb3b543edce57538ad1d8204fca9c97106ac1f4c281d7d` | dup: identical to voice-improve/reports/V4-review.md (sha256 match), 8682 bytes |
| `voice/voice-improve-stage/reports/V4-review.md.bak-20261122-privacy` | duplicate or undo copy | 1 | 7.4 KB |  | `5458f2c7fc43650d076380208192bf071471a944d8aeeef98e52f0b6b9de13f1` | dup: identical to voice-improve/reports/V4-review.md.bak-20261122-privacy (sha256 match), 7527 bytes |
| `voice/voice-improve-stage/reports/V4-serving-reviewed.diff` | duplicate or undo copy | 1 | 23.0 KB |  | `d38f58eca264eb8d8a7af7a403b9c6bd5bc721cd619bee01beb2666c519be8b8` | dup: identical to voice-improve/reports/V4-serving-reviewed.diff (sha256 match), 23541 bytes |
| `voice/voice-improve-stage/reports/V4-serving.diff` | duplicate or undo copy | 1 | 21.4 KB |  | `dd309e884ec7f98050c54321e7778feff1228bc2dc82cceafc17971d9e1aed0f` | dup: identical to voice-improve/reports/V4-serving.diff (sha256 match), 21865 bytes |
| `voice/voice-improve-stage/reports/V4.md` | duplicate or undo copy | 1 | 3.8 KB |  | `b37cb9651d69a60031f5e96504528402266ebb70f6ad8ad73141f69284d4c682` | dup: identical to voice-improve/reports/V4.md (sha256 match), 3870 bytes |
| `voice/voice-improve-stage/reports/V4b-early-text.md` | duplicate or undo copy | 1 | 4.5 KB |  | `30c07cadbd45bd1d7da4d8137b37069693c0a443af7a60e3abd2891bdd91e8bd` | dup: identical to voice-improve/reports/V4b-early-text.md (sha256 match), 4611 bytes |
| `voice/voice-improve-stage/reports/V5.md` | duplicate or undo copy | 1 | 3.5 KB |  | `d5ca0943684790693b667fa1b2f208546c92a4adf108a1d1db2f035aabe33d90` | dup: identical to voice-improve/reports/V5.md (sha256 match), 3627 bytes |
| `voice/voice-improve-stage/reports/night1-notes.md` | duplicate or undo copy | 1 | 788 B |  | `04920f84ce72e7acee21826fb064c36cb93af7bea403fa79c183060d03fea4d1` | dup: identical to voice-improve/reports/night1-notes.md (sha256 match), 788 bytes |
| `voice/voice-improve-stage/rw/__init__.py` | duplicate or undo copy | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | dup: identical to voice-improve/rw/__init__.py (sha256 match), 0 bytes |
| `voice/voice-improve-stage/rw/common.py` | duplicate or undo copy | 1 | 3.8 KB |  | `58c381338043ea15483d456575e9d20ca2303f6c4b9de45975f8a897d1b07e11` | dup: identical to voice-improve/rw/common.py (sha256 match), 3851 bytes |
| `voice/voice-improve-stage/rw/common.py.bak-20261123-n2` | duplicate or undo copy | 1 | 2.2 KB |  | `9594978635b53133dd0412226df4470335188b0d08aa576be2d94b0607f366cd` | dup: identical to voice-improve/rw/common.py.bak-20261123-n2 (sha256 match), 2257 bytes |
| `voice/voice-improve-stage/rw/cycle.py.bak-20261123-n2` | duplicate or undo copy | 1 | 7.9 KB |  | `eb644886a1e77b696a3fdb1c16d2c549224e5dda202dc7f2688206fe3183945f` | dup: identical to voice-improve/rw/cycle.py.bak-20261123-n2 (sha256 match), 8130 bytes |
| `voice/voice-improve-stage/rw/data.py` | duplicate or undo copy | 1 | 8.4 KB |  | `0f4ae6fea18bb2f17b9d05e01361284bebcc5a75efb01b8a32b0f1029f665011` | dup: identical to voice-improve/rw/data.py (sha256 match), 8579 bytes |
| `voice/voice-improve-stage/rw/data.py.bak-20261123-n2` | duplicate or undo copy | 1 | 7.2 KB |  | `59458b97460ed73377ceb2e79ad30eb9effa8e4711c6fd98998c6423e8b3f829` | dup: identical to voice-improve/rw/data.py.bak-20261123-n2 (sha256 match), 7397 bytes |
| `voice/voice-improve-stage/rw/decision.py.bak-20261123-n2` | duplicate or undo copy | 1 | 4.3 KB |  | `8d029400e7cc17b8f6819c5843136aff6e275046003c0b0dbd47649dc4ea23fd` | dup: identical to voice-improve/rw/decision.py.bak-20261123-n2 (sha256 match), 4360 bytes |
| `voice/voice-improve-stage/rw/evalgen.py.bak-20261123-fix` | duplicate or undo copy | 1 | 4.1 KB |  | `f353b101394aad1dababc7e2354ff47ebbc56aa3080bd5b52a80241a5c794108` | dup: identical to voice-improve/rw/evalgen.py.bak-20261123-fix (sha256 match), 4175 bytes |
| `voice/voice-improve-stage/rw/judge.py` | duplicate or undo copy | 1 | 5.6 KB |  | `6ae1a87d5dec23bb76c5648dbf52451cdd6f8d4fcc3bf7670161a0b579ebf9f2` | dup: identical to voice-improve/rw/judge.py (sha256 match), 5747 bytes |
| `voice/voice-improve-stage/rw/judge.py.bak-20261123-n2` | duplicate or undo copy | 1 | 5.2 KB |  | `adcaf06a23cc282c0e7bf6975a4ef43b0441254594cf0a1baf2e1d97cd1b03be` | dup: identical to voice-improve/rw/judge.py.bak-20261123-n2 (sha256 match), 5302 bytes |
| `voice/voice-improve-stage/rw/rank_guard.py` | duplicate or undo copy | 1 | 619 B |  | `e25ed35e30aa2e663a0731cee755ee2c92695504647be44229c077351a88f501` | dup: identical to voice-improve/rw/rank_guard.py (sha256 match), 619 bytes |
| `voice/voice-improve-stage/rw/teacher_voice.py` | duplicate or undo copy | 1 | 7.6 KB |  | `71fdc7ca3d169a18452113b511a3f73e13ff84a28b07e62482b4df4077503119` | dup: identical to voice-improve/rw/teacher_voice.py (sha256 match), 7774 bytes |
| `voice/voice-improve-stage/rw/teacher_voice.py.bak-20261123-n2` | duplicate or undo copy | 1 | 6.9 KB |  | `4a2229b4def185ae4238d5011f3c1b34bf690ee73b766bb1625de3769d50aa53` | dup: identical to voice-improve/rw/teacher_voice.py.bak-20261123-n2 (sha256 match), 7095 bytes |
| `voice/voice-improve-stage/rw/test_rw.py` | duplicate or undo copy | 1 | 11.9 KB |  | `f7ba2d54f2660c7019ff7bf7e61b1eaa08558b4a64d7cc6d9222245bed9c3d7c` | dup: identical to voice-improve/rw/test_rw.py (sha256 match), 12227 bytes |
| `voice/voice-improve-stage/rw/tests/test_n2_night_guards.py` | duplicate or undo copy | 1 | 8.5 KB |  | `a8da690fc806c31dded739b716dad18197cdfe8229c4a52afbec6c39303fbc8a` | dup: identical to voice-improve/rw/tests/test_n2_night_guards.py (sha256 match), 8725 bytes |
| `voice/voice-improve-stage/rw/tests/test_v6_2.py` | duplicate or undo copy | 1 | 9.4 KB |  | `a708fec11e319e2366bbe244293ed6b30e10f003a26bff6f3fe39253d459d36d` | dup: identical to voice-improve/rw/tests/test_v6_2.py (sha256 match), 9628 bytes |
| `voice/voice-improve-stage/rw/train_cycle.py` | duplicate or undo copy | 1 | 6.3 KB |  | `97670874649828b4f83b17142adadac3abbb64180e88a6d5c2b379ae28eb9a55` | dup: identical to voice-improve/rw/train_cycle.py (sha256 match), 6485 bytes |
| `voice/voice-improve-stage/rw/train_cycle.py.bak-20261123-rwc` | duplicate or undo copy | 1 | 6.2 KB |  | `40255a169aaaed8b583aa55517c73320ada127bf9588b58eeb5f61dcd6bca8fd` | dup: identical to voice-improve/rw/train_cycle.py.bak-20261123-rwc (sha256 match), 6397 bytes |
| `voice/voice-improve-stage/rw/voice_read.py` | duplicate or undo copy | 1 | 1003 B |  | `6455afe44e48add3a9a606859cd11d77d1e91ff7277b485a1ce330259a2f9f6c` | dup: identical to voice-improve/rw/voice_read.py (sha256 match), 1003 bytes |
| `voice/voice-improve-stage/rw/writer_guard.py` | duplicate or undo copy | 1 | 2.2 KB |  | `e67c3fd2d96a31ac2339cad759f8b9d2baf90d6996b2ab3d39aab2f63fbd630b` | dup: identical to voice-improve/rw/writer_guard.py (sha256 match), 2217 bytes |
| `voice/voice-improve-stage/tts/train_tts.py` | duplicate or undo copy | 1 | 19.8 KB |  | `e862375910fa2dd2a79ef89030dd2ce0050bb9ba1517c42c2a8782b13e7d4f1c` | dup: identical to voice-improve/tts/train_tts.py (sha256 match), 20291 bytes |
| `voice/voice-improve-stage/tts/train_tts.py.bak-20261123-fix` | duplicate or undo copy | 1 | 19.5 KB |  | `ea0ecc02ce161b2f74d185ce496ab3ca12e27e1c34d775437e9250910c4ec747` | dup: identical to voice-improve/tts/train_tts.py.bak-20261123-fix (sha256 match), 20001 bytes |
| `voice/voice-improve/asr/train_asr.py.bak-20261123-fix` | duplicate or undo copy | 1 | 13.2 KB |  | `89279ba26b8996ce6567a4e3a2cd5a2a5bbe0de208f42c9b9cdb84c9b10f5a2a` | bak: backup duplicate of train_asr.py, 13564 bytes |
| `voice/voice-improve/autopilot/.lock` | other | 1 | 0 B |  | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | runtime: lock or pid file, 0 bytes |
| `voice/voice-improve/autopilot/briefs.toml.bak-20261122-rev` | duplicate or undo copy | 1 | 4.1 KB |  | `9c9c32519e53f9defe8dbc91550cc18763911a51d69a23b870caec8d9c68b8cd` | bak: backup duplicate of briefs.toml, 4170 bytes |
| `voice/voice-improve/autopilot/briefs.toml.bak-20261123-order` | duplicate or undo copy | 1 | 4.1 KB |  | `cbfd8a16f0a5b6aec016a4e7f5dcd107092d5cc28b9800a371f5e7f722d81d09` | bak: backup duplicate of briefs.toml, 4201 bytes |
| `voice/voice-improve/autopilot/morning_report.py.bak-20261122-rev` | duplicate or undo copy | 1 | 3.4 KB |  | `9b5406a5583cdb1d71add9089bae2bda8d2a1b60c9208afafb7b9b05a8e0f526` | bak: backup duplicate of morning_report.py, 3517 bytes |
| `voice/voice-improve/autopilot/morning_report.py.bak-20261123-order` | duplicate or undo copy | 1 | 3.6 KB |  | `9ceac027f85b4e3ff5c9c6b9a6abac631f16ce1e71707097fc0111a64b7944e3` | bak: backup duplicate of morning_report.py, 3727 bytes |
| `voice/voice-improve/autopilot/runs/2026-11-23/V3b-1-1/worker.json` | private text data | 1 | 728.4 KB | 288 items | `6033a061e3ab948b294d6f48a948c352bfe362a89bbc45bb1711c2fa663a3650` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 745869 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-23/V6-1-1/worker.json` | private text data | 1 | 635.7 KB | 182 items | `cde4ae343a940ddd79f5c689033374509dae5dd4dae55a957fca284ae5349676` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 650945 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-23/V6-2-1/worker.json` | private text data | 1 | 497.1 KB | 175 items | `400a5e2b2dbd121f9b986691951cf88511c099b88bc3620e503f08a04dc369ae` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 509008 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-24/V3b-2a-1/worker.json` | private text data | 1 | 684.9 KB | 240 items | `03e67d88003a1bb8db405ad9cf96f5453c397dc0e751e85bf60f77c74bafb1b5` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 701352 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-24/V3b-2b-1/worker.json` | private text data | 1 | 285.1 KB | 87 items | `00fb6519324a2e2a97dc53b69fa0226f273389e1de48a7e64040c56042894d2a` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 291902 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-24/V7a-1/worker.json` | private text data | 1 | 557.2 KB | 184 items | `7d4de0f939d31ff2b724e0b8ce85a0a6f722d61e036b09d23d0385f82992072b` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 570622 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-25/V3b-2c-1/worker.json` | private text data | 1 | 534.7 KB | 171 items | `e6a2b8fc93eeb708311b4dcf68abbf2a9a62ba86c92f6851f7e713481dd7dd51` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 547558 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-25/V8a-1/worker.json` | private text data | 1 | 478.6 KB | 190 items | `4b5bef5b0f1b1578393479de8a36908c7527fdc7a4de2f91cd669471a5549ea4` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 490070 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-25/V9-1/worker.json` | private text data | 1 | 948.3 KB | 375 items | `2e308dc70763009f7c39b570382dc91abeafa3d464ebe4718581384b62647da7` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 971010 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-26/V6-1/worker.json` | private text data | 1 | 1.1 MB | 377 items | `f914de8f2728e81d49c1efb0f7d9d1ab8a4f3267c5fbbf7efe3006f459948b35` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 1113579 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-26/V7b-1/worker.json` | private text data | 1 | 911.3 KB | 288 items | `07a4f121aad8cde2302e0f9b401d9ba1200638a028cb29693cbd9d12e65c924d` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 933210 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-26/V8b-1/worker.json` | private text data | 1 | 257.1 KB | 139 items | `bb4a6b1c060eeb3ddd6e922cd528925b4929567fc0db59d03f47abd109626efb` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 263308 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-27/V11b-1/worker.json` | private text data | 1 | 450.9 KB | 177 items | `497b6e6f0adccdbb0563dae21734dc413521e1e2858b3dc595473b64d6fd8eef` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 461680 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-27/V12-1/worker.json` | private text data | 1 | 549.6 KB | 199 items | `601f0a5351b0be9c32afb043158c1a18aa4311fba3c7b7b20fec170d6055c871` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 562759 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-27/V6-2/worker.json` | private text data | 1 | 1.6 MB | 579 items | `ae0b6e8bf130cc8e91845204340410453d881f754de386ab2db8c532d6aa00b9` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 1663432 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-28/V7c-1/worker.json` | private text data | 1 | 468.5 KB | 146 items | `f23073699262e83c55ca27fe41541c9535dfa4b0d1f9efa092002513e503e62d` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 479707 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-28/V7c-2/worker.json` | private text data | 1 | 1.0 MB | 255 items | `733b03493bcc9042443118c490ac0cb872ac6944fa1064608e0dd68855a957ef` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 1092393 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-29/V10-1/worker.json` | private text data | 1 | 371.7 KB | 89 items | `4cf63422b1b05985e9d9d80c0a1953f348964a3ec082dfe3644bc968775aa1cc` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 380587 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/runs/2026-11-29/V6b-1/worker.json` | private text data | 1 | 589.4 KB | 243 items | `992f1f30691833337c81b6afd9f8cd108fb2796237d2de57ca5cc833ce55ebf6` | prompt-log: autopilot worker agent transcript (stream-json of a claude -p build run), 603548 bytes; outcome is in reports/ and checks.json |
| `voice/voice-improve/autopilot/tests/test_autopilot.py.bak-20261122-rev` | duplicate or undo copy | 1 | 11.5 KB |  | `36f1ee03fdc4c1f96a845271444afd11a5a3355c8789b78161e959ccd26c4fba` | bak: backup duplicate of test_autopilot.py, 11789 bytes |
| `voice/voice-improve/autopilot/tests/test_autopilot.py.bak-20261123-n2` | duplicate or undo copy | 1 | 16.4 KB |  | `4a66e7b2c2a32663f15b68f032b7139eea453b1e6523291d272d66d6beed9729` | bak: backup duplicate of test_autopilot.py, 16809 bytes |
| `voice/voice-improve/autopilot/vi_autopilot.py.bak-20261122-rev` | duplicate or undo copy | 1 | 22.7 KB |  | `ea2a231477623c568326c21177723f067610f032ae8ed5ffbf7c05f16160b915` | bak: backup duplicate of vi_autopilot.py, 23216 bytes |
| `voice/voice-improve/autopilot/vi_autopilot.py.bak-20261123-n2` | duplicate or undo copy | 1 | 28.7 KB |  | `b554a7fa8b33f9f56961c69116b5792dbbbf91f0a61474e28dbf3b420058a03f` | bak: backup duplicate of vi_autopilot.py, 29383 bytes |
| `voice/voice-improve/capture/collector.py.bak-20261121-review` | duplicate or undo copy | 1 | 9.4 KB |  | `39b80773ee344288560ad2bc8ed1e641d60ed8f9342e98fbdad7903ea930b4e7` | bak: backup duplicate of collector.py, 9624 bytes |
| `voice/voice-improve/capture/collector.py.bak-20261122-early` | duplicate or undo copy | 1 | 10.5 KB |  | `f32c21b811d840a8cf9d401325484a8f9235844d6bd85d0b81631ff7637ced77` | bak: backup duplicate of collector.py, 10765 bytes |
| `voice/voice-improve/capture/collector.py.bak-20261122-privacy` | duplicate or undo copy | 1 | 9.7 KB |  | `1449ef77c1efcc4ec8f7ad6ff7b9652b68510eb36e0befb9ce3934fd95286532` | bak: backup duplicate of collector.py, 9962 bytes |
| `voice/voice-improve/capture/tests/test_v4_capture.py.bak-20261122-privacy` | duplicate or undo copy | 1 | 8.6 KB |  | `e372828ec0ca227204c4d61a68ca384a717d6d0dda13cb80aeec17bf92874e7b` | bak: backup duplicate of test_v4_capture.py, 8774 bytes |
| `voice/voice-improve/capture/tests/test_v4_review.py.bak-20261122-early` | duplicate or undo copy | 1 | 2.9 KB |  | `59579e0ab9c185f839e1a0bc32b893f4ee0409d9dee22a87bdc9e8748d26661f` | bak: backup duplicate of test_v4_review.py, 2985 bytes |
| `voice/voice-improve/capture/tests/test_v4_review.py.bak-20261122-privacy` | duplicate or undo copy | 1 | 2.8 KB |  | `7e5e5149ac6ccaca0cde8bb3f83fb437fec0cfe847c94d44528012ea4767fd80` | bak: backup duplicate of test_v4_review.py, 2847 bytes |
| `voice/voice-improve/capture/vi_client.py.bak-20261121-review` | duplicate or undo copy | 1 | 3.0 KB |  | `0fc058ae5088e8f358afdb08a0ecfd0553e843f5106b4fb2069ec6a7d8ee6a0f` | bak: backup duplicate of vi_client.py, 3120 bytes |
| `voice/voice-improve/config.merged.toml.bak-20261123-cuda` | duplicate or undo copy | 1 | 7.5 KB |  | `b600a0639a75717f10388bd4ed6c23da7ac9bfb0a3b89e83a20562157af1073a` | bak: backup duplicate of config.merged.toml, 7684 bytes |
| `voice/voice-improve/config.merged.toml.bak-20261123-merged` | duplicate or undo copy | 1 | 3.8 KB |  | `444b6b13f31749a054e6e3c492bb67c19b4d7ee8c47a9e198f2baa7329a7d73a` | bak: backup duplicate of config.merged.toml, 3927 bytes |
| `voice/voice-improve/config.merged.toml.bak-20261123-n2` | duplicate or undo copy | 1 | 6.2 KB |  | `5376143c385583212c2d2ece515371f0da16a1187bf8bb1d94e8c6ea4a2e15a2` | bak: backup duplicate of config.merged.toml, 6368 bytes |
| `voice/voice-improve/config.merged.toml.bak-20261123-rwc` | duplicate or undo copy | 1 | 4.7 KB |  | `33e25dc8675c23d9a7a6a36a73ef2c0cd19bf609477fa42d9ebcfe0b61421861` | bak: backup duplicate of config.merged.toml, 4851 bytes |
| `voice/voice-improve/config.merged.toml.bak-20261123-v3b1` | duplicate or undo copy | 1 | 5.3 KB |  | `d2fdfcc4c901e0087c9b69ffe49120c45afadc828cfe87355a0af08a7bb78d2f` | bak: backup duplicate of config.merged.toml, 5414 bytes |
| `voice/voice-improve/config.merged.toml.bak-20261123-win` | duplicate or undo copy | 1 | 7.4 KB |  | `f52a0aa49eec1ab3d75c3b5089a79ed03de5db6f73503c4fdfd4ef246f4acdf8` | bak: backup duplicate of config.merged.toml, 7579 bytes |
| `voice/voice-improve/config.night.toml.bak-20261123-crash` | duplicate or undo copy | 1 | 6.0 KB |  | `6f9ebcd7bb5c09e12d7443a2803e494617000ece57e2b9042ca86b744761cd76` | bak: backup duplicate of config.night.toml, 6190 bytes |
| `voice/voice-improve/config.night.toml.bak-20261123-cuda` | duplicate or undo copy | 1 | 6.4 KB |  | `d0be2bd639dae4a8f0402c4fd06627f83e32bdf4ac772cb0f93f0666fa937ecb` | bak: backup duplicate of config.night.toml, 6567 bytes |
| `voice/voice-improve/config.toml.bak-20261122-guard` | duplicate or undo copy | 1 | 3.0 KB |  | `6a0ad38b8c6f67a27cf8b2a255410e143655af4387c9c96c505ca31df3e6cceb` | bak: backup duplicate of config.toml, 3029 bytes |
| `voice/voice-improve/config.toml.bak-20261122-n1` | duplicate or undo copy | 1 | 3.0 KB |  | `5c5b3fe396c32a7f8b1a3ff54780961e04e398e1d8ca2a080a94b00e2d1c0416` | bak: backup duplicate of config.toml, 3104 bytes |
| `voice/voice-improve/config.toml.bak-20261122-tts` | duplicate or undo copy | 1 | 3.0 KB |  | `90166828184b7a200598ca23dbaf06a06b82cc5f1c0562013f6eafdc1f7b85e3` | bak: backup duplicate of config.toml, 3104 bytes |
| `voice/voice-improve/config.toml.bak-20261123-aa` | duplicate or undo copy | 1 | 3.1 KB |  | `16c983dac03fac2018d174402cf2e18109631efabc9683b7b178247d5f0d237d` | bak: backup duplicate of config.toml, 3153 bytes |
| `voice/voice-improve/config.toml.bak-20261123-cuda` | duplicate or undo copy | 1 | 7.5 KB |  | `b600a0639a75717f10388bd4ed6c23da7ac9bfb0a3b89e83a20562157af1073a` | bak: backup duplicate of config.toml, 7684 bytes |
| `voice/voice-improve/config.toml.bak-20261123-merged` | duplicate or undo copy | 1 | 3.0 KB |  | `9abc8985f35c55c98a94130d482941b298bebfd62c10fc1079762403a2cfed87` | bak: backup duplicate of config.toml, 3099 bytes |
| `voice/voice-improve/config.toml.bak-20261123-n2` | duplicate or undo copy | 1 | 5.3 KB |  | `d2fdfcc4c901e0087c9b69ffe49120c45afadc828cfe87355a0af08a7bb78d2f` | bak: backup duplicate of config.toml, 5414 bytes |
| `voice/voice-improve/config.toml.bak-20261123-rwc` | duplicate or undo copy | 1 | 4.7 KB |  | `33e25dc8675c23d9a7a6a36a73ef2c0cd19bf609477fa42d9ebcfe0b61421861` | bak: backup duplicate of config.toml, 4851 bytes |
| `voice/voice-improve/config.toml.bak-20261123-win` | duplicate or undo copy | 1 | 7.4 KB |  | `f52a0aa49eec1ab3d75c3b5089a79ed03de5db6f73503c4fdfd4ef246f4acdf8` | bak: backup duplicate of config.toml, 7579 bytes |
| `voice/voice-improve/config.toml.bak-merged` | duplicate or undo copy | 1 | 3.0 KB |  | `9abc8985f35c55c98a94130d482941b298bebfd62c10fc1079762403a2cfed87` | bak: backup duplicate of config.toml, 3099 bytes |
| `voice/voice-improve/data/day0.tar` | other | 1 | 15.2 MB |  | `f62c4d83c796e1ece347ff6c843f44c3a20ca4638e92a5f3ee1ef474daa89fdd` | archive: archive, 15912960 bytes |
| `voice/voice-improve/eval/baseline.py.bak-20261122-hdr` | duplicate or undo copy | 1 | 24.8 KB |  | `5ffb4415e53984a42a8a08e7aa78a2dbe8be961897bd460d73184713ab6a3443` | bak: backup duplicate of baseline.py, 25445 bytes |
| `voice/voice-improve/eval/locked/content/l_rw.jsonl` | other | 1 | 23.5 KB | 81 lines | `ee8ec8c86bf6b29dbdea2393d48eaf5148b3782653da224ce95de8815c342f80` | dataset: locked rewriter set built from his dictated sessions: 81 lines with raw/src/prev text; hashes stay in eval/locked/MANIFEST.json; 24107 bytes |
| `voice/voice-improve/eval/sets/grader/words` | duplicate or undo copy | 1 | 2.4 MB |  | `be41ad97963bf8dabedd5871d5d691596175269d540956b0f9965a885c2bbab9` | third-party: byte-identical to macOS /usr/share/dict/words (web2 list, 235976 lines, cmp checked); restore from the OS; 2493885 bytes |
| `voice/voice-improve/eval/sets/rw_gate.json` | private text data | 1 | 32.6 KB | 6 keys | `1770d946e8756c625b7cd5ac0796a83d462f254f344c3c7f6753019e5b42d57c` | dataset: rewriter gate set built from his dictated sessions: 94 items with raw/src/prev/old_out text of his speech, 21 Nov 2026; 33388 bytes |
| `voice/voice-improve/eval/tests/test_v2_baseline.py.bak-20261122-hdr` | duplicate or undo copy | 1 | 3.9 KB |  | `ac2d7beb793932da3f1350eda12d9b4e1c8eb214c03dc15e31283bcfb4f574bb` | bak: backup duplicate of test_v2_baseline.py, 4012 bytes |
| `voice/voice-improve/nightly.sh.bak-20261122-v5hook` | duplicate or undo copy | 1 | 1.9 KB |  | `f21796c99e5d47ffdfbb0ac81d2628db99dfc227aa1084dba0a5bc5a058980e5` | bak: backup duplicate of nightly.sh, 1912 bytes |
| `voice/voice-improve/nightly.sh.bak-20261123-n2` | duplicate or undo copy | 1 | 2.3 KB |  | `c919276c5520b51d866e0f583aacb5a151405b22eace985a70d2b98817652abd` | bak: backup duplicate of nightly.sh, 2364 bytes |
| `voice/voice-improve/ops/mic_push.log` | runtime log | 1 | 7.0 KB | 54 lines | `d56db8cfd098b410c0d9db2c2e501ee72e369493c8256d94ea060df001ac54e7` | log: mic uploader counter log 22 Nov 2026: 54 JSON lines, session ids and byte counts; 7126 bytes |
| `voice/voice-improve/ops/push.sh.bak-20261122-rev` | duplicate or undo copy | 1 | 1.0 KB |  | `8eb4ecfff6971c5ecbdca822785ff2a9d059660a861df67d6765061cf7382dd9` | bak: backup duplicate of push.sh, 1036 bytes |
| `voice/voice-improve/pc/coach_tasks.ps1.bak-20261123-v3b1` | duplicate or undo copy | 1 | 800 B |  | `2f9413cd361cbe185532ff4f762b2356c1adab14589b5b393303ec8218cba2a7` | bak: backup duplicate of coach_tasks.ps1, 800 bytes |
| `voice/voice-improve/pc/install_night_20261123.ps1.bak-20261123-crash` | duplicate or undo copy | 1 | 950 B |  | `d391cf53520f213b650fcaa4e175907657e74e76159773f5e21cc2b26e6058be` | bak: backup duplicate of install_night_20261123.ps1, 950 bytes |
| `voice/voice-improve/queue/night_pull.sh.bak-20261123-crash` | duplicate or undo copy | 1 | 498 B |  | `e0e0246551282a4dc9c473a1044452f1dece167b0fcca719ea998c3b91a52c32` | bak: backup duplicate of night_pull.sh, 498 bytes |
| `voice/voice-improve/queue/night_run.py.bak-20261123-crash` | duplicate or undo copy | 1 | 16.9 KB |  | `be522469d34dd2db572cefe167ebe08683ef38e0ab890519554f08193c95a02e` | bak: backup duplicate of night_run.py, 17290 bytes |
| `voice/voice-improve/queue/night_run.sh.bak-20261123-crash` | duplicate or undo copy | 1 | 1.2 KB |  | `6abb3530060bedca82d256d5a3ae1df9fe5ea5b5a5e655c284a9ac24460b375d` | bak: backup duplicate of night_run.sh, 1180 bytes |
| `voice/voice-improve/queue/run.py.bak-20261122-ap` | duplicate or undo copy | 1 | 25.3 KB |  | `f5e6793d3724202f4d59856c4ae4b747aaf3dd1f426087fa3af6692a7b90707a` | bak: backup duplicate of run.py, 25862 bytes |
| `voice/voice-improve/queue/run.py.bak-20261122-v5hook` | duplicate or undo copy | 1 | 22.5 KB |  | `c16d18435df905fd9ae3ddcc4638c5ee0e429b002af423ff62a6239a16110889` | bak: backup duplicate of run.py, 23063 bytes |
| `voice/voice-improve/queue/run.py.bak-20261123-n2` | duplicate or undo copy | 1 | 29.5 KB |  | `5403b71a38041dc18e38e8983fb246c3b76b47cf6ad9c1b4fb1af93c3e57accc` | bak: backup duplicate of run.py, 30181 bytes |
| `voice/voice-improve/queue/run.py.bak-20261123-n2b` | duplicate or undo copy | 1 | 32.6 KB |  | `186e0e7b684086ce76c6692556e97d66492a70735fed5ab2591abcaa56fca752` | bak: backup duplicate of run.py, 33351 bytes |
| `voice/voice-improve/queue/run.py.bak-20261123-v3b1` | duplicate or undo copy | 1 | 29.9 KB |  | `412a91acae11b061ce1ce517d7baacdf99efd64fc250681358928e7e7f31cd72` | bak: backup duplicate of run.py, 30641 bytes |
| `voice/voice-improve/queue/tests/test_merged.py.bak-20261123-merged` | duplicate or undo copy | 1 | 4.0 KB |  | `b311cd7e52d3c2a91a492807dca15f0e72262de002f04aaa1d39d0966c502dfc` | bak: backup duplicate of test_merged.py, 4091 bytes |
| `voice/voice-improve/queue/tests/test_merged.py.bak-20261123-rwc` | duplicate or undo copy | 1 | 4.0 KB |  | `94f07bfbfec281e0f81964fc72ccdc0dc67b250ecffd9f08f2b49c6c15faf749` | bak: backup duplicate of test_merged.py, 4096 bytes |
| `voice/voice-improve/queue/tests/test_merged.py.bak-20261123-v3b1` | duplicate or undo copy | 1 | 4.1 KB |  | `9373b2e019e6bb2339af83a1c0f3ecaf1040e20019b3bb4f44d80fd7c75edfd7` | bak: backup duplicate of test_merged.py, 4244 bytes |
| `voice/voice-improve/queue/tests/test_merged.py.bak-20261123-win` | duplicate or undo copy | 1 | 9.5 KB |  | `2a96f78a4ce87a34961d5d0a94f9c09d5f3025ef835b69f818093c9ec992487e` | bak: backup duplicate of test_merged.py, 9759 bytes |
| `voice/voice-improve/queue/tests/test_run.py.bak-20261122-ap` | duplicate or undo copy | 1 | 9.7 KB |  | `8da430af8fd7a879982b01b1753388eb8a191e75c0516b002072126ec6a0ecb0` | bak: backup duplicate of test_run.py, 9910 bytes |
| `voice/voice-improve/queue/tests/test_run.py.bak-20261123-merged` | duplicate or undo copy | 1 | 9.8 KB |  | `ca97f87ef3da2bd4fd400750979faf43c63d5bfb6018a34954e19324f3da1704` | bak: backup duplicate of test_run.py, 10027 bytes |
| `voice/voice-improve/queue/tests/test_voice_unload.py.bak-20261123-fix` | duplicate or undo copy | 1 | 5.9 KB |  | `4899b9b8427ce60e585f7a083152c33db480de70a5d56aac9211003b9f1691db` | bak: backup duplicate of test_voice_unload.py, 6006 bytes |
| `voice/voice-improve/queue/voice_unload.py.bak-20261123-crash` | duplicate or undo copy | 1 | 14.6 KB |  | `e41b09fd5711977b4004a6538707225b4bb90200e2876fe9eec46557d0fe3c94` | bak: backup duplicate of voice_unload.py, 14904 bytes |
| `voice/voice-improve/queue/voice_unload.py.bak-20261123-fix` | duplicate or undo copy | 1 | 13.2 KB |  | `7f883d781643c7a15be2968427b0493d250ff6bab19ae95a2358b6d2916bae24` | bak: backup duplicate of voice_unload.py, 13554 bytes |
| `voice/voice-improve/reports/V4-review.md.bak-20261122-privacy` | duplicate or undo copy | 1 | 7.4 KB |  | `5458f2c7fc43650d076380208192bf071471a944d8aeeef98e52f0b6b9de13f1` | bak: backup duplicate of V4-review.md, 7527 bytes |
| `voice/voice-improve/rw/common.py.bak-20261123-n2` | duplicate or undo copy | 1 | 2.2 KB |  | `9594978635b53133dd0412226df4470335188b0d08aa576be2d94b0607f366cd` | bak: backup duplicate of common.py, 2257 bytes |
| `voice/voice-improve/rw/cycle.py.bak-20261123-n2` | duplicate or undo copy | 1 | 7.9 KB |  | `eb644886a1e77b696a3fdb1c16d2c549224e5dda202dc7f2688206fe3183945f` | bak: backup duplicate of cycle.py, 8130 bytes |
| `voice/voice-improve/rw/data.py.bak-20261123-n2` | duplicate or undo copy | 1 | 7.2 KB |  | `59458b97460ed73377ceb2e79ad30eb9effa8e4711c6fd98998c6423e8b3f829` | bak: backup duplicate of data.py, 7397 bytes |
| `voice/voice-improve/rw/decision.py.bak-20261123-n2` | duplicate or undo copy | 1 | 4.3 KB |  | `8d029400e7cc17b8f6819c5843136aff6e275046003c0b0dbd47649dc4ea23fd` | bak: backup duplicate of decision.py, 4360 bytes |
| `voice/voice-improve/rw/decision.py.bak-20261123-rw` | duplicate or undo copy | 1 | 4.3 KB |  | `8d029400e7cc17b8f6819c5843136aff6e275046003c0b0dbd47649dc4ea23fd` | bak: backup duplicate of decision.py, 4360 bytes |
| `voice/voice-improve/rw/evalgen.py.bak-20261123-fix` | duplicate or undo copy | 1 | 4.1 KB |  | `f353b101394aad1dababc7e2354ff47ebbc56aa3080bd5b52a80241a5c794108` | bak: backup duplicate of evalgen.py, 4175 bytes |
| `voice/voice-improve/rw/judge.py.bak-20261123-n2` | duplicate or undo copy | 1 | 5.2 KB |  | `adcaf06a23cc282c0e7bf6975a4ef43b0441254594cf0a1baf2e1d97cd1b03be` | bak: backup duplicate of judge.py, 5302 bytes |
| `voice/voice-improve/rw/teacher_voice.py.bak-20261123-n2` | duplicate or undo copy | 1 | 6.9 KB |  | `4a2229b4def185ae4238d5011f3c1b34bf690ee73b766bb1625de3769d50aa53` | bak: backup duplicate of teacher_voice.py, 7095 bytes |
| `voice/voice-improve/rw/train_cycle.py.bak-20261123-rwc` | duplicate or undo copy | 1 | 6.2 KB |  | `40255a169aaaed8b583aa55517c73320ada127bf9588b58eeb5f61dcd6bca8fd` | bak: backup duplicate of train_cycle.py, 6397 bytes |
| `voice/voice-improve/tts/train_tts.py.bak-20261123-fix` | duplicate or undo copy | 1 | 19.5 KB |  | `ea0ecc02ce161b2f74d185ce496ab3ca12e27e1c34d775437e9250910c4ec747` | bak: backup duplicate of train_tts.py, 20001 bytes |
| `voice/voice-live/bench/ref/2026-11-21_18-04-08.json` | private text data | 1 | 774 B | 34 items | `872c2bc2ddfb8cd86f35f5cc881119fa1be3cd3c559e2921be2c290ddc95334a` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_18-04-08, 774 bytes |
| `voice/voice-live/bench/ref/2026-11-21_18-46-53.json` | private text data | 1 | 462 B | 21 items | `0098cac48fcfc2c619ec3286b24226d6121fe61c1a757ccfda74aa2465a5182b` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_18-46-53, 462 bytes |
| `voice/voice-live/bench/ref/2026-11-21_18-48-33.json` | private text data | 1 | 2.3 KB | 103 items | `de07704e68400749d78db585f5cd69c990a1b4e714950cf4f953351de835c63d` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_18-48-33, 2388 bytes |
| `voice/voice-live/bench/ref/2026-11-21_18-50-07.json` | private text data | 1 | 1.8 KB | 80 items | `fc9b52abbd7cd1617827df8878ae9c416d09d3868f9c5a26ce195256df72634b` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_18-50-07, 1860 bytes |
| `voice/voice-live/bench/ref/2026-11-21_18-51-06.json` | private text data | 1 | 2.9 KB | 128 items | `7790f9a1a6651abe0fda45854fefb7e2d5bdbc203b8cc6a07677df392c7e8b42` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_18-51-06, 2952 bytes |
| `voice/voice-live/bench/ref/2026-11-21_19-59-06.json` | private text data | 1 | 1.4 KB | 62 items | `8f35e2588d3931627e3574f450771bf902c4ceb169927c87153911be040d1bb6` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_19-59-06, 1430 bytes |
| `voice/voice-live/bench/ref/2026-11-21_20-00-04.json` | private text data | 1 | 617 B | 28 items | `23fbd1591a9ae5f82d60e9869e31b2294fdc9aa3cef7ad705793b10a892c0472` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_20-00-04, 617 bytes |
| `voice/voice-live/bench/ref/2026-11-21_20-01-04.json` | private text data | 1 | 404 B | 19 items | `e7e54142cbe5e9b00df723dc57ff9067437e051b7d7fd9cb9751a3013130cf8d` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_20-01-04, 404 bytes |
| `voice/voice-live/bench/ref/2026-11-21_20-01-25.json` | private text data | 1 | 2 B |  | `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_20-01-25, 2 bytes |
| `voice/voice-live/bench/ref/2026-11-21_20-01-57.json` | private text data | 1 | 1.3 KB | 59 items | `d011c9dc88e05c06efe06f6e703f6014b243142244cca60597fd1dccda03486e` | transcript: word timings (ASR words with times) of his 21 Nov session 2026-11-21_20-01-57, 1319 bytes |
| `voice/voice-live/bench/runs/o1_after.log` | runtime log | 1 | 3.3 KB | 37 lines | `e938022539f5e66d4f65d60dbcfc87fed0fd7b6efcd0af6803c701d24153fd22` | log: runtime server or batch log 21 Nov 2026, 3379 bytes |
| `voice/voice-live/bench/runs/o1_batch1.log` | runtime log | 1 | 6.7 KB | 76 lines | `7bd2e9cb9c63c11243adae6374c69bdd8c5048e73ff8f7e255b7118b45bac998` | log: runtime server or batch log 21 Nov 2026, 6823 bytes |
| `voice/voice-live/bench/runs/o1_batch2.log` | runtime log | 1 | 6.8 KB | 74 lines | `02ed1da0d6209b3d7dd0aafc324c4ec30812a3db3913f4001e9cde20c9be4ef2` | log: runtime server or batch log 21 Nov 2026, 6927 bytes |
| `voice/voice-live/live/guard.py.bak-20261121-o2` | duplicate or undo copy | 1 | 5.0 KB |  | `1ddc362ff8a0d9b7c6ae1232e2e34c8b0b93dcd59eea19efa9fca165aa1e10d8` | bak: backup duplicate of guard.py, 5077 bytes |
| `voice/voice-live/live/live.py.bak-20261121-asr` | duplicate or undo copy | 1 | 46.9 KB |  | `ad6a2494de91eb5b3f3495edae6680bf26f48b5982fbb009666bbb452d79d66c` | bak: backup duplicate of live.py, 48011 bytes |
| `voice/voice-live/live/live.py.bak-20261121-o1` | duplicate or undo copy | 1 | 41.1 KB |  | `007617a7d7f95947010642d80f98c84c93cb0f42a1c205d0fb601755d95836f9` | bak: backup duplicate of live.py, 42043 bytes |
| `voice/voice-live/live/live.py.bak-20261121-o2` | duplicate or undo copy | 1 | 45.3 KB |  | `aa0ec56dd02fdc2b05adea6863ead0f7e0f1cc5cfe638b444e054d8742cc21b4` | bak: backup duplicate of live.py, 46395 bytes |
| `voice/voice-live/live/live.py.bak-20261121-o3` | duplicate or undo copy | 1 | 45.4 KB |  | `6a39480b07c9ca25506aa5814ff10505d3239172c3e2a4b80f59fea6b23e4f9f` | bak: backup duplicate of live.py, 46470 bytes |
| `voice/voice-live/live/live.py.bak-20261121-o3b` | duplicate or undo copy | 1 | 46.6 KB |  | `06635db949118c6483481071f7b3f0f232f166519950ddcf93eb15e061e2be6e` | bak: backup duplicate of live.py, 47727 bytes |
| `voice/voice-live/live/live.py.bak-20261122-capture` | duplicate or undo copy | 1 | 47.1 KB |  | `0ef491ab5042f6ea3ceb75f4d8b39417f33f6b3b25d9a9de9385609c9a6f453a` | bak: backup duplicate of live.py, 48242 bytes |
| `voice/voice-live/live/live.py.bak-20261122-early` | duplicate or undo copy | 1 | 48.5 KB |  | `02f09be57a9d58ea88530581e231f3e3a981cbd1d7b0f49b918241a8f2ee3f3a` | bak: backup duplicate of live.py, 49670 bytes |
| `voice/voice-live/live/panel.py.bak-20261121-o1` | duplicate or undo copy | 1 | 3.1 KB |  | `a5a6e150f5fce8e76d9920d81715d8730286f303906744e2e3b6a195619251de` | bak: backup duplicate of panel.py, 3193 bytes |
| `voice/voice-live/live/panel.py.bak-20261121-o3` | duplicate or undo copy | 1 | 3.5 KB |  | `d0792379e723d3a36e28b5c9183e7e1203865af739e86d0cdb7fbfa046ef9209` | bak: backup duplicate of panel.py, 3575 bytes |
| `voice/voice-live/live/practice.html.bak-20261121-o3` | duplicate or undo copy | 1 | 7.4 KB |  | `b404304f75af8613d37ff4b3cc0a833d08112e132fbc463d3ea652c7e1ca9fb4` | bak: backup duplicate of practice.html, 7589 bytes |
| `voice/voice-live/live/practice.html.bak-20261121-o3c` | duplicate or undo copy | 1 | 7.7 KB |  | `6f75d0229ee600d26b1cb6069f6ceba8bfdbae3e257f18e6f2329b5ea5ccea40` | bak: backup duplicate of practice.html, 7866 bytes |
| `voice/voice-live/live/practice.html.bak-20261125-labels` | private text data | 1 | 7.7 KB |  | `9bae760d7e25d04e430224e51fb31f9fc9ffd0b62e8122b2122267c122babcba` | bak: backup duplicate of practice.html, 7864 bytes |
| `voice/voice-live/live/practice.py.bak-20261121-o3` | duplicate or undo copy | 1 | 7.9 KB |  | `5fb35c0d734f9013299558815717cf5a16bad6be6516e084104ad2c7388c603e` | bak: backup duplicate of practice.py, 8057 bytes |
| `voice/voice-live/live/practice.py.bak-20261121-o3c` | duplicate or undo copy | 1 | 12.0 KB |  | `69e813655c1b0d176f7c36518b4545286fbc9ff6ca2276b149fe6c5f07a70dbd` | bak: backup duplicate of practice.py, 12289 bytes |
| `voice/voice-live/live/practice.py.bak-20261125-labels` | private text data | 1 | 12.4 KB |  | `073aae255ba686b1abee55aac612f2f4ca54b9033bb2e0c07925e2c7bc44fb8d` | bak: backup duplicate of practice.py, 12700 bytes |
| `voice/voice-live/live/rewrite.py.bak-20261121-o2` | duplicate or undo copy | 1 | 3.4 KB |  | `90040712db635bea3de6c15df889c3c81100e949bc806a1126a2b190b21c81af` | bak: backup duplicate of rewrite.py, 3526 bytes |
| `voice/voice-live/live/stream.py.bak-20261121-o1` | duplicate or undo copy | 1 | 47.1 KB |  | `753305f4dfc3b2640576f71a3462a8c9df71615c75a9efb696d76edd8613148f` | bak: backup duplicate of stream.py, 48244 bytes |
| `voice/voice-live/live/stream.py.bak-20261121-o2` | duplicate or undo copy | 1 | 55.3 KB |  | `8c9eb760f3a640616f5df79d6f472e08378132444371bf9e6c8350bde3a065e8` | bak: backup duplicate of stream.py, 56608 bytes |
| `voice/voice-live/live/stream.py.bak-20261121-o3` | duplicate or undo copy | 1 | 56.0 KB |  | `73d7f0328254f3ea669ec1d19ad45c8eead159bda032bd5f3058b07753e86b87` | bak: backup duplicate of stream.py, 57311 bytes |
| `voice/voice-live/live/stream.py.bak-20261122-capture` | duplicate or undo copy | 1 | 56.4 KB |  | `09d2ce76990d81d334e8d077ff154bb6bdd9a9055933689fb3b6eee048312c9a` | bak: backup duplicate of stream.py, 57789 bytes |
| `voice/voice-live/live/stream.py.bak-20261122-early` | duplicate or undo copy | 1 | 56.6 KB |  | `987e66e4bd8334de20a473f8a782da2e89c48c5b059622bf088b8b4462c0ae68` | bak: backup duplicate of stream.py, 57958 bytes |
| `voice/voice-live/live/tts_remote.py.bak-20261122-early` | duplicate or undo copy | 1 | 12.2 KB |  | `4a47079ac3d88058252776c3ac7269692e755d1806f873fe80ab01d1579cae13` | bak: backup duplicate of tts_remote.py, 12515 bytes |
| `voice/voice-live/local-rw/srv06.log` | runtime log | 1 | 19.1 KB | 286 lines | `4039a03c82ec18bd96b5ba899260a8a936b594bae6708f31aea270dd74d273d2` | log: runtime server or batch log 21 Nov 2026, 19527 bytes |
| `voice/voice-live/local-rw/srv_proxy.log` | runtime log | 1 | 19.1 KB | 286 lines | `6bbe022e224338f1ea09f6ec2ad45c8b97f257e695b62b499a86215bb58b13dc` | log: runtime server or batch log 21 Nov 2026, 19549 bytes |
| `voice/voice-live/newtts/tg.py.bak-20261121-argv` | duplicate or undo copy | 1 | 1.0 KB |  | `84fc254baf51790c31a081be7b110d2b9d856636d4d69f39319a36922bbf7a57` | bak: backup duplicate of tg.py, 1058 bytes |
| `voice/voice-live/newtts/tg.py.bak-20261122-nodm` | duplicate or undo copy | 1 | 1.7 KB |  | `6653da379d6ea75db237d1be05eb60adcec44b0b7bd144e43ef20217995cfba8` | bak: backup duplicate of tg.py, 1694 bytes |
| `voice/voice-live/newtts/tg.py.bak-20261122-route` | duplicate or undo copy | 1 | 1.2 KB |  | `57db5d50a2ac4ed5113182bbb95fca9ec655228a7e88cb0cd924682dc7f54de7` | bak: backup duplicate of tg.py, 1266 bytes |
| `voice/voice-live/newtts/owner_ref_dictation_long.txt` | audio | 1 | 218 B | 1 lines | `7a140dc152dbfa527642df62a4c28fb3b69e744a764488285f7155be4f4e56e1` | transcript: transcript of his reference dictation recording (218 bytes); 218 bytes |
| `voice/voice-live/pc/asr_server.py.bak-20261121-review` | duplicate or undo copy | 1 | 5.3 KB |  | `f910cfef6599f95b12acced0a15b47ef2016b76476245e4be46265ed9ef3069d` | bak: backup duplicate of asr_server.py, 5379 bytes |
| `voice/voice-live/pc/asr_server.py.bak-20261122-capture` | duplicate or undo copy | 1 | 4.1 KB |  | `d8439bcce074aca1a6259e42bb8be05173ea7617d5c80ff65d7adf10ffa395d2` | bak: backup duplicate of asr_server.py, 4158 bytes |
| `voice/voice-live/pc/install_tasks.ps1.bak-20261121-asr` | duplicate or undo copy | 1 | 1.6 KB |  | `bb6dc95e0e204105be9c16d0841f1166342c2f4df73bbdb2c7319e72c18eda46` | bak: backup duplicate of install_tasks.ps1, 1681 bytes |
| `voice/voice-live/pc/rw_proxy.py.bak-20261121-review` | duplicate or undo copy | 1 | 5.6 KB |  | `aaa251eda1034618d6d053e9a24ccb1923129a5f4bebf4f46321ad9a3f932bef` | bak: backup duplicate of rw_proxy.py, 5778 bytes |
| `voice/voice-live/pc/rw_proxy.py.bak-20261122-capture` | duplicate or undo copy | 1 | 3.2 KB |  | `9ef334da68efbcdc0d19360bd3159a53954d829844691c60d13e261ea2f461f3` | bak: backup duplicate of rw_proxy.py, 3235 bytes |
| `voice/voice-live/pc/vl_tts_server.py.bak-20261121-review` | duplicate or undo copy | 1 | 13.2 KB |  | `e8f450cebf5d2e9559e02d56435f5c83e8d6b2df8fa668972a2a24941a606804` | bak: backup duplicate of vl_tts_server.py, 13489 bytes |
| `voice/voice-live/pc/vl_tts_server.py.bak-20261122-capture` | duplicate or undo copy | 1 | 9.0 KB |  | `d92e3b759adc595ac409048a93c96ea9a117f69b80056ae1a3fd1c7691f06d4a` | bak: backup duplicate of vl_tts_server.py, 9230 bytes |
| `voice/voice-live/record.sh.old_21nov` | duplicate or undo copy | 1 | 1.5 KB |  | `5172d9b4368a66345532c685d74a16c2993d89e0cf58cb717c5b0640bfd294bb` | bak: backup duplicate of record.sh, 1562 bytes |
| `voice/voice-live/samples/bake_qwen3fast_standin.wav` | audio | 1 | 300.0 KB |  | `b6ffb9f697b8db1b0a94fba0404e045d392d4decc845fb9f16bb7530ec7b4197` | audio: audio recording or render, 307244 bytes |
| `voice/voice-live/samples/bake_qwen3fast_owner_long.wav` | audio | 1 | 378.8 KB |  | `cca34790086577944a1129902a6ddb240d55bc6a53e261a61f85b44ca09e13d4` | audio: audio recording or render, 387884 bytes |
| `voice/voice-live/samples/bake_qwen3fast_owner_short.wav` | audio | 1 | 360.0 KB |  | `3ca317d02adc3dac01e1dceb0aed2ac657561d706ed590ed0dd9204c940605f0` | audio: audio recording or render, 368684 bytes |
| `voice/voice-live/samples/dsm_sample.wav` | audio | 1 | 292.5 KB |  | `09a018414aeb8fab915ea139010826d593133fdc6a3513f6cfcd3171072922a2` | audio: audio recording or render, 299564 bytes |
| `voice/voice-live/samples/gen.log` | runtime log | 1 | 1.4 KB | 27 lines | `4e8ce5b3eb33c14beefcd7e4e01a1517bda1b1d409e204fc26cb5049255c9e0e` | log: sample generation log, 1413 bytes |
| `voice/voice-live/samples/myvoice_kyutai075_long_a.wav` | audio | 1 | 543.8 KB |  | `5a931afefa13e48d00e60dfcef3909af4c413ee8504cca462259963eb650614b` | audio: audio recording or render, 556844 bytes |
| `voice/voice-live/samples/myvoice_kyutai075_long_b.wav` | audio | 1 | 495.0 KB |  | `d46be10dc440543229f3914c8bfbcc18b5541f74cb63695b51c2ffc4a0ae7797` | audio: audio recording or render, 506924 bytes |
| `voice/voice-live/samples/myvoice_kyutai075_long_c.wav` | audio | 1 | 408.8 KB |  | `cb21d823a6db0edf03a2c44ca6a9f70ad2718fa29962f84072459e26df8bc748` | audio: audio recording or render, 418604 bytes |
| `voice/voice-live/samples/myvoice_kyutai075_short_a.wav` | audio | 1 | 588.8 KB |  | `e611288c331fb44b7a114cb8b249517a882d52489073d45364347d997e284525` | audio: audio recording or render, 602924 bytes |
| `voice/voice-live/samples/myvoice_kyutai075_short_b.wav` | audio | 1 | 600.0 KB |  | `07223f91e06d8a7a7d7d55c902be9dc5f32a509ccbe05503bdb7b851cb335a57` | audio: audio recording or render, 614444 bytes |
| `voice/voice-live/samples/myvoice_kyutai075_short_c.wav` | audio | 1 | 450.0 KB |  | `752e672fe3f170c917b8d97f3957dbb97d6147ee9b89568f312c186033544571` | audio: audio recording or render, 460844 bytes |
| `voice/voice-live/samples/myvoice_qwen3tts06fast_long_a.wav` | audio | 1 | 435.0 KB |  | `6a07c0737fb7b40cd18910a0a33fc86a07630b8c5fda7b9b5110156db382666d` | audio: audio recording or render, 445484 bytes |
| `voice/voice-live/samples/myvoice_qwen3tts06fast_long_b.wav` | audio | 1 | 495.0 KB |  | `fceb7295a3dbdede203a046beba27ab0aba46fb1ccfae9efb0ee818d19a3eac6` | audio: audio recording or render, 506924 bytes |
| `voice/voice-live/samples/myvoice_qwen3tts06fast_long_c.wav` | audio | 1 | 390.0 KB |  | `4c62224b7325f74df22260e3b9dfee8fb039b2e744b5f6977f366df9a904e40f` | audio: audio recording or render, 399404 bytes |
| `voice/voice-live/samples/myvoice_qwen3tts06fast_short_a.wav` | audio | 1 | 420.0 KB |  | `8ee95d8927e8ca60d517df429841da3d5147f8a1477b6dc367ddd5549471edc7` | audio: audio recording or render, 430124 bytes |
| `voice/voice-live/samples/myvoice_qwen3tts06fast_short_b.wav` | audio | 1 | 435.0 KB |  | `74f33047c7996454150d6a5e65bc20c9d119c83aefc94121afab94ea07ccfaef` | audio: audio recording or render, 445484 bytes |
| `voice/voice-live/samples/myvoice_qwen3tts06fast_short_c.wav` | audio | 1 | 367.5 KB |  | `489264cea5e5f0ab125ea2e86a1c991efb865060c35f5a4c9c0b8ffdb7d05979` | audio: audio recording or render, 376364 bytes |
| `voice/voice-live/samples/myvoice_voxcpm2_a.wav` | audio | 1 | 1.1 MB |  | `8933b87eafde4249be9b493ac54c4010f5bf23ec3d461a69d48a386a9b273dcd` | audio: audio recording or render, 1167404 bytes |
| `voice/voice-live/samples/myvoice_voxcpm2_b.wav` | audio | 1 | 1.2 MB |  | `c0e681a169f929f1ada6c40cb00b1305271fce22271b19d256fa589774589be9` | audio: audio recording or render, 1290284 bytes |
| `voice/voice-live/samples/myvoice_voxcpm2_c.wav` | audio | 1 | 930.0 KB |  | `e93b2fe68ffbecda0f986cd39f87a1b400d87fd1247e80213031c87b13bf8dd9` | audio: audio recording or render, 952364 bytes |
| `voice/voice-live/samples/myvoice_voxcpm2fast_a.wav` | audio | 1 | 900.0 KB |  | `3b1bc4b1fb238d421cb5ec4bccebc56c06d142b797cf9f2cc411a988ae59a852` | audio: audio recording or render, 921644 bytes |
| `voice/voice-live/samples/myvoice_voxcpm2fast_b.wav` | audio | 1 | 1.1 MB |  | `63537c3fd5037a95e143c5378135bf51863d0a62b9a85663ef383ee23e8d1c8b` | audio: audio recording or render, 1182764 bytes |
| `voice/voice-live/samples/myvoice_voxcpm2fast_c.wav` | audio | 1 | 870.0 KB |  | `d606ad7e00473e8e3e05e0f15628cc89f6c06d4816469f1b0751958b980067b5` | audio: audio recording or render, 890924 bytes |
| `voice/voice-live/samples/pocket_alba.wav` | audio | 1 | 236.3 KB |  | `0f865a9e25e1ccce954cc70163e1b10b7779ca523e855ae9c73d6d46495efb3f` | audio: audio recording or render, 241964 bytes |
| `voice/voice-live/samples/pocket_alba_presetvoice.wav` | audio | 1 | 232.5 KB |  | `9b034a0cb7688364295623b6f83538c1b9df55e1f0684ca320a6a4e80fc8306e` | audio: audio recording or render, 238124 bytes |
| `voice/voice-live/samples/pocket_anna.wav` | audio | 1 | 303.8 KB |  | `45289b0f0692f3131a581d4b1f1c2f2b88bcd297fc9a7610038d0ab3e962a57d` | audio: audio recording or render, 311084 bytes |
| `voice/voice-live/samples/pocket_azelma.wav` | audio | 1 | 303.8 KB |  | `b197d784dd992abf20a0bec348e79d798d464b1c52bfc975aefe2694933cc26b` | audio: audio recording or render, 311084 bytes |
| `voice/voice-live/samples/pocket_bill_boerst.wav` | audio | 1 | 285.0 KB |  | `80da875a80647f2d2f76aaea166201c3eb3c7d19094358e58de0a8db945cace2` | audio: audio recording or render, 291884 bytes |
| `voice/voice-live/samples/pocket_caro_davy.wav` | audio | 1 | 345.0 KB |  | `df217073dddf40fb1a33adb0307ee26c676dd1d5a49a070657da1296df3a5aea` | audio: audio recording or render, 353324 bytes |
| `voice/voice-live/samples/pocket_charles.wav` | audio | 1 | 296.3 KB |  | `e246a1b7b5030887ceafe45e645e8a3a8a1b07a4137d0aada8fd3a43aac713f8` | audio: audio recording or render, 303404 bytes |
| `voice/voice-live/samples/pocket_cosette.wav` | audio | 1 | 240.0 KB |  | `ac73ef51d35e3115cd948a6ed1b6a3ed1e746b973be1556f830d5c0f1061ad84` | audio: audio recording or render, 245804 bytes |
| `voice/voice-live/samples/pocket_daan.wav` | audio | 1 | 288.8 KB |  | `ec8babe45a972fbb3a319032cad9a7b0c6c37ae3390e380d9ac4e4f983d49a44` | audio: audio recording or render, 295724 bytes |
| `voice/voice-live/samples/pocket_eponine.wav` | audio | 1 | 303.8 KB |  | `cc9225c26e5631efddf5702d9ce17edc44b8db2824d2126b398a4ad6df966c67` | audio: audio recording or render, 311084 bytes |
| `voice/voice-live/samples/pocket_estelle.wav` | audio | 1 | 236.3 KB |  | `92093c38f65f15b04321853fce991840e89385c3b7c10d5c7cef67225c035903` | audio: audio recording or render, 241964 bytes |
| `voice/voice-live/samples/pocket_eve.wav` | audio | 1 | 266.3 KB |  | `61cad3e72765ccee6750ec6a2376301ff3a654388bb949756c2c6971402cc9d0` | audio: audio recording or render, 272684 bytes |
| `voice/voice-live/samples/pocket_fantine.wav` | audio | 1 | 285.0 KB |  | `522bab286148c6563e9ecbcbd58649ffde3b9b86d8136701fa92e08ce999c911` | audio: audio recording or render, 291884 bytes |
| `voice/voice-live/samples/pocket_george.wav` | audio | 1 | 281.3 KB |  | `cd7cdf40188b712bc7efd0f4b19a33bd9a2c4e0f1067523dc39149be06b8752e` | audio: audio recording or render, 288044 bytes |
| `voice/voice-live/samples/pocket_giovanni.wav` | audio | 1 | 330.0 KB |  | `46ad26721f5007bf8fbda57a428e99538e5dbc8527fc4a4c12e1de4344b3ab28` | audio: audio recording or render, 337964 bytes |
| `voice/voice-live/samples/pocket_jane.wav` | audio | 1 | 288.8 KB |  | `e77e02b00fc944cd4c044ae80d9e1d2a06c816e124651f84465cf1cfa92455ae` | audio: audio recording or render, 295724 bytes |
| `voice/voice-live/samples/pocket_javert.wav` | audio | 1 | 412.5 KB |  | `e61554c239d84c22de38a25be3f812e8d10dcf51c9a3574a240f66abab592f93` | audio: audio recording or render, 422444 bytes |
| `voice/voice-live/samples/pocket_jean.wav` | audio | 1 | 243.8 KB |  | `3f173b3c2099d55b789f8258f06b8e54605ce69323ed75a0e5e6ebe64f7e0709` | audio: audio recording or render, 249644 bytes |
| `voice/voice-live/samples/pocket_juergen.wav` | audio | 1 | 225.0 KB |  | `f3f59330fea6c898bd130fcdfc37a7c6b561eff4802a0379c27641cf32272800` | audio: audio recording or render, 230444 bytes |
| `voice/voice-live/samples/pocket_lola.wav` | audio | 1 | 262.5 KB |  | `e3f3f09c25b24de62b29f16d2e63ac1c7dad5ed464cbafe38ddb8bc6255c724a` | audio: audio recording or render, 268844 bytes |
| `voice/voice-live/samples/pocket_marius.wav` | audio | 1 | 236.3 KB |  | `a25c5911441af2ad153c791832f248912bb07d2bf51f30a02befc9506942c1b4` | audio: audio recording or render, 241964 bytes |
| `voice/voice-live/samples/pocket_mary.wav` | audio | 1 | 266.3 KB |  | `1403704021a928057c2b30ac5ccda43b773ae569c1e88899b8d75a09aa7b8947` | audio: audio recording or render, 272684 bytes |
| `voice/voice-live/samples/pocket_michael.wav` | audio | 1 | 285.0 KB |  | `4d9867ddcb2141d238bf7e558fb36c87aac953f780f41a9d95f9f9a6362b72ec` | audio: audio recording or render, 291884 bytes |
| `voice/voice-live/samples/pocket_paul.wav` | audio | 1 | 296.3 KB |  | `1b4d5bd04ae61ad45fbc09cdf8739d2f9334bb9093d8286ad25a904628945248` | audio: audio recording or render, 303404 bytes |
| `voice/voice-live/samples/pocket_peter_yearsley.wav` | audio | 1 | 255.0 KB |  | `a991b7e7b7759364c03ad2df3aa5371d8439a0cdb2c85ddabc672995c47dd559` | audio: audio recording or render, 261164 bytes |
| `voice/voice-live/samples/pocket_rafael.wav` | audio | 1 | 285.0 KB |  | `25166e5ffe2266ee689a98e5208646936aa7696dc7652e48f62905f5e9915563` | audio: audio recording or render, 291884 bytes |
| `voice/voice-live/samples/pocket_stuart_bell.wav` | audio | 1 | 363.8 KB |  | `7ccf6ddbdf5ba46e38e2dd612cf441cc051e8589c850dda6fc0ac07fdf3ccd34` | audio: audio recording or render, 372524 bytes |
| `voice/voice-live/samples/pocket_vera.wav` | audio | 1 | 292.5 KB |  | `4f13b855fd396d7fd0f1e5cea933d373e21dc9de21b0cd49377868ea0403739f` | audio: audio recording or render, 299564 bytes |
| `voice/voice-live/samples/pocketclone_owner_long_a.wav` | audio | 1 | 382.5 KB |  | `247303b65531ed44a47cf111b37502c1152cc343891d0fe1968d032b6d6fd8d7` | audio: audio recording or render, 391724 bytes |
| `voice/voice-live/samples/pocketclone_owner_long_b.wav` | audio | 1 | 562.5 KB |  | `983dd17079137acf2bd2660453af42e5de33d95d902215f2f010968492adc829` | audio: audio recording or render, 576044 bytes |
| `voice/voice-live/samples/pocketclone_owner_long_c.wav` | audio | 1 | 390.0 KB |  | `8dd8bd226e937ce7ba81ba1137c36af2af12d6af79524ddce0e2dabdd066447c` | audio: audio recording or render, 399404 bytes |
| `voice/voice-live/samples/pocketclone_owner_short_a.wav` | audio | 1 | 510.0 KB |  | `ad471699e8d4aa9df4d2881d4e03d6429cd074ee33010b0e334a9f1b1f08b44f` | audio: audio recording or render, 522284 bytes |
| `voice/voice-live/samples/pocketclone_owner_short_b.wav` | audio | 1 | 622.5 KB |  | `e0078c46d217739efa8bdd6f8176038fb5a4a7b973d5c05147fc87f65bc167ea` | audio: audio recording or render, 637484 bytes |
| `voice/voice-live/samples/pocketclone_owner_short_c.wav` | audio | 1 | 416.3 KB |  | `b73de96e177147652fdacee242fac411d6b729befcc622aceaa2955f500123e5` | audio: audio recording or render, 426284 bytes |
| `voice/voice-live/samples/qwen3_clone_standin.wav` | audio | 1 | 288.8 KB |  | `4282044d448b6341d545a76040f22fa5ed5d6a6edf7dcf44eac23b60cb913614` | audio: audio recording or render, 295724 bytes |
| `voice/voice-live/samples/ref_dictation_long.wav` | audio | 1 | 1.2 MB |  | `af57bbfa2a531aec153d8bb0bcc9d3e2aa4558b72bbf56ed9c2902436df8d90f` | audio: audio recording or render, 1225480 bytes |
| `voice/voice-live/samples/ref_dictation_short.wav` | audio | 1 | 413.0 KB |  | `9a2b07a0b5b6af3de50353b7afe425bc7864b981f59f89dc5ca5fdfcc7c8da66` | audio: audio recording or render, 422922 bytes |
| `voice/voice-live/samples/say.wav` | audio | 1 | 131.3 KB |  | `89731fd45b2d6bc1847a98567c46485819172e25f69c56b300343136403c021c` | audio: audio recording or render, 134444 bytes |
| `voice/voice-live/samples/telegram_sent.json` | other | 1 | 1.8 KB | 11 keys | `121634149c46d83bba555170e18daf0bc6f9e0f50b03f4f90db4e2251ab80ff5` | runtime: Telegram send receipts for sample clips (message ids), 1826 bytes; 1826 bytes |
| `voice/voice-live/samples/tg_send_clones.py.bak-20261122-argv` | duplicate or undo copy | 1 | 4.0 KB |  | `f41cee4aa7dcc4fbbcd34733c6f6408adcabd90153a0dbfe40b3fa061f137e13` | bak: backup duplicate of tg_send_clones.py, 4079 bytes |
| `voice/voice-live/stream/rw_evalset.jsonl` | private text data | 1 | 61.8 KB | 175 lines | `40f8772760df8ad021d18b28b7dbc681d6c03d827f2743a271a9d6e676fd8463` | dataset: rewriter eval set built from his 21 Nov sessions: 175 lines with raw/src/prev/old_out text of his speech; 63249 bytes |
| `voice/voice-live/stream/swift/applestt` | other | 1 | 138.4 KB |  | `bba74ac98c9d5e0d879977acacec3ee1eecbec72670a9aa51f674b2746257885` | binary: compiled Mach-O from stream/swift/applestt.swift (141768 bytes); rebuild with swiftc; 141768 bytes |
| `voice/voice-live/stream/swift/probe` | other | 1 | 62.3 KB |  | `70c5d3687998cc0c91cd250fc77b37e94edc70455c44c53b55c3e76afd6ccb35` | binary: compiled Mach-O from stream/swift/probe.swift (63768 bytes); rebuild with swiftc; 63768 bytes |
| `voice/voice-live/stream/test/b1_16k.raw` | private text data | 1 | 1.6 MB |  | `17810e15ffa1f57f61eb545496beeb33464af40bb8ea1a38fb7f3902f38b3d7a` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/filler_a.wav` | audio | 1 | 281.3 KB |  | `60423868df7ba029b25fafa820aabb32d63d722ecdfc9214be65b6f0891ed10b` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/filler_b.wav` | audio | 1 | 183.8 KB |  | `1288155321185868eca317851b9f1e3511ac93e136cceaf9cbbaf59760fd5a58` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/filler_c.wav` | audio | 1 | 191.3 KB |  | `11a75650da0d74a61f64e6979b84b03c289a48c8510ab3963a09b51d3bc3390d` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/filler_d.wav` | audio | 1 | 41.3 KB |  | `81463c3e78eb4e1f0e6d9799184c24ace08f4d688fa51d19f319fc74efac7b97` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/filler_e.wav` | audio | 1 | 52.5 KB |  | `44582775a562294a3cda2559078508d64a33d56eb43b6850bd472860c876a488` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/filler_f.wav` | audio | 1 | 41.3 KB |  | `3589dd3bd46216eeafad4f479416ddbd422bf8d2c8b146e1b52491c483b479f1` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/mono60.aiff` | private text data | 1 | 2.3 MB |  | `f61dbf0bc71f4050e93ebfe706a0efacb0312f0581fa7d78034a6c0d7ce833ec` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/mono60.txt` | private text data | 1 | 912 B | 1 lines | `08a15e287cc78140f93aede0775dbe434b292412ab76433a1ba0f19f7491d311` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/mono60_16k.raw` | private text data | 1 | 1.7 MB |  | `d680ded8042a004d9534be9f7de2018877b8beba575931dc9cc9630f3a4bf42d` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/mono60_48k.wav` | audio | 1 | 5.0 MB |  | `514b4d30a7c4547a4f5cd406963e0c3d61455fc69d58ce29a74595d025235161` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/mono60_ref.txt` | private text data | 1 | 723 B | 1 lines | `a7134def08da83edac2c23cd453cb9bd0eee1ad78cf82c7ba5cb42776c436c8e` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/out_s2.wav` | audio | 1 | 13.8 MB |  | `1947d835384a87f71bdeda63f8921093a640a6c1d31b5cf93e3641a62f171eb4` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/out_s3.wav` | audio | 1 | 13.8 MB |  | `b4943bf2317d6f839f981a136b02256d8d73bfd388960e0677e5bf3edad82e7f` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/out_s4.wav` | audio | 1 | 10.2 MB |  | `e5ad6e98e7a8d9664a915917f1cb5fe8ad1eb8831805f3117e92513341cdb0d5` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/out_strip1.wav` | audio | 1 | 12.0 MB |  | `7284ed1f8373d6e79fa99829725ef0e829af99ded35f890f668df6868f4f1f22` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/probe_mono60_dt.jsonl` | private text data | 1 | 91.5 KB | 180 lines | `fb4e522289547511c773df6719855d565e98107af0127f007d8950712cb32e96` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/probe_mono60_qwen.jsonl` | private text data | 1 | 8.2 KB | 58 lines | `e62eb32de693cc08a6b6729fc461bf033794a8cdea14853f91d2c4bc1669381a` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/probe_mono60_st.jsonl` | private text data | 1 | 50.9 KB | 227 lines | `f7b9d25ee07b81b5955610dad42008f1b9a9e25c99264260697f9d37aabf21fa` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/probe_mono60_st_o0.jsonl` | private text data | 1 | 50.9 KB | 227 lines | `07d1db910f48e62376d1672e0282c018ae1486120af3a850adf79ff0748639ae` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/probe_mono60_st_o1.jsonl` | private text data | 1 | 50.8 KB | 227 lines | `e953150ac964fb7be22a43e272850517b3555df4dfaba32d301d74eeac40481a` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/rw_example_k12.json` | private text data | 1 | 572 B | 3 items | `fc36ad90df926195bef3b49d2f464df52c1c572a61dd776d2074ade0de531ef8` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/rw_example_k3.json` | private text data | 1 | 1.2 KB | 12 items | `96215b4b277f832741fcd898570402f6151565b78ea1a88eddb16343654e5b3c` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/rw_example_k7.json` | private text data | 1 | 777 B | 6 items | `01ec618d38fae29a99147761a88606e31e3facfcdffe17f6ec3bfebe962efbde` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/scripts/s0_example.txt` | private text data | 1 | 176 B | 1 lines | `e62eb795e26fb14619bbff02ac28bda6cee27e8c5a57c36763cb2757ac4dd6f8` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/scripts/s1_status.txt` | private text data | 1 | 238 B | 1 lines | `59ed7e5ee74e4b839041a4784dba5cec79bcd375fffc0563f5627cd8c51403a9` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/scripts/s2_client.txt` | private text data | 1 | 244 B | 1 lines | `2d168975bd1effa1df51b9e46fd10bf4c4f51890588d54bdfb91c57c5c8b4629` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/scripts/s3_plan.txt` | private text data | 1 | 252 B | 1 lines | `b3e4a554f4e08e5c710ea37da656cbe886617893b68851ca23203be325e06028` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/scripts/s4_problem.txt` | private text data | 1 | 234 B | 1 lines | `f0eec50a30d6ffc8c7d5ec310f426f2eabfe133009c7d169c0d1f20a3d8327b3` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/scripts/s5_opinion.txt` | private text data | 1 | 244 B | 1 lines | `f845538867e7f0ce88a06f93189e482763ec52c657de1f1d7bf2d339fc2f667c` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/scripts/s6_question.txt` | private text data | 1 | 235 B | 1 lines | `7c4f296ee62f3ac8b58858d2ccecf8b81a9d0dd8926842ebb79193263ea3f455` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/selftest_0362975f9e.truth.jsonl` | private text data | 1 | 10.3 KB | 22 lines | `528f6fb796e1ba0c8f5dee4b995f38593774021b73684c1f10edc6ecb45f6028` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/selftest_0362975f9e.wav` | audio | 1 | 9.7 MB |  | `33bf6c2d2a76bafff0ebb87886129495e420788970738c010b2493397c3502b5` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/selftest_ebbd9fc7a6.truth.jsonl` | private text data | 1 | 4.2 KB | 9 lines | `c326f7cac4f20ee9e29deb0e981a75f166a10e5ccbc0bd7b81983a8a07226f69` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/stream/test/selftest_ebbd9fc7a6.wav` | audio | 1 | 4.0 MB |  | `f481158bdff0f803161cd6155a2f4ba9867e23578f9d1954b55c439dfeb3d5d2` | reading scripts and their recognised text: the owner read them aloud, so the words are in his captured dictation |
| `voice/voice-live/test/b1_script.aiff` | audio | 1 | 2.0 MB |  | `ec811e221891cdb3b830f9cbbe37e73b53b75af242e3b61d9c3cc6ff587d57eb` | audio: audio recording or render, 2134688 bytes |
| `voice/voice-live/test/b1_script_48k.wav` | audio | 1 | 4.7 MB |  | `dac1eb67e02d755a2edf95bfda7d142f1ca02971824773dcb125d11590732610` | audio: audio recording or render, 4926102 bytes |
| `voice/voice-live/test/cap_blackhole_153836.wav` | audio | 1 | 12.2 MB |  | `7cc079ce0c428915686c42796a62c4a7131b2b7f0b1f44589885c6008212869c` | audio: audio recording or render, 12801534 bytes |
| `voice/voice-live/test/cap_blackhole_154108.wav` | audio | 1 | 12.2 MB |  | `93303b31ccc6da95b0e7ca04cc6a776b9d1bbc7123f941e45754bd24e1dcad1c` | audio: audio recording or render, 12810830 bytes |
| `voice/voice-live/test/cap_blackhole_154322.wav` | audio | 1 | 27.4 MB |  | `3627512b32d8c93d6ceea760ce9355038fa6b70081f33c9894d6572d4bb2d271` | audio: audio recording or render, 28769368 bytes |
| `voice/voice-live/test/cap_blackhole_154556.wav` | audio | 1 | 27.4 MB |  | `6313d8b11802593cedda4def3148d9674238ed05b8cda7eea2cc6cd1362f0cb4` | audio: audio recording or render, 28769368 bytes |
| `voice/voice-live/test/cap_tone_MUTE.wav` | audio | 1 | 3.3 MB |  | `5563cbcf05d1703f4802f9ce5d2625daed1ce7a1770b786d2fcad430a44adc40` | audio: audio recording or render, 3440728 bytes |
| `voice/voice-live/test/cap_tone_RAW.wav` | audio | 1 | 6.2 MB |  | `a87a6d746d820f978ffb6fe95e40cc1a5889b52167a5518f0051a144e509d9a0` | audio: audio recording or render, 6520408 bytes |
| `voice/voice-live/test/modes.log` | runtime log | 1 | 625 B | 9 lines | `92c35d2ac428f8a40fc075cef517d783ddac7d68a06108808f021864a085cab4` | log: pipeline test output 21 Nov 2026 with the Mac Tailscale IP and a panel access key; 625 bytes |
| `voice/voice-live/test/out_134411.wav` | audio | 1 | 10.2 MB |  | `d2f45a842289ac458266578dda9ae34a2e8a649e1df79031c161486bd226490c` | audio: audio recording or render, 10690604 bytes |
| `voice/voice-live/test/out_135805.wav` | audio | 1 | 9.6 MB |  | `c34f1835576b3c5b9c6a8c862b482060bf7cd43336eb885fd4e6c012ba84328a` | audio: audio recording or render, 10108844 bytes |
| `voice/voice-live/test/out_135920.wav` | audio | 1 | 9.7 MB |  | `9ef56baf5121bf08f68302e573e45ce6b76c9e5b6885eb6661e51fdf81dcce1e` | audio: audio recording or render, 10208684 bytes |
| `voice/voice-live/test/out_161631.wav` | audio | 1 | 10.1 MB |  | `107a28453803ed474531cb16b450fd551c34046b88f2c5fcf606681d64a62b36` | audio: audio recording or render, 10606124 bytes |
| `voice/voice-live/test/out_modes.wav` | audio | 1 | 9.8 MB |  | `807d15c6f40e2e2b9fd83d1114f2754b428e73c1cde507371dae88fea327abf3` | audio: audio recording or render, 10266284 bytes |
| `voice/voice-live/test/out_raw.wav` | audio | 1 | 3.1 MB |  | `9a235132951b174d0c45fe22cd4dbf98704dec7749c045447ca8e35be66ae23d` | audio: audio recording or render, 3237164 bytes |
| `voice/voice-live/test/out_run1.wav` | audio | 1 | 9.9 MB |  | `3add4badba2ce2cab27ba1eb967c321b572faf86cbfeb519499bb3715a632105` | audio: audio recording or render, 10366124 bytes |
| `voice/voice-live/test/out_run2.wav` | audio | 1 | 9.6 MB |  | `903936a52b05ca1f6811954554a38f034e16b875be9c06ce4aad588e68cfd614` | audio: audio recording or render, 10087724 bytes |
| `voice/voice-live/test/out_run3.wav` | audio | 1 | 9.7 MB |  | `cd37410cad2afb3d92f7a912015e75156a2e4f40c2d5d309dfa7c1ec2d9c31c8` | audio: audio recording or render, 10128044 bytes |
| `voice/voice-live/test/practice_in.aiff` | audio | 1 | 422.1 KB |  | `d3bc3a96f9c4ea092244d122b37b5b4bb87eb7a6cc78de3830224c54ed31f699` | audio: audio recording or render, 432254 bytes |
| `voice/voice-live/test/practice_in.wav` | audio | 1 | 910.3 KB |  | `3744d88815817c016ad6e7f7ca6ea95c71ecd90cbc5be83ae50623f9aa2c2f35` | audio: audio recording or render, 932124 bytes |
| `voice/voice-live/test/seg1.wav` | audio | 1 | 112.6 KB |  | `a4c85808753ca54975044852a8ca525f9c22e7a142233208b6d61c9e45d123b6` | audio: audio recording or render, 115278 bytes |
| `voice/voice-live/test/short12.wav` | audio | 1 | 1.1 MB |  | `9f54c3c2440009b06727d5ecd9005cbb501d47c378318687b455139c1857556c` | audio: audio recording or render, 1152078 bytes |
| `voice/voice-live/test/tone_5s_48k.wav` | audio | 1 | 468.8 KB |  | `92a31612311b248d38f3ca8dbc7023105479a680dae2889b9e1ab0a524cb9ba8` | audio: audio recording or render, 480044 bytes |
| `voice/voice-live/voice/standin_ref.aiff` | audio | 1 | 640.2 KB |  | `bb82f54b7cffd4c9abaf2d6fa31e254e737a3c5e4a43fa6b4e0646d70290d087` | audio: audio recording or render, 655520 bytes |
| `voice/voice-live/voice/standin_ref.wav` | audio | 1 | 692.5 KB |  | `9d82711568dbfb786d4a14fe5613cdc70e95ccab89a87447ee7d5fcf8fb62adf` | audio: audio recording or render, 709112 bytes |
| `voice/voice-live/voice/owner_pocket_long.safetensors` | model weights | 1 | 15.0 MB |  | `a0d281036468d47c69e54288cf9d9db25a55caeaeac467190021f9431666dabd` | weights: model weights or voice embedding, 15779640 bytes |
| `voice/voice-live/voice/owner_ref_dictation_long.txt` | audio | 1 | 218 B | 1 lines | `7a140dc152dbfa527642df62a4c28fb3b69e744a764488285f7155be4f4e56e1` | transcript: transcript of his reference dictation recording (218 bytes); 218 bytes |
| `voice/voice-live/voice/owner_ref_dictation_long.wav` | audio | 1 | 1.2 MB |  | `af57bbfa2a531aec153d8bb0bcc9d3e2aa4558b72bbf56ed9c2902436df8d90f` | audio: audio recording or render, 1225480 bytes |
| `voice/voice-live/voice/owner_ref_dictation_short.txt` | audio | 1 | 56 B | 1 lines | `5ab10a6a1a89b38d9a14b927fa5eb1e7e4f78a4a649c3fd25d113c5c69459206` | transcript: transcript of his reference dictation recording (56 bytes); 56 bytes |
| `voice/voice-live/voice/owner_ref_dictation_short.wav` | audio | 1 | 413.0 KB |  | `9a2b07a0b5b6af3de50353b7afe425bc7864b981f59f89dc5ca5fdfcc7c8da66` | audio: audio recording or render, 422922 bytes |
| `voice/voice-live/voice/owner_ref_fast.txt` | audio | 1 | 168 B | 1 lines | `f56063d3567f43eaa115989895e9f881b840433ccb5ea8963ea1a6206981192c` | transcript: transcript of his reference recording (168 bytes); 168 bytes |
| `voice/voice-live/voice/owner_ref_fast.wav` | audio | 1 | 665.7 KB |  | `2cbfbec639152f57498c851802aa7103e143164041913b81067b445bdd4157b4` | audio: audio recording or render, 681678 bytes |

## 4. Third-party code and models (linked, not copied)

| What | Version seen | Where it was used | Licence |
|---|---|---|---|
| Qwen3.5-4B (serving base, Q4_K_M GGUF) | file names in `prompt-coach/serve/results` | text rewriter on the PC, llama-server | Apache-2.0 (Qwen), check the model card |
| Qwen3-0.6B | q06 runs | small text arm | Apache-2.0, check the model card |
| Qwen3.8-27B writer (Huihui abliterated UD-Q4_K_XL GGUF) | `docs/prompt-coach/build-facts.md` | teacher and judge | see the model card |
| Qwen/Qwen3-ASR-1.7B (-hf and mlx-community 8-bit) | REVISION in `prompt-coach/asr/STATUS.md` | STT base | Apache-2.0 |
| Musci-research/Musci-ASR-qwen-1019-hf | HF, 27 Oct 2026 | STT test arm (a third-party GRPO fine-tune, never evaluated here) | Apache-2.0 |
| mlx-audio | 0.6.5, patched by `prompt-coach/asr/tools/patch_mlx_audio_context.py` | Mac STT server | MIT, https://github.com/Blaizzy/mlx-audio |
| llama.cpp llama-server | build 11719 | serving on the PC | MIT, https://github.com/ggml-org/llama.cpp |
| Unsloth, TRL, PEFT, transformers | WSL venv `~/ft` (TRL 1.18.2, PEFT 0.22.0, transformers 5.23.0 in `~/asr`) | LoRA training | Apache-2.0 |
| kyutai/pocket-tts | pocket-tts 4.0.1 | TTS voice | see https://huggingface.co/kyutai |
| VoxCPM2 | voxcpm 2.0.3 | TTS LoRA trial | Apache-2.0, check the repo |
| faster-whisper large-v3-turbo | ct2 | agreement filter for STT pseudo-labels | MIT |
| Hammerspoon | app | dictation hotkey | MIT |

Licences are noted from memory and are unverified; check each upstream page before reuse.

`prompt-coach/asr/asrlab/data/words.txt` and `common_tokens.txt` are generic word lists kept because `vocab.py` reads them.

## Left out of this repository version

Notes, plans, status and live-test files, logs and run outputs of the original (they may quote the owner or hold session history). They stay in the local archive. 655 files:

- `docs/prompt-coach/BUILD-PLAN.md`
- `docs/prompt-coach/DICTATION-PLAN.md`
- `docs/prompt-coach/FAILURES.md`
- `docs/prompt-coach/FINAL-SUMMARY.md`
- `docs/prompt-coach/HANDOFF.md`
- `docs/prompt-coach/READINESS-2026-11-20.md`
- `docs/prompt-coach/START-STATE.txt`
- `docs/prompt-coach/TECHNICAL-OVERVIEW.md`
- `docs/prompt-coach/WEEK-EXPERIMENT.md`
- `docs/prompt-coach/build-facts.md`
- `docs/prompt-coach/build-prior-art.md`
- `docs/prompt-coach/claude-prompting-digest.md`
- `docs/prompt-coach/dictation-research.md`
- `docs/prompt-coach/model-choice.md`
- `docs/prompt-coach/network-latency.md`
- `docs/prompt-coach/plan-prompt-coach-context-20261128.md`
- `docs/prompt-coach/plan.md`
- `docs/prompt-coach/prompt-coach-magazine.html`
- `docs/prompt-coach/stt-and-replace-prior-art.md`
- `docs/prompt-coach/track-A.md`
- `docs/prompt-coach/track-B.md`
- `docs/prompt-coach/track-C.md`
- `docs/voice/AUTOPILOT-plan.md`
- `docs/voice/FAILURES.md`
- `docs/voice/PLAN-voice-improve.md`
- `docs/voice/VOICE-TEST.md`
- `docs/voice/bench.md`
- `docs/voice/build-briefs.md`
- `docs/voice/cloning.md`
- `docs/voice/fix-plan.md`
- `docs/voice/frontier-practice.md`
- `docs/voice/kernels-plan.md`
- `docs/voice/landscape-2026.md`
- `docs/voice/logs/audit-0e2148e4-misses-20261123.md`
- `docs/voice/logs/fixes-20261124-landing.md`
- `docs/voice/logs/handover-voice-improve-20261124.md`
- `docs/voice/logs/plan-fixes-20261124.md`
- `docs/voice/logs/plan-voice-improve-takeover-20261124.md`
- `docs/voice/logs/plan-voice-training-fix-20261123.md`
- `docs/voice/logs/report-voice-training-20261124.md`
- `docs/voice/logs/review-landing-20261124.md`
- `docs/voice/logs/voice-training-fix-20261123-progress.md`
- `docs/voice/mac-disk.md`
- `docs/voice/model-editing-2026.html`
- `docs/voice/model-editing-2026.md`
- `docs/voice/phone-tts.md`
- `docs/voice/plan.md`
- `docs/voice/research.md`
- `docs/voice/results-log.md`
- `docs/voice/stt-kyutai.md`
- `docs/voice/training-late-2026.html`
- `docs/voice/training-late-2026.md`
- `pc/win/cluster/asr-download.log`
- `pc/win/cluster/logs/coach-bluegreen.log`
- `pc/win/cluster/logs/coach-lab.log`
- `pc/win/cluster/logs/coach-proxy-launch.log`
- `pc/win/cluster/logs/coach-watchdog.log`
- `pc/win/cluster/logs/pc-coach-dl.log`
- `pc/win/cluster/prompt-coach/logs/asr-nightly-2026-11-20.log`
- `pc/win/cluster/prompt-coach/logs/asr-nightly-2026-11-21.log`
- `pc/win/cluster/prompt-coach/logs/asr-nightly-2026-11-22.log`
- `pc/win/cluster/prompt-coach/logs/asr-nightly-2026-11-23.log`
- `pc/win/cluster/prompt-coach/logs/daylab-2026-11-21.log`
- `pc/win/cluster/prompt-coach/logs/daylab-2026-11-22.log`
- `pc/win/cluster/prompt-coach/logs/daylab-2026-11-23.log`
- `pc/win/cluster/prompt-coach/logs/daylab-2026-11-24.log`
- `pc/win/cluster/prompt-coach/logs/daylab-2026-11-25.log`
- `pc/win/cluster/prompt-coach/logs/f2.sh`
- `pc/win/cluster/prompt-coach/logs/h.sh`
- `pc/win/cluster/prompt-coach/logs/i.sh`
- `pc/win/cluster/prompt-coach/logs/j.sh`
- `pc/win/cluster/prompt-coach/logs/launch_now.sh`
- `pc/win/cluster/prompt-coach/logs/m.sh`
- `pc/win/cluster/prompt-coach/logs/n.sh`
- `pc/win/cluster/prompt-coach/logs/nightly-2026-11-20.log`
- `pc/win/cluster/prompt-coach/logs/nightly-2026-11-21.log`
- `pc/win/cluster/prompt-coach/logs/nightly-2026-11-22.log`
- `pc/win/cluster/prompt-coach/logs/nightly-2026-11-23.log`
- `pc/win/cluster/prompt-coach/logs/nightly-manual-2026-11-22.log`
- `pc/win/cluster/prompt-coach/logs/nightly-manual2-2026-11-22.log`
- `pc/win/cluster/prompt-coach/logs/o.sh`
- `pc/win/cluster/prompt-coach/logs/q.sh`
- `pc/win/cluster/prompt-coach/logs/sync-2026-11-20.log`
- `pc/win/cluster/prompt-coach/logs/sync-2026-11-21.log`
- `pc/win/cluster/prompt-coach/logs/sync-2026-11-22.log`
- `pc/win/cluster/prompt-coach/logs/sync-2026-11-23.log`
- `pc/win/cluster/prompt-coach/logs/sync-2026-11-24.log`
- `pc/win/cluster/prompt-coach/reservations/prompt-coach.json`
- `pc/win/cluster/prompt-coach/reservations/speedup-apply-round4.json`
- `pc/win/cluster/prompt-coach/reservations/tom-g-lora.json`
- `pc/win/cluster/prompt-coach/reservations/voice-improve.json`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-21/day_lab.log`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-21/summary.json`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-22/day_lab.log`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-22/summary.json`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-23/day_lab.log`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-23/summary.json`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-24/day_lab.log`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-24/summary.json`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-25/day_lab.log`
- `pc/win/cluster/prompt-coach/serve/results/day/2026-11-25/summary.json`
- `pc/win/cluster/prompt-coach/state/emb_floor.json`
- `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000-q06/gate.json`
- `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000-q06/nightly.log`
- `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/abs-cap-20261119-2355/gate.json`
- `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/abs-cap-20261119-2355/state.json`
- `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/gate.json`
- `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/invalid-20261119-2337/gate.json`
- `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/nightly.log`
- `pc/win/cluster/prompt-coach/state/runs/p00000-202611192000/state.json`
- `pc/win/cluster/prompt-coach/state/runs/p00001-202611202000/nightly.log`
- `pc/win/cluster/prompt-coach/state/runs/p00001-202611202000/state.json`
- `pc/win/cluster/prompt-coach/state/runs/p00003-202611221900/gate.json`
- `pc/win/cluster/prompt-coach/state/runs/p00003-202611221900/nightly.log`
- `pc/win/cluster/prompt-coach/state/runs/p00003-202611221900/state.json`
- `pc/win/cluster/prompt-coach/state/runs/p00004-202611231900/gate.json`
- `pc/win/cluster/prompt-coach/state/runs/p00004-202611231900/nightly.log`
- `pc/win/cluster/prompt-coach/state/runs/p00004-202611231900/state.json`
- `pc/win/cluster/voice-improve/autopilot/runs/2026-11-23/autopilot.log`
- `pc/win/cluster/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot.out`
- `pc/win/cluster/voice-improve/board/index_mini.html`
- `pc/win/cluster/voice-improve/logs/night-20261123-dryrun.log`
- `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/asr_train.out`
- `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/coach_asr.out`
- `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/coach_asr_gate.out`
- `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/coach_rw_p3.out`
- `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/rw_eval.out`
- `pc/win/cluster/voice-improve/logs/night-20261123-dryrun/tts_train.out`
- `pc/win/cluster/voice-improve/logs/night-20261123.log`
- `pc/win/cluster/voice-improve/logs/night-20261123.stages-dryrun.log`
- `pc/win/cluster/voice-improve/logs/night-20261123.stages.log`
- `pc/win/cluster/voice-improve/logs/night-20261123/asr_train.out`
- `pc/win/cluster/voice-improve/logs/night-20261123/coach_asr.out`
- `pc/win/cluster/voice-improve/logs/night-20261123/coach_asr_gate.out`
- `pc/win/cluster/voice-improve/logs/night-20261123/coach_rw_p3.out`
- `pc/win/cluster/voice-improve/logs/night-20261123/report.out`
- `pc/win/cluster/voice-improve/logs/night-20261123/rw_eval.out`
- `pc/win/cluster/voice-improve/logs/night-20261123/tts_train.out`
- `pc/win/cluster/voice-improve/logs/power-2026-11-21.log`
- `pc/win/cluster/voice-improve/logs/power-2026-11-22.log`
- `pc/win/cluster/voice-improve/logs/power-2026-11-23.log`
- `pc/win/cluster/voice-improve/logs/power-2026-11-24.log`
- `pc/win/cluster/voice-improve/logs/power-2026-11-25.log`
- `pc/win/cluster/voice-improve/logs/power-test-2026-11-21-2308.log`
- `pc/win/cluster/voice-improve/logs/power-test-2026-11-21-2309.log`
- `pc/win/cluster/voice-improve/logs/power-test-2026-11-21-2310.log`
- `pc/win/cluster/voice-improve/logs/power-test-2026-11-21-2318.log`
- `pc/win/cluster/voice-improve/logs/purge.log`
- `pc/win/cluster/voice-improve/logs/queue-2026-11-22.log`
- `pc/win/cluster/voice-improve/logs/queue-2026-11-23.log`
- `pc/win/cluster/voice-improve/logs/queue-2026-11-24.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-21-2247.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-21-2250.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-21-2319.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-0921.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-1201.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-1220.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-1407.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-1446.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-1453.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-1456.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-1509.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-1631.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-23-1730.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-24-0924.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-24-1203.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-24-1730.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-25-1209.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-25-1447.log`
- `pc/win/cluster/voice-improve/logs/queue-dryrun-2026-11-25-1453.log`
- `pc/win/cluster/voice-improve/logs/s4u_test.log`
- `pc/win/cluster/voice-improve/logs/voice_unload.log`
- `pc/win/cluster/voice-improve/logs/voice_unload_test.log`
- `pc/win/cluster/voice-improve/reports/report-voice-training-20261124.md`
- `pc/win/cluster/voice-improve/state/asr/20261123/eval.json`
- `pc/win/cluster/voice-improve/state/asr/20261123/lora/adapter-bf16/adapter_config.json`
- `pc/win/cluster/voice-improve/state/asr/20261123/lora/adapter/adapter_config.json`
- `pc/win/cluster/voice-improve/state/asr/20261123/lora/train.json`
- `pc/win/cluster/voice-improve/state/asr/20261123/pseudo.json`
- `pc/win/cluster/voice-improve/state/asr/20261123/segments.json`
- `pc/win/cluster/voice-improve/state/asr/20261123/train.json`
- `pc/win/cluster/voice-improve/state/asr/20261123/train.log`
- `pc/win/cluster/voice-improve/state/asr/smoke-20261123/eval.json`
- `pc/win/cluster/voice-improve/state/asr/smoke-20261123/lora/adapter-bf16/adapter_config.json`
- `pc/win/cluster/voice-improve/state/asr/smoke-20261123/lora/adapter/adapter_config.json`
- `pc/win/cluster/voice-improve/state/asr/smoke-20261123/lora/train.json`
- `pc/win/cluster/voice-improve/state/asr/smoke-20261123/pseudo.json`
- `pc/win/cluster/voice-improve/state/asr/smoke-20261123/segments.json`
- `pc/win/cluster/voice-improve/state/asr/smoke-20261123/train.json`
- `pc/win/cluster/voice-improve/state/asr/smoke-20261123/train.log`
- `pc/win/cluster/voice-improve/state/console_idle.json`
- `pc/win/cluster/voice-improve/state/decisions/20261123-rw.json`
- `pc/win/cluster/voice-improve/state/decisions/20261124-rw.json`
- `pc/win/cluster/voice-improve/state/night/20261123/state-dryrun.json`
- `pc/win/cluster/voice-improve/state/night/20261123/state.json`
- `pc/win/cluster/voice-improve/state/queue-test-merged/runs/test-merged-1021/queue.log`
- `pc/win/cluster/voice-improve/state/queue-test-merged/runs/test-merged-1021/state.json`
- `pc/win/cluster/voice-improve/state/queue-test-merged/runs/test-merged-1037/queue.log`
- `pc/win/cluster/voice-improve/state/queue-test-merged/runs/test-merged-1037/state.json`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261121/power_checks.json`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261121/queue.log`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261121/state.json`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261123/power_checks.json`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261123/queue.log`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261123/state.json`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261124/power_checks.json`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261124/queue.log`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261124/state.json`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261125/power_checks.json`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261125/queue.log`
- `pc/win/cluster/voice-improve/state/queue/dryrun/20261125/state.json`
- `pc/win/cluster/voice-improve/state/queue/runs/20261122/power_checks.json`
- `pc/win/cluster/voice-improve/state/queue/runs/20261122/queue.log`
- `pc/win/cluster/voice-improve/state/queue/runs/20261122/state.json`
- `pc/win/cluster/voice-improve/state/queue/runs/20261123/queue.log`
- `pc/win/cluster/voice-improve/state/queue/runs/20261123/state.json`
- `pc/win/cluster/voice-improve/state/queue/runs/20261124/power_checks.json`
- `pc/win/cluster/voice-improve/state/queue/runs/20261124/queue.log`
- `pc/win/cluster/voice-improve/state/queue/runs/20261124/state.json`
- `pc/win/cluster/voice-improve/state/rw/20261123/adapter/adapter_config.json`
- `pc/win/cluster/voice-improve/state/rw/20261123/data.json`
- `pc/win/cluster/voice-improve/state/rw/20261123/decision.json`
- `pc/win/cluster/voice-improve/state/rw/20261123/evalgen.json`
- `pc/win/cluster/voice-improve/state/rw/20261123/judge.json`
- `pc/win/cluster/voice-improve/state/rw/20261123/teacher.json`
- `pc/win/cluster/voice-improve/state/rw/20261123/train.json`
- `pc/win/cluster/voice-improve/state/rw/20261123/trainer/checkpoint-22/adapter_config.json`
- `pc/win/cluster/voice-improve/state/rw/20261123/trainer/checkpoint-22/trainer_state.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/adapter/adapter_config.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/data.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/decision.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/evalgen.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/judge.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/teacher.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/train.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/trainer/checkpoint-50/adapter_config.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/trainer/checkpoint-50/trainer_state.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/trainer/checkpoint-63/adapter_config.json`
- `pc/win/cluster/voice-improve/state/rw/20261124/trainer/checkpoint-63/trainer_state.json`
- `pc/win/cluster/voice-improve/state/test-merged-procs.log`
- `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/latest/lora_config.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/latest/training_state.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/step_0000000/lora_config.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/step_0000000/training_state.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/step_0000100/lora_config.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/step_0000100/training_state.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/step_0000132/lora_config.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/step_0000132/training_state.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/ckpt/train.log`
- `pc/win/cluster/voice-improve/state/tts/20261123/eval.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/prep.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/train.json`
- `pc/win/cluster/voice-improve/state/tts/20261123/train.log`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/latest/lora_config.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/latest/training_state.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/step_0000000/lora_config.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/step_0000000/training_state.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/step_0000004/lora_config.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/step_0000004/training_state.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/step_0000005/lora_config.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/step_0000005/training_state.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/ckpt/train.log`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/prep.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/train.json`
- `pc/win/cluster/voice-improve/state/tts/smoke-20261123/train.log`
- `pc/win/cluster/voice-improve/state/v2/baseline-n1-asr-noreg_earnings22.jsonl`
- `pc/win/cluster/voice-improve/state/v2/baseline-n1-asr-noreg_voxpopuli.jsonl`
- `pc/win/cluster/voice-improve/state/v2/baseline-n1-tts-result.json`
- `pc/win/cluster/voice-improve/state/v2/baseline-n1-tts.jsonl`
- `pc/win/cluster/voice-improve/state/v2/baseline-n99-asr-noreg_earnings22.jsonl`
- `pc/win/cluster/voice-improve/state/v2/baseline-n99-asr-noreg_voxpopuli.jsonl`
- `pc/win/cluster/voice-improve/state/v2/baseline-n99-tts-result.json`
- `pc/win/cluster/voice-improve/state/v2/baseline-n99-tts.jsonl`
- `pc/win/cluster/voice-improve/state/v2/baseline-naa1-tts.jsonl`
- `pc/win/cluster/voice-improve/state/v2/baseline-naa2-tts.jsonl`
- `pc/win/cluster/voice-improve/state/v2/cheap-n99-a0-noreg_earnings22.jsonl`
- `pc/win/cluster/voice-improve/state/v2/cheap-n99-a0-noreg_voxpopuli.jsonl`
- `pc/win/cluster/voice-improve/state/v2/dryrun-aa-tts.json`
- `pc/win/cluster/voice-improve/state/v2/dryrun-baseline-224910.json`
- `pc/win/cluster/voice-improve/state/v2/dryrun-baseline-224935.json`
- `pc/win/cluster/voice-improve/state/v2/dryrun-baseline-230330.json`
- `pc/win/cluster/voice-improve/state/v2/dryrun-baseline-230735.json`
- `pc/win/cluster/voice-improve/state/v2/dryrun-cheap-225629.json`
- `pc/win/cluster/voice-improve/state/v2/dryrun-cheap-231914.json`
- `pc/win/cluster/voice-improve/state/voice_unload.json`
- `pc/win/cluster/voice-improve/state/watchdog.json`
- `pc/win/cluster/voice-live/logs/bench_win_2.log`
- `pc/win/cluster/voice-live/logs/bench_win_4.log`
- `pc/win/cluster/voice-live/logs/bench_win_6.log`
- `pc/wsl/coach/diag/attempt1.log`
- `pc/wsl/coach/diag/attempt2.log`
- `pc/wsl/coach/diag/launch_ce.sh`
- `pc/wsl/coach/diag/launch_judge.sh`
- `pc/wsl/coach/diag/meminfo.log`
- `pc/wsl/coach/diag/sitecustomize.py`
- `pc/wsl/coach/diag/smi.csv`
- `pc/wsl/coach/diag/smi2.csv`
- `prompt-coach/FIX-20261122.md`
- `prompt-coach/README.md`
- `prompt-coach/app/INTERFACE.md`
- `prompt-coach/app/LIVE-TEST.md`
- `prompt-coach/app/PERMISSIONS.md`
- `prompt-coach/app/STATUS.md`
- `prompt-coach/asr/STATUS.md`
- `prompt-coach/asr/reports/2026-11-20.json`
- `prompt-coach/asr/reports/2026-11-23.json`
- `prompt-coach/asr/reports/2026-11-24.json`
- `prompt-coach/asr/reports/latest.json`
- `prompt-coach/asr/runs/b6-rehearsal/b6-report.json`
- `prompt-coach/asr/runs/b6-rehearsal/mac-adapter.json`
- `prompt-coach/asr/runs/b6-rehearsal/pc-adapter-opus.json`
- `prompt-coach/asr/runs/b6-rehearsal/sketch-hf-adapter.json`
- `prompt-coach/asr/runs/b6-rehearsal/sketch-hf-base.json`
- `prompt-coach/asr/runs/b6/names.json`
- `prompt-coach/asr/runs/b6/sketch-hf-base-cpu.json`
- `prompt-coach/asr/runs/b6/sketch-mac-base.json`
- `prompt-coach/docs/dashboard.html`
- `prompt-coach/download/wait.log`
- `prompt-coach/lab/ARMS.md`
- `prompt-coach/lab/PC-RUNBOOK.md`
- `prompt-coach/lab/STATUS.md`
- `prompt-coach/lab/eval-20261122/RESULTS.md`
- `prompt-coach/lab/eval-20261122/build_set.py`
- `prompt-coach/lab/eval-20261122/report.py`
- `prompt-coach/lab/eval-20261122/run_eval.py`
- `prompt-coach/lab/eval-20261122/score_similarity.py`
- `prompt-coach/lab/schema.md`
- `prompt-coach/lab/sim-out/dashboard.html`
- `prompt-coach/lab/sim-out/sim.toml`
- `prompt-coach/lab/sim-out/sim_night.toml`
- `prompt-coach/lab/sim-out/simulation.log`
- `prompt-coach/ops/STATUS.md`
- `prompt-coach/ops/chain-small.log`
- `prompt-coach/ops/chain.log`
- `prompt-coach/ops/logs-small/coldstart.last`
- `prompt-coach/ops/logs-small/coldstart.log`
- `prompt-coach/ops/logs-small/convert.last`
- `prompt-coach/ops/logs-small/convert.log`
- `prompt-coach/ops/logs-small/gate.last`
- `prompt-coach/ops/logs-small/gate.log`
- `prompt-coach/ops/logs-small/prep_base.last`
- `prompt-coach/ops/logs-small/prep_base.log`
- `prompt-coach/ops/logs-small/push.log`
- `prompt-coach/ops/logs-small/report.last`
- `prompt-coach/ops/logs-small/report.log`
- `prompt-coach/ops/logs-small/server-base.log`
- `prompt-coach/ops/logs-small/server-challenger.log`
- `prompt-coach/ops/logs-small/server-lora.log`
- `prompt-coach/ops/logs-small/server-merged.log`
- `prompt-coach/ops/logs-small/train.last`
- `prompt-coach/ops/logs-small/train.log`
- `prompt-coach/ops/logs/apply-24x7.log`
- `prompt-coach/ops/logs/coldstart.last`
- `prompt-coach/ops/logs/coldstart.log`
- `prompt-coach/ops/logs/convert.last`
- `prompt-coach/ops/logs/convert.log`
- `prompt-coach/ops/logs/download.log`
- `prompt-coach/ops/logs/gate.last`
- `prompt-coach/ops/logs/gate.log`
- `prompt-coach/ops/logs/inventory.last`
- `prompt-coach/ops/logs/inventory.log`
- `prompt-coach/ops/logs/prep_base.last`
- `prompt-coach/ops/logs/prep_base.log`
- `prompt-coach/ops/logs/push.log`
- `prompt-coach/ops/logs/report.last`
- `prompt-coach/ops/logs/report.log`
- `prompt-coach/ops/logs/servelab.log`
- `prompt-coach/ops/logs/server-base.log`
- `prompt-coach/ops/logs/server-challenger.fail`
- `prompt-coach/ops/logs/server-challenger.log`
- `prompt-coach/ops/logs/server-lora.log`
- `prompt-coach/ops/logs/server-merged.log`
- `prompt-coach/ops/logs/stage_bound.log`
- `prompt-coach/ops/logs/stage_bound2.log`
- `prompt-coach/ops/logs/stage_bound3.log`
- `prompt-coach/ops/logs/train.last`
- `prompt-coach/ops/logs/train.log`
- `prompt-coach/ops/logs/week_up.log`
- `prompt-coach/ops/results-small/challenger.txt`
- `prompt-coach/ops/results-small/first-gate.md`
- `prompt-coach/ops/results-small/inventory.txt`
- `prompt-coach/ops/results-small/latency.jsonl`
- `prompt-coach/ops/results-small/state-p00000-202611192000-q06.json`
- `prompt-coach/ops/results/challenger.txt`
- `prompt-coach/ops/results/first-gate.md`
- `prompt-coach/ops/results/inventory.txt`
- `prompt-coach/ops/results/state-p00000-202611192000.json`
- `prompt-coach/ops/state-small/arm-base.txt`
- `prompt-coach/ops/state-small/arm-challenger.txt`
- `prompt-coach/ops/state-small/arm-lora.txt`
- `prompt-coach/ops/state-small/arm-merged.txt`
- `prompt-coach/ops/state-small/base_dir`
- `prompt-coach/ops/state-small/chain.done`
- `prompt-coach/ops/state-small/chain.pid`
- `prompt-coach/ops/state-small/coldstart.done`
- `prompt-coach/ops/state-small/convert.done`
- `prompt-coach/ops/state-small/convert.env`
- `prompt-coach/ops/state-small/deadline`
- `prompt-coach/ops/state-small/gate.done`
- `prompt-coach/ops/state-small/parity.done`
- `prompt-coach/ops/state-small/parity.out`
- `prompt-coach/ops/state-small/period`
- `prompt-coach/ops/state-small/prep_base.done`
- `prompt-coach/ops/state-small/report.done`
- `prompt-coach/ops/state-small/serve.done`
- `prompt-coach/ops/state-small/serve_mode`
- `prompt-coach/ops/state-small/train.done`
- `prompt-coach/ops/state/arm-base.txt`
- `prompt-coach/ops/state/arm-challenger.txt`
- `prompt-coach/ops/state/arm-lora.txt`
- `prompt-coach/ops/state/arm-merged.txt`
- `prompt-coach/ops/state/base_dir`
- `prompt-coach/ops/state/chain.done`
- `prompt-coach/ops/state/chain.pid`
- `prompt-coach/ops/state/coldstart.done`
- `prompt-coach/ops/state/convert.done`
- `prompt-coach/ops/state/convert.env`
- `prompt-coach/ops/state/deadline`
- `prompt-coach/ops/state/dl.pid`
- `prompt-coach/ops/state/dl.restarts`
- `prompt-coach/ops/state/dl.started`
- `prompt-coach/ops/state/download.done`
- `prompt-coach/ops/state/gate.done`
- `prompt-coach/ops/state/inventory.done`
- `prompt-coach/ops/state/parity.done`
- `prompt-coach/ops/state/parity.out`
- `prompt-coach/ops/state/period`
- `prompt-coach/ops/state/prep_base.done`
- `prompt-coach/ops/state/push.done`
- `prompt-coach/ops/state/report.done`
- `prompt-coach/ops/state/serve.done`
- `prompt-coach/ops/state/serve_mode`
- `prompt-coach/ops/state/servelab.done`
- `prompt-coach/ops/state/smoke.done`
- `prompt-coach/ops/state/train.done`
- `prompt-coach/ops/state/wait_download.done`
- `prompt-coach/reports/p00000-202611192000-q06.md`
- `prompt-coach/reports/p00000-202611192000.md`
- `prompt-coach/reports/p00003-202611221900.md`
- `prompt-coach/reports/p00004-202611231900.md`
- `prompt-coach/serve/KERNEL-TODO.md`
- `prompt-coach/serve/STATUS.md`
- `prompt-coach/serve/proxy/README.md`
- `prompt-coach/serve/results/arms/arm-base.txt`
- `prompt-coach/serve/results/arms/arm-lora-1.txt`
- `prompt-coach/serve/results/arms/arm-lora-swap-a.txt`
- `prompt-coach/serve/results/arms/arm-mtp.txt`
- `prompt-coach/serve/results/arms/arm-ngram-mod.txt`
- `prompt-coach/serve/results/arms/arm-ngram-simple.txt`
- `prompt-coach/serve/results/arms/arm-nocache.txt`
- `prompt-coach/serve/results/arms/arm-nofa.txt`
- `prompt-coach/serve/results/arms/arm-nographs.txt`
- `prompt-coach/serve/results/arms/arm-plain.txt`
- `prompt-coach/serve/results/arms/fail-lora-1.log`
- `prompt-coach/serve/results/arms/fail-lora-swap-a.log`
- `prompt-coach/serve/results/arms/fail-mtp.log`
- `prompt-coach/serve/results/arms/fail-ngram-mod.log`
- `prompt-coach/serve/results/arms/fail-ngram-simple.log`
- `prompt-coach/serve/results/arms/fail-nocache.log`
- `prompt-coach/serve/results/arms/fail-nofa.log`
- `prompt-coach/serve/results/arms/fail-nographs.log`
- `prompt-coach/serve/results/arms/fail-plain.log`
- `prompt-coach/serve/results/arms/ssh-base.log`
- `prompt-coach/serve/results/arms/ssh-lora-1.log`
- `prompt-coach/serve/results/arms/ssh-lora-swap-a.log`
- `prompt-coach/serve/results/arms/ssh-mtp.log`
- `prompt-coach/serve/results/arms/ssh-ngram-mod.log`
- `prompt-coach/serve/results/arms/ssh-ngram-simple.log`
- `prompt-coach/serve/results/arms/ssh-nocache.log`
- `prompt-coach/serve/results/arms/ssh-nofa.log`
- `prompt-coach/serve/results/arms/ssh-nographs.log`
- `prompt-coach/serve/results/arms/ssh-plain.log`
- `prompt-coach/serve/results/chipcast-predictions.json`
- `prompt-coach/serve/results/chipcast-predictions.md`
- `prompt-coach/serve/results/clock-after-2026-11-20.txt`
- `prompt-coach/serve/results/clock-before-2026-11-20.txt`
- `prompt-coach/serve/results/demo/arm-demo06.txt`
- `prompt-coach/serve/results/demo/arm-demo4b.txt`
- `prompt-coach/serve/results/demo/ssh-4b.log`
- `prompt-coach/serve/results/demo/ssh-demo.log`
- `prompt-coach/serve/results/demo/ssh-demo.pid`
- `prompt-coach/serve/results/failover-live-1-2026-11-20.txt`
- `prompt-coach/serve/results/failover-live-2-midflight-2026-11-20.txt`
- `prompt-coach/serve/results/lab.done`
- `prompt-coach/serve/results/lab.log`
- `prompt-coach/serve/results/latency-table.md`
- `prompt-coach/serve/results/latency.jsonl`
- `prompt-coach/serve/results/llama-bench.jsonl`
- `prompt-coach/serve/results/llama-server-help.txt`
- `prompt-coach/serve/results/pc-ggufs.txt`
- `prompt-coach/serve/results/pc-status.txt`
- `prompt-coach/serve/results/swap-test-2026-11-20.log`
- `prompt-coach/serve/results/swap-test.log`
- `prompt-coach/serve/results/wait.log`
- `prompt-coach/state/promote-ledger.jsonl`
- `voice/voice-improve-stage/autopilot/runs/launchd-com.owner.vi-autopilot-gonogo.err`
- `voice/voice-improve-stage/autopilot/runs/launchd-com.owner.vi-autopilot-gonogo.out`
- `voice/voice-improve-stage/autopilot/runs/launchd-com.owner.vi-autopilot-report.err`
- `voice/voice-improve-stage/autopilot/runs/launchd-com.owner.vi-autopilot-report.out`
- `voice/voice-improve-stage/autopilot/runs/launchd-com.owner.vi-autopilot.err`
- `voice/voice-improve-stage/autopilot/runs/launchd-com.owner.vi-autopilot.out`
- `voice/voice-improve/autopilot/briefs.toml`
- `voice/voice-improve/autopilot/runs/2026-11-23/V3b-1-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-23/V3b-1-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-23/V6-1-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-23/V6-1-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-23/V6-2-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-23/V6-2-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-23/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-11-24/V3b-2a-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-24/V3b-2a-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-24/V3b-2b-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-24/V3b-2b-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-24/V7a-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-24/V7a-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-24/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-11-25/V3b-2c-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-25/V3b-2c-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-25/V8a-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-25/V8a-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-25/V9-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-25/V9-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-25/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-11-26/V6-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-26/V6-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-26/V7b-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-26/V7b-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-26/V8b-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-26/V8b-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-26/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-11-27/V11b-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-27/V11b-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-27/V12-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-27/V12-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-27/V6-2/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-27/V6-2/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-27/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-11-28/V7c-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-28/V7c-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-28/V7c-2/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-28/V7c-2/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-28/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-11-29/V10-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-29/V10-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-29/V6b-1/checks.json`
- `voice/voice-improve/autopilot/runs/2026-11-29/V6b-1/worker.err`
- `voice/voice-improve/autopilot/runs/2026-11-29/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-11-30/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-01/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-02/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-03/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-04/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-05/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-06/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-07/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-08/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-09/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-10/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-11/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-12/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-13/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-14/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-15/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-16/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-17/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-18/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-19/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-20/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-21/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-22/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-23/autopilot.log`
- `voice/voice-improve/autopilot/runs/2026-12-24/autopilot.log`
- `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot-gonogo.err`
- `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot-gonogo.out`
- `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot-report.err`
- `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot-report.out`
- `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot.err`
- `voice/voice-improve/autopilot/runs/launchd-com.owner.vi-autopilot.out`
- `voice/voice-improve/board/mac_tg_summary.voice.patch`
- `voice/voice-improve/board/samples/index_sample.html`
- `voice/voice-improve/board/samples/sample_aa.json`
- `voice/voice-improve/board/samples/sample_baselines.json`
- `voice/voice-improve/board/samples/sample_results.jsonl`
- `voice/voice-improve/goal23/arm-costs.md`
- `voice/voice-improve/goal23/existing.md`
- `voice/voice-improve/power/SUPERVISED-TEST.md`
- `voice/voice-improve/queue/GOVERNANCE.md`
- `voice/voice-improve/queue/MERGED.md`
- `voice/voice-improve/queue/tests/canary.log`
- `voice/voice-improve/reports/AUTOPILOT-build.md`
- `voice/voice-improve/reports/V1.md`
- `voice/voice-improve/reports/V11.md`
- `voice/voice-improve/reports/V11a.md`
- `voice/voice-improve/reports/V12.md`
- `voice/voice-improve/reports/V2.md`
- `voice/voice-improve/reports/V3a.md`
- `voice/voice-improve/reports/V3b-2.md`
- `voice/voice-improve/reports/V4-review.md`
- `voice/voice-improve/reports/V4-serving-reviewed.diff`
- `voice/voice-improve/reports/V4-serving.diff`
- `voice/voice-improve/reports/V4.md`
- `voice/voice-improve/reports/V4b-early-text.md`
- `voice/voice-improve/reports/V5.md`
- `voice/voice-improve/reports/V6.md`
- `voice/voice-improve/reports/V6b.md`
- `voice/voice-improve/reports/V7.md`
- `voice/voice-improve/reports/V7b.md`
- `voice/voice-improve/reports/V7c.md`
- `voice/voice-improve/reports/V8.md`
- `voice/voice-improve/reports/V8b.md`
- `voice/voice-improve/reports/V9.md`
- `voice/voice-improve/reports/night1-notes.md`
- `voice/voice-improve/state/v2/unpack.ps1`
- `voice/voice-improve/state/v2/unpack.sh`
- `voice/voice-live/bench/runs/after_turn/summary.json`
- `voice/voice-live/bench/runs/after_turn/summary.md`
- `voice/voice-live/bench/runs/before_smooth/summary.json`
- `voice/voice-live/bench/runs/before_smooth/summary.md`
- `voice/voice-live/bench/runs/smoke_turn/summary.json`
- `voice/voice-live/bench/runs/smoke_turn/summary.md`
- `voice/voice-live/bench/runs/v11a_idle2_turn/summary.json`
- `voice/voice-live/bench/runs/v11a_idle2_turn/summary.md`
- `voice/voice-live/bench/runs/v11a_idle_turn/summary.json`
- `voice/voice-live/bench/runs/v11a_idle_turn/summary.md`
- `voice/voice-live/bench/runs/v11a_push2_turn/summary.json`
- `voice/voice-live/bench/runs/v11a_push2_turn/summary.md`
- `voice/voice-live/bench/runs/v11a_push_turn/summary.json`
- `voice/voice-live/bench/runs/v11a_push_turn/summary.md`
- `voice/voice-live/bench/runs/v1_turn/summary.json`
- `voice/voice-live/bench/runs/v1_turn/summary.md`
- `voice/voice-live/bench/runs/v2a_turn/summary.json`
- `voice/voice-live/bench/runs/v2a_turn/summary.md`
- `voice/voice-live/bench/runs/v2b_turn/summary.json`
- `voice/voice-live/bench/runs/v2b_turn/summary.md`
- `voice/voice-live/bench/runs/v4after_turn/summary.json`
- `voice/voice-live/bench/runs/v4after_turn/summary.md`
- `voice/voice-live/bench/runs/v4before_turn/summary.json`
- `voice/voice-live/bench/runs/v4before_turn/summary.md`
- `voice/voice-live/live/INTERFACE.md`
- `voice/voice-live/pc/HOSTING.md`
- `voice/voice-live/record_scripts/read_10min.txt`
- `voice/voice-live/record_scripts/read_60s.txt`
- `voice/voice-live/samples/build_index.py`
- `voice/voice-live/samples/gen_pocket.py`
- `voice/voice-live/samples/index.html`
- `voice/voice-live/samples/pocket_meta.json`
- `voice/voice-live/samples/tg_send_clones.py`
- `voice/voice-live/test/bh_capture.py`
- `voice/voice-live/test/measure.py`
- `voice/voice-live/test/run_blackhole_test.sh`
- `voice/voice-live/test/run_file_test.sh`
- `voice/voice-live/test/rw_probe.jsonl`
- `voice/voice-live/test/rw_probe.py`
- `voice/voice-live/test/script.txt`
- `voice/voice-live/test/script_say.txt`
