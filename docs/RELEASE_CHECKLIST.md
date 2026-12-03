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

## GitHub protection

The draft branch does not configure repository-level protection. Before production, open repository **Settings**, select **Branches**, and use **Add classic branch protection rule** for the `main` branch pattern. Require a pull request before merging, a review from an eligible maintainer, dismissal of approvals on new changes, and the current required CI checks. Disable force pushes and deletion. Keep a second eligible reviewer available for maintainer-authored PRs, which their author cannot approve. Verify that dataset approval continues to apply to the exact candidate revision.

Scheduled GitHub Actions run from the default branch. The current workflow checks the official source in read-only mode. Automatic candidate PR creation and an approval-aware deployment require a later release configuration.
