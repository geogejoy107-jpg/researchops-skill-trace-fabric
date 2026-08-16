---
name: research-intake-plan
description: Build a bounded research plan and Research Contract candidate without authority writes.
assign_when: A versioned research question needs decomposition, missing-context checks, and a reviewable candidate plan.
---

# Research Intake Plan

Status: `proposed` · authority: `candidate` · canonical: `false` · Phase A capability: `implemented`

Convert a bounded research request into a reviewable task graph and Research Contract candidate. This skill is a pure transformation: it does not create MIS authority records, call a runtime, mutate memory, or guess missing revisions and dataset versions.

```researchops-skill-contract
{
  "schema_version": 1,
  "skill_id": "research-intake-plan",
  "name": "Research Intake Plan",
  "version": "1.0.0",
  "content_hash": "sha256:2e7764beeacb226fb795fd627b5c97d75d1c45be77a9f8040650589bbde7cfba",
  "purpose": "Turn bounded research inputs into a candidate task graph, a Research Contract candidate, and an explicit missing-information list without creating authority state.",
  "owner": "Research Lead",
  "inputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["research_question", "repository_refs", "dataset_refs", "constraints", "budget_ceiling"],
    "properties": {
      "research_question": {"type": "string", "minLength": 10, "maxLength": 2000},
      "repository_refs": {"type": "array", "maxItems": 20, "items": {"type": "object", "additionalProperties": false, "required": ["repository_id", "revision"], "properties": {"repository_id": {"type": "string", "maxLength": 160}, "revision": {"type": "string", "maxLength": 80}}}},
      "dataset_refs": {"type": "array", "maxItems": 20, "items": {"type": "object", "additionalProperties": false, "required": ["dataset_id", "version"], "properties": {"dataset_id": {"type": "string", "maxLength": 160}, "version": {"type": "string", "maxLength": 120}}}},
      "constraints": {"type": "array", "maxItems": 50, "items": {"type": "string", "maxLength": 500}},
      "budget_ceiling": {"type": "object", "additionalProperties": false, "required": ["compute_units", "time_seconds"], "properties": {"compute_units": {"type": "integer", "minimum": 0}, "time_seconds": {"type": "integer", "minimum": 0}}}
    }
  },
  "outputs_schema": {
    "type": "object",
    "additionalProperties": false,
    "required": ["plan_candidate", "research_contract_candidate", "missing_information", "authority_conflicts"],
    "properties": {
      "plan_candidate": {"type": "object", "additionalProperties": false, "required": ["plan_id", "work_packages", "status"], "properties": {"plan_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "work_packages": {"type": "array", "maxItems": 100, "items": {"type": "string", "maxLength": 160}}, "status": {"const": "proposed"}}},
      "research_contract_candidate": {"type": "object", "additionalProperties": false, "required": ["contract_id", "question_hash", "status", "canonical"], "properties": {"contract_id": {"type": "string", "maxLength": 160, "pattern": "^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$"}, "question_hash": {"type": "string", "maxLength": 71, "pattern": "^sha256:[a-f0-9]{64}$"}, "status": {"const": "proposed"}, "canonical": {"const": false}}},
      "missing_information": {"type": "array", "maxItems": 100, "items": {"type": "string", "maxLength": 500}},
      "authority_conflicts": {"type": "array", "maxItems": 100, "items": {"type": "string", "maxLength": 500}}
    }
  },
  "invocation_conditions": [
    "The caller supplies a bounded research question and explicit budget ceiling.",
    "Repository and dataset references are IDs plus exact versions, not file bodies or credentials.",
    "Outputs remain local candidates until a governed MIS plan creation step occurs."
  ],
  "dependent_tools": [],
  "side_effect_class": "none",
  "permission_scope": ["bounded_input:read", "candidate_output:emit_local"],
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
  "failure_modes": ["blocked_missing_context", "blocked_authority_conflict", "blocked_unversioned_source", "blocked_budget_unspecified"],
  "retry_policy": {
    "max_attempts": 0,
    "retryable_failures": [],
    "backoff": "none"
  },
  "rollback": {
    "mode": "none",
    "rejection_behavior": "no_side_effect",
    "cancel_behavior": "not_applicable",
    "expiry_behavior": "not_applicable"
  },
  "security_boundary": {
    "forbidden_inputs": ["credential", "secret", "raw_transcript", "raw_matrix_message", "raw_prompt", "raw_response", "token_stream", "chain_of_thought", "hidden_reasoning", "private_absolute_path", "unredacted_personal_data"],
    "forbidden_outputs": ["credential_material", "raw_source_body", "canonical_memory", "fabricated_revision", "fabricated_dataset_version"],
    "redaction_required": true,
    "secret_handling": "reference_only",
    "private_path_policy": "reject_absolute_paths"
  },
  "evidence_outputs": ["plan_candidate_id", "research_contract_candidate_id", "question_hash", "missing_information_codes", "authority_conflict_codes"],
  "compatibility": {
    "agentteams_version": "v1.2.2",
    "research_lab_version": "v0.4.1",
    "mis_contract": "candidate-plan-boundary-v1"
  },
  "reuse_targets": ["QwenPaw coordinator", "OpenClaw intake worker", "Hermes offline planner", "AgentTeams collaboration room"],
  "status": "proposed",
  "canonical": false
}
```

## Procedure

1. Normalize the question, source IDs, exact revisions, constraints, and budget without dereferencing private content.
2. Classify each missing or conflicting input; never invent a commit, dataset version, metric, or authority decision.
3. Emit a candidate work graph with owner, reviewer, stage gates, and stop conditions.
4. Emit only stable IDs, hashes, bounded summaries, and the explicit missing-information list.
5. Stop with `blocked_missing_context` or `blocked_authority_conflict` when the contract cannot be made deterministic.

## Authority boundary

The result is not an approved MIS Plan, frozen protocol, experiment launch, or scientific claim. Promotion requires the appropriate governed Skill and human approval path.
