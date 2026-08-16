# ResearchOps Skill & Trace Fabric

GOAI 2026 Agent Infrastructure M1 submission for governable, reviewable, and replayable multi-agent research operations.

**Online demo:** https://researchops-trace-fabric.wuer3624.chatgpt.site

The reference module coordinates five visible conversation lanes and seven versioned ResearchOps skills while keeping four authority planes separate:

- **AgentTeams** coordinates collaboration and bounded handoffs.
- **OpenClaw / QwenPaw / Hermes** are explicit model-runtime routes, not implicit authority.
- **AgentOps MIS** owns task state, permissions, prepared actions, human approval, and audit evidence.
- **Research Lab** owns protocol freeze, evidence quality, and scientific claim gates.

The repository contains an executable local Phase B reference runtime, deterministic trace builder and read-only replay, attack and end-to-end checks, an interactive presentation demo, and the submitted proposal PDF. It does **not** contain the AgentOps MIS product core, private conversations, raw prompts or responses, credentials, production endpoints, or inherited private repository history.

## Verified evidence

| Evidence lane | Result |
| --- | ---: |
| Core static checks | 1450 passed |
| Phase B runtime checks | 86 passed |
| Semantic attack cases | 19 / 19 blocked |
| Deterministic trace rebuilds | 10 / 10 stable |
| End-to-end governance chains | 7 passed |
| Replay side effects | 0 |

The counts above are local reference-runtime evidence. They are not claims of live AgentTeams interoperability, production deployment, or scientific-result validity.

## GOAI preliminary evaluation alignment

The submission is organized against the official Agent Infra dimensions published for the preliminary stage:

| Official dimension | Weight | Primary evidence |
| --- | ---: | --- |
| Scenario value and industry replicability | 25% | Proposal sections 1–2; reusable ResearchOps workflow |
| Multi-agent collaboration and autonomous closure | 25% | Five lanes, bounded handoffs, controller and E2E checks |
| Skill engineering and ecosystem reuse | 25% | Seven versioned skill contracts, registries, inputs/outputs and failure boundaries |
| Engineering, runtime validation and secure auditability | 20% | Phase B runtime, deterministic TraceBundle, attack matrix and read-only replay |
| Open / open-source contribution | 5% | Source-visible reference module, schemas, examples, demo and reproducible checks |

Detailed claim-to-evidence mapping is in `docs/competitions/goai-2026/SCORE_EVIDENCE_MATRIX.md`.

## Repository map

- `docs/competitions/goai-2026/` — architecture, routing, evidence matrix, schemas, examples, and reference runtime.
- `profiles/goai-agent-infra/` — proposed five-lane profile and pinned AgentTeams baseline.
- `skills/researchops/` — seven bounded, versioned skill contracts.
- `demo/` — interactive presentation site source.
- `output/pdf/` — validated M1 proposal PDF.

## Run the reference checks

Python 3.11+ is recommended; the runtime uses only the Python standard library.

```bash
python3 docs/competitions/goai-2026/validation/validate_goai_m1_phase_b.py
python3 docs/competitions/goai-2026/validation/goai_m1_controller_smoke.py
python3 docs/competitions/goai-2026/validation/goai_m1_trace_replay_smoke.py
python3 docs/competitions/goai-2026/validation/goai_m1_e2e_smoke.py
```

## Run the demo

```bash
cd demo
npm install
npm test
npm run dev
```

The demo is a presentation surface. It does not invoke models, access production services, persist visitor data, or execute external side effects.

## Rights and disclosure

This is a source-visible competition evaluation release, not an open-source license grant. See [LICENSE.md](LICENSE.md), [NOTICE.md](NOTICE.md), [SECURITY.md](SECURITY.md), and [SBOM.md](SBOM.md).
