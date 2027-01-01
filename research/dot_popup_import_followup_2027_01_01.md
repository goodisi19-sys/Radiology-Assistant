# Imported phrase popup modality regression

Base 52fd5c3e. Reproduced on Linux actual Qt editor: in a synthetic MRI draft, the ordinary whole-line prefix list offered imported CT, MR and ambiguous lines despite filtering the contextual index. Synthetic test failed before changes. No real reports used.
- Track imported source identities and normalized phrase/template references; backfill isolated profiles at startup and maintain in the import/delete transaction. Generic whole-line suggestion route now requires a live matching MR/CT reference for an imported source. Unresolved templates cannot enter this route. Shared and explicitly personal phrases are retained. The source-window path remains modality-tagged.
- Real editor popup model and actual Tab acceptance tested in both known study types, before/after restart, optional transition reranker off/on. Removed provenance tables' contents to exercise the old-profile backfill. Existing manual standard still selectable.
- Restrict exclusions to named collections (including archive/folder names), not arbitrary dated paths. Test dated CT files and ZIP members as well as agreed excluded folders/ZIPs.
- All eight import smoke tests passed through source app entry point. Windows full regression, actual compiled executable and private profile isolation mandatory before delivery. No clinical validation.
