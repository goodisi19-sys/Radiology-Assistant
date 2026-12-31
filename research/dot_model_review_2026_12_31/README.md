# Local model review — 31 December 2026

Independent CPU tests on the same first 180 cases from the reproducible 1200 real-prefix source-backed fixture of the 497-template library, branch `d1cbc128`. This is not a clinical evaluation and no patient data or template fixture is included in this directory. The working models are unchanged.

## Kasya-embed-150M

Official model: https://huggingface.co/Quakeer444/Kasya-embed-150M (Apache-2.0, Russian primary, author reports 73.37 on ruMTEB, not radiology autocomplete). Revision `852321007b9259b88526f6146ca6ed85a1acf139`, official INT8-weight ONNX 279,479,078 bytes SHA-256 `c25dedb01d5b1de26639a205ab890b3e4a7141bd4a18d31eb5a964851a686280`, Dense 2,362,528 bytes SHA `e58a11994534a4a899e1db67c24bfb62d6271e6c8d4ddf9a34b2aad93858d384`. ONNXRuntime 1.32.0, 2 CPU threads, 128 tokens, mean pooling + Dense + L2, cached library embeddings. Existing runtime pin remains 1.23.2.

| Approach | Top-1 /180 | Top-3 | MRR |
|---|---:|---:|---:|
| FTS | 100 | 153 | 0.7204 |
| Hardened source transition | 105 | 154 | 0.7357 |
| Kasya prefix only | 96 | 155 | 0.7058 |
| FTS + Kasya prefix | 109 | 157 | 0.7496 |
| FTS + Kasya bounded prior lines | 97 | 150 | 0.7041 |

Prefix fusion worsened 35 cases, improved 41; it does not use the hardened medical guard. Median 115.9 ms, p95 155.9 ms; peak RSS 507688 KiB. Bounded prior: median 160.0 ms, p95 215.4 ms, peak RSS 525132 KiB, 42 improved/44 worsened. Model materialization ~921 ms, 522 unique candidate vector precompute ~32.9 s. Reject from typing loop; no clinical superiority established. Model weights deleted after evaluation; script and pinned hashes retained.

## Compact multilingual NLI

Official base https://huggingface.co/MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli (MIT, Russian XNLI author score 71.4%, not clinical). Third-party quantization https://huggingface.co/onnx-community/multilingual-MiniLMv2-L6-mnli-xnli-ONNX rev `ca5daf3d11b6c4b3143b1f4602a2edfb64c3ad7e`, 107,415,176 bytes SHA-256 `55614f3c7da74184742eaa0006b978744437aa91de9ba4913db42f94d7844a8f`. Derivative card lacks explicit separate licensing; do not distribute. 24 synthetic pairs: 8/24 correct, 5/9 contradictions detected, 6 false contradiction flags out of 15 noncontradictory. Median 1.37 ms, p95 2.36 ms; peak RSS 485064 KiB. Reject as medical warning agent even at high thresholds. Keep deterministic protected signatures.

Reproduce the benchmark fixture locally with the existing `research/dot_context_2026_12_30/probe_context.py --limit 1200 --full --real-prefix`; place the generated fixture in this directory as `fixture.json` (never commit it). In an independent venv install numeric/tokenizer/ORT 1.32.0/safetensors dependencies, run `fetch.py`, `evaluate.py 180`, `evaluate_windowed.py 180`, and `fetch_nli.py`, `test_nli.py` from this folder. See measured JSON. Do not send corpus text to any API.
