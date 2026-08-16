---
name: verify-research-evidence
description: Independently evaluate protocol-bound evidence and scientific claim eligibility.
assign_when: A bounded evidence manifest needs stage, provenance, completeness, and claim-gate verification by a non-producer.
---

# Verify Research Evidence

Status: `proposed` · authority: `candidate` · canonical: `false` · runtime integration: `proposed`

Evaluate whether governed evidence is complete, protocol-compatible, stage-eligible, and sufficient for each proposed claim. A successful process exit is only one observation; it is never equivalent to a valid scientific conclusion.

```researchops-skill-contract
{
  "schema_version": 1,
  "skill_id": "verify-research-evidence",
  "name": "Verify Research Evidence",
  "version": "1.0.0",
  "content_hash": "sha256:17760037d52d87c20b0c26709b1f92a028a1049b4dd48ea1d66ff27d6dd7e74e",
  "purpose": "Create an independently reviewed MIS Evaluation candidate that checks protocol identity, trial stage, metric and artifact completeness, provenance, and the evidence relationship for every proposed research claim.",
  "owner": "Evidence Auditor",
  "inputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["experiment_id", "protocol_hash", "run_ids", "artifact_ids", "evaluation_case_ids", "proposed_claims"],
    "properties": {
      "experiment_id": {"type": "string", "maxLength": 160},
      "protocol_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"},
      "run_ids": {"type": "array", "minItems": 1, "maxItems": 200, "items": {"type": "string", "maxLength": 160}},
      "artifact_ids": {"type": "array", "maxItems": 500, "items": {"type": "string", "maxLength": 160}},
      "evaluation_case_ids": {"type": "array", "minItems": 1, "maxItems": 100, "items": {"type": "string", "maxLength": 160}},
      "proposed_claims": {"type": "array", "maxItems": 100, "items": {"type": "object", "additionalProperties": false, "required": ["claim_id", "bounded_statement", "required_stage"], "properties": {"claim_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "bounded_statement": {"type": "string", "maxLength": 1000}, "required_stage": {"enum": ["smoke", "pilot", "search", "confirmatory", "release"]}}}}
    }
  },
  "outputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["evaluation_candidate", "claim_gate_result", "unsupported_items", "evidence_manifest_hash"],
    "properties": {
      "evaluation_candidate": {"type": "object", "additionalProperties": false, "required": ["evaluation_id", "status", "producer_independent", "canonical"], "properties": {"evaluation_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "status": {"enum": ["pass", "fail", "blocked"]}, "producer_independent": {"const": true}, "canonical": {"const": false}}},
      "claim_gate_result": {"type": "object", "additionalProperties": false, "required": ["eligible_claim_ids", "ineligible_claim_ids", "reason_codes"], "properties": {"eligible_claim_ids": {"type": "array", "maxItems": 100, "items": {"type": "string", "maxLength": 160}}, "ineligible_claim_ids": {"type": "array", "maxItems": 100, "items": {"type": "string", "maxLength": 160}}, "reason_codes": {"type": "array", "maxItems": 100, "items": {"type": "string", "maxLength": 160}}}},
      "unsupported_items": {"type": "array", "maxItems": 100, "items": {"type": "string", "maxLength": 500}},
      "evidence_manifest_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}
    }
  },
  "invocation_conditions": [
    "The auditor did not produce the claim or the decisive evidence under review.",
    "All Runs, protocols, metrics, artifacts, approvals, and evaluation cases are referenced by scoped IDs and hashes.",
    "Only confirmatory or release-stage evidence may support a formal claim; smoke, pilot, and search evidence remain exploratory.",
    "Protocol mismatches, missing seeds, incomplete metrics, or missing artifacts fail closed."
  ],
  "dependent_tools": ["mis_plan_evidence_read", "mis_run_read", "mis_artifact_metadata_read", "mis_approval_read", "research_lab_claim_gate", "mis_evaluation_write"],
  "side_effect_class": "internal_authority_write",
  "permission_scope": ["mis:plan_evidence:read", "mis:run:read", "mis:artifact:read_metadata", "mis:approval:read", "research_lab:claim_gate:evaluate", "mis:prepared_action:create", "mis:evaluation:create_once", "mis:audit:append"],
  "approval_policy": {
    "mode": "risk_based",
    "risk_floor": "medium",
    "prepared_action_required": true,
    "exact_action_hash_required": true,
    "independent_reviewer_required": true,
    "expires_after_seconds": 3600
  },
  "idempotency": {
    "required": true,
    "key_fields": ["experiment_id", "protocol_hash", "run_ids", "artifact_ids", "evaluation_case_ids", "proposed_claims"],
    "execute_once": true
  },
  "failure_modes": ["blocked_auditor_not_independent", "blocked_protocol_mismatch", "blocked_missing_metric", "blocked_missing_artifact", "blocked_missing_seed", "blocked_stage_ineligible", "blocked_evidence_conflict", "approval_rejected", "approval_expired", "action_hash_mismatch"],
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
    "forbidden_inputs": ["credential", "secret", "raw_transcript", "raw_matrix_message", "raw_prompt", "raw_response", "token_stream", "chain_of_thought", "hidden_reasoning", "raw_log_stream", "raw_artifact_body", "private_absolute_path", "self_authored_decisive_claim"],
    "forbidden_outputs": ["credential_material", "raw_evidence_body", "unsupported_claim_as_pass", "automatic_canonical_promotion", "scientific_conclusion_without_gate"],
    "redaction_required": true,
    "secret_handling": "reference_only",
    "private_path_policy": "reject_absolute_paths"
  },
  "evidence_outputs": ["prepared_action_id", "approval_id", "evaluation_id", "claim_gate_result_hash", "evidence_manifest_hash", "unsupported_item_codes", "audit_event_id"],
  "compatibility": {
    "agentteams_version": "v1.2.2",
    "research_lab_version": "v0.4.1",
    "mis_contract": "plan-evidence-evaluation-artifact-audit-v1"
  },
  "reuse_targets": ["QwenPaw evidence auditor", "OpenClaw independent verifier", "Hermes deterministic evidence checker", "AgentTeams evidence room"],
  "status": "proposed",
  "canonical": false
}
```

## Procedure

1. Establish reviewer independence and freeze the bounded evidence-manifest snapshot.
2. Verify Task/Plan/Run relationships, exact protocol identity, approvals, Trial stage, seeds, metrics, artifact hashes, and evaluation cases.
3. Evaluate each claim separately. Smoke, pilot, and search evidence can motivate later work but cannot support a formal claim.
4. Prepare the Evaluation write with exact evidence-manifest and action hashes; require independent human review where policy requires it.
5. Append the immutable Evaluation and audit link once. Unsupported or conflicting items remain explicit.

## Authority boundary

Research Lab determines protocol/trial semantics and Claim Gate inputs. MIS owns Evaluation, Artifact links, and Audit. AgentTeams may schedule reviewers but cannot author and approve the same conclusion or promote it to Canonical.
