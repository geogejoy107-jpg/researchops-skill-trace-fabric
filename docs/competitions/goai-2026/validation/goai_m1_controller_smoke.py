#!/usr/bin/env python3
"""Table-driven offline acceptance for the GOAI M1 five-lane controller."""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
import threading
from pathlib import Path
from typing import Any, Mapping


COMPETITION_DIR = Path(__file__).resolve().parents[1]
ROOT = COMPETITION_DIR.parents[2]
sys.path.insert(0, str(COMPETITION_DIR / "runtime"))

from goai_m1_runtime import (  # noqa: E402
    MultiModelController,
    OfflineAdapter,
    load_control_fabric,
    validate_control_fabric,
)


CASES = (
    ("intake_and_decomposition", "research-lead", "research-intake-plan", "qwenpaw", "openclaw"),
    ("protocol_design", "protocol-planner", "freeze-experiment-protocol", "qwenpaw", "openclaw"),
    ("execution_control", "training-operator", "submit-governed-experiment", "hermes", "openclaw"),
    ("reconciliation", "failure-recovery", "recover-from-checkpoint", "hermes", "qwenpaw"),
    ("evidence_and_retention", "evidence-auditor", "verify-research-evidence", "qwenpaw", "openclaw"),
)
EXPECTED_SKILLS = {
    "research-intake-plan", "freeze-experiment-protocol", "submit-governed-experiment",
    "monitor-and-reconcile-experiment", "recover-from-checkpoint",
    "verify-research-evidence", "curate-research-memory",
}
FIXED_NOW = dt.datetime(2026, 8, 12, 8, 0, 1, tzinfo=dt.timezone.utc)


def require(condition: bool, message: str, failures: list[str]) -> None:
    if not condition:
        failures.append(message)


def public(value: Any) -> Mapping[str, Any]:
    if isinstance(value, Mapping):
        return value
    method = getattr(value, "to_dict", None)
    return method() if callable(method) else {}


def authority_verifier(receipt: Mapping[str, Any], payload: Mapping[str, Any]) -> bool:
    """Fixture stand-in for an authenticated MIS receipt lookup."""
    return (
        str(receipt.get("approval_ref", "")).startswith("approval-goai-")
        and receipt.get("reviewer_type") == "human"
        and receipt.get("requested_by_agent_id") == payload.get("identity_id")
        and receipt.get("executor_agent_id") == payload.get("identity_id")
        and receipt.get("prepared_action_ref") == payload.get("prepared_action_ref")
    )


class AuthorityClaimStore:
    def __init__(self) -> None:
        self.claims: set[str] = set()
        self.lock = threading.Lock()

    def claim(self, claim_key: str, _receipt: Mapping[str, Any], _payload: Mapping[str, Any]) -> bool:
        with self.lock:
            if claim_key in self.claims:
                return False
            self.claims.add(claim_key)
            return True


def make_controller(fabric: Any, *, available: bool = True, claim_store: AuthorityClaimStore | None = None) -> MultiModelController:
    adapters = {
        runtime: OfflineAdapter(runtime, available=available)
        for runtime in ("qwenpaw", "openclaw", "hermes")
    }
    store = claim_store or AuthorityClaimStore()
    return MultiModelController(
        fabric,
        adapters,
        approval_verifier=authority_verifier,
        approval_claimer=store.claim,
        clock=lambda: FIXED_NOW,
    )


class FailingAdapter(OfflineAdapter):
    def execute(self, **_kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("injected adapter failure")


def approval_for(controller: MultiModelController, lane_id: str, *, nonce: str, **kwargs: Any) -> dict[str, Any]:
    prepared_action_ref = f"prepared-action-goai-{nonce}"
    binding = controller.approval_binding(
        lane_id,
        context=kwargs["context"],
        object_refs=kwargs["object_refs"],
        prepared_action_ref=prepared_action_ref,
        requested_tool_scope=kwargs.get("requested_tool_scope"),
        skill_id=kwargs.get("skill_id"),
        preferred_runtime=kwargs.get("preferred_runtime"),
        force_primary_unavailable=kwargs.get("force_primary_unavailable", False),
    )
    identity_id = controller.fabric.lanes[lane_id].identity_id
    return {
        "prepared_action_ref": prepared_action_ref,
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


def execute(controller: MultiModelController, lane_id: str, *, nonce: str, **kwargs: Any) -> Any:
    try:
        return controller.execute(lane_id, **kwargs)
    except Exception as exc:
        if "authority-verified" not in str(exc) or "approval" not in str(exc):
            raise
    approval = approval_for(controller, lane_id, nonce=nonce, **kwargs)
    return controller.execute(lane_id, **{**kwargs, "approval": approval})


def refs(nonce: str) -> dict[str, str]:
    return {
        "workspace_id": "workspace-goai-01", "project_id": "project-goai-001",
        "task_id": "task-goai-000001", "plan_id": "plan-goai-000001",
        "run_id": "run-goai-0000001", "correlation_id": "correlation-goai-01",
        "idempotency_key": f"idempotency-goai-{nonce}",
    }


def main() -> int:
    failures: list[str] = []
    fabric = load_control_fabric(ROOT)
    require(not validate_control_fabric(fabric), f"control fabric invalid: {validate_control_fabric(fabric)}", failures)
    controller = make_controller(fabric)
    receipts: list[Mapping[str, Any]] = []

    for index, (lane_id, identity_id, skill_id, primary, fallback) in enumerate(CASES):
        context = {"bounded_summary": f"Execute bounded {lane_id} fixture.", "redaction_status": "clean"}
        normal = public(execute(
            controller, lane_id, nonce=f"normal-{index:02d}", context=context,
            object_refs=refs(f"normal-{index:02d}"), requested_tool_scope=[], skill_id=skill_id,
        ))
        require(normal.get("status") == "succeeded", f"{lane_id}: primary did not succeed", failures)
        require(normal.get("selected_runtime") == primary, f"{lane_id}: primary route mismatch", failures)
        require(normal.get("identity_id") == identity_id, f"{lane_id}: identity mismatch", failures)
        require(normal.get("tool_scope") == (), f"{lane_id}: explicit empty tool scope was elevated", failures)
        identity = fabric.identities[identity_id]
        skill = fabric.skills[skill_id]
        expected_permissions = tuple(sorted(set(identity.permission_scopes) & set(skill.permission_scope)))
        require(normal.get("permission_scopes") == expected_permissions, f"{lane_id}: permission intersection mismatch", failures)

        fallback_decision = public(execute(
            controller, lane_id, nonce=f"fallback-{index:02d}",
            context={"bounded_summary": f"Fallback bounded {lane_id} fixture.", "redaction_status": "clean"},
            object_refs=refs(f"fallback-{index:02d}"), requested_tool_scope=[], skill_id=skill_id,
            force_primary_unavailable=True,
        ))
        require(fallback_decision.get("selected_runtime") == fallback, f"{lane_id}: fallback mismatch", failures)
        require(fallback_decision.get("tool_scope") == (), f"{lane_id}: fallback expanded scope", failures)
        receipts.append(public(fallback_decision.get("receipt") or {}))

    require(set(fabric.skills) == EXPECTED_SKILLS, "control fabric does not bind exactly seven Skills", failures)

    try:
        execute(
            controller, "execution_control", nonce="scope-reject",
            context={"bounded_summary": "Reject scope expansion.", "redaction_status": "clean"},
            object_refs=refs("scope-reject"), requested_tool_scope=["root.shell.unbounded"],
            skill_id="submit-governed-experiment",
        )
        failures.append("fabricated tool scope expansion was accepted")
    except Exception:
        pass

    boundary_kwargs = {
        "context": {"bounded_summary": "Approval boundary fixture.", "redaction_status": "clean"},
        "object_refs": refs("approval-boundary"), "requested_tool_scope": [],
        "skill_id": "submit-governed-experiment",
    }
    valid = approval_for(controller, "execution_control", nonce="approval-boundary", **boundary_kwargs)
    invalid_approvals = (
        ("self approval", {**valid, "reviewer_id": "training-operator"}),
        ("expired approval", {**valid, "expires_at": "2026-08-12T08:00:01Z"}),
        ("tampered action hash", {**valid, "action_hash": "sha256:" + "c" * 64}),
    )
    for label, approval in invalid_approvals:
        try:
            controller.execute("execution_control", **boundary_kwargs, approval=approval)
            failures.append(f"{label} was accepted")
        except Exception:
            pass

    once_kwargs = {
        "context": {"bounded_summary": "Execute-once fixture.", "redaction_status": "clean"},
        "object_refs": refs("execute-once"), "requested_tool_scope": [],
        "skill_id": "submit-governed-experiment",
    }
    once_approval = approval_for(controller, "execution_control", nonce="execute-once", **once_kwargs)
    first = public(controller.execute("execution_control", **once_kwargs, approval=once_approval))
    require(first.get("status") == "succeeded", "first approved execution failed", failures)
    try:
        controller.execute("execution_control", **once_kwargs, approval=once_approval)
        failures.append("approved prepared action executed more than once")
    except Exception:
        pass

    shared_store = AuthorityClaimStore()
    first_controller = make_controller(fabric, claim_store=shared_store)
    second_controller = make_controller(fabric, claim_store=shared_store)
    cross_kwargs = {
        "context": {"bounded_summary": "Cross-controller execute-once fixture.", "redaction_status": "clean"},
        "object_refs": refs("cross-controller"), "requested_tool_scope": [],
        "skill_id": "submit-governed-experiment",
    }
    cross_approval = approval_for(first_controller, "execution_control", nonce="cross-controller", **cross_kwargs)
    require(public(first_controller.execute("execution_control", **cross_kwargs, approval=cross_approval)).get("status") == "succeeded", "first cross-controller execution failed", failures)
    try:
        second_controller.execute("execution_control", **cross_kwargs, approval=cross_approval)
        failures.append("authority claim was replayed across controller instances")
    except Exception:
        pass

    ambiguous_store = AuthorityClaimStore()
    ambiguous_controller = make_controller(fabric, claim_store=ambiguous_store)
    ambiguous_controller.adapters["hermes"] = FailingAdapter("hermes")
    ambiguous_kwargs = {
        "context": {"bounded_summary": "Ambiguous external-submit failure fixture.", "redaction_status": "clean"},
        "object_refs": refs("ambiguous-submit"), "requested_tool_scope": [],
        "skill_id": "submit-governed-experiment",
    }
    ambiguous_approval = approval_for(ambiguous_controller, "execution_control", nonce="ambiguous-submit", **ambiguous_kwargs)
    ambiguous = public(ambiguous_controller.execute("execution_control", **ambiguous_kwargs, approval=ambiguous_approval))
    require(ambiguous.get("status") == "degraded", "ambiguous adapter failure was not degraded", failures)
    ambiguous_controller.adapters["hermes"] = OfflineAdapter("hermes")
    try:
        ambiguous_controller.execute("execution_control", **ambiguous_kwargs, approval=ambiguous_approval)
        failures.append("ambiguous consumed action was retried after adapter failure")
    except Exception:
        pass

    substitution_kwargs = {
        "context": {"bounded_summary": "Reject runtime substitution.", "redaction_status": "clean"},
        "object_refs": refs("runtime-substitution"), "requested_tool_scope": [],
        "skill_id": "submit-governed-experiment",
    }
    primary_approval = approval_for(controller, "execution_control", nonce="runtime-substitution", **substitution_kwargs)
    try:
        controller.execute("execution_control", **substitution_kwargs, approval=primary_approval, force_primary_unavailable=True)
        failures.append("post-approval primary-to-fallback substitution was accepted")
    except Exception:
        pass

    try:
        controller.execute(
            "execution_control",
            context={"bounded_summary": "Reject Skill tool escalation.", "redaction_status": "clean"},
            object_refs=refs("skill-tool-escalation"), requested_tool_scope=["runtime_submit_adapter"],
            skill_id="monitor-and-reconcile-experiment",
        )
        failures.append("Skill dependency tool scope expansion was accepted")
    except Exception:
        pass

    blocked = public(make_controller(fabric, available=False).execute(
        "intake_and_decomposition",
        context={"bounded_summary": "No runtime fixture.", "redaction_status": "clean"},
        object_refs=refs("no-runtime"), requested_tool_scope=[], skill_id="research-intake-plan",
    ))
    require(blocked.get("status") == "blocked" and blocked.get("reason_code") == "no_compatible_runtime", "runtime outage was not a structured blocked decision", failures)
    require(blocked.get("receipt") is None, "blocked decision emitted a handoff receipt", failures)

    degraded_controller = make_controller(fabric)
    degraded_controller.adapters["qwenpaw"] = FailingAdapter("qwenpaw")
    degraded = public(degraded_controller.execute(
        "intake_and_decomposition",
        context={"bounded_summary": "Adapter failure fixture.", "redaction_status": "clean"},
        object_refs=refs("adapter-failure"), requested_tool_scope=[], skill_id="research-intake-plan",
    ))
    require(degraded.get("status") == "degraded" and degraded.get("reason_code") == "runtime_execution_failed", "adapter exception was not a structured degraded decision", failures)
    require(degraded.get("receipt") is None, "degraded decision emitted a handoff receipt", failures)

    for label, bad_context, bad_refs in (
        ("sensitive context", {"bounded_summary": "contains " + "s" + "k-1234567890abcdef", "redaction_status": "clean"}, refs("sensitive-context")),
        ("sensitive reference", {"bounded_summary": "Reference fixture.", "redaction_status": "clean"}, {**refs("sensitive-ref"), "run_id": "s" + "k-1234567890abcdef"}),
        ("extra object ref", {"bounded_summary": "Reference fixture.", "redaction_status": "clean"}, {**refs("extra-ref"), "extra_id": "extra-goai-0001"}),
    ):
        try:
            controller.execute("intake_and_decomposition", context=bad_context, object_refs=bad_refs, requested_tool_scope=[], skill_id="research-intake-plan")
            failures.append(f"{label} was accepted")
        except Exception:
            pass

    serialized = json.dumps(receipts, ensure_ascii=False, sort_keys=True).lower()
    require("author" + "ization:" + " bearer" not in serialized, "receipt exposed authorization material", failures)
    require(re.search(r"(?<![a-z])s" + r"k-[a-z0-9._-]{12,}", serialized) is None, "receipt exposed secret-shaped token", failures)

    result = {
        "ok": not failures, "operation": "goai_m1_controller_smoke", "lane_count": len(CASES),
        "skill_count": len(fabric.skills), "primary_and_fallback_checked": True,
        "permission_intersection_checked": True, "explicit_empty_scope_preserved": True,
        "approval_payload_bound": True, "authority_execute_once_checked": True,
        "ambiguous_failure_retry_rejected": True, "skill_tool_allowlist_checked": True,
        "structured_outage_checked": True, "secret_leaked": False, "failures": failures,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
