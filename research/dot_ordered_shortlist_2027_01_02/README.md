# Ordered context eligibility and backoff

Base: 2f625c6163d0c8b58a188c0af8b5d473f1dac033.
Reproduced three new tests (eight failing subcases on base):
same-scope wrong-order hits prevented shorter FTS backoff; 151 wrong-order
windows hid an eligible source in FTS and fallback, including partial last
word and one typo; actual Qt popup failed to show the shorter Quick Line.

The SQL query now applies the necessary ordered last-two-word condition
before the 150-window cap. The condition uses the same prefix or
one-Damerau-edit guard as the existing Python ranking. No persistent
schema changes, and no new facts or candidate generation. Existing
scope, area, protected-suffix and final ordered-ranking guards remain.
FTS tries shorter queries until a ranked eligible result, not just a
raw SQL result. The ordinary FTS priority and score are unchanged.

The actual Qt regression uses neutral synthetic wording, saves two
Quick Lines via the editor, invokes the popup and accepts the correct
shorter suffix with Tab. Tests do not access patient data.

## Source-backed lookup comparison
Pinned base and patched retrieval in same disposable stock profile,
alternating execution order, 400 deterministic three-word source
contexts with their sources still indexed. Index: 499 sources, 277488
windows, 3726 phrases, 183070720 bytes. Top 5 exact source suffix, MRR,
warm lookup p50/p95 milliseconds, cloud CPU (not target-PC latency).
This is a retrieval check, not a medical quality or unseen-source test.

| Path | Base hits | Fixed hits | Base MRR | Fixed MRR | Base p50/p95 | Fixed p50/p95 |
|---|---:|---:|---:|---:|---:|---:|
| FTS | 349/400 | 349/400 | .70675 | .70675 | 3.0032/15.0417 | 2.9897/15.8933 |
| fallback | 170/400 | 336/400 | .37142 | .68721 | 12.3552/49.6700 | 45.7434/68.5586 |

Fallback recall markedly improves at an observed latency cost; this
is a separate SQL-only contingency, not the normal FTS path. No claim
of a gain in general intelligence or target-PC speed.

## Synthetic stress
300 repeated warm lookups per case, same study/region; hits are repeated
retrieval of one expected source, not independent samples.

| Path, decoys | Base hits | Fixed hits | Base p50/p95 ms | Fixed p50/p95 ms |
|---|---:|---:|---:|---:|
| FTS, 1 wrong-order | 0 | 300 | .0241/.0432 | .0407/.0646 |
| FTS, 151 wrong-order | 0 | 300 | .4124/.4924 | .1609/.1942 |
| fallback, 1 wrong-order | 300 | 300 | .0350/.0493 | .0359/.0533 |
| fallback, 151 wrong-order | 0 | 300 | .2782/.6127 | .1203/.2565 |

No new EXE, main, installed build, or personal data changed.

Final targeted gate: 52/52 in 55.596 s (including actual Qt and existing
scope, provenance, slot Tab, transition suites). Additional protected
suffix backoff regression passed together with the other ordered SQL
tests, making 53 distinct checks over the two runs. Max transition GUI
tick 183.68 ms locally; not a full app latency benchmark. Windows CI
pending. The protected suffix case also fails on the pinned base.
