# Verification evidence

Research date: 3 December 2026.

| Official representation | Observation | Remaining question |
| --- | --- | --- |
| [Electronic bulletin](https://etesty.md.gov.cz/ro/Bulletin) | Latest listed publication is 8 October 2026. The [current PDF link](https://etesty.md.gov.cz/binary_content_storage/Vestnik/etesty_za_20261008_195641.pdf) has a dated filename. | Obtain the PDF bytes, checksum and effective release scope. |
| [Online bulletin](https://etesty.md.gov.cz/ro/Bulletin/List?id=99) | The public list includes IDs, dated entries, ordered choices and explicit `data-iscorrect` on options. Page 2 of category 54 accepted the public `pageSize=5&pagex=2` parameters. The markup contains separate answer-image and video references. | Verify full traversal, total coverage, group B and media bytes. |
| [Group B safe-driving practice](https://etesty.md.gov.cz/ro/DLArea/Index?id=3) | The [Ministry home page](https://etesty.md.gov.cz/ro/Home/) explicitly links this lesson for B. Its page embeds a list of 101 internal question IDs observed in the browser. The public lesson client uses the [structured question response](https://etesty.md.gov.cz/api/v1/PublicWeb/Question/2253), which supplies question and answer IDs, dates, points and explicit correctness. Observed [video](https://etesty.md.gov.cz/api/v1/PublicWeb/Question/5653) and [image answers](https://etesty.md.gov.cz/api/v1/PublicWeb/Question/2084) also expose media hashes. | Reconcile the complete topic and group scopes. The legacy lesson route is not a documented export API and belongs to the same official service. |
| [New eTesty](https://etesty.md.gov.cz/et) | The public group B sample rendered 25 questions, the legal category quotas and 30 minutes. One video looped automatically. Another accepted an answer before playback and offered Replay after playback. | Inventory and verify all modes across applicable dynamic tasks. |
| [Paper tests](https://etesty.md.gov.cz/ro/PrintPaperTests) | Official group B random sample facility. | Useful for spot checks only. |
| [Ministry information response](https://md.gov.cz/Ministerstvo/Zadost-o-poskytnuti-informace-(1)/Poskytnute-informace/Testove-otazky-(1)) | The search index reproduces the Ministry's discussion of rights, hosting and the absence of a public API. The live page presented a verification challenge. | Retain the complete response as review evidence and obtain explicit coverage for intended multimedia uses. |

The initial approved group B count is zero. The web listing's page total is not an authoritative question count. Candidate data require exact IDs and independent field verification. A fixture result is not live or independent source evidence.

The public listing contains at least one two-choice question with two complete statements, [RP2110009](https://etesty.md.gov.cz/co/DLTest/AnswerDetailSt?id=5378&qn=7). Preserve the official alternatives and flag such records for independent review. The group B safe-driving lesson is only one part of group applicability. Section 17 also sets group-specific topic scope for vehicle conditions and related regulations.

## Executed checks

- The [full online check](https://github.com/Jyskra/ridicak-volne/actions/runs/47188612453) cross-checked 1,136 records between the all-question view and the seven category listings. It reconciled all 101 records from the public group B safe-driving lesson and compared a structured sample against its bulletin entry.
- The same run verified the published digests of three image-only options on one official question.
- The [first PDF comparison](https://github.com/Jyskra/ridicak-volne/actions/runs/47187499204) retrieved the dated PDF and extracted text. The strict bracketed-header parser recognized zero question IDs. Keep this release unapproved until the independent representation can be reconciled.
- [CI](https://github.com/Jyskra/ridicak-volne/actions/runs/47188971512) passed the 39 Python tests covering source parsing, verification, release consistency and failure handling.
