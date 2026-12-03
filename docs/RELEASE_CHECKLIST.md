# Release checklist

Public deployment remains blocked until every applicable item is checked.

- [ ] Authoritative group B question IDs exactly match the individually validated release.
- [ ] Correct answer IDs, wording, ordering, scoring, categories, applicability and effective dates are verified.
- [ ] Every required image, video and other asset renders and has a verified provenance and checksum.
- [ ] Rights for the implemented distribution modes are documented, including offline copies.
- [ ] Official video playback, replay and answer selection behavior has been verified.
- [ ] Maintainer explicitly approved the dataset and public deployment. Independent instructor review has been requested.
- [ ] Required CI checks pass. The report includes actual coverage and 10,000 generated tests, with 95% branch coverage targeted for critical engine logic.
- [ ] Cross-browser, physical-device, keyboard and screen-reader testing is documented. Essential flows have no serious accessibility failures.
- [ ] Dependency and application security reviews are complete. No critical or high-severity release defects remain.
- [ ] Rollback and withdrawal are tested, including the limits for devices that remain offline.
