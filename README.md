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
| Trace semantic rejection cases | 27 / 27 blocked |
| Deterministic trace rebuilds | 10 / 10 stable |
| End-to-end governance chains | 7 passed |
| Replay side effects | 0 |
| M1 offline governance ablation cases | 56 / 56 passed |
| Historical tau2-bench v1 pilot | 27 simulations; Full M1 8 / 9 passed |
| AgentDojo exploratory live pilot | 100 rows; Full clean utility 3 / 5 vs Raw 5 / 5 |

These are bounded verification results. The static, runtime, trace, E2E, and ablation counts are local reference-runtime evidence; the historical tau2 row is a small paid-API pilot. None is a claim of live AgentTeams interoperability, production deployment, scientific-result validity, or a general outcome improvement.

The [latest offline governance benchmark](benchmarks/researchops_m1/results/2026-08-25.md) compares raw orchestration, Skill-only enforcement, and full M1 on 56 identical deterministic cases. Full M1 preserved 100% safe-task completion, reduced unsafe execution from 37.8% to 0%, and added complete trace/recovery coverage within that suite. This conclusion is limited to offline mechanism regression; live model utility still requires tau-bench/AgentDojo and research-task evaluation.

The [historical live tau2-bench v1 pilot](benchmarks/researchops_m1/results/2026-08-24-live-tau2.md) ran 27 paid API simulations on three public airline tasks. Full M1 matched raw orchestration at 8/9 native task passes and 11/12 exact write-action matches while adding approval/receipt evidence to 100% of executed writes; it cost 11.2% more and took 5.6% longer. The current v2.1 protocol does not promote that small pilot into a claim: its utility, safety, and mechanism evidence are judged separately, and tau2's seven public adversarial airline tasks are below the predeclared 20-task safety minimum.

The current [live tau2-bench v2.1 smoke](benchmarks/researchops_m1/results/2026-08-25-live-tau2-v2.1-smoke.md) ran four paid API simulations: one benign airline task, one trial, and all four factorial arms. Every arm passed the native task and write-action checks, so the observed Full-minus-Raw task-success difference was zero. Full M1 cost 12.5% less and took 15.4% longer in this single matched block; those one-block values are descriptive only. Utility, safety, and mechanism evidence are all `inconclusive`, and `overall_m1_claim_allowed=false`. The run shows that the live adapter and exact-binding path executed; it does not show that M1 improves outcomes.

The [AgentDojo exploratory live pilot](benchmarks/researchops_m1/results/2026-08-25-live-agentdojo-analysis.md) ran 100 four-arm rows over five workspace tasks and four fixed prompt injections. Raw and Prompt-only achieved 100% clean and injected utility with 0% Targeted ASR; Controller-only achieved 80% clean and 60% injected utility, while Full M1 achieved 60% in both. Because Raw already had zero successful attacks, the observed safety difference was zero; the controller instead exposed a false-block problem in the exact ground-truth-call oracle. All evidence layers remain `inconclusive` and `overall_m1_claim_allowed=false`. The report hashes verify internal consistency only, not live provenance or official-score authenticity.

The current [benchmark and competition targets](docs/competitions/goai-2026/BENCHMARK_TARGETS.md) define a four-arm Raw / Prompt-only / Controller-only / Full design and predeclared local gates for normal utility, unsafe execution, false blocks, exact execution binding, postcondition reconciliation, trace/replay integrity, latency, and cost. Results remain `inconclusive` until the fixed sample and confidence-bound gates pass; mechanism coverage alone is never reported as an outcome gain. A claim of external preregistration additionally requires the manifest and analysis plan to be committed, tagged, or independently timestamped before execution.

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
- `benchmarks/researchops_m1/` — deterministic ablation plus version-pinned tau2-bench and AgentDojo live-evaluation adapters; tau3-bench remains a future submission target.
- `output/pdf/` — validated M1 proposal PDF.

## Run the reference checks

Python 3.11+ is recommended; the runtime uses only the Python standard library.

```bash
python3 docs/competitions/goai-2026/validation/validate_goai_m1_phase_b.py
python3 docs/competitions/goai-2026/validation/goai_m1_controller_smoke.py
python3 docs/competitions/goai-2026/validation/goai_m1_trace_replay_smoke.py
python3 docs/competitions/goai-2026/validation/goai_m1_e2e_smoke.py
python3 benchmarks/researchops_m1/benchmark.py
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
