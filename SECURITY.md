# Security

Report vulnerabilities through the repository's private vulnerability reporting feature if available. If it is disabled, contact the maintainer privately and share affected versions, impact and how to verify the issue. Avoid posting secrets, private data or exploit details publicly.

The pipeline fetches only expected official HTTPS origins. It rejects unexpected redirects, oversized or partial bodies, media URLs on unapproved hosts and unmatched source structures. External source text is inert data. Raw files and unapproved candidate snapshots stay outside the Git history and public artifacts.

The draft workflows use read-only repository access. Do not execute code from a fork workflow with write permissions or credentials. Public deployment requires a separately approved release.
