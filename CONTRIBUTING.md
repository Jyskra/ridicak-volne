# Contributing

Open a pull request from a development branch. Describe the affected workflow, reference authoritative sources for any exam behavior, and provide actual verification results.

For question data, include the official question ID, applicable group, source release, official reference and observed discrepancy. Use question revisions to bind manual verification to specific evidence. Include the explanation revision for explanation reports. Avoid sharing personal records.

For explanations, link the exact question revision and authoritative references, give the review date and identify the reviewer. Candidate explanations remain unavailable until independently fact-checked and approved by a maintainer.

Preserve official wording, option order, answer IDs, and media associations. Stop acquisition on incomplete traversal, conflicting evidence, unexpected markup, or an access challenge. Keep raw source snapshots and candidate data out of Git. A dataset change needs an independent check and maintainer approval.

Keep data acquisition independent of the UI. Preserve saved progress, dataset versions, and exam deadlines across reloads. Practice can give immediate feedback. An active exam shows feedback after finalization.

## Local development

Python 3.11.5 or newer is required for the acquisition pipeline. Run these commands from the repository root before requesting review.

```sh
python -m pip install -r requirements-pipeline.txt Pillow==13.0.0
python -m unittest discover -s pipeline/tests -v
node --test tests/*.test.mjs
node scripts/build.mjs
```

To open the local build, run `python -m http.server 8765 --directory dist` and visit `http://localhost:8765/`. See [testing](docs/TESTING.md) for browser verification.

## Deployment and project references

Cloudflare Pages builds the production site from `main` using `node scripts/build.mjs` from the repository root and publishes `dist`. See [the release checklist](docs/RELEASE_CHECKLIST.md) for production gates.

- [Architecture](docs/ARCHITECTURE.md)
- [Data acquisition](docs/DATA_PIPELINE.md)
- [Source research and verification](docs/DATA_VERIFICATION.md)
- [Examination rules](docs/EXAM_RULES.md)
- [Implementation roadmap](docs/ROADMAP.md)

Original code is [MIT-licensed](LICENSE). Official questions and multimedia have [separate rights](DATA_LICENSE.md).
