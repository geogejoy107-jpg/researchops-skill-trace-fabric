---
name: freeze-experiment-protocol
description: Prepare an immutable experiment protocol through exact-hash MIS approval controls.
assign_when: A reviewed Research Contract has exact code, dataset, environment, and evaluation versions ready to freeze.
---

# Freeze Experiment Protocol

Status: `proposed` · authority: `candidate` · canonical: `false` · Phase A capability: `implemented`

Prepare an immutable, content-addressed protocol version from a reviewed Research Contract. The future authority write is represented as an exact-hash PreparedAction; Phase A implements only this reusable contract and procedure.

```researchops-skill-contract
{
  "schema_version": 1,
  "skill_id": "freeze-experiment-protocol",
  "name": "Freeze Experiment Protocol",
  "version": "1.0.0",
  "content_hash": "sha256:743363b68706096bb1661e0edffce375bcc79c83d04250f9553289fdf6c26888",
  "purpose": "Prepare and govern an immutable ProtocolVersion whose hash binds the research contract, exact code revision, dataset versions, environment reference, and evaluation protocol.",
  "owner": "Protocol Planner",
  "inputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["research_contract_candidate_id", "exact_code_revision", "dataset_versions", "environment_ref", "evaluation_protocol_hash"],
    "properties": {
      "research_contract_candidate_id": {"type": "string", "maxLength": 160},
      "exact_code_revision": {"type": "string", "maxLength": 64, "pattern": "^[a-f0-9]{40,64}$"},
      "dataset_versions": {"type": "array", "minItems": 1, "maxItems": 50, "items": {"type": "object", "additionalProperties": false, "required": ["dataset_id", "version", "manifest_hash"], "properties": {"dataset_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "version": {"type": "string", "maxLength": 120, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:+-]{0,119}$"}, "manifest_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}}}},
      "environment_ref": {"type": "object", "additionalProperties": false, "required": ["environment_id", "lock_hash"], "properties": {"environment_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "lock_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}}},
      "evaluation_protocol_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}
    }
  },
  "outputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["prepared_action", "protocol_artifact_candidate", "protocol_hash", "approval_state"],
    "properties": {
      "prepared_action": {"type": "object", "additionalProperties": false, "required": ["action_id", "action_hash", "expires_at"], "properties": {"action_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "action_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}, "expires_at": {"type": "string", "maxLength": 40, "format": "date-time"}}},
      "protocol_artifact_candidate": {"type": "object", "additionalProperties": false, "required": ["artifact_id", "content_hash", "body_omitted"], "properties": {"artifact_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "content_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}, "body_omitted": {"const": true}}},
      "protocol_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"},
      "approval_state": {"enum": ["pending", "approved", "rejected", "expired", "cancelled"]}
    }
  },
  "invocation_conditions": [
    "The Research Contract candidate has an assigned human owner and independent scientific reviewer.",
    "The code revision is clean and exact; every dataset and environment input is versioned and hashed.",
    "The frozen write executes only after the approved action hash is re-read unchanged and unexpired."
  ],
  "dependent_tools": ["mis_prepared_action", "mis_approval", "research_lab_protocol_contract"],
  "side_effect_class": "internal_authority_write",
  "permission_scope": ["mis:prepared_action:create", "mis:approval:read", "research_lab:protocol_version:create_once", "artifact:metadata_write"],
  "approval_policy": {
    "mode": "always",
    "risk_floor": "medium",
    "prepared_action_required": true,
    "exact_action_hash_required": true,
    "independent_reviewer_required": true,
    "expires_after_seconds": 3600
  },
  "idempotency": {
    "required": true,
    "key_fields": ["research_contract_candidate_id", "exact_code_revision", "dataset_versions", "environment_ref", "evaluation_protocol_hash"],
    "execute_once": true
  },
  "failure_modes": ["blocked_dirty_revision", "blocked_unversioned_dataset", "blocked_environment_unpinned", "blocked_dangerous_reference", "blocked_decision_conflict", "approval_rejected", "approval_expired", "action_hash_mismatch"],
  "retry_policy": {
    "max_attempts": 1,
    "retryable_failures": ["approval_expired"],
    "backoff": "none"
  },
  "rollback": {
    "mode": "compensating_action",
    "rejection_behavior": "no_side_effect",
    "cancel_behavior": "cancel_if_safe",
    "expiry_behavior": "reject_and_reprepare"
  },
  "security_boundary": {
    "forbidden_inputs": ["credential", "secret", "raw_transcript", "raw_matrix_message", "raw_prompt", "raw_response", "token_stream", "chain_of_thought", "hidden_reasoning", "private_absolute_path", "dirty_worktree_as_clean", "raw_dataset_body"],
    "forbidden_outputs": ["mutable_protocol", "credential_material", "raw_artifact_body", "automatic_canonical_promotion"],
    "redaction_required": true,
    "secret_handling": "reference_only",
    "private_path_policy": "reject_absolute_paths"
  },
  "evidence_outputs": ["prepared_action_id", "exact_action_hash", "approval_id", "protocol_artifact_id", "protocol_hash", "audit_event_id"],
  "compatibility": {
    "agentteams_version": "v1.2.2",
    "research_lab_version": "v0.4.1",
    "mis_contract": "prepared-action-approval-artifact-audit-v1"
  },
  "reuse_targets": ["QwenPaw protocol planner", "Hermes governed executor", "OpenClaw review worker", "AgentTeams protocol room"],
  "status": "proposed",
  "canonical": false
}
```

## Procedure

1. Re-read the exact source revisions and hashes; fail closed on dirty or missing provenance.
2. Canonicalize only the bounded protocol contract, then compute its protocol hash deterministically.
3. Prepare an immutable action whose hash binds the complete write intent and expiry.
4. Require an independent reviewer and authorized human approval; the producing agent cannot approve it.
5. Re-read the approval and exact action hash immediately before a single write. On expiry or mismatch, prepare a new action.

## Authority boundary

AgentTeams may coordinate review, but MIS owns PreparedAction, Approval, Artifact, and Audit. Research Lab owns the immutable ProtocolVersion. Phase A does not perform that write.
