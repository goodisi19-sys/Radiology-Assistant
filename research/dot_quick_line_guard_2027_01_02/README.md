# Quick Lines: unresolved heading and shortlist scope

Base: 6ea13b1ff8f8af7923f018db03d4efbd1f3961c2, isolated experiment branch.
Two additional regressions reproduced on the exact base source:
newly saved headerless personal line had NULL provenance and the retrieval
missed the only MRI candidate when 151 CT Quick Lines preceded it.
Both FTS and no-FTS failed the shortlist stress case.

The editor now stores a new headerless selection as unresolved. Manual
search/insertion remains available; explicit "General" restores automatic
suggestions in both modalities. A new copy of a built-in also defaults to
unresolved. Existing saved personal/legacy rows are not migrated.
A status message explains how to activate an unresolved line.
The older provenance test now requires explicit scope for its headerless
synthetic selection, and still verifies that save/favorite alone do not add
a whole phrase, that approved Quick Lines do, and that recall persists.

A temporary SQL mapping of explicit tags is refreshed with the index;
scope and area eligibility apply before the bounded 150-window shortlist
in FTS and fallback. The existing Python guards remain. A shorter match
can be tried when no eligible row survived the first SQL match.
No changes to persistent window format, existing index source digests,
clinical fact guards, or installed application.

Synthetic warm retrieval benchmark, 300 iterations per cell, cloud CPU,
p50/p95 milliseconds. A single correct lower-priority source, duplicate
wrong-scope contexts seeded ahead of it. Counts are repeated retrieval
hits, not 300 independent clinical examples.

| Fixture | Path | Base hits | Fixed hits | Base p50/p95 | Fixed p50/p95 |
|---|---|---:|---:|---:|---:|
| 20 wrong | FTS | 300 | 300 | .5012/.6144 | .1129/.1788 |
| 20 wrong | fallback | 300 | 300 | .4080/.4816 | .0973/.1296 |
| 151 wrong | FTS | 0 | 300 | 2.6361/2.8753 | .3489/.4333 |
| 151 wrong | fallback | 0 | 300 | .7059/.7915 | .4383/.5305 |
| 20 eligible | FTS | 300 | 300 | .7059/.8489 | .7472/1.3690 |
| 20 eligible | fallback | 300 | 300 | .6127/.6807 | .6623/.7573 |

Lookup only; tests may run concurrently, not a statistically independent
performance or clinical-quality estimate. Ordinary eligible-path overhead is
small in this fixture, not evidence for actual target-PC GUI latency.
The stress test also covers shorter-context backoff. Actual Qt tests cover
headerless save, source selection, manual visibility, explicit General,
restart, popup and Tab insertion. No user or patient data used.

Final targeted gate: 49/49 pass (46.129 s, Qt offscreen Linux), including
retrieval, actual GUI, provenance, slot Tab and transition tests.
Shorter-context stress assertion was additionally rerun successfully in
both SQL modes. Existing transition GUI max tick 183.09 ms.
Full Windows CI pending. No new frozen EXE, main or production change.
