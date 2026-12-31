# Opt-in source transition integration (experimental)

Based on research commit `378ad3d9c9e6d070ebe01bf1d2da6c4f8c3cc965`. Separate branch; no changes to main, existing Codex branch or user data. The hardened algorithm is used, not the earlier optimistic fuzzy probe. No new model weights or network calls.

## Implementation

- New local AI checkbox, off by default. When off, no thread/executor is created and ordinary ranking is preserved.
- Build the verified library transition index in a background worker; snapshot SQLite only on the owning GUI thread via queued timer. One build at a time; version/generation gate rejects stale results, cancellation/disabling/close do not block typing, exception yields the unchanged normal order.
- A ready index influences only the top eight candidates after the original lexical + personalization + optional semantic/context scores. It respects prior explicit preference; only one unambiguous supported candidate, exact typed prefix and earlier two lines, same trust/category/modality, same hardened protected suffix signature and existing safe-suffix rules. It never rewrites candidate text, never auto-inserts, never changes an open popup during worker completion. No transition ranking while editing before nonblank right-side text. Methodology remains excluded by existing entry point.
- No new storage tables. Existing user settings store only the opt-in flag; draft is not stored by the new module. Existing learning remains unchanged.

## Evidence to date

Actual production ranking helper + `ContextIndex.suggest(30)` + empty-user-memory `PhraseMemory` through the same full catalogue and 1200 real-prefix cases. Results in `production-optin-results.json`: Top-1 641→681, Top-3 1023→1028, MRR 0.7001→0.7191. Excluding the answer source from transition evidence only: 648/1200. 46 first-position changes, zero mismatches of the *structural* protected signature. This is library reconstruction, not clinical validation; source already exists in candidate index. Ranking helper median 0.390 ms/p95 1.129 ms; snapshot 19.877 ms, background build 763 ms on Linux cloud CPU. Not a physical Windows measurement.

Passed separately: 17 runtime/protected cases, 42 prior focused tests, actual Qt editor test using synthetic templates (settings toggle default off, fallback during build, real candidate reorder, disabling immediately restores baseline, actual Tab acceptance preserves prefix). Qt Linux/offscreen, no Windows EXE claim. A 10 ms Qt timer remained active during the opt-in build (max observed gap 118.68 ms under concurrent suite workload). Model construction itself occurs in a worker; no guarantee of exact latency on Windows. Complete suite launched separately, status not yet verified at this checkpoint.

## Reproduction

Run `prepare_catalog.py`, extract the two checked-in model asset archives into `models/`, use requirements.txt, `QT_QPA_PLATFORM=offscreen python tools/run_full_tests.py` on Linux. For focused tests: `python -m unittest test_source_transition_runtime test_source_transition_ranker test_gui_source_transition`. Full source-probe fixture (local only) generation documented in README.md; call `python research/dot_context_2026_12_30/measure_production_optin.py ABS_FIXTURE ABS_OUTPUT`. Do not commit generated fixture or patient data. Windows packaging/run and independent clinician evaluation still required before default activation or release.

## Windows exact-source CI (completed)

[Windows CI run 52826269783](https://github.com/goodisi19-sys/Radiology-Assistant/actions/runs/52826269783), exact source commit `769b21ade71145f57820aada9937835d2e15f1a7`, succeeded: 18/18 targeted tests (17.917 s) and 252/252 full suite (744.164 s). Qt timer maximum gap during one-time opt-in activation was 281.96 ms in the targeted run and 125.1 ms in the full run. Earlier Linux full 240/240 (before final small changes and extra test discovery); final focused 18/18. These are engineering checks, not medical validation or a physical workstation performance guarantee.

## Separate EXE acceptance workflow

The package-only branch adds a frozen `--source-transition-smoke-test` entry point that reuses the already-tested synthetic Qt editor path with isolated temporary user data. It does not change ordinary startup or the tested ranking algorithm. The branch-only workflow compiles the existing CPU worker and portable executable, runs the established full EXE smoke test, browser dispatch test without external requests, and new packaged opt-in editor test. It uploads a ZIP and SHA-256 only after success, with read-only repository permissions and no GitHub release or edits to main. No user database or draft is packaged.

## Isolated profile correction (31 December)

The prior test EXE `574a7e6` used the same roaming profile as the production app. Separate executable folders alone did not isolate SQLite/settings/autosave. The prior smoke tests redirected the data path to a temp directory, so that problem was not observed. Do not launch the older experimental EXE; no evidence of any user data change is available. The new experimental branch uses an app-specific, separate `GenericDataLocation/RadiologyAssistantExperimentalOptIn` profile (unfrozen source: `user_data_experimental`), and mutable glossary is profile-local. It does not import or migrate the production profile. The window title clearly identifies the experimental version. The branch CI adds a normal frozen startup with no flags and an actual profile smoke that toggles the setting, writes an autosave and glossary, and validates byte-identical synthetic production database, autosave, both glossary files. The test only runs on a disposable GitHub Windows runner, refuses existing files, and uses no patient data. Windows acceptance is required before sharing a replacement ZIP.
