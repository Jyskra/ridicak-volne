# Verification commands

Run `python -m unittest discover -s pipeline/tests -v` from the repository root. Tests use synthetic HTML saved in the test suite. Live official source checks are read-only and separate from fixture tests.

For the app, run `node --test tests/model.test.mjs` and `node scripts/build.mjs`. With Playwright 1.60.0 and Chromium installed, run `python tests/browser_smoke.py`. Use `CHROMIUM_PATH` to select an installed Chrome for local testing.

The browser checks use the bundled practice dataset. They cover saved immediate feedback, results, mistake review, history, catalogue search and widths from 320 to 1440 pixels, deadline restoration and expiry on reload, and practice with the network disabled after initial loading.

Set `RESULT_SCREENSHOTS` to an output directory to capture the 8/10 results at 360 and 1440 pixels. The browser suite also verifies a perfect score, an incomplete attempt, keyboard focus, and explanation visibility in practice and timed sessions. The explanation texts in this test are fixtures.

Later milestones add unit, integration and browser verification, physical-device and screen-reader checks, and release evidence. No fixture result approves a candidate dataset.

The full catalogue check exercises group filtering and source-only entries. It opens a verified image question, magnifies the image, submits an answer and reviews the error at widths of 360, 390, 768 and 1440 pixels. Set `CATALOGUE_SCREENSHOTS` to an output directory to capture the homepage at 390 and 1440 pixels during that check.

Video practice checks verify the official playback link and answer feedback without consuming video bandwidth. The regular training pool is checked separately. For a first-visit transfer estimate, separate the compressed application and catalogue files from the images preloaded for offline practice. Content-addressed images already stored by the service worker are reused on release updates.
