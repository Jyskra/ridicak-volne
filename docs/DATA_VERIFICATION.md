# Verification evidence

The [catalogue audit](CATALOGUE_AUDIT.md) records the current all-groups release and the codes that require an official-source fallback. Run `python -m pipeline.catalogue` with Pillow and FFmpeg installed to reproduce the audit in `.work/catalogue`. Compare the report and staged assets before incorporating the catalogue. The complete Group B exam pool remains a separate verification task.

Research updated 4 December 2026.

| Official representation | Observation | Remaining question |
| --- | --- | --- |
| [Electronic bulletin](https://etesty.md.gov.cz/ro/Bulletin) | Latest listed publication is 8 October 2026. The [current PDF](https://etesty.md.gov.cz/binary_content_storage/Vestnik/etesty_za_20261008_195641.pdf) was retrieved and hashed. | Confirm effective release scope and reconcile PDF question blocks. |
| [Online bulletin](https://etesty.md.gov.cz/ro/Bulletin/List?id=99) | The public list includes IDs, dated entries, ordered choices and explicit `data-iscorrect` on options. The all-question list and seven category lists agree on 1,136 records for the 8 October 2026 release. The markup contains separate answer-image and video references. | Compare the PDF question blocks and establish the official Group B exam applicability for each record. |
| [Group B safe-driving practice](https://etesty.md.gov.cz/ro/DLArea/Index?id=3) | The [Ministry home page](https://etesty.md.gov.cz/ro/Home/) explicitly links this lesson for B. Its page embeds a list of 101 internal question IDs observed in the browser. The public lesson client uses the [structured question response](https://etesty.md.gov.cz/api/v1/PublicWeb/Question/2253), which supplies question and answer IDs, dates, points and explicit correctness. Observed [video](https://etesty.md.gov.cz/api/v1/PublicWeb/Question/5653) and [image answers](https://etesty.md.gov.cz/api/v1/PublicWeb/Question/2084) also expose media hashes. | Reconcile the complete topic and group scopes. The legacy lesson route is not a documented export API and belongs to the same official service. |
| [New eTesty](https://etesty.md.gov.cz/et) | The public group B sample rendered 25 questions, the legal category quotas and 30 minutes. One video looped automatically. Another accepted an answer before playback and offered Replay after playback. | Inventory and verify all modes across applicable dynamic tasks. |
| [Legacy Group B sample](https://etesty.md.gov.cz/co/DLTest/SampleTest/B) | The [embedded-data probe](https://github.com/Jyskra/ridicak-volne/actions/runs/47369237267) found 25 unique codes in an inline script. The [strict JSON probe](https://github.com/Jyskra/ridicak-volne/actions/runs/47369630570) did not find a JSON container that binds 25 distinct question records to ordered test slots. | Establish individual sample membership from verified positions or a documented source field. Random practice samples cannot establish the complete exam bank. |
| [Paper tests](https://etesty.md.gov.cz/ro/PrintPaperTests) | The group B route produces a random 25-question sample with a points and answer-key grid. Prompts can establish individual sample membership when wording, choices and points match a unique official record. | The printed sample omits stable question IDs and cannot establish the complete group B pool. |
| [Ministry information response](https://md.gov.cz/Ministerstvo/Zadost-o-poskytnuti-informace-(1)/Poskytnute-informace/Testove-otazky-(1)) | The search index reproduces the Ministry's discussion of rights, hosting and the absence of a public API. The live page presented a verification challenge. | Retain the complete response as review evidence and obtain explicit coverage for intended multimedia uses. |

The practice preview includes 65 reviewed Group B safe-driving items. Approval of a complete Group B examination dataset still requires exact applicability and independent field verification. The page total is only navigation metadata. Live audit evidence and fixture results have separate records.

The public listing contains at least one two-choice question with two complete statements, [RP2110009](https://etesty.md.gov.cz/co/DLTest/AnswerDetailSt?id=5378&qn=7). Preserve the official alternatives and flag such records for independent review. The group B safe-driving lesson is only one part of group applicability. Section 17 also sets group-specific topic scope for vehicle conditions and related regulations.

## Executed checks

- The [full online check](https://github.com/Jyskra/ridicak-volne/actions/runs/47188612453) cross-checked 1,136 records between the all-question view and the seven category listings. It reconciled all 101 records from the public group B safe-driving lesson and compared a structured sample against its bulletin entry.
- The [complete lesson comparison](https://github.com/Jyskra/ridicak-volne/actions/runs/47189680232) found zero field differences across those 101 questions when comparing separately fetched structured and bulletin records. It checked the IDs, points, wording, choice order, correct choice and media URLs.
- The same run verified the published digests of three image-only options on one official question.
- The [first PDF comparison](https://github.com/Jyskra/ridicak-volne/actions/runs/47187499204) retrieved the dated PDF and extracted text. The strict bracketed-header parser recognized zero question IDs. Keep this release unapproved until the independent representation can be reconciled.
- The [second PDF comparison](https://github.com/Jyskra/ridicak-volne/actions/runs/47189181573) independently found all 1,136 online question codes somewhere in the 641,029 extracted PDF characters. Its header layout checks still failed. Token coverage does not establish exact PDF question blocks, absence of additional IDs or agreement on answer wording, the key and multimedia. PDF SHA-256 `c50ac53afb63821d6baa68b4008031c6fe40ae7fe3cdd0fac3aad8af84018af9`.
- The [first expanded lesson audit](https://github.com/Jyskra/ridicak-volne/actions/runs/47367855624) matched all 101 records, with zero missing or disputed. It found 65 text questions, 33 questions with image formats awaiting decoder support, and 3 MP4 questions. The three MP4 files matched their published hashes. Video metadata probing was unavailable on that runner.
- The [second expanded lesson audit](https://github.com/Jyskra/ridicak-volne/actions/runs/47368848488) verified 45 PNG references across 33 static-image questions. The first expanded draft staged 98 Group B safe-driving questions, comprising 65 unchanged text questions and 33 image questions. The separate FFmpeg check fully decoded the 3 MP4 files after SHA-256 verification. The draft excludes the video questions pending redistribution review and verification of their official playback controls.
- The [complete bulletin and structured-record audit](https://github.com/Jyskra/ridicak-volne/actions/runs/47366757754) checked 1,136 records for the 8 October 2026 release. It found 1,110 matching records, 26 disputed records and zero missing records. The 101 explicitly listed B safe-driving records all matched. The remaining 1,035 records had unresolved B applicability within that audit. It recorded 283 matched media references and 272 references outside that run’s format allowlist. That full-catalogue run preceded PNG support and compared media metadata. It did not download and verify all media bytes.
- The [paper sample audit](https://github.com/Jyskra/ridicak-volne/actions/runs/47371408854) verified the Group B heading, all 25 numbered slots and their points, and the complete printed answer key. It uniquely matched 12 active text questions to complete bulletin wording, ordered choices, and the structured answer mapping. Ten are outside safe driving. Eleven slots require media and two have unresolved choice layouts. The official sample was retrieved at 16:02:35 UTC on 4 December 2026. Its SHA-256 is `af6dcb882018318476d1ffe832c5c15bdc211746d3b4f38ba98e56c3e7f969b3`.
- The [draft paper staging run](https://github.com/Jyskra/ridicak-volne/actions/runs/47372362105) verified 17 of 25 slots in a different official sample. Eight require media. Four of the 17 verified questions were already in the draft. The 13 additions include eight road-rules, two vehicle-conditions, two related-regulations and one first-aid question. The [draft review dataset](https://github.com/Jyskra/ridicak-volne/commit/14e6c7b) now contains 111 questions. The sample was retrieved at 17:08:14 Prague time on 4 December 2026. Its SHA-256 is `d1944a71620335e214bc419dadc9afc806adee086f296dd76d0cbeff03fda051`.
- [CI](https://github.com/Jyskra/ridicak-volne/actions/runs/47188971512) passed the 39 Python tests covering source parsing, verification, release consistency and failure handling.

A complete Group B exam release requires an authoritative list of the applicable active question codes and any required media redistribution terms. The documented practice subset can be reviewed separately.

## Reproduce the Group B audit

The [Ministry home page](https://etesty.md.gov.cz/ro/Home/) explicitly labels its safe-driving lesson for Group B. Its list establishes membership for 101 distinct practice records in that lesson. The other practice links have general topic labels. The structured response field `basketScopeId` remains unclassified. The audit records its value for source review and leaves eligibility unresolved for records outside the explicit lesson.

The original text-only practice build included 65 questions from that lesson. The current review dataset records separately how many questions were added using a verified paper sample.

Run the scoped audit to reconcile the lesson against separately acquired bulletin and structured records.

```sh
python -m pipeline.group_b_audit \
  --report .work/b-audit.json \
  --expected-release 2026-10-08
```

Add `--audit-all` to enumerate the entire online bulletin and fetch each structured record. This checks content outside the Group B lesson while leaving those records’ group applicability unresolved. It can take about half an hour at the pipeline’s request interval. An access refusal, rate limit or HTML challenge from a structured or binary endpoint stops acquisition. Use `--offline` to replay the same audit from a populated evidence cache.

The audit compares the official question code, numeric source ID, point value, prompt, answer options in order, and correct choice. It compares media URLs and formats in the exact prompt or choice slot. It records display-only whitespace differences separately and retains the bulletin wording. It checks the lesson ID set and bulletin release again before producing results. The report distinguishes matching content, missing responses, and disputed content. These are separately acquired forms of the same official service. The independent PDF coverage work remains a separate check.

To verify still-image bytes and prepare an unapproved practice candidate, install Pillow in the pipeline environment and run the media options below. The command writes the report, unapproved practice JSON and verified still-image bytes within `.work`. It keeps each unchanged text question’s existing content revision.

```sh
python -m pip install Pillow==13.0.0
python -m pipeline.group_b_audit \
  --report .work/b-audit.json \
  --candidate .work/b-candidate.json \
  --asset-dir .work/b-assets \
  --expected-release 2026-10-08 \
  --verify-images --verify-videos
```

Image checks require the official URL, expected MIME type, matching published SHA-256 and a successful full JPEG or PNG decode. They apply to prompt images and every image choice. The still-image candidate also requires static presentation settings and a valid current question interval. It excludes animations and omits unresolved or unavailable images. The report keeps a separate count of each classification.

The video audit verifies the official SHA-256 and MP4 file header. When `ffprobe` is installed, it also records stream dimensions and duration. The additional FFmpeg run tested the full decoding of all three scoped video files. Their official examination controls and redistribution terms still require review. Keep raw reports and unstaged assets in the work directory. The draft bundles only the verified still images.

## Reproduce one paper membership sample

Install Poppler’s `pdftotext` and `pdfplumber==0.11.11` alongside the pipeline dependencies. The command requests one official group B PDF, checks its numbered slots and positional answer key, and compares each complete text-only item with its unique bulletin and structured records. Each request can generate a different test. Pass `--offline` to reproduce the same sample from a populated local evidence cache.

```sh
python -m pipeline.paper_b_audit \
  --output .work/paper-b-proof.json \
  --candidate .work/paper-b-candidate.json \
  --expected-release 2026-10-08
```

The optional candidate includes active, plain-text records with familiar practice settings and a per-question PDF hash, retrieval time and ordinal. Keep the unapproved file within the work directory. The report’s membership count can be higher than its candidate count because display settings and current validity are separate eligibility checks.
