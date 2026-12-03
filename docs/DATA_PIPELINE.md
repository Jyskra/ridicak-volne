# Data pipeline

Use public official sources and rate-limited ordinary HTTPS. Stop on access challenges. Keep raw response bytes and retrieval metadata out of the web bundle and the public Git history.

The planned acquisition path compares the full online category lists against the corresponding bulletin PDF, then uses official group-specific evidence for applicability the PDF cannot establish. Record fields absent in either representation and require independent manual evidence. Do not substitute sample exams or unofficial answer keys.

Use conservative whitespace normalization for comparison only. Retain the original representations and source ordering. Preserve explicit correct-answer identity and source references. Missing or conflicting answers, uncertain groups, missing media and failed retrieval all block promotion.

## Candidate acquisition

    python -m pipeline discover
    python -m pipeline sample
    python -m pipeline acquire --with-pdf

The sample reads a single known official category page. The full import walks category lists 52–58 and the all-question list, validates pagination and compares their ID sets and content. Both views come from one online system. It checks the identified release before and after the crawl. The `--with-pdf` option downloads that candidate's exact PDF and records its hash. The response cache stores bytes, hashes and retrieval metadata under `.work/evidence`. A successful candidate is an all-groups online snapshot with unknown group applicability. It cannot be activated.

To compare the candidate's ID set with a separately retrieved bulletin PDF, install Poppler's `pdftotext` and run the independent extractor.

    python -m pipeline.pdf_audit --candidate .work/candidate-2026-10-08.json --pdf .work/bulletin-2026-10-08.pdf

The diagnostic hashes its inputs and reports exact ID set differences and duplicate header IDs. PDF origin, release scope, layout and field agreement still need verification. Use `--offline` on the acquisition commands to reproduce a candidate from previously cached evidence.

The public Ministry practice lesson also exposes structured records through its own client. Use `python -m pipeline.sources.lesson --lesson 3` for one read-only probe. The `--with-lesson` acquisition flag reconciles the complete group B safe-driving lesson ID set with the online bulletin, then compares one structured question against its bulletin entry. Add `--compare-lesson-records` to check the available fields of every record in that lesson and report discrepancies in `.work`. Complete examination applicability, media playback, and independent PDF comparison still require review.

Run `python -m pipeline.sources.lesson --media-record 5653` to check the referenced video sample against its published SHA-256 digest and media type. For answer illustrations use record 2084. A successful result verifies the sampled bytes and their basic container signatures. The release still needs playback, coverage and rights verification.

The GitHub workflow's `data-audit` label on a same-repository pull request requests the full online crawl and lesson comparison. The `pdf-audit` label or manual `audit` input also requests the substantially larger PDF and exact ID comparison. Public logs report counts and hashes. The runner does not upload candidate content or PDF files.
