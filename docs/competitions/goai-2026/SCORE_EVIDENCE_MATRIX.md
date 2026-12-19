# Score-to-Evidence Matrix

Status: **proposed** module. Scoring weights are **implemented** as a 2026-08-10
first-party rules snapshot; competition acceptance and final schedule remain
**pending evidence**.

| Candidate dimension | Evidence artifact | Current state | Gate before claim |
|---|---|---|---|
| Scenario value | PROJECT_INTRO, architecture, roles | **proposed** | Human product/research review. |
| Multi-agent closed loop | identities, profile, controller runtime and E2E smoke | five-lane local controller and fallback loop **implemented**; live AgentTeams execution **pending evidence** | Live bounded AgentTeams demo if required. |
| Skill engineering/reuse | Skill list, seven candidate packages, binding validator | seven Skills bound and executed through local reference receipts **implemented**; upstream upload/assignment **proposed** | Live assignment evidence for interoperability claims. |
| Governance/security | MIS approval/audit/gateway source and boundaries | **implemented** for core primitives; **existing but not integrated** with AgentTeams | Targeted existing smokes plus integration review. |
| Scientific integrity | Research Lab protocol/provenance/claim-gate source | **implemented** for Lab; **existing but not integrated** with M1 | Research Lab test suite and bounded integration evidence. |
| Observability/trace | schemas, projector, TraceBundle and replay smokes | v2 exact-action evidence projection/replay **implemented**; 27 semantic escapes rejected and 10/10 hashes stable | Production snapshot/live adapter acceptance before deployment claim. |
| Open-source contribution | disclosure and future allowlist plan | **proposed** | Owner approval, licensing review, NOTICE/SBOM, separate release. |
| Competition compliance | RULES_SNAPSHOT and checklist | **implemented** public-source snapshot; **pending evidence** at submission time | Authorized portal and schedule readback immediately before submission. |

## Local runtime indicators

- 5/5 conversation lanes and 7/7 Skills bound.
- Primary and compatible fallback routes verified; scope expansion and post-approval
  substitution rejected.
- 27/27 targeted structural and cross-object semantic escapes rejected.
- Same snapshot rebuilt 10 times with one stable root hash.
- Replay recorded zero file, SQLite, socket, URL, or subprocess calls.
- End-to-end local controller produced seven decisions, seven projected source
  events, one deterministic bundle and a read-only replay with zero authority writes.

## Existing regression evidence to invoke only when authorized

- `python3 scripts/research_experiment_api_smoke.py` — bounded Research Lab evidence
  ingest, idempotency, projection and unsafe-payload rejection.
- `python3 scripts/agent_gateway_runtime_event_smoke.py` — Agent Gateway runtime
  event boundary.
- `python3 scripts/prepared_action_approval_wall_smoke.py` — approval/exact-resume
  behavior.
- `python3 scripts/plan_evidence_manifest_smoke.py` — plan-to-evidence binding.

Passing those tests establishes existing component behavior, not AgentTeams
interoperability or a competition submission result.
