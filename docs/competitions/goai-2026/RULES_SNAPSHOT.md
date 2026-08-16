# Rules and Evidence Snapshot

Status: **submission-time public readback complete** · Evidence date: 2026-08-16 · Canonical: **false**

## Verified first-party sources

- GOAI [Agent Infra track page](https://www.goaihz.com/tracks?track=infra).
- GOAI [Agent Infra handbook](https://oss.goaihz.com/prod/20260720/6e21b053-f18b-4857-83e2-835bd96d5434.pdf), verified SHA-256 `689feb5e39a2369d859945234bba3a577e2f567ed9a962459aa334886ab4c1eb`.
- GOAI [preliminary proposal template](https://oss.goaihz.com/prod/20260804/2e567d1a-99c1-45ce-8a0f-3d36d11f3314.pptx), verified SHA-256 `aec6bc36eb057d26623a2c9dcde3e028ed6dbc4d94d1a06bb4018e9af392307c`.
- GOAI [official registration announcement](https://www.goaihz.com/en/news/track-criteria-release).
- AgentTeams [v1.2.2 release](https://github.com/agentscope-ai/AgentTeams/releases/tag/v1.2.2), exact tag commit [`849182af8e017168a5a200a87b1062142caf462d`](https://github.com/agentscope-ai/AgentTeams/commit/849182af8e017168a5a200a87b1062142caf462d), and [Apache-2.0 license](https://github.com/agentscope-ai/AgentTeams/blob/v1.2.2/LICENSE).

These sources were initially captured on 2026-08-10; the public Agent Infra track page
and preliminary submission requirements were read back on 2026-08-16. Authenticated
portal fields remain **blocked/unknown** until a browser is connected.

## Schedule and submissions

| Stage | Verified public fact | Remaining uncertainty |
|---|---|---|
| Preliminary | Closes `2026-08-16T23:59:59+08:00`; required: project introduction within 500 Chinese characters and proposal PPT/PDF; executable AgentTeams package is optional. | Authenticated portal fields and any later organizer update are **blocked/unknown** until an authorized submitter checks them. |
| Semifinal | Submission date is 2026-09-03; Top 30 advance from preliminary. Updated proposal, executable AgentTeams package, and runnable demo or video are required. | Exact closing second and any later organizer update are **pending evidence**. |
| Final | Top 15 advance from semifinal. | Later-stage logistics remain **pending evidence**. |

Agent Identity is a cross-stage technical requirement, but it is not listed as a separate preliminary upload field. This package places the identity list in the proposal appendix and does not claim that the portal has a dedicated field.

## Verified hard requirements

1. Design at least three functionally distinct agents and explain identity, capability boundary, and collaboration. M1 implements five locally.
2. Use AgentTeams as the multi-agent collaboration design baseline.
3. Include reusable Skills and explain name, purpose, inputs/outputs, invocation, dependencies, failure handling, security boundary, reuse value, and collaboration.
4. Implement at least two of RAG, memory storage, shared state, and trace observability. If RAG is omitted, implement at least two of the other three.
5. High-risk actions require appropriate permission, approval, rollback, and audit boundaries; this is not an unconditional approval requirement for pure/read-only actions.

MCP is recommended, not mandatory, when an equivalent external-tool contract exists. Covering one or two of Trace, Log, and Metrics is also a recommendation rather than a hard threshold.

## First-party wording conflict

The public track table, toolchain summary, and proposal template describe official Alibaba Cloud Skills as recommended reuse. Handbook FAQ Q6 says participants should use them. This is an unresolved first-party conflict. M1 records it as **blocked/unknown** and requires either actual bounded reuse of an official Skill or written organizer clarification before a compliance claim.

## Verified scoring weights

| Dimension | Weight |
|---|---:|
| Scenario value | 25% |
| Multi-Agent closed loop | 25% |
| Skill design and reuse | 25% |
| Engineering completeness and safety | 20% |
| Open-source contribution | 5% |

## AgentTeams v1.2.2 boundary

- **Verified upstream**: Manager-to-Worker custom Skill delivery, `Worker.spec.skills` assignment, validation of `SKILL.md`, and Worker runtime IDs `openclaw`, `copaw`, `qwenpaw`, and `hermes`.
- **Verified upstream**: Manager runtime IDs are `openclaw`, `copaw`, and `qwenpaw`; Hermes is not a Manager runtime in the v1.2.2 CRD.
- **Verified upstream**: QwenPaw hot refresh uses internal runtime endpoints; MIS must not treat those as a stable public AgentTeams Skill API.
- **Implemented locally, live integration pending**: M1 has a bounded reference adapter,
  but no upstream AgentTeams assignment or live-provider receipt.
- **Implemented local convention**: any `agentteams.*` RuntimeEvent name in M1 is an
  AgentOps MIS normalized projection, with `namespace_owner=agentops_mis`; it is not
  an upstream v1.2.2 event contract.

## Evidence discipline

Every claim must use one of: `implemented`, `existing but not integrated`, `proposed`,
`pending evidence`, or `blocked/unknown`. Static validation and Phase B local smokes
prove only the bounded reference-runtime behavior they exercise. They are not evidence
of live AgentTeams assignment, provider interoperability, scientific validity, or
competition acceptance.
