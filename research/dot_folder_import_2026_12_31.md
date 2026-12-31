# Folder import and duplicate maintenance

Base: isolated experimental profile branch d1cbc128. Production main and previous test package unchanged. Local only, no upload of documents.

- Library menu folder import scans subfolders and supported documents; previews text/errors, modality and anatomical area before selection and confirmation.
- DOCX, ODT, RTF, plain text/Markdown, text PDF and ZIP entries. Unsupported binary DOC and scanned/encrypted PDFs report errors, not guessed content. Existing excluded folders remain excluded.
- Reimports skip exact duplicates. Explicit duplicate cleanup requires matching raw and effective text plus modality/category, with backup and confirmation. Different dimensions, negations, spacing and line breaks stay separate. Source tombstones survive restart. Existing editor draft and personal verified memory stay intact.
- CT metadata reaches context index and tree. MR and CT grouping do not replace report text.
- Four synthetic tests (three parser/database and one actual Qt editor/menu flow) passed with source launch and new pinned parsers. Windows CI repeats all source tests, then four packaged smoke suites plus ordinary executable/profile isolation.
- Model trial report: research/dot_model_review_2026_12_31/README.md. Unproven neural ranking and NLI are not shipped.
