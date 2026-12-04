# Verification commands

Run `python -m unittest discover -s pipeline/tests -v` from the repository root. Tests use synthetic HTML saved in the test suite. Live official source checks are read-only and separate from fixture tests.

On the `preview` branch, run `node --test tests/model.test.mjs` and `node scripts/build.mjs`. With Playwright 1.60.0 and Chromium installed, run `python tests/browser_smoke.py`. Use `CHROMIUM_PATH` to select an installed Chrome for local testing.

The browser checks use the bundled 65-question preview. They cover saved immediate feedback, results, mistake review, history, catalogue search and widths from 320 to 1440 pixels, deadline restoration and expiry on reload, and practice with the network disabled after initial loading.

Later milestones add unit, integration and browser verification, physical-device and screen-reader checks, and release evidence. No fixture result approves a candidate dataset.
