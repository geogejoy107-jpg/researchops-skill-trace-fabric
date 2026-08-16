---
name: curate-research-memory
description: Create deduplicated, sourced research-memory candidates without canonical promotion.
assign_when: An independently verified Evaluation should become bounded candidate memory with invalidation and relationship metadata.
---

# Curate Research Memory

Status: `proposed` · authority: `candidate` · canonical: `false` · runtime integration: `proposed`

Turn an independently verified Evaluation and bounded evidence references into deduplicated Memory Candidates. This Skill never writes canonical memory and never stores raw conversations, model inputs, model outputs, or evidence bodies.

```researchops-skill-contract
{
  "schema_version": 1,
  "skill_id": "curate-research-memory",
  "name": "Curate Research Memory",
  "version": "1.0.0",
  "content_hash": "sha256:1d8816e78da35d321a98bdb6d547d6f8ef559327993fddb69cbf9cd39e89fb6b",
  "purpose": "Create reviewable, deduplicated research-memory candidates whose sources, scope, evidence references, invalidation conditions, and relationships are explicit, without canonical promotion.",
  "owner": "Evidence Auditor",
  "inputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["evaluation_id", "evaluation_hash", "evidence_refs", "project_delta_ref", "workspace_id"],
    "properties": {
      "evaluation_id": {"type": "string", "maxLength": 160},
      "evaluation_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"},
      "evidence_refs": {"type": "array", "minItems": 1, "maxItems": 500, "items": {"type": "object", "additionalProperties": false, "required": ["kind", "object_id", "content_hash"], "properties": {"kind": {"enum": ["commit", "run", "artifact", "evaluation", "audit"]}, "object_id": {"type": "string", "maxLength": 160}, "content_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}}}},
      "project_delta_ref": {"type": "string", "maxLength": 160},
      "workspace_id": {"type": "string", "maxLength": 160}
    }
  },
  "outputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["memory_candidates", "deduplication_report", "promotion_state"],
    "properties": {
      "memory_candidates": {"type": "array", "maxItems": 100, "items": {"type": "object", "additionalProperties": false, "required": ["candidate_id", "bounded_summary", "source_refs", "scope", "invalidation_conditions", "relationship", "canonical"], "properties": {"candidate_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "bounded_summary": {"type": "string", "maxLength": 1000}, "source_refs": {"type": "array", "maxItems": 500, "items": {"type": "string", "maxLength": 160}}, "scope": {"type": "string", "maxLength": 160}, "invalidation_conditions": {"type": "array", "minItems": 1, "maxItems": 50, "items": {"type": "string", "maxLength": 500}}, "relationship": {"enum": ["new", "duplicate_of", "updates", "supersedes", "conflicts_with"]}, "canonical": {"const": false}}}},
      "deduplication_report": {"type": "object", "additionalProperties": false, "required": ["compared_candidate_ids", "relationship_hash"], "properties": {"compared_candidate_ids": {"type": "array", "maxItems": 500, "items": {"type": "string", "maxLength": 160}}, "relationship_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}}},
      "promotion_state": {"const": "candidate_only"}
    }
  },
  "invocation_conditions": [
    "The Evaluation exists, is independently produced, and its hash matches the bounded evidence snapshot.",
    "Every candidate cites scoped commit, Run, Artifact, Evaluation, or Audit references and at least one invalidation condition.",
    "Existing reviewed and candidate memory is searched for duplicate, update, supersede, and conflict relationships.",
    "Promotion to Canonical is a separate human-governed workflow and is not invokable by this Skill."
  ],
  "dependent_tools": ["mis_evaluation_read", "mis_memory_scope_read", "mis_prepared_action", "mis_approval", "mis_candidate_memory_write"],
  "side_effect_class": "internal_authority_write",
  "permission_scope": ["mis:evaluation:read", "mis:artifact:read_metadata", "mis:memory:read_scoped", "mis:prepared_action:create", "mis:approval:read", "mis:memory_candidate:create_once", "mis:audit:append"],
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
    "key_fields": ["evaluation_id", "evaluation_hash", "evidence_refs", "project_delta_ref", "workspace_id"],
    "execute_once": true
  },
  "failure_modes": ["blocked_evaluation_unverified", "blocked_evidence_hash_mismatch", "blocked_scope_mismatch", "blocked_missing_invalidation_condition", "blocked_relationship_conflict", "blocked_raw_content", "approval_rejected", "approval_expired", "action_hash_mismatch"],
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
    "forbidden_inputs": ["credential", "secret", "raw_transcript", "raw_matrix_message", "raw_prompt", "raw_response", "token_stream", "chain_of_thought", "hidden_reasoning", "raw_log_stream", "raw_artifact_body", "private_absolute_path"],
    "forbidden_outputs": ["credential_material", "raw_conversation", "raw_evidence_body", "canonical_memory", "automatic_canonical_promotion", "unsupported_fact"],
    "redaction_required": true,
    "secret_handling": "reference_only",
    "private_path_policy": "reject_absolute_paths"
  },
  "evidence_outputs": ["prepared_action_id", "approval_id", "memory_candidate_ids", "evaluation_id", "source_ref_hashes", "relationship_hash", "audit_event_id"],
  "compatibility": {
    "agentteams_version": "v1.2.2",
    "research_lab_version": "v0.4.1",
    "mis_contract": "candidate-memory-review-audit-v1"
  },
  "reuse_targets": ["QwenPaw memory curator", "OpenClaw scoped-memory worker", "Hermes deterministic deduplicator", "AgentTeams evidence-retention room"],
  "status": "proposed",
  "canonical": false
}
```

## Procedure

1. Re-read the independently produced Evaluation and verify its evidence hash.
2. Convert only reviewed conclusions into bounded summaries with scoped source IDs and hashes.
3. Search reviewed and candidate memory, then classify each item as `new`, `duplicate_of`, `updates`, `supersedes`, or `conflicts_with`.
4. Add explicit invalidation conditions and prepare an exact-hash candidate write for independent review.
5. Append candidate memory once. Leave all candidates `canonical=false`; promotion is outside this Skill.

## Authority boundary

MIS owns Memory Review and Canonical promotion. AgentTeams only coordinates curation, and the Evidence Auditor cannot promote its own candidate. This competition module writes no project memory.
