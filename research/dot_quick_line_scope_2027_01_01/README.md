# Personal Quick Lines: explicit CT/MRI scope

Base: `dde74a2c47285a61e4095e2fa196fc81d616ca45`.
An independent issue discovered during the scoped slot recall research
(`17b4e77e598dcccfaf96a468a3e9cd9b608382e6`): newly curated quick lines
without modality in the phrase were offered in both MRI and CT, even
when that line was copied out of an MRI report. This is a reproduced
scope ambiguity, not an observed patient error.

This isolated patch retains existing Quick Lines UI and insertion
mechanism. New lines saved from a clear MRI/CT document header receive a
study-type tag, independently of modality mentioned in a comparison in
the findings. Mixed header is marked unresolved; it does not offer
automatic completions until the user chooses the type or marks it
general. Generic/unlabelled legacy quick lines remain unchanged. The
new type can be edited in Quick Lines; text edits retain its existing
tag, removal removes metadata, old duplicate text does not silently
change scope. Explicit tags use strict header context in the existing FTS
popup, including cache invalidation. The manual list remains available.
No automated clinical facts, no new model, no integration of the
overly narrow experimental recall/rerank.

New metadata table has no destructive migration or alteration of
existing quick-line rows. User can choose General to deliberately use
one line in both studies. The pre-existing generic word/phrase memory
and original library remain separate and are not claimed to be fully
scope-isolated by this patch.

Local microbenchmark: 3000 header-scope parses of a lengthy synthetic
document, p50 0.00494 ms, p95 0.00518 ms cloud CPU; not a full editor or
target-device latency benchmark.

No patient files, no main/release modification. Source-level tests
only; Windows CI intended before any packaging.

Local gate on final code: 32/32 passed, 60.557 s (new header/modal scope,
real Qt popup, explicit scope change, text edit/removal/restart, legacy
quick line, existing slot Tab, contextual retrieval, provenance, folder
import and source transition). Existing source-transition GUI tick max
106.14 ms. Windows CI and frozen EXE still separate.
