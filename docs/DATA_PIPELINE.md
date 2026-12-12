# Data pipeline

Use public official sources and rate-limited ordinary HTTPS. Stop on access challenges. Keep raw response bytes and retrieval metadata out of the web bundle and the public Git history.

The acquisition path compares the full online category lists against the corresponding bulletin PDF, then uses official group-specific evidence for applicability the PDF cannot establish. Record fields absent in either representation and require independent manual evidence. Do not substitute sample exams or unofficial answer keys.

Use conservative whitespace normalization for comparison only. Retain the original representations and source ordering. Preserve explicit correct-answer identity and source references. Missing or conflicting answers, uncertain groups, missing media and failed retrieval all block promotion.

## Candidate acquisition

    python -m pipeline discover
    python -m pipeline sample
    python -m pipeline acquire --with-pdf

The sample reads a single known official category page. The full import walks category lists 52–58 and the all-question list, validates pagination and compares their ID sets and content. Both views come from one online system. It checks the identified release before and after the crawl. The `--with-pdf` option downloads that candidate's exact PDF and records its hash. The response cache stores bytes, hashes and retrieval metadata under `.work/evidence`. A successful candidate is an all-groups online snapshot with unknown group applicability. It cannot be activated.

To compare the candidate's ID set with a separately retrieved bulletin PDF, install Poppler's `pdftotext` and run the independent extractor.

    python -m pipeline.pdf_audit --candidate .work/candidate-2026-10-08.json --pdf .work/bulletin-2026-10-08.pdf

The diagnostic hashes its inputs and reports exact ID set differences and duplicate header IDs. For the recognized chapter layout it also checks the position of correct choices and point values. Require the exact edition and verify wording and media separately. Use `--offline` on the acquisition commands to reproduce a candidate from previously cached evidence.

The public Ministry practice lesson also exposes structured records through its own client. Use `python -m pipeline.sources.lesson --lesson 3` for one read-only probe. The `--with-lesson` acquisition flag reconciles the complete group B safe-driving lesson ID set with the online bulletin, then compares one structured question against its bulletin entry. Add `--compare-lesson-records` to check the available fields of every record in that lesson and report discrepancies in `.work`. Complete examination applicability, media playback, and independent PDF comparison still require review.

Run `python -m pipeline.sources.lesson --media-record 5653` to check the referenced video sample against its published SHA-256 digest and media type. For answer illustrations use record 2084. A successful result verifies the sampled bytes and their basic container signatures. The release still needs playback, coverage and rights verification.

The GitHub workflow's `data-audit` label on a same-repository pull request requests the full online crawl and lesson comparison. The `pdf-audit` label or manual `audit` input also requests the substantially larger PDF and exact ID comparison. Public logs report counts and hashes. The runner does not upload candidate content or PDF files.

## Review workflow in 2.0

The default branch runs `catalogue-review.yml` daily at 04:19 UTC. It probes the edition and one page. On Sunday, a manual run or a different edition, it runs `python -m pipeline.release` with Pillow, FFmpeg and Poppler. The public requester uses a minimum 1.5 second interval, validates response sizes and formats and supports conditional requests using the local evidence cache. Hosted runs start clean. Do not publish the cache.

1. Fetch all lists, distinct lesson memberships, per-record evidence and media where a complete new candidate is possible. Compare current and proposed revisions, verify published hashes, decode media and reconcile the independent PDF codes, points and keys. Check that the release and lesson membership did not change. On source errors, unexplained omissions, altered approved practice revisions or failed checks, leave the last public dataset intact.
2. A mismatch between edition and category IDs still fails strict `pipeline acquire`. For the previously verified edition only, the review command can separately reconcile all categories and lessons against the current content, check every omitted record's validity and compare the PDF hash with `docs/validity.json`. Run `python -m pipeline.reconcile` to see the evidence. An unchanged expiry report creates no PR. A verified change creates a **validity-only** report. It cannot be staged as a dataset. This diagnostic does not re-download every video. Review and update `docs/validity.json` and `web/assets/availability.mjs` together after approval.
3. Review files are local to `.work/release`. Add `--offline` to replay from `.work/release/evidence`. The stand-alone reconciliation command uses `.work/evidence`. The workflow pushes only the change report and manifest to `data/review-<sha256>`. It checks all PR states to avoid duplicate proposals. An Actions token allowed to create PRs is required. No branch protection or account permissions are changed here.
4. A maintainer compares the evidence, rights, changed fields and stable revisions with a local rerun, then explicitly approves that exact digest. Do not merge a report as if it were the public dataset. For compatible changes, run `python -m pipeline.release --approved-sha256 <approved digest>` in an isolated checkout of the matching base. It checks the digest and images and stages files only locally. The digest binds content but does not authenticate a reviewer. Require human approval on GitHub. Different editions require renewed paper/lesson evidence and a reviewed migration before staging.
5. Put approved data, applicable images, validity evidence, migration checks and `web/assets/releases.mjs` in the reviewed change. Do not commit raw responses, MP4s or PDF files. Re-run [all tests](TESTING.md), review Pages preview and obtain final approval on that revision. Only a maintainer merge into main publishes through the existing Pages setup.

## Rollback

Branch from the deployed main revision. Use `git revert <approved-data-commit>` for a single data change or `git revert -m 1 <merge-commit>` for a dedicated data merge. Restore the matching JSON files, media, release metadata and validity evidence as one unit. Check progress against the old and newer revision on a copy, run the build and tests and review the rollback PR before merging. Do not reset a shared branch or clear user storage. Offline installations need connectivity and a worker activation before a withdrawal takes effect.

The [Czech road sign review](SIGNS.md) uses a separate command, source catalogue, review folder and approval diff. Updating the bulletin never regenerates the signs.
