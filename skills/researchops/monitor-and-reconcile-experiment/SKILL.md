---
name: monitor-and-reconcile-experiment
description: Reconcile a Run and JobAttempt from bounded observations while preserving unknown state.
assign_when: A governed experiment needs cursor-based status observation, receipt reconciliation, or a next-action candidate.
---

# Monitor and Reconcile Experiment

Status: `proposed` · authority: `candidate` · canonical: `false` · runtime integration: `proposed`

Read bounded heartbeat, status, receipt, and log-summary evidence for a Run and JobAttempt. Preserve uncertainty across disconnections and restarts; a failed observation is never silently promoted to a failed experiment.

```researchops-skill-contract
{
  "schema_version": 1,
  "skill_id": "monitor-and-reconcile-experiment",
  "name": "Monitor and Reconcile Experiment",
  "version": "1.0.0",
  "content_hash": "sha256:f70b73005df315886ba705f95249632ef7d9e7702e98c3d6637f4106e0d65ca4",
  "purpose": "Reconcile a governed Run and Research Lab JobAttempt from bounded observations, receipts, and cursors while preserving unknown state and proposing rather than executing the next action.",
  "owner": "Failure and Recovery Engineer",
  "inputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["run_id", "job_attempt_id", "last_cursor", "observation_deadline"],
    "properties": {
      "run_id": {"type": "string", "maxLength": 160},
      "job_attempt_id": {"type": "string", "maxLength": 160},
      "last_cursor": {"type": ["string", "null"], "maxLength": 160},
      "observation_deadline": {"type": "string", "maxLength": 40, "format": "date-time"}
    }
  },
  "outputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["observation", "bounded_log_summary", "next_cursor", "next_action_candidate"],
    "properties": {
      "observation": {"type": "object", "additionalProperties": false, "required": ["status", "observed_at", "source_ref", "payload_hash", "confidence"], "properties": {"status": {"enum": ["queued", "running", "succeeded", "failed", "cancelled", "unknown"]}, "observed_at": {"type": "string", "maxLength": 40, "format": "date-time"}, "source_ref": {"type": "string", "maxLength": 160}, "payload_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}, "confidence": {"enum": ["direct_receipt", "corroborated", "partial", "unknown"]}}},
      "bounded_log_summary": {"type": "object", "additionalProperties": false, "required": ["summary", "content_hash", "raw_output_omitted"], "properties": {"summary": {"type": "string", "maxLength": 1000}, "content_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}, "raw_output_omitted": {"const": true}}},
      "next_cursor": {"type": ["string", "null"], "maxLength": 160},
      "next_action_candidate": {"enum": ["observe_later", "reconcile_receipt", "prepare_recovery", "prepare_cancel", "request_human_review", "none"]}
    }
  },
  "invocation_conditions": [
    "The caller has workspace-scoped read access to the named Run, JobAttempt, connector, and bounded receipts.",
    "The observation uses a monotonic cursor or explicit full-snapshot identifier.",
    "A single timeout, missing heartbeat, or disconnected connector maps to unknown rather than failed."
  ],
  "dependent_tools": ["mis_run_read", "mis_runtime_event_read", "research_lab_attempt_read", "runtime_bounded_status_read"],
  "side_effect_class": "read_only",
  "permission_scope": ["mis:run:read", "mis:runtime_event:read_redacted", "research_lab:job_attempt:read", "runtime:status:read_bounded", "artifact:metadata_read"],
  "approval_policy": {
    "mode": "not_required",
    "risk_floor": "low",
    "prepared_action_required": false,
    "exact_action_hash_required": false,
    "independent_reviewer_required": false,
    "expires_after_seconds": 0
  },
  "idempotency": {
    "required": false,
    "key_fields": [],
    "execute_once": false
  },
  "failure_modes": ["blocked_scope_mismatch", "blocked_unbounded_log_request", "connector_unavailable", "receipt_conflict", "cursor_regression", "observation_unknown"],
  "retry_policy": {
    "max_attempts": 5,
    "retryable_failures": ["connector_unavailable", "observation_unknown"],
    "backoff": "exponential"
  },
  "rollback": {
    "mode": "none",
    "rejection_behavior": "no_side_effect",
    "cancel_behavior": "not_applicable",
    "expiry_behavior": "not_applicable"
  },
  "security_boundary": {
    "forbidden_inputs": ["credential", "secret", "raw_transcript", "raw_matrix_message", "raw_log_stream", "raw_prompt", "raw_response", "token_stream", "chain_of_thought", "hidden_reasoning", "private_absolute_path", "unbounded_artifact_body"],
    "forbidden_outputs": ["credential_material", "raw_stdout", "raw_stderr", "raw_remote_payload", "private_server_address", "fabricated_terminal_state"],
    "redaction_required": true,
    "secret_handling": "reference_only",
    "private_path_policy": "reject_absolute_paths"
  },
  "evidence_outputs": ["runtime_event_id", "observation_status", "observation_payload_hash", "bounded_summary_hash", "receipt_ref", "next_cursor", "next_action_candidate"],
  "compatibility": {
    "agentteams_version": "v1.2.2",
    "research_lab_version": "v0.4.1",
    "mis_contract": "runtime-event-external-link-read-v1"
  },
  "reuse_targets": ["Hermes recovery observer", "OpenClaw connector monitor", "QwenPaw evidence coordinator", "AgentTeams reconciliation room"],
  "status": "proposed",
  "canonical": false
}
```

## Procedure

1. Verify workspace scope and the Run–Trial–JobAttempt association before reading connector state.
2. Resume from the last monotonic cursor and collect only bounded status, receipt metadata, and redacted summaries.
3. Correlate direct receipts, runtime observations, and MIS events; keep conflicts explicit.
4. Emit `unknown` when evidence is insufficient. Do not treat disconnect, silence, or retry exhaustion as a scientific failure.
5. Propose the next action. Any cancel, retry, or recovery remains a separate approved PreparedAction.

## Authority boundary

This read-only Skill cannot mutate a Run, JobAttempt, approval, evaluation, or remote job. State projection belongs to the governed Phase B adapter and MIS/Research Lab owners.
