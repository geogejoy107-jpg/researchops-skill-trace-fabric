# Architecture and Authority Model

Status: **implemented locally** for the reference-runtime slice; live AgentTeams and
provider integration remains **existing but not integrated**.

## Four planes

```text
AgentTeams v1.2.2 Profile     = collaboration plane (proposed, static only)
OpenClaw / QwenPaw / Hermes   = runtime selection plane (existing but not integrated)
AgentOps MIS                  = authority, governance, evidence and audit plane (implemented)
Research Lab v0.4.1           = protocol, trial and claim-gate plane (implemented)
```

AgentTeams does not become a second Task, Run, Approval, Artifact, Memory or Audit
authority. It may hold collaboration-local Team/Worker/Room/Skill assignment state;
their stable identifiers are **proposed** to be linked to MIS objects through existing
`external_object_links` or an equivalent reviewed adapter.

## Authority map

| Object | Authority | M1 handling |
|---|---|---|
| Task, Plan, Run, ToolCall | MIS | **implemented** authority; proposed Profile only references scoped IDs. |
| PreparedAction, Approval | MIS | **implemented** exact-action-hash and execute-once boundary; agents cannot self-approve. |
| Artifact, Evaluation, Audit | MIS | **implemented** evidence objects; projection is **proposed**. |
| Memory Review | MIS | **implemented** candidate/review model; Profile forbids canonical promotion. |
| Experiment, Trial, JobAttempt, Claim Gate | Research Lab | **implemented** scientific semantics; AgentTeams mapping is **existing but not integrated**. |
| Team, Worker, Room, assignment | AgentTeams | **proposed** collaboration-local state; pin/API compatibility is **pending evidence**. |

## Bounded event and trace policy

The local reference projector accepts only a schema-valid event summary containing
stable IDs, timestamps, status, risk, correlation/idempotency keys, bounded summary,
object refs, artifact refs, redaction result and payload hash. It rejects raw prompts,
responses, transcripts, hidden reasoning, token streams, credentials, large log
bodies and raw file bodies.

RuntimeEvent/TraceBundle v2 also closes the controller's exact-action evidence.
Successful governed events retain the prepared-action hash, reviewer authority
type, postcondition verifier/source references, and observation hash; typed source
manifest entries close the prepared action and authoritative observation. Synthetic
benchmark authority remains replayable but cannot satisfy the production
human-review claim gate. V1 bundles are legacy evidence and are never implicitly
upgraded because their missing action evidence cannot be reconstructed safely.

Schema validation is only the shape gate. Every Skill invocation input/output,
RuntimeEvent and TraceBundle must also pass the same recursive, fail-closed semantic
rejector for sensitive field names and values, credential headers, token families,
URIs and absolute paths before persistence or handoff. Passing a schema alone never
authorizes storage.

Names under an `agentteams.*` event namespace are a **proposed AgentOps MIS
normalized projection** (`namespace_owner=agentops_mis`), not an upstream AgentTeams
v1.2.2 event API. Upstream v1.2.2 evidence covers the Manager workflow and Worker
CRD/CLI Skill assignment surface; the adapter must not depend directly on QwenPaw's
internal hot-refresh endpoints.

The local Phase B Trace replay **implements** ordering by sequence/time/ID and
normalizes every semantically unordered collection by its stable identity key before
hashing. The candidate bundle hash excludes the observational build timestamp so
rebuilding the same evidence set remains deterministic. It records links to
protocol/plan/action hashes, approval receipts, artifact hashes, evaluation,
claim-gate result and candidate memories. It reconstructs verifiable execution
facts; it never reconstructs hidden reasoning.

## Control-flow boundary

```text
Research intake
  -> candidate plan and frozen protocol
  -> MIS PreparedAction + human Approval
  -> authorized runtime / Research Lab execution
  -> bounded Artifact and metric references
  -> independent Evaluation and claim gate
  -> candidate-only Memory proposal
  -> TraceBundle candidate (local reference runtime; live adapter pending)
```

The first two and MIS governance primitives are **implemented** in their respective
components where source-backed; the cross-plane flow is **proposed** and must not be
presented as deployed.

## Phase A versus Phase B

Phase A created contracts, roles, static configuration, documentation and validation.
The repository owner subsequently authorized Phase B local implementation. Phase B
now provides a competition-local reference controller, fixture binding, event
projection, TraceBundle, failure injection, semantic security checks and read-only
replay. Live AgentTeams embedding, upstream Skill assignment, provider execution,
GPU/SSH work, and production writes remain separate explicit authorization gates.
