# Architecture

The first target is a static, local-first PWA for group B with no account, analytics, backend dependency or deployment before release approval.

1. A Python pipeline reads versioned official source evidence, validates exact question identities and compares independent representations. It emits candidate data and discrepancy reports for human review.
2. An approved release uses immutable content revisions and a signed-off activation pointer. Failed imports and partial downloads never update the pointer. Critical withdrawals can invalidate affected content when the application is online.
3. An independent TypeScript domain owns selection, scoring, exam timing and learning scheduling. Rules, datasets and question revisions are pinned to each attempt.
4. An IndexedDB transaction owns changes to attempts, learning history and settings. The exam deadline is absolute. Monotonic time within a running instance detects wall-clock anomalies. Cross-tab writes must use a consistent revision and deadline.
5. The Czech React interface uses Vite for static builds and semantically describes each state. The PWA caches shell, data and optional multimedia independently. Media needed by a selected exam is checked before starting its timer.
6. GitHub Actions verifies changes and proposes dataset updates. Production deployment requires an explicitly approved dataset, a validated software build and maintainer approval.

A public read-only client can inspect its own data. It cannot provide certified examination security. This architecture keeps the simulation predictable without locking the browser or introducing accounts.
