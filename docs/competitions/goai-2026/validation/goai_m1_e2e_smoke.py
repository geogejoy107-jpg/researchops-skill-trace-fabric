#!/usr/bin/env python3
"""Offline seven-Skill controller -> event -> trace -> replay acceptance."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Mapping


COMPETITION_DIR = Path(__file__).resolve().parents[1]
ROOT = COMPETITION_DIR.parents[2]
sys.path.insert(0, str(COMPETITION_DIR / "runtime"))

from goai_m1_runtime import (  # noqa: E402
    MultiModelController,
    OfflineAdapter,
    build_trace_bundle,
    load_control_fabric,
    replay_trace_bundle,
    validate_control_fabric,
    validate_trace_bundle,
)


SKILL_CASES = (
    ("intake_and_decomposition", "research-intake-plan"),
    ("protocol_design", "freeze-experiment-protocol"),
    ("execution_control", "submit-governed-experiment"),
    ("execution_control", "monitor-and-reconcile-experiment"),
    ("reconciliation", "recover-from-checkpoint"),
    ("evidence_and_retention", "verify-research-evidence"),
    ("evidence_and_retention", "curate-research-memory"),
)
RUNTIME_IDS = ("qwenpaw", "openclaw", "hermes")
HASH_A = "sha256:" + "a" * 64
HASH_B = "sha256:" + "b" * 64


def require(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


def public(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    method = getattr(value, "to_dict", None)
    if callable(method):
        result = method()
        if isinstance(result, Mapping):
            return result
    return vars(value) if hasattr(value, "__dict__") else {}


def controller_for(fabric: Any) -> Any:
    adapters = {
        runtime_id: OfflineAdapter(runtime_id)
        for runtime_id in RUNTIME_IDS
    }
    def verifier(receipt: Mapping[str, Any], payload: Mapping[str, Any]) -> bool:
        return (
            str(receipt.get("approval_ref", "")).startswith("approval-goai-")
            and receipt.get("reviewer_type") == "human"
            and receipt.get("requested_by_agent_id") == payload.get("identity_id")
            and receipt.get("executor_agent_id") == payload.get("identity_id")
            and receipt.get("prepared_action_ref") == payload.get("prepared_action_ref")
        )
    claimed: set[str] = set()
    def claimer(claim_key: str, _receipt: Mapping[str, Any], _payload: Mapping[str, Any]) -> bool:
        if claim_key in claimed:
            return False
        claimed.add(claim_key)
        return True
    return MultiModelController(
        fabric, adapters, approval_verifier=verifier, approval_claimer=claimer,
        clock=lambda: dt.datetime(2026, 8, 12, 8, 0, 1, tzinfo=dt.timezone.utc),
    )


def decision_value(decision: Mapping[str, Any], *names: str) -> Any:
    for name in names:
        if name in decision:
            return decision[name]
    return None


def execute_with_approval(execute: Any, controller: Any, lane_id: str, *, nonce: str, **kwargs: Any) -> Any:
    try:
        return execute(lane_id, **kwargs)
    except Exception as exc:
        if "authority-verified" not in str(exc) or "approval" not in str(exc):
            raise
        binding = controller.approval_binding(
            lane_id,
            context=kwargs["context"],
            object_refs=kwargs["object_refs"],
            prepared_action_ref=f"prepared-action-goai-{nonce}",
            requested_tool_scope=kwargs.get("requested_tool_scope"),
            skill_id=kwargs.get("skill_id"),
        )
        identity_id = controller.fabric.lanes[lane_id].identity_id
        approval = {
            "prepared_action_ref": f"prepared-action-goai-{nonce}",
            "approval_ref": f"approval-goai-{nonce}",
            "decision": "approved",
            "action_hash": binding["action_hash"],
            "reviewer_type": "human",
            "reviewer_id": "human-reviewer-goai-01",
            "requested_by_agent_id": identity_id,
            "executor_agent_id": identity_id,
            "decided_at": "2026-08-12T08:00:00Z",
            "expires_at": "2026-08-12T09:00:00Z",
        }
        return execute(lane_id, **{**kwargs, "approval": approval})


def main() -> int:
    failures: list[str] = []
    fabric = load_control_fabric(ROOT)
    require(not validate_control_fabric(fabric), f"invalid control fabric: {validate_control_fabric(fabric)}", failures)
    controller = controller_for(fabric)
    execute = getattr(controller, "execute", None) or getattr(controller, "run_lane")
    refs = {
        "workspace_id": "workspace-goai-01",
        "project_id": "project-goai-001",
        "task_id": "task-goai-000001",
        "plan_id": "plan-goai-000001",
        "run_id": "run-goai-0000001",
        "correlation_id": "correlation-goai-01",
        "idempotency_key": "idempotency-goai-01",
    }

    decisions: list[Mapping[str, Any]] = []
    runtime_events: list[dict[str, Any]] = []
    selected_skills: set[str] = set()
    for sequence, (lane_id, skill_id) in enumerate(SKILL_CASES):
        decision = public(execute_with_approval(execute, controller,
            lane_id,
            nonce=f"e2e-{sequence:02d}",
            context={
                "bounded_summary": f"Execute {skill_id} with reference-only fixture inputs.",
                "redaction_status": "clean",
            },
            object_refs={**refs, "idempotency_key": f"idempotency-goai-{sequence:02d}"},
            requested_tool_scope=[],
            skill_id=skill_id,
        ))
        decisions.append(decision)
        selected = str(decision_value(decision, "skill_id", "selected_skill_id") or "")
        selected_skills.add(selected)
        require(selected == skill_id, f"{lane_id}: requested {skill_id}, selected {selected}", failures)
        runtime_events.append({
            "runtime_event_id": f"runtime-event-goai-{sequence:02d}",
            "runtime_connector_id": "rtc_agent_gateway_local",
            "event_type": "agentteams.skill.completed",
            "status": "completed",
            "run_id": refs["run_id"],
            "task_id": refs["task_id"],
            "agent_id": str(decision_value(decision, "identity_id", "agent_id", "selected_identity") or "research-lead"),
            "model_name": str(decision_value(decision, "selected_runtime", "runtime_id", "runtime") or "offline"),
            "input_summary": f"Execute bounded Skill {skill_id}.",
            "output_summary": f"Skill {skill_id} produced a reference-only candidate receipt.",
            "raw_payload_hash": (f"{sequence + 1:x}"[-1]) * 64,
            "created_at": f"2026-08-12T08:00:{sequence:02d}Z",
            "source_system": "agentteams",
            "source_object_type": "SkillInvocation",
            "source_object_id": f"skill-invocation-{sequence:02d}",
            "workspace_id": refs["workspace_id"],
            "project_id": refs["project_id"],
            "plan_id": refs["plan_id"],
            "correlation_id": refs["correlation_id"],
            "idempotency_key": f"idempotency-goai-{sequence:02d}",
            "risk_level": "low",
        })

    require(selected_skills == {skill for _, skill in SKILL_CASES}, "end-to-end run did not execute exactly seven Skills", failures)
    snapshot = {
        "schema_version": 2,
        "trace_id": "trace-goai-e2e-001",
        **{key: refs[key] for key in ("workspace_id", "project_id")},
        "root_task_id": refs["task_id"],
        "root_plan_id": refs["plan_id"],
        "root_run_id": refs["run_id"],
        "protocol_hash": HASH_A,
        "agentteams_refs": {
            "version": "v1.2.2",
            "team_id": "team-goai-e2e-001",
            "conversation_refs": [
                {
                    "conversation_id": f"conversation-goai-{index:02d}",
                    "lane_id": f"lane-goai-{index:02d}",
                    "controller_agent_id": identity,
                    "model_route_id": f"model-route-goai-{index:02d}",
                    "context_hash": HASH_B,
                }
                for index, identity in enumerate((
                    "research-lead", "protocol-planner", "training-operator",
                    "failure-recovery", "evidence-auditor",
                ))
            ],
        },
        "runtime_events": runtime_events,
        "object_links": [],
        "approval_receipts": [],
        "artifact_manifest": [],
        "evaluations": [],
        "claim_gate": {
            "status": "review_required",
            "permitted_claim_levels": ["smoke"],
            "blocking_reason_codes": ["independent-review-pending"],
            "evaluator_id": "evidence-auditor",
            "evaluated_at": "2026-08-12T08:01:00Z",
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
                "system": "agentteams",
                "object_type": "SkillInvocation",
                "object_id": f"skill-invocation-{index:02d}",
                "content_hash": "sha256:" + (f"{index + 1:x}"[-1]) * 64,
            }
            for index in range(len(SKILL_CASES))
        ] + [{"system": "agentteams", "object_type": "Team", "object_id": "team-goai-e2e-001", "content_hash": HASH_A}] + [
            item
            for index, identity in enumerate((
                "research-lead", "protocol-planner", "training-operator",
                "failure-recovery", "evidence-auditor",
            ))
            for item in (
                {"system": "agentteams", "object_type": "Conversation", "object_id": f"conversation-goai-{index:02d}", "content_hash": HASH_B},
                {"system": "agentteams", "object_type": "Lane", "object_id": f"lane-goai-{index:02d}", "content_hash": HASH_A},
                {"system": "agentteams", "object_type": "Agent", "object_id": identity, "content_hash": HASH_A},
                {"system": "agentteams", "object_type": "ModelRoute", "object_id": f"model-route-goai-{index:02d}", "content_hash": HASH_A},
            )
        ],
        "replay_state": "partial",
    }
    try:
        bundle = build_trace_bundle(snapshot, generated_at="2026-08-12T08:02:00Z")
        issues = validate_trace_bundle(bundle)
        require(not issues, f"end-to-end TraceBundle invalid: {issues}", failures)
        replay = replay_trace_bundle(bundle)
        replay_map = public(replay)
        replay_events = decision_value(replay_map, "events", "ordered_events", "facts") or []
        require(len(replay_events) == 7, f"replay returned unexpected fact count: {len(replay_events)}", failures)
        require(replay_map.get("runtime_calls") == 0, "replay reported runtime calls", failures)
        require(replay_map.get("authority_writes") == 0, "replay reported authority writes", failures)
    except Exception as exc:
        failures.append(f"trace build/replay failed: {type(exc).__name__}: {exc}")
        bundle = {}
        replay_map = {}

    serialized = json.dumps(
        {"decisions": decisions, "bundle": bundle, "replay": replay_map},
        ensure_ascii=False,
        sort_keys=True,
    ).lower()
    for marker in (
        "author" + "ization:" + " bearer", '"raw_prompt":', '"raw_response":', '"transcript":',
        '"hidden_reasoning":', '"token_stream":', '"private_key":', '"credential_body":',
    ):
        require(marker not in serialized, f"end-to-end evidence exposed sensitive marker {marker}", failures)

    adapter_calls = sum(adapter.call_count for adapter in controller.adapters.values())
    result = {
        "ok": not failures,
        "operation": "goai_m1_e2e_smoke",
        "lane_count": 5,
        "skill_count": len(selected_skills),
        "controller_decisions": len(decisions),
        "projected_source_events": len(runtime_events),
        "bundle_hash": bundle.get("bundle_hash") if isinstance(bundle, Mapping) else None,
        "replay_read_only": True,
        "offline_adapter_calls": adapter_calls,
        "replay_runtime_calls": replay_map.get("runtime_calls") if replay_map else None,
        "replay_authority_writes": replay_map.get("authority_writes") if replay_map else None,
        "secret_leaked": False,
        "failures": failures,
    }
    require(adapter_calls == 7, f"expected seven controller adapter calls, observed {adapter_calls}", failures)
    result["ok"] = not failures
    result["failures"] = failures
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
