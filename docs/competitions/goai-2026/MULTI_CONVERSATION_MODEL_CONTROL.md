# Multi-Conversation and Multi-Model Control

Status: **implemented locally** · Live runtime integration: **existing but not integrated**

## Five bounded conversation lanes

| Lane | Primary identity | Input boundary | Output boundary | Escalation |
|---|---|---|---|---|
| Intake and decomposition | Research Lead | scoped task and approved context refs | task/plan candidate and delegation refs | human owner for scope conflict |
| Protocol design | Protocol Planner | research question, versioned dataset/code/environment refs | protocol candidate/hash | scientific reviewer before freeze |
| Execution control | Training Operator | approved protocol, prepared-action reference | run/job receipt and artifact refs | MIS Approval for risky action |
| Reconciliation | Failure & Recovery Engineer | bounded health/state/log summaries | recovery candidate or unknown-state report | human reviewer for uncertain or costly action |
| Evidence and retention | Evidence Auditor | run/evaluation/artifact/approval refs | evaluation, claim-gate result, candidate memory, trace candidate | independent reviewer for claims/promotion |

No lane receives raw Matrix history, prompt/response bodies, hidden reasoning,
credentials, private keys, raw file contents or broad workspace access.

## Model routing and fallback

Routing is an **implemented local reference policy**, not a live provider claim:

1. The Research Lead selects a lane-specific model profile based on capability,
   permission scope, availability, cost/budget policy and required reviewer.
2. A fallback may only receive the same bounded, redacted input contract and must
   preserve task/run/correlation references. It cannot inherit a broader tool scope.
3. If no compatible runtime is available, emit a bounded `blocked`/`degraded`
   candidate event; do not fabricate completion or infer external state.
4. The control lane may coordinate work, but cannot approve its own high-risk action,
   settle a scientific claim, or finalize any MIS authority object.
5. Any side-effecting action follows MIS PreparedAction → Approval → exact-hash
   resume/execute-once semantics; another model may not substitute altered arguments.

## Conversation handoff contract

Each lane handoff contains only: identity ID, task/plan/run references, permitted Skill
ID/version/hash, correlation and idempotency keys, bounded state summary, risk level,
allowed-tool scope, artifact/object refs, and redaction status. A receiver verifies
scope and immutable references before acting. It may return a candidate, a refusal or
an escalation; it never writes canonical memory or self-approves.

## Control evidence

The Phase B TraceBundle v2 orders event summaries by deterministic sequence and
records hashes/references rather than conversation content. Governed successful
events retain prepared-action, reviewer-authority, and postcondition evidence; a
synthetic benchmark reviewer stays distinguishable and cannot satisfy the human
review gate. Local projection, ten-run hash stability, 27 fail-closed negative cases,
and pure read-only replay are **implemented** and test-backed. Projection from a
production MIS snapshot and live provider interoperability remain **pending
evidence** under a separate opt-in acceptance.
