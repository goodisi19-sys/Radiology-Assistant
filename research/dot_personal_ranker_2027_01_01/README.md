# Personal learning, grouped holdout and local evidence experiment — 1 January 2027

Base: 040673aab10a3d6570b918a1cebb164daf1bd908; research parent 54c3621713d23d6c8db479e2089667c06ae597a3. No app/runtime modifications. The user's ordinary templates are starting points, often substantially rewritten. Do not equate imported stock templates with confirmed preferences.

## Current behavior (verified through existing Qt tests)

- `CorrectionLearning`: user-approved replacement is committed after surviving 10 seconds; undo or edit before deadline and disabled learning discard pending choices. The existing word-level ranker learns bounded feedback.
- `save_file/export_to_path`: only successful explicit saves call `learn_saved_description`; primarily changed/inserted lines against the inserted template. Repeated equivalent saves do not inflate existing adaptive/AI memory. Autosave only writes a draft on disk. A failure/cancel does not learn.
- `FavoritesPanel.store/update/remove`: stores local rich text but does **not** presently teach suggestions. Existing regression explicitly asserts that favorite creation does not train old memory. Favorite is a style preference, not automatic verification of all medical statements.
- `verify_current`: explicitly verified standards are another existing signal. No change to legacy behavior in this experiment.

Seven existing targeted tests passed (correction lifecycle 3, favorite-versus-export 1, duplicate saves 1, failed save 1, cancellation 1).

## Grouped held-out generic learned ranker

1200 real-prefix cases with candidates from the existing 497-template library, 3 retrieval misses; top 8 shortlist. Coarse anatomic-area/modality groups, merging groups with cross-family trigram Jaccard >=0.70 (5 merges). Five out-of-fold groups of 842/199/75/67/17 cases. Training labels and hardened transition evidence exclude the held-out family; lexical retrieval uses the full fixed catalogue, so this is not an independent clinical dataset. Highly uneven groups limit inference. No test tuning.

| Method | Top-1 /1200 | Top-3 | MRR |
|---|---:|---:|---:|
| Lexical | 641 | 1023 | .7001 |
| Hardened transition, training families only | 641 | 1023 | .7001 |
| Regularized pairwise linear ranker | 645 | 1022 | .7020 |

Learned changed rank improved 8, worsened 3; no protected-signature violations among changed Top-1 under the same incumbent guard. p50/p95 feature computation and scoring .262/.976 ms; hardened .248/.683 ms; overall peak RSS 407128 KiB (includes full application fixture and index; not incremental ranker RAM or target Windows measurements). Gain only 4/1200, Top-3 fell. **Do not integrate**. A protected-signature match is a limited mechanical safeguard, not clinical validation.

## Personal evidence prototype (shadow only)

`evidence.py` is a private local SQLite research prototype with distinct source types and weights (confirmed correction 3, explicit saved revision 2, favorite style 1.5; stock templates 0; capped sum 4). Only safe language candidates matching exact region and MR/CT can get a score. Hash full eligible style identity to deduplicate across a save and the same favorite, and hash individual safe choices; do not retain raw report text, filenames, patient IDs or protected facts. Replace evidence when the same document/favorite revision changes, remove on explicit deletion/undo. Exclude headings, medical protected signatures, numbers, sides/levels, identifiable tokens, unresolved modality. It is intentionally conservative and may discard useful language; no proof of robust PII redaction or medical correctness.

2 evidence unit tests and 1 synthetic **actual Qt action** shadow harness passed. The harness observes success of real save, favorite creation/cancellation/removal and delayed correction/undo, then records research evidence separately; it is not embedded in production. Also tests repeat saving/favorite cross-source dedup, restart, adaptation to revised style, retraction, cold start and negative behavior. An initial run exposed double counting when the favorite contained extra headings; fixed by deduplicating on the full eligible document stamp.

No real verified personal choices were available for evaluation, so a preference shift in a scripted tied case is a functional test, not intelligence evidence. Next step, if authorized to test in a disposable install: opt-in local shadow collection and acceptance-rate comparison against baseline, no automatic changes, explicit review. Continue rejecting models that do not demonstrate a substantial independent improvement.

## Reproduce

From repository root, install existing pinned requirements, restore catalogue (prepare_catalog.py); set QT_QPA_PLATFORM=offscreen. Run grouped_probe.py, test_evidence.py, test_shadow_ui.py in this directory using the environment's Python. Raw fixture remains in memory. All committed results are aggregate statistics only.
