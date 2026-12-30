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
