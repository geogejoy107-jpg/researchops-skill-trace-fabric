# Software Bill of Materials

Snapshot date: 2026-08-16.

## Reference runtime

- Python 3.11+.
- Standard library only; no required PyPI packages.

## Interactive demo

Direct runtime dependencies are pinned in `demo/package.json` and the full transitive dependency graph is locked by `demo/package-lock.json`.

- `next` 16.3.1
- `react` 19.2.6
- `react-dom` 19.2.6

Build and development dependencies, including vinext, Vite, Wrangler, TypeScript, ESLint, Tailwind CSS, and Cloudflare tooling, are likewise pinned in those files. This document is a human-readable inventory; `package-lock.json` is the authoritative JavaScript dependency lock.
