---
name: submit-governed-experiment
description: Prepare and submit one idempotent external-compute action under MIS approval.
assign_when: A frozen protocol Trial is ready for a budget-bounded compute target and authorized exact-hash execution.
---

# Submit Governed Experiment

Status: `proposed` · authority: `candidate` · canonical: `false` · runtime integration: `proposed`

Transform an approved protocol Trial into a durable MIS PreparedAction and a single, idempotent external-compute submission. Phase A defines and validates the contract only; it does not submit jobs or use runtime credentials.

```researchops-skill-contract
{
  "schema_version": 1,
  "skill_id": "submit-governed-experiment",
  "name": "Submit Governed Experiment",
  "version": "1.0.0",
  "content_hash": "sha256:edba4839d9ff56f2a9b8ff4f1be96b32720281298f7749495adcd43be19798ac",
  "purpose": "Convert a frozen protocol Trial into an exact-hash, approved, idempotent external-compute request that creates one Run and one JobAttempt receipt without exposing secrets.",
  "owner": "Training Operator",
  "inputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["protocol_hash", "trial_id", "trial_spec_hash", "compute_target_ref", "budget", "idempotency_key"],
    "properties": {
      "protocol_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"},
      "trial_id": {"type": "string", "maxLength": 160},
      "trial_spec_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"},
      "compute_target_ref": {"type": "string", "maxLength": 132, "pattern": "^compute-ref:[a-zA-Z0-9._-]{1,120}$"},
      "budget": {"type": "object", "additionalProperties": false, "required": ["compute_units", "time_seconds"], "properties": {"compute_units": {"type": "integer", "minimum": 1}, "time_seconds": {"type": "integer", "minimum": 1}}},
      "idempotency_key": {"type": "string", "maxLength": 160, "pattern": "^[a-zA-Z0-9._:-]{16,160}$"}
    }
  },
  "outputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["run_id", "job_attempt_id", "prepared_action_id", "approval_state", "submission_receipt"],
    "properties": {
      "run_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"},
      "job_attempt_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"},
      "prepared_action_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"},
      "approval_state": {"enum": ["pending", "approved", "rejected", "expired", "cancelled"]},
      "submission_receipt": {"type": "object", "additionalProperties": false, "required": ["receipt_id", "request_hash", "remote_job_ref", "submitted_at", "raw_output_omitted"], "properties": {"receipt_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "request_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}, "remote_job_ref": {"type": "string", "maxLength": 160}, "submitted_at": {"type": "string", "maxLength": 40, "format": "date-time"}, "raw_output_omitted": {"const": true}}}
    }
  },
  "invocation_conditions": [
    "The protocol hash resolves to an immutable Research Lab protocol and the Trial belongs to it.",
    "The compute target is a logical reference whose capability and trust state were read from MIS.",
    "MIS has persisted the PreparedAction before any side effect and an authorized human approved the exact unexpired action hash.",
    "Unknown connector or remote status fails closed and is reconciled before retry."
  ],
  "dependent_tools": ["mis_runtime_connector_read", "mis_prepared_action", "mis_approval", "research_lab_trial_read", "runtime_submit_adapter"],
  "side_effect_class": "external_compute",
  "permission_scope": ["mis:runtime_connector:read", "mis:prepared_action:create", "mis:approval:read", "mis:run:create_once", "research_lab:trial:read", "runtime:job:submit_once", "artifact:receipt_metadata_write"],
  "approval_policy": {
    "mode": "risk_based",
    "risk_floor": "high",
    "prepared_action_required": true,
    "exact_action_hash_required": true,
    "independent_reviewer_required": true,
    "expires_after_seconds": 1800
  },
  "idempotency": {
    "required": true,
    "key_fields": ["protocol_hash", "trial_id", "trial_spec_hash", "compute_target_ref", "idempotency_key"],
    "execute_once": true
  },
  "failure_modes": ["blocked_protocol_mismatch", "blocked_connector_untrusted", "blocked_budget_exceeded", "blocked_secret_reference_invalid", "approval_rejected", "approval_expired", "action_hash_mismatch", "submission_unknown", "duplicate_receipt_conflict"],
  "retry_policy": {
    "max_attempts": 2,
    "retryable_failures": ["submission_unknown"],
    "backoff": "exponential"
  },
  "rollback": {
    "mode": "cancel",
    "rejection_behavior": "no_side_effect",
    "cancel_behavior": "stop_and_reconcile",
    "expiry_behavior": "reject_and_reprepare"
  },
  "security_boundary": {
    "forbidden_inputs": ["credential", "secret", "private_key", "raw_transcript", "raw_matrix_message", "raw_prompt", "raw_response", "token_stream", "chain_of_thought", "hidden_reasoning", "private_absolute_path", "unbounded_command"],
    "forbidden_outputs": ["credential_material", "raw_stdout", "raw_stderr", "raw_runtime_response", "private_server_address", "automatic_claim"],
    "redaction_required": true,
    "secret_handling": "reference_only",
    "private_path_policy": "reject_absolute_paths"
  },
  "evidence_outputs": ["run_id", "job_attempt_id", "prepared_action_id", "approval_id", "exact_action_hash", "idempotency_key_hash", "submission_receipt_id", "audit_event_id"],
  "compatibility": {
    "agentteams_version": "v1.2.2",
    "research_lab_version": "v0.4.1",
    "mis_contract": "runtime-connector-prepared-action-run-audit-v1"
  },
  "reuse_targets": ["Hermes execution operator", "OpenClaw runtime adapter", "QwenPaw review coordinator", "AgentTeams execution-control room"],
  "status": "proposed",
  "canonical": false
}
```

## Procedure

1. Resolve the immutable protocol and Trial, then read connector capability, trust, and observation level from MIS.
2. Canonicalize the bounded submission intent; persist the PreparedAction, idempotency key hash, and exact action hash before any external call.
3. Require independent review and authorized human approval. Re-read the approval subject, expiry, budget, and hash immediately before execution.
4. Submit exactly once and persist the bounded receipt before announcing a state transition.
5. On timeout or disconnection, preserve `submission_unknown`; reconcile the receipt and remote reference before any retry.

## Authority boundary

MIS owns Task, Plan, Run, PreparedAction, Approval, Artifact, and Audit. Research Lab owns Trial and JobAttempt semantics. The runtime only executes. AgentTeams only coordinates; it cannot approve, submit directly, or mark the Run complete.
