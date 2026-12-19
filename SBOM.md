# Software Bill of Materials

Snapshot date: 2026-08-25.

## Reference runtime

- Python 3.11+.
- Standard library only; no required PyPI packages.

## Interactive demo

Direct runtime dependencies are pinned in `demo/package.json` and the full transitive dependency graph is locked by `demo/package-lock.json`.

- `next` 16.3.1
- `react` 19.2.6
- `react-dom` 19.2.6

Build and development dependencies, including vinext, Vite, Wrangler, TypeScript, ESLint, Tailwind CSS, and Cloudflare tooling, are likewise pinned in those files. This document is a human-readable inventory; `package-lock.json` is the authoritative JavaScript dependency lock.

## Optional external evaluation checkouts

These projects are not vendored, imported by the reference runtime, or included in
the submission archive. The live benchmark adapters require separate checkouts and
fail closed unless their pinned source identity matches:

- `tau2-bench` `v1.0.1`, commit `fc0055dc4e0a316c3f83133267fbd6faaa770992`.
- `agentdojo` `0.1.35`, commit `089ed468cf3ed0322acc66b0211f26d9d90dbf60`.

Each upstream checkout's own lockfile is authoritative for its transitive Python
dependencies. Generated reports retain source-identity evidence but never vendor
the upstream datasets, prompts, trajectories, credentials, or model responses.
