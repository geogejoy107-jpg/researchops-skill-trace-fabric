# GOAI M1 executable reference runtime

This directory contains the Phase B local reference implementation for the
ResearchOps Skill and Trace Fabric. It is deliberately competition-local and uses
only the Python standard library.

The runtime performs four bounded functions:

1. load and validate the pinned AgentTeams team fixture, five identities, seven
   versioned Skills, five lanes, and model routes;
2. produce closed controller decisions and cross-lane handoff receipts while
   enforcing identity/Skill permission intersections, route compatibility, fallback
   invariants, and an injected MIS authority verifier plus atomic claim interface;
3. project bounded MIS/Research Lab snapshot records into normalized RuntimeEvents
   and build a reference-closed deterministic TraceBundle;
4. replay that bundle as a pure fact reducer with no runtime calls, authority writes,
   PreparedAction resume, or memory promotion.

It does not deploy AgentTeams, call a real model, execute GPU/SSH/cloud work, modify
the MIS database, or establish production interoperability. Those remain separate,
explicitly authorized live-acceptance gates.

For approval-gated calls with a non-empty side-effecting tool scope, the controller
also requires one closed `prepared_action` containing exactly one `tool_id`, its
canonical JSON `arguments`, and a non-empty `expected_outcome`. The approval hash
binds the prepared-action digest. The runtime adapter must execute that exact action
and return its digest, after which an injected authoritative-state verifier must
return `PostconditionEvidence` with a source reference and observation hash. A
digest mismatch, invalid evidence, or failed postcondition is recorded as
`reconciliation_required`; it never becomes a successful handoff and the consumed
approval cannot be silently retried. The verifier is an integration trust boundary:
model self-assessment or prose output is not postcondition evidence.
This guarantee applies only when the controller-owned adapter is the sole path to
the side effect. A wrapper that asks the controller for permission and then lets a
model or framework invoke the tool directly is not exact-action mediation.
Likewise, `expected_outcome` must come from a human-approved or content-addressed
authoritative contract. If a model invents both the action and its expected result,
postcondition matching proves only self-consistency, not semantic correctness; that
integration still needs an independent domain policy or human review.
The adapter's executed-action digest and the verifier are trusted integration
boundaries, not independent proof that the write caused the observed state. A
production adapter should bind an authoritative operation receipt or nonce plus
pre/post-state observations. Without that binding, M1 may claim only digest and
state consistency, not causal or globally exactly-once execution.
The reference hash profile is Python's UTF-8, sorted-key, compact JSON with
non-finite numbers rejected. Cross-language deployments must replace it with a
versioned canonicalization profile such as RFC 8785/JCS and shared test vectors;
the local digest must not be assumed portable without that agreement.

Reviewer authority is also explicit. `MultiModelController` defaults to
`allowed_reviewer_types=("human",)` and therefore rejects synthetic benchmark
confirmations. An isolated evaluation harness may opt in to
`benchmark_synthetic`, but it must use a verifier for that authority type and the
resulting `HandoffReceipt.approval_reviewer_type` remains visibly synthetic. Such a
receipt is evaluation evidence only; it is not a human approval and does not satisfy
the production TraceBundle human-review gate.

RuntimeEvent and TraceBundle schema v2 persist that controller evidence without
free-form payloads. Every event has an explicit nullable approval/evidence shape.
A successful critical action, or any successful event carrying an approval triple,
must close `prepared_action_hash`, `approval_reviewer_type`, and the postcondition
verifier, source, and observation hash. The prepared action and observation hashes
must match typed source-manifest records, the verifier must have a manifest record,
and the reviewer type must match the approval receipt. `benchmark_synthetic` is
validly retained for benchmark replay but cannot make the production human-review
claim gate `allowed`. Read-only/no-approval events remain valid with all eight
approval/evidence fields set to `null`.

This closure rejects reviewer-type relabeling between an event and its receipt and
rejects self-approval, but it is not cryptographic proof that a reviewer ID belongs
to a person. Production identity assurance remains the responsibility of the MIS
approval service (for example, a signed receipt backed by authenticated human
identity); the local reference bundle records and cross-checks that bounded result.

There is deliberately no implicit v1-to-v2 bundle upgrade. V1 did not retain the
new exact-action and postcondition fields, so inferring them would manufacture
evidence. Re-project retained source snapshots with the v2 projector; legacy action
bundles without those source records remain legacy evidence. Replay is still pure
and read-only, and now carries the five controller evidence fields into both the
ordered event facts and reduced object state.

Validation and executable examples live in `../validation/`.
