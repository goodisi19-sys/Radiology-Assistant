# Personal-learning provenance regression fix, 2027-01-01

Base: `040673aab10a3d6570b918a1cebb164daf1bd908` (last delivered isolated build).
User-approved direction: prefer confirmed corrections, deliberate saves and favorites;
ordinary stock templates are scaffolding, often substantially rewritten.

## Changes

- Opening a file or favorite establishes its actual text as the comparison
  baseline. New empty documents start with an empty baseline. Successful
  saves advance that baseline even if learning is disabled. Compare formatted
  equivalents so automatic case/punctuation fixes aren't mistaken for user edits.
- Routine successful save/export only learns genuinely added or changed lines.
  It records adaptive continuations as `saved`, not as a verified standard.
  Failed, canceled and auto-saves still do not advance the learning baseline.
- Explicit verification/confirmation creates a distinct `explicit_verified`
  source. Legacy `verified` adaptive rows, which can include routine saves, are
  retained but not offered as verified continuations. Explicit standards
  stored independently in `verified_standards` are restored into the new
  source through the existing startup restoration path. Old manually confirmed
  continuations without independently recorded provenance cannot be reliably
  distinguished; they remain stored, not silently deleted.
- The clear-saved action removes only saved adaptive continuations. The old
  mixed rows and new explicit standards are not removed. Existing generic
  lexical/n-gram memory is separate; this is not a full memory reset.
- Favorite opening clears stale document/context state. Favoriting a stock
  template does not yet teach the automatic personalization layer.

## Boundaries

The old explicitly confirmed adaptive continuation mechanism is still a
user-selected reference, not a medical truth inference. It was not expanded
to new clinical content. It does not yet provide strict modality/anatomy
isolation for every old explicit entry. Existing generic lexical/n-gram
learning has no reconstructible historical provenance. A new personalization
layer should not ingest those old mixed records as verified evidence.

The new UI-level regression test uses invented text only and exercises
open, successful save, save-as, editing, re-save, disabled learning, favorite
open, restart, personal-standard popup, clear-saved, and legacy preservation.
An additional synthetic novel-phrase test proves that the actual existing
explicit Quick Lines action can add an absent full candidate: routine save
and star leave it absent from the full context index, deliberate quick-line
curation adds it and persists after restart. This is a functional recall
demonstration, not a clinical or measured personal model accuracy result.
Quick Lines currently supports unspecified modality; it is not proof of
strict future CT/MRI-scoped automatic recall.

No patient reports, no updates to main, no new distributable yet.

Original commit reproduction (real Qt file-open/TXT save in temporary profile):
4 `verified` adaptive rows after saving untouched synthetic file, still 4
rows after clear-saved. New regression checks zero learning on untouched file.

Local Linux/Qt offscreen gate: 80/80 tests in adaptive completion,
new provenance regression, application and LocalAI passed (109.068 s).
The novel-rewrite full-recall test passed separately (5.812 s).
No Windows EXE claim is made by this source-only gate.
