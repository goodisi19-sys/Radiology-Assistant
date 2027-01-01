# Compact Russian cross-encoder screening — 1 January 2027

Model: ARGA100/ru-reranker-modernbert-small (34.5M parameters, MIT label), pinned revision 8d4ea05d7c793bc812879ca18e7e310ac4cb228f. Official card: https://huggingface.co/ARGA100/ru-reranker-modernbert-small. Its generic self-reported benchmark is not clinical evidence. The official repository provides FP32 safetensors (~138 MB), not a ready ONNX export.

Local PyTorch CPU test, 2 threads, max 128 tokens per pair, top 8 existing candidates, real typed prefix with/without preceding 2 lines, 180 source-backed cases from 497-template fixture; source already indexed, not independent clinical validation. No remote inference; no app/runtime changes.

| Method | Top-1 /180 | Top-3 | MRR |
|---|---:|---:|---:|
| Lexical baseline | 100 | 153 | 0.7204 |
| Cross encoder prefix | 56 | 136 | 0.5612 |
| Lexical + prefix fusion | 86 | 147 | 0.6738 |
| Cross encoder prior lines | 58 | 133 | 0.5623 |
| Lexical + prior fusion | 91 | 147 | 0.6808 |

Top-8 score latency p50/p95: prefix 49.802/195.539ms, prior 86.576/208.434ms; peak RSS 634204 KiB on cloud CPU, not target Windows measurements. Six synthetic protected-attribute contrasts: 5/6 correctly ranked, insufficient for safety. Best fusion worsened 56 and improved 36 rankings. Reject integration; ONNX export is not justified by these quality results. Weights not committed.

Reproduce: generate source-backed fixture using research/dot_context_2026_12_30/probe_context.py --limit 180 --full --real-prefix --output <summary> --fixture <private fixture>. Download pinned official model to a private local directory, create metadata.json with ID/revision/license/file hashes, install torch CPU, transformers 5.12.1, numpy, safetensors, run evaluate.py with RAD_MODEL_DIR, RAD_FIXTURE and RAD_RESULTS. Never upload corpus/fixture or patient data. Clinical guardrails stay unchanged.
