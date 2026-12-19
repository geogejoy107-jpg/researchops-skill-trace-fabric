#!/usr/bin/env python3
"""Determinism, semantic-closure, and read-only replay acceptance for M1."""

from __future__ import annotations

import builtins
import copy
import json
import os
import socket
import sqlite3
import subprocess
import sys
import urllib.request
from contextlib import ExitStack
from pathlib import Path
from typing import Any, Mapping
from unittest.mock import patch


COMPETITION_DIR = Path(__file__).resolve().parents[1]
RUNTIME_ROOT = COMPETITION_DIR / "runtime"
sys.path.insert(0, str(RUNTIME_ROOT))

from goai_m1_runtime import (  # noqa: E402
    build_trace_bundle,
    canonical_json,
    content_hash,
    project_runtime_events,
    replay_trace_bundle,
    validate_trace_bundle,
)


HASH_A = "sha256:" + "a" * 64
HASH_B = "sha256:" + "b" * 64
HASH_C = "sha256:" + "c" * 64
HASH_D = "sha256:" + "d" * 64
HASH_E = "sha256:" + "e" * 64
GENERATED_AT = "2026-08-12T08:00:00Z"


def require(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


def base_snapshot() -> dict[str, Any]:
    return {
        "schema_version": 2,
        "trace_id": "trace-goai-000001",
        "workspace_id": "workspace-goai-01",
        "project_id": "project-goai-001",
        "root_task_id": "task-goai-000001",
        "root_plan_id": "plan-goai-000001",
        "root_run_id": "run-goai-0000001",
        "protocol_hash": HASH_A,
        "agentteams_refs": {
            "version": "v1.2.2",
            "team_id": "team-goai-000001",
            "conversation_refs": [
                {
                    "conversation_id": "conversation-goai-01",
                    "lane_id": "lane-intake-goai-01",
                    "controller_agent_id": "research-lead",
                    "model_route_id": "planning-route-goai-01",
                    "context_hash": HASH_B,
                }
            ],
        },
        "runtime_events": [
            {
                "runtime_event_id": "runtime-event-goai-01",
                "runtime_connector_id": "rtc_agent_gateway_local",
                "event_type": "run.status_observed",
                "status": "completed",
                "run_id": "run-goai-0000001",
                "task_id": "task-goai-000001",
                "agent_id": "research-lead",
                "input_summary": "Observe bounded research execution state.",
                "output_summary": "Execution completed with bounded references.",
                "raw_payload_hash": "b" * 64,
                "created_at": "2026-08-12T07:59:00Z",
                "source_system": "agentops_mis",
                "source_object_type": "Run",
                "source_object_id": "run-goai-0000001",
                "workspace_id": "workspace-goai-01",
                "project_id": "project-goai-001",
                "plan_id": "plan-goai-000001",
                "correlation_id": "correlation-goai-01",
                "idempotency_key": "idempotency-goai-01",
                "risk_level": "low",
            },
            {
                "runtime_event_id": "runtime-event-governed-01",
                "runtime_connector_id": "rtc_agent_gateway_local",
                "event_type": "tool.action.completed",
                "status": "completed",
                "run_id": "run-goai-0000001",
                "task_id": "task-goai-000001",
                "agent_id": "training-operator",
                "input_summary": "Execute the approved bounded prepared action.",
                "output_summary": "Approved action completed with authoritative state evidence.",
                "raw_payload_hash": "e" * 64,
                "created_at": "2026-08-12T07:59:30Z",
                "source_system": "agentops_mis",
                "source_object_type": "RunAction",
                "source_object_id": "run-action-goai-0001",
                "workspace_id": "workspace-goai-01",
                "project_id": "project-goai-001",
                "plan_id": "plan-goai-000001",
                "correlation_id": "correlation-goai-01",
                "idempotency_key": "idempotency-governed-goai-01",
                "risk_level": "critical",
                "prepared_action_ref": "prepared-action-goai-01",
                "approval_ref": "approval-goai-0000001",
                "action_hash": HASH_A,
                "prepared_action_hash": HASH_C,
                "approval_reviewer_type": "human",
                "postcondition_verifier_id": "postcondition-verifier-goai-01",
                "postcondition_source_ref": "postcondition-observation-goai-01",
                "postcondition_observation_hash": HASH_D,
            }
        ],
        "object_links": [],
        "approval_receipts": [{
            "approval_id": "approval-goai-0000001",
            "prepared_action_id": "prepared-action-goai-01",
            "action_hash": HASH_A,
            "decision": "approved",
            "reviewer_type": "human",
            "reviewer_id": "reviewer-goai-00001",
            "requested_by_agent_id": "training-operator",
            "executor_agent_id": "training-operator",
            "decided_at": "2026-08-12T07:58:00Z",
            "expires_at": "2026-08-12T08:58:00Z",
        }],
        "artifact_manifest": [],
        "evaluations": [],
        "claim_gate": {
            "status": "review_required",
            "permitted_claim_levels": ["smoke"],
            "blocking_reason_codes": ["independent-review-pending"],
            "evaluator_id": "evidence-auditor",
            "evaluated_at": "2026-08-12T07:59:30Z",
            "content_hash": HASH_A,
        },
        "memory_candidates": [],
        "redaction_report": {
            "applied": True,
            "policy": "bounded-projection-v1",
            "scan_status": "clean",
            "finding_codes": [],
            "report_hash": HASH_B,
        },
        "source_manifest": [
            {
                "system": "agentops_mis",
                "object_type": "Run",
                "object_id": "run-goai-0000001",
                "content_hash": HASH_B,
            },
            {
                "system": "agentops_mis",
                "object_type": "RunAction",
                "object_id": "run-action-goai-0001",
                "content_hash": HASH_E,
            },
            {
                "system": "agentops_mis",
                "object_type": "PreparedAction",
                "object_id": "prepared-action-goai-01",
                "content_hash": HASH_C,
            },
            {
                "system": "agentops_mis",
                "object_type": "PostconditionVerifier",
                "object_id": "postcondition-verifier-goai-01",
                "content_hash": HASH_A,
            },
            {
                "system": "research_lab",
                "object_type": "PostconditionObservation",
                "object_id": "postcondition-observation-goai-01",
                "content_hash": HASH_D,
            },
            {"system": "agentteams", "object_type": "Team", "object_id": "team-goai-000001", "content_hash": HASH_A},
            {"system": "agentteams", "object_type": "Conversation", "object_id": "conversation-goai-01", "content_hash": HASH_B},
            {"system": "agentteams", "object_type": "Lane", "object_id": "lane-intake-goai-01", "content_hash": HASH_A},
            {"system": "agentteams", "object_type": "Agent", "object_id": "research-lead", "content_hash": HASH_A},
            {"system": "agentteams", "object_type": "ModelRoute", "object_id": "planning-route-goai-01", "content_hash": HASH_A},
        ],
        "replay_state": "partial",
    }


def sorted_records(value: Any, fields: tuple[str, ...]) -> Any:
    if not isinstance(value, list):
        return value
    return sorted(value, key=lambda row: canonical_json([row.get(name) for name in fields]))


def rehash(bundle: Mapping[str, Any]) -> dict[str, Any]:
    """Recompute the schema-defined hash so negative tests reach semantic gates."""

    result = copy.deepcopy(dict(bundle))
    normalized = copy.deepcopy(result)
    normalized.pop("bundle_hash", None)
    normalized.pop("generated_at", None)
    events = normalized.get("ordered_events")
    if isinstance(events, list):
        for event in events:
            if isinstance(event, dict):
                event["external_refs"] = sorted_records(
                    event.get("external_refs"), ("system", "type", "id", "content_hash")
                )
                event["artifact_refs"] = sorted_records(
                    event.get("artifact_refs"), ("artifact_id", "kind", "content_hash")
                )
        normalized["ordered_events"] = sorted_records(events, ("sequence", "occurred_at", "event_id"))
    refs = normalized.get("agentteams_refs")
    if isinstance(refs, dict):
        refs["conversation_refs"] = sorted_records(
            refs.get("conversation_refs"),
            ("conversation_id", "lane_id", "controller_agent_id", "model_route_id", "context_hash"),
        )
    for field_name, keys in (
        ("object_links", ("source_system", "source_type", "source_id", "relation", "target_system", "target_type", "target_id", "link_hash")),
        ("approval_receipts", ("approval_id", "prepared_action_id", "action_hash")),
        ("artifact_manifest", ("artifact_id", "content_hash", "metadata_hash")),
        ("evaluations", ("evaluation_id", "content_hash")),
        ("memory_candidates", ("memory_candidate_id", "content_hash")),
        ("source_manifest", ("system", "object_type", "object_id", "content_hash")),
    ):
        normalized[field_name] = sorted_records(normalized.get(field_name), keys)
    for field_name in ("evaluations", "memory_candidates"):
        for item in normalized.get(field_name) or []:
            if isinstance(item, dict) and "evidence_refs" in item:
                item["evidence_refs"] = sorted(item["evidence_refs"])
            if isinstance(item, dict) and "source_refs" in item:
                item["source_refs"] = sorted(item["source_refs"])
    for field_name, nested_name in (("claim_gate", "permitted_claim_levels"), ("claim_gate", "blocking_reason_codes"), ("redaction_report", "finding_codes")):
        item = normalized.get(field_name)
        if isinstance(item, dict) and isinstance(item.get(nested_name), list):
            item[nested_name] = sorted(item[nested_name])
    result["bundle_hash"] = content_hash(normalized)
    return result


def rejected(bundle: Mapping[str, Any]) -> tuple[bool, str]:
    try:
        issues = validate_trace_bundle(bundle)
        if issues:
            return True, " | ".join(str(issue) for issue in issues)
        replay_trace_bundle(bundle)
        return False, "accepted"
    except Exception as exc:
        return True, f"{type(exc).__name__}: {exc}"


def semantic_cases(bundle: Mapping[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    cases: list[tuple[str, dict[str, Any]]] = []

    partial_approval = copy.deepcopy(dict(bundle))
    partial_approval["ordered_events"][0]["prepared_action_ref"] = "prepared-action-goai-01"
    cases.append(("partial_approval_triple", rehash(partial_approval)))

    root_mismatch = copy.deepcopy(dict(bundle))
    root_mismatch["ordered_events"][0]["workspace_id"] = "workspace-other-01"
    cases.append(("root_reference_mismatch", rehash(root_mismatch)))

    rejected_receipt = copy.deepcopy(dict(bundle))
    rejected_receipt["approval_receipts"][0]["decision"] = "rejected"
    cases.append(("rejected_approval_succeeded", rehash(rejected_receipt)))

    missing_prepared_hash = copy.deepcopy(dict(bundle))
    missing_prepared_hash["ordered_events"][1]["prepared_action_hash"] = None
    cases.append(("missing_prepared_action_hash", rehash(missing_prepared_hash)))

    missing_evidence_field = copy.deepcopy(dict(bundle))
    missing_evidence_field["ordered_events"][1].pop("postcondition_source_ref")
    cases.append(("missing_postcondition_field", rehash(missing_evidence_field)))

    invalid_postcondition_hash = copy.deepcopy(dict(bundle))
    invalid_postcondition_hash["ordered_events"][1]["postcondition_observation_hash"] = "sha256:" + "G" * 64
    cases.append(("invalid_postcondition_hash", rehash(invalid_postcondition_hash)))

    reviewer_mismatch = copy.deepcopy(dict(bundle))
    reviewer_mismatch["approval_receipts"][0]["reviewer_type"] = "benchmark_synthetic"
    cases.append(("reviewer_type_mismatch", rehash(reviewer_mismatch)))

    pseudo_human = copy.deepcopy(dict(bundle))
    pseudo_human["approval_receipts"][0]["reviewer_id"] = "training-operator"
    cases.append(("pseudo_human_self_approval", rehash(pseudo_human)))

    synthetic_claim = copy.deepcopy(dict(bundle))
    synthetic_claim["ordered_events"][1]["approval_reviewer_type"] = "benchmark_synthetic"
    synthetic_claim["approval_receipts"][0]["reviewer_type"] = "benchmark_synthetic"
    synthetic_claim["claim_gate"].update({
        "status": "allowed",
        "permitted_claim_levels": ["pilot"],
        "blocking_reason_codes": [],
    })
    cases.append(("synthetic_production_gate", rehash(synthetic_claim)))

    legacy_v1 = copy.deepcopy(dict(bundle))
    legacy_v1["schema_version"] = 1
    legacy_v1["ordered_events"][0]["schema_version"] = 1
    legacy_v1["ordered_events"][1]["schema_version"] = 1
    cases.append(("legacy_v1_requires_reprojection", rehash(legacy_v1)))

    sequence_hole = copy.deepcopy(dict(bundle))
    sequence_hole["ordered_events"][0]["sequence"] = 7
    cases.append(("non_dense_sequence", rehash(sequence_hole)))

    blocked_redaction = copy.deepcopy(dict(bundle))
    blocked_redaction["redaction_report"]["scan_status"] = "blocked"
    blocked_redaction["redaction_report"]["finding_codes"] = ["sensitive-value"]
    blocked_redaction["replay_state"] = "complete"
    cases.append(("blocked_redaction_complete", rehash(blocked_redaction)))

    unsupported_claim = copy.deepcopy(dict(bundle))
    unsupported_claim["claim_gate"].update({
        "status": "allowed",
        "permitted_claim_levels": ["final_scientific"],
        "blocking_reason_codes": [],
    })
    unsupported_claim["evaluations"] = []
    cases.append(("final_claim_without_independent_pass", rehash(unsupported_claim)))

    dangling_artifact = copy.deepcopy(dict(bundle))
    dangling_artifact["ordered_events"][0]["artifact_refs"] = [{
        "artifact_id": "artifact-goai-00001",
        "kind": "MetricSummary",
        "content_hash": HASH_B,
    }]
    cases.append(("dangling_artifact_reference", rehash(dangling_artifact)))

    self_parent = copy.deepcopy(dict(bundle))
    self_parent["ordered_events"][0]["parent_event_id"] = self_parent["ordered_events"][0]["event_id"]
    cases.append(("self_parent_event", rehash(self_parent)))

    source_drift = copy.deepcopy(dict(bundle))
    source_drift["source_manifest"][0]["content_hash"] = HASH_A
    cases.append(("source_hash_drift", rehash(source_drift)))

    dangling_evidence = copy.deepcopy(dict(bundle))
    dangling_evidence["evaluations"] = [{
        "evaluation_id": "evaluation-goai-0001", "evaluator_id": "independent-reviewer-01",
        "verdict": "pass", "summary": "Independent bounded evaluation.",
        "evidence_refs": ["missing-evidence-goai-01"], "content_hash": HASH_A,
    }]
    cases.append(("dangling_evaluation_evidence", rehash(dangling_evidence)))

    dangling_memory = copy.deepcopy(dict(bundle))
    dangling_memory["memory_candidates"] = [{
        "memory_candidate_id": "memory-candidate-goai-01", "summary": "Bounded candidate memory.",
        "source_refs": ["missing-source-goai-01"], "content_hash": HASH_A,
        "invalidation_rule_code": "source-change", "review_status": "pending", "canonical": False,
    }]
    cases.append(("dangling_memory_source", rehash(dangling_memory)))

    dangling_link = copy.deepcopy(dict(bundle))
    dangling_link["object_links"] = [{
        "source_system": "agentops_mis", "source_type": "Run", "source_id": "run-goai-0000001",
        "relation": "derived_from", "target_system": "agentops_mis", "target_type": "Artifact",
        "target_id": "missing-artifact-goai-01", "link_hash": HASH_A,
    }]
    cases.append(("dangling_object_link", rehash(dangling_link)))

    unsafe_event_redaction = copy.deepcopy(dict(bundle))
    unsafe_event_redaction["ordered_events"][0]["redaction"]["safe_to_persist"] = False
    cases.append(("unsafe_event_redaction", rehash(unsafe_event_redaction)))

    uppercase_risk = copy.deepcopy(dict(bundle))
    uppercase_risk["ordered_events"][0]["risk_level"] = "HIGH"
    cases.append(("uppercase_risk_level", rehash(uppercase_risk)))

    sensitive_value = copy.deepcopy(dict(bundle))
    sensitive_value["ordered_events"][0]["summary"] = "secret " + "agt" + "ok_1234567890abcdef"
    cases.append(("secret_shaped_value", rehash(sensitive_value)))

    dangling_external = copy.deepcopy(dict(bundle))
    dangling_external["ordered_events"][0]["external_refs"] = [{
        "system": "agentops_mis", "type": "Artifact", "id": "missing-external-goai-01",
        "content_hash": HASH_A,
    }]
    cases.append(("dangling_external_reference", rehash(dangling_external)))

    unknown_bundle_field = copy.deepcopy(dict(bundle))
    unknown_bundle_field["unreviewed_extension"] = "bounded-but-not-contracted"
    cases.append(("unknown_bundle_field", rehash(unknown_bundle_field)))

    unknown_event_field = copy.deepcopy(dict(bundle))
    unknown_event_field["ordered_events"][1]["unreviewed_execution_evidence"] = HASH_A
    cases.append(("unknown_event_field", rehash(unknown_event_field)))

    unknown_conversation_route = copy.deepcopy(dict(bundle))
    unknown_conversation_route["agentteams_refs"]["conversation_refs"][0]["model_route_id"] = "unknown-route-goai-01"
    cases.append(("unknown_agentteams_route", rehash(unknown_conversation_route)))

    invalid_context_hash = copy.deepcopy(dict(bundle))
    invalid_context_hash["agentteams_refs"]["conversation_refs"][0]["context_hash"] = "not-a-content-hash"
    cases.append(("invalid_agentteams_context_hash", rehash(invalid_context_hash)))
    return cases


def replay_without_side_effects(bundle: Mapping[str, Any]) -> tuple[Any, dict[str, int]]:
    calls = {"open": 0, "os_open": 0, "path_write": 0, "sqlite": 0, "socket": 0, "urlopen": 0, "subprocess": 0}

    def blocked(label: str):
        def inner(*_args: Any, **_kwargs: Any) -> Any:
            calls[label] += 1
            raise AssertionError(f"read-only replay attempted {label}")
        return inner

    with ExitStack() as stack:
        stack.enter_context(patch.object(builtins, "open", blocked("open")))
        stack.enter_context(patch.object(os, "open", blocked("os_open")))
        stack.enter_context(patch.object(Path, "write_text", blocked("path_write")))
        stack.enter_context(patch.object(Path, "write_bytes", blocked("path_write")))
        stack.enter_context(patch.object(sqlite3, "connect", blocked("sqlite")))
        stack.enter_context(patch.object(socket, "create_connection", blocked("socket")))
        stack.enter_context(patch.object(socket.socket, "connect", blocked("socket")))
        stack.enter_context(patch.object(urllib.request, "urlopen", blocked("urlopen")))
        stack.enter_context(patch.object(subprocess, "run", blocked("subprocess")))
        stack.enter_context(patch.object(subprocess, "Popen", blocked("subprocess")))
        result = replay_trace_bundle(copy.deepcopy(dict(bundle)))
    return result, calls


def main() -> int:
    failures: list[str] = []
    snapshot = base_snapshot()
    events = project_runtime_events(snapshot)
    require(len(events) == 2, f"projector returned {len(events)} events", failures)
    require([event.get("sequence") for event in events] == [0, 1], f"projector sequence is not dense: {events}", failures)
    require(
        all(events[0].get(field) is None for field in (
            "prepared_action_ref", "approval_ref", "action_hash", "prepared_action_hash",
            "approval_reviewer_type", "postcondition_verifier_id",
            "postcondition_source_ref", "postcondition_observation_hash",
        )),
        "read-only/no-approval projection did not retain explicit null evidence fields",
        failures,
    )

    bundles = [build_trace_bundle(copy.deepcopy(snapshot), generated_at=GENERATED_AT) for _ in range(10)]
    hashes = [bundle.get("bundle_hash") for bundle in bundles]
    require(len(set(hashes)) == 1, f"ten deterministic builds produced different hashes: {hashes}", failures)
    require(not validate_trace_bundle(bundles[0]), f"positive bundle invalid: {validate_trace_bundle(bundles[0])}", failures)

    synthetic_snapshot = copy.deepcopy(snapshot)
    synthetic_snapshot["runtime_events"][1]["approval_reviewer_type"] = "benchmark_synthetic"
    synthetic_snapshot["approval_receipts"][0].update({
        "reviewer_type": "benchmark_synthetic",
        "reviewer_id": "benchmark-reviewer-goai-01",
    })
    try:
        synthetic_bundle = build_trace_bundle(synthetic_snapshot, generated_at=GENERATED_AT)
        require(
            not validate_trace_bundle(synthetic_bundle),
            f"review-required synthetic benchmark bundle invalid: {validate_trace_bundle(synthetic_bundle)}",
            failures,
        )
        synthetic_replay, synthetic_calls = replay_without_side_effects(synthetic_bundle)
        require(
            synthetic_replay["events"][1]["approval_reviewer_type"] == "benchmark_synthetic",
            "synthetic reviewer authority was not retained during replay",
            failures,
        )
        require(
            all(count == 0 for count in synthetic_calls.values()),
            f"synthetic evidence replay performed side effects: {synthetic_calls}",
            failures,
        )
    except Exception as exc:
        failures.append(f"synthetic evidence replay failed: {type(exc).__name__}: {exc}")

    rejection_receipts: dict[str, str] = {}
    for name, mutated in semantic_cases(bundles[0]):
        was_rejected, receipt = rejected(mutated)
        rejection_receipts[name] = receipt
        require(was_rejected, f"negative case {name!r} was accepted", failures)

    original_bytes = canonical_json(bundles[0])
    try:
        replay, calls = replay_without_side_effects(bundles[0])
        require(all(count == 0 for count in calls.values()), f"replay performed side effects: {calls}", failures)
        require(canonical_json(bundles[0]) == original_bytes, "replay mutated the input bundle", failures)
        replay_event = replay.get("events", [None, None])[1]
        governed_event = bundles[0]["ordered_events"][1]
        for field in (
            "prepared_action_hash", "approval_reviewer_type", "postcondition_verifier_id",
            "postcondition_source_ref", "postcondition_observation_hash",
        ):
            require(
                replay_event.get(field) == governed_event.get(field),
                f"replay lost governed execution evidence field {field}",
                failures,
            )
        object_key = "agentops_mis:RunAction:run-action-goai-0001"
        object_state = replay.get("object_states", {}).get(object_key, {})
        for field in (
            "prepared_action_hash", "approval_reviewer_type", "postcondition_verifier_id",
            "postcondition_source_ref", "postcondition_observation_hash",
        ):
            require(
                object_state.get(field) == governed_event.get(field),
                f"replay object state lost governed execution evidence field {field}",
                failures,
            )
        replay_again, calls_again = replay_without_side_effects(bundles[0])
        require(canonical_json(replay) == canonical_json(replay_again), "replay facts are not deterministic", failures)
        require(all(count == 0 for count in calls_again.values()), f"second replay performed side effects: {calls_again}", failures)
    except Exception as exc:
        failures.append(f"read-only replay failed: {type(exc).__name__}: {exc}")
        calls = {}

    serialized = json.dumps({"bundle": bundles[0], "rejections": rejection_receipts}, ensure_ascii=False, sort_keys=True).lower()
    for marker in ("author" + "ization:" + " bearer", '"raw_prompt":', '"raw_response":', '"hidden_reasoning":', '"token_stream":', '"private_key":'):
        require(marker not in serialized, f"trace evidence exposed sensitive marker {marker}", failures)

    result = {
        "ok": not failures,
        "operation": "goai_m1_trace_replay_smoke",
        "deterministic_rebuilds": 10,
        "schema_version": 2,
        "governed_evidence_fields": 5,
        "synthetic_reviewer_replayed": True,
        "bundle_hash": hashes[0] if hashes else None,
        "semantic_rejections": rejection_receipts,
        "read_only_replay_calls": calls,
        "secret_leaked": False,
        "failures": failures,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
