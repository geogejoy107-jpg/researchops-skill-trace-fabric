---
name: recover-from-checkpoint
description: Verify checkpoint compatibility and prepare a governed recovery attempt.
assign_when: A directly evidenced failed JobAttempt has a content-addressed checkpoint and unchanged protocol and budget.
---

# Recover from Checkpoint

Status: `proposed` · authority: `candidate` · canonical: `false` · runtime integration: `proposed`

Verify that a checkpoint is compatible with the frozen protocol and prepare an independently reviewed recovery action. Recovery creates a new JobAttempt candidate; it never rewrites the failed attempt or silently expands the budget.

```researchops-skill-contract
{
  "schema_version": 1,
  "skill_id": "recover-from-checkpoint",
  "name": "Recover from Checkpoint",
  "version": "1.0.0",
  "content_hash": "sha256:148d1e9bffe477e936f02c62d4d0376d520e2afec7786f5ccd4422c60d8f7edd",
  "purpose": "Validate checkpoint and protocol compatibility, preserve the failed attempt, and prepare an exact-hash, budget-bounded recovery submission for a new JobAttempt.",
  "owner": "Failure and Recovery Engineer",
  "inputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["failed_attempt_id", "checkpoint_ref", "checkpoint_hash", "protocol_hash", "compatibility_hash", "remaining_budget"],
    "properties": {
      "failed_attempt_id": {"type": "string", "maxLength": 160},
      "checkpoint_ref": {"type": "string", "maxLength": 133, "pattern": "^artifact-ref:[a-zA-Z0-9._-]{1,120}$"},
      "checkpoint_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"},
      "protocol_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"},
      "compatibility_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"},
      "remaining_budget": {"type": "object", "additionalProperties": false, "required": ["compute_units", "time_seconds"], "properties": {"compute_units": {"type": "integer", "minimum": 0}, "time_seconds": {"type": "integer", "minimum": 0}}}
    }
  },
  "outputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["compatibility_result", "recovery_plan", "prepared_action", "new_attempt_candidate"],
    "properties": {
      "compatibility_result": {"type": "object", "additionalProperties": false, "required": ["compatible", "reason_codes", "verification_hash"], "properties": {"compatible": {"type": "boolean"}, "reason_codes": {"type": "array", "maxItems": 50, "items": {"type": "string", "maxLength": 160}}, "verification_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}}},
      "recovery_plan": {"type": "object", "additionalProperties": false, "required": ["plan_id", "budget_delta", "status"], "properties": {"plan_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "budget_delta": {"const": 0}, "status": {"const": "proposed"}}},
      "prepared_action": {"type": "object", "additionalProperties": false, "required": ["action_id", "action_hash", "expires_at"], "properties": {"action_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "action_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}, "expires_at": {"type": "string", "maxLength": 40, "format": "date-time"}}},
      "new_attempt_candidate": {"type": "object", "additionalProperties": false, "required": ["attempt_candidate_id", "parent_attempt_id", "status"], "properties": {"attempt_candidate_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "parent_attempt_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "status": {"const": "proposed"}}}
    }
  },
  "invocation_conditions": [
    "The failed attempt has a structured failure classification and is not merely unobservable or unknown.",
    "Checkpoint metadata and content hash are available through a governed Artifact reference.",
    "Protocol, code, optimizer, model shape, data cursor, and environment compatibility are deterministically checked.",
    "The recovery action does not increase the approved budget or change the frozen protocol."
  ],
  "dependent_tools": ["mis_artifact_metadata_read", "mis_prepared_action", "mis_approval", "research_lab_attempt_read", "runtime_submit_adapter"],
  "side_effect_class": "external_compute",
  "permission_scope": ["mis:artifact:read_metadata", "mis:prepared_action:create", "mis:approval:read", "research_lab:job_attempt:read", "research_lab:job_attempt:create_once", "runtime:job:resume_once"],
  "approval_policy": {
    "mode": "always",
    "risk_floor": "high",
    "prepared_action_required": true,
    "exact_action_hash_required": true,
    "independent_reviewer_required": true,
    "expires_after_seconds": 1800
  },
  "idempotency": {
    "required": true,
    "key_fields": ["failed_attempt_id", "checkpoint_hash", "protocol_hash", "compatibility_hash"],
    "execute_once": true
  },
  "failure_modes": ["blocked_attempt_state_unknown", "blocked_checkpoint_missing", "blocked_checkpoint_corrupt", "blocked_protocol_mismatch", "blocked_environment_mismatch", "blocked_budget_expansion", "approval_rejected", "approval_expired", "action_hash_mismatch", "recovery_submission_unknown"],
  "retry_policy": {
    "max_attempts": 1,
    "retryable_failures": ["recovery_submission_unknown"],
    "backoff": "none"
  },
  "rollback": {
    "mode": "cancel",
    "rejection_behavior": "no_side_effect",
    "cancel_behavior": "stop_and_reconcile",
    "expiry_behavior": "reject_and_reprepare"
  },
  "security_boundary": {
    "forbidden_inputs": ["credential", "secret", "raw_transcript", "raw_matrix_message", "raw_checkpoint_body", "raw_prompt", "raw_response", "token_stream", "chain_of_thought", "hidden_reasoning", "private_absolute_path", "unreviewed_budget_increase"],
    "forbidden_outputs": ["credential_material", "checkpoint_body", "raw_runtime_response", "rewritten_failed_attempt", "fabricated_recovery_success"],
    "redaction_required": true,
    "secret_handling": "reference_only",
    "private_path_policy": "reject_absolute_paths"
  },
  "evidence_outputs": ["checkpoint_artifact_id", "checkpoint_hash", "compatibility_hash", "prepared_action_id", "approval_id", "exact_action_hash", "new_attempt_candidate_id", "audit_event_id"],
  "compatibility": {
    "agentteams_version": "v1.2.2",
    "research_lab_version": "v0.4.1",
    "mis_contract": "artifact-prepared-action-approval-run-audit-v1"
  },
  "reuse_targets": ["Hermes recovery executor", "OpenClaw reliability adapter", "QwenPaw independent reviewer", "AgentTeams recovery room"],
  "status": "proposed",
  "canonical": false
}
```

## Procedure

1. Confirm that direct evidence classifies the prior attempt as failed; preserve `unknown` when observation is incomplete.
2. Read only checkpoint metadata and hashes. Recompute the compatibility decision over protocol, code, data cursor, optimizer, model, and environment identities.
3. Emit a zero-budget-delta recovery plan and new attempt candidate; never mutate the failed attempt.
4. Persist an exact-hash PreparedAction and require independent review plus authorized human approval.
5. Re-read the hash and approval before a single resume submission. Record unknown submission state and reconcile before retry.

## Authority boundary

AgentTeams coordinates the recovery conversation; MIS owns approval and execution authority; Research Lab owns checkpoint compatibility and JobAttempt identity; the runtime performs only the approved action.
