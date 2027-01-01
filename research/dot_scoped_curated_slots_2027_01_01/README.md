# Scoped curated personal slots (research-only)

Base: `683401e61c2d22f95ff15038da5eb1c72ec39519` style evidence experiment,
which used the Windows-tested provenance fix `dde74a2...`.
No changes to delivered build or main.

## Verified operation

Use a genuinely rewritten line from an explicit successful save, confirmed
edit or revised favorite as a *proposal*, not a verified medical fact.
Show the user a slot-only skeleton. It is not available in the candidate
index until separately approved. Require an exact literal typed prefix,
known matching modality and anatomy, description section, no right-hand
text, an explicit allowlist of neutral grammar, and independently typed
slots for all findings/measurements/sides/levels. Unrecognized or
protected language is rejected. Do not retain the old source report in
this research database. Explicit user approval of a phrase is different
from starring a whole report.

**Actual Qt** test exercises opening and saving an unchanged real file
(no proposal), saving a genuine edit, explicit approval, absent
catalogue phrase, real candidate popup and Tab insertion, mandatory
slot selections filled by the user, disabled fallback and cold restart.
Existing Quick Lines is compared through its own real entry point:
it also recalls the absent phrase and provides the same literal text
saving, but an unscoped quick line is offered in both MRI and CT.
New scoped candidate is offered only for its approved modality. This
is a reproducible scope ambiguity in existing Quick Lines, not proof
that a clinical error occurred.

**Synthetic grammar templates**: 10/10 accepted, 0/10 stock recall,
10/10 curated recall, 4/4 unsupported/negative examples rejected.
No tested wrong modality, region, methodology, disabled hits. 270
literal characters saved summed (27 mean, 18–48 range); all slot
values are still typed by the user, and the extra approval time is
not counted. Exact lookup p50 0.0254 ms / p95 0.0608 ms (300 samples,
cloud CPU, no full popup timing or user-device claim).
The actual one-case Qt comparison saves 48 literal characters versus
manual typing, but not versus existing explicit Quick Lines.

**Crucial negative result**: only 2/2847 known-scope catalogue
phrase/scope pairs could derive a skeleton under this restricted
grammar even with an optimistic 2–5 word allowed prefix and assuming
all were eligible new edits. Thus this strict automatic proposal
mechanism is too narrow for broad personalization. Do not ship it
as autonomous learning or enlarge the allowlist based on this
small synthetic set. Real user acceptance and independent medical
safety have not been established.

3/3 module tests and 1/1 Qt test passed in temporary Linux offscreen
profile. No patient data, no network model calls. All aggregate counts
are in results.json; no catalogue prose is exported.

Recommended independent improvement: preserve the existing Quick
Lines workflow while letting deliberately saved MRI/CT lines carry
an explicit study type. Keep previously unscoped generic lines
unchanged and avoid inferring ambiguous modalities. Verify existing
editing, removal and restart behavior before releasing.
