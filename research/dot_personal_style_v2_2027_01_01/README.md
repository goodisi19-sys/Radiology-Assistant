# Personal style v2, 2027-01-01

Research-only, based on Windows-CI-verified provenance fix
`dde74a2c47285a61e4095e2fa196fc81d616ca45`.
No production runtime or working EXE changes.

## Actual checks

- 3 pure Python tests and 1 actual Qt editor test pass. The latter uses a
  fresh temporary profile, actual open/save/autosave/favorite store/removal,
  existing delayed correction/undo, two synthetic indexed candidates, the
  actual completion popup and Tab/undo. The shadow hook learns the genuinely
  changed line, not opening or unchanged saving. It reorders the already
  present candidate on opt-in, then returns the production order on opt-out.
  It does not retrieve a previously absent phrase.
- Save and star of the same eligible document do not double count; repeat
  saves preserve still-present evidence; a superseded saved line and removed
  star retract their respective contributions. Unknown region or modality
  is not evidence. Keys and candidate identities use keyed hashes; this is
  not encryption or a guarantee against reidentification. The secret stays
  in the same local experimentation database. No reports or filenames
  persisted in the new ledger, no network or patient data in tests.
- Reranker only changes the first eight already retrieved candidates when
  overall source tier and exact scope match, the language-only gate permits
  both, protected signatures are unchanged, literal prefix matches and
  lexical scores differ by at most one. Unknown study type, missing
  candidate, high-confidence baseline, protected terms, measurements,
  sides and negative terms tested against no promotion.
- Catalogue coverage probe: 478 indexed source templates, 3951 unique
  phrase/area/modality triples; 2847 known-scope triples (all MRI).
  Only 227 pass the strict language-only gate (7.97% of known-scope
  triples; 5.75% of all). This is an upper bound on the number of eligible
  catalogue phrases, not coverage of user queries or acceptance rate.
  CT has no comparable known-scope stock cohort in this fixture.
  The ranker cannot credibly be advertised as a substantial improvement
  yet, despite the successful functional test.

## Decision

Keep as an isolated research prototype: synthetic two-way preference
proves event handling and UI functionality, not smarter clinical
autocomplete. Do not release or activate it on working profiles.
Next compare explicit reusable revised phrases with slot-based variants
where clinical facts remain untouched or must be supplied by the user;
measure actual typed characters saved and acceptance on disjoint families,
avoid optimizing stock template reproduction. The existing verified
provenance patch is independent.
