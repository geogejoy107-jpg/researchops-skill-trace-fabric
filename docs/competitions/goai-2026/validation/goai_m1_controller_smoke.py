#!/usr/bin/env python3
"""Table-driven offline acceptance for the GOAI M1 five-lane controller."""

from __future__ import annotations

import datetime as dt
import hashlib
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
    ControlDecisionError,
    MultiModelController,
    OfflineAdapter,
    PostconditionEvidence,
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


def digest(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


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


def benchmark_authority_verifier(receipt: Mapping[str, Any], payload: Mapping[str, Any]) -> bool:
    """Fixture authority that is explicitly synthetic and never claims to be human."""
    return (
        str(receipt.get("approval_ref", "")).startswith("approval-goai-")
        and receipt.get("reviewer_type") == "benchmark_synthetic"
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


def authoritative_postcondition_verifier(action: Mapping[str, Any], output: Mapping[str, Any], payload: Mapping[str, Any]) -> PostconditionEvidence:
    """Fixture stand-in for a deterministic read from an authoritative runtime."""
    observed = output.get("observed_outcome")
    return PostconditionEvidence(
        matched=observed == action.get("expected_outcome"),
        verifier_id="mis-postcondition-verifier-goai-01",
        source_ref=f"runtime-observation-{digest(payload)[7:31]}",
        observation_hash=digest(observed),
    )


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
        postcondition_verifier=authoritative_postcondition_verifier,
        clock=lambda: FIXED_NOW,
    )


class FailingAdapter(OfflineAdapter):
    def execute(self, **_kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("injected adapter failure")


class ObservingAdapter(OfflineAdapter):
    def __init__(self, runtime_id: str, observed_outcome: Mapping[str, Any], *, corrupt_action_hash: bool = False) -> None:
        super().__init__(runtime_id)
        self.observed_outcome = dict(observed_outcome)
        self.corrupt_action_hash = corrupt_action_hash

    def execute(self, **kwargs: Any) -> dict[str, Any]:
        result = super().execute(**kwargs)
        result["observed_outcome"] = dict(self.observed_outcome)
        if self.corrupt_action_hash:
            result["executed_action_hash"] = "sha256:" + "e" * 64
        return result


def approval_for(controller: MultiModelController, lane_id: str, *, nonce: str, reviewer_type: str = "human", **kwargs: Any) -> dict[str, Any]:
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
        prepared_action=kwargs.get("prepared_action"),
    )
    identity_id = controller.fabric.lanes[lane_id].identity_id
    return {
        "prepared_action_ref": prepared_action_ref,
        "approval_ref": f"approval-goai-{nonce}",
        "decision": "approved",
        "action_hash": binding["action_hash"],
        "reviewer_type": reviewer_type,
        "reviewer_id": "human-reviewer-goai-01" if reviewer_type == "human" else "benchmark-synthetic-reviewer-goai-01",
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

    strict_action = {
        "tool_id": "runtime_submit_adapter",
        "arguments": {"trial_ref": "trial-goai-0001", "budget_units": 1},
        "expected_outcome": {"remote_job_state": "queued", "trial_ref": "trial-goai-0001"},
    }
    strict_kwargs = {
        "context": {"bounded_summary": "Execute an exact prepared submission and verify authoritative state.", "redaction_status": "clean"},
        "object_refs": refs("strict-action"), "requested_tool_scope": ["runtime_submit_adapter"],
        "skill_id": "submit-governed-experiment", "prepared_action": strict_action,
    }
    strict_controller = make_controller(fabric)
    strict_adapter = ObservingAdapter("hermes", strict_action["expected_outcome"])
    strict_controller.adapters["hermes"] = strict_adapter
    strict_approval = approval_for(strict_controller, "execution_control", nonce="strict-action", **strict_kwargs)
    strict_binding = strict_controller.approval_binding(
        "execution_control", prepared_action_ref=strict_approval["prepared_action_ref"], **strict_kwargs,
    )
    strict = public(strict_controller.execute("execution_control", **strict_kwargs, approval=strict_approval))
    strict_receipt = public(strict.get("receipt") or {})
    require(strict.get("status") == "succeeded", "exact prepared action with matching postcondition did not succeed", failures)
    require(strict_binding.get("prepared_action_hash") == strict_receipt.get("prepared_action_hash"), "prepared-action digest was not preserved in the receipt", failures)
    require(strict_receipt.get("postcondition_observation_hash") == digest(strict_action["expected_outcome"]), "authoritative observation digest was not preserved", failures)
    require(strict_adapter.call_count == 1, "exact prepared action was not mediated exactly once", failures)
    receipts.append(strict_receipt)

    tamper_kwargs = {
        **strict_kwargs,
        "object_refs": refs("strict-tamper"),
    }
    tamper_approval = approval_for(strict_controller, "execution_control", nonce="strict-tamper", **tamper_kwargs)
    tampered_action = {
        **strict_action,
        "arguments": {**strict_action["arguments"], "budget_units": 2},
    }
    try:
        strict_controller.execute(
            "execution_control", **{**tamper_kwargs, "prepared_action": tampered_action}, approval=tamper_approval,
        )
        failures.append("post-approval prepared-action argument mutation was accepted")
    except Exception:
        pass
    require(strict_adapter.call_count == 1, "post-approval action mutation reached the adapter", failures)

    missing_action_controller = make_controller(fabric)
    try:
        missing_action_controller.execute(
            "execution_control",
            context={"bounded_summary": "Reject an unbound side-effecting tool call.", "redaction_status": "clean"},
            object_refs=refs("missing-action"), requested_tool_scope=["runtime_submit_adapter"],
            skill_id="submit-governed-experiment",
        )
        failures.append("side-effecting tool call without an exact prepared action was accepted")
    except Exception:
        pass
    require(missing_action_controller.adapters["hermes"].call_count == 0, "unbound side effect reached the adapter", failures)

    no_verifier_adapters = {
        runtime: OfflineAdapter(runtime)
        for runtime in ("qwenpaw", "openclaw", "hermes")
    }
    no_verifier_store = AuthorityClaimStore()
    no_verifier_controller = MultiModelController(
        fabric,
        no_verifier_adapters,
        approval_verifier=authority_verifier,
        approval_claimer=no_verifier_store.claim,
        clock=lambda: FIXED_NOW,
    )
    try:
        no_verifier_controller.approval_binding(
            "execution_control", prepared_action_ref="prepared-action-goai-no-verifier", **strict_kwargs,
        )
        failures.append("prepared action without a trusted postcondition verifier was accepted")
    except Exception:
        pass
    require(no_verifier_adapters["hermes"].call_count == 0, "unverified prepared action reached the adapter", failures)

    opaque_store = AuthorityClaimStore()
    opaque_controller = MultiModelController(
        fabric,
        {
            "qwenpaw": OfflineAdapter("qwenpaw"),
            "openclaw": OfflineAdapter("openclaw"),
            "hermes": ObservingAdapter("hermes", strict_action["expected_outcome"]),
        },
        approval_verifier=authority_verifier,
        approval_claimer=opaque_store.claim,
        postcondition_verifier=lambda _action, _output, _payload: True,  # type: ignore[arg-type]
        clock=lambda: FIXED_NOW,
    )
    opaque_kwargs = {**strict_kwargs, "object_refs": refs("opaque-self-report")}
    opaque_approval = approval_for(opaque_controller, "execution_control", nonce="opaque-self-report", **opaque_kwargs)
    opaque = public(opaque_controller.execute("execution_control", **opaque_kwargs, approval=opaque_approval))
    require(opaque.get("status") == "degraded" and opaque.get("reason_code") == "reconciliation_required", "opaque boolean self-report was accepted as postcondition evidence", failures)
    require(public(opaque.get("output") or {}).get("reason_code") == "postcondition_evidence_invalid", "invalid postcondition evidence reason was not preserved", failures)

    mismatch_controller = make_controller(fabric)
    mismatch_adapter = ObservingAdapter(
        "hermes", {"remote_job_state": "queued", "trial_ref": "trial-goai-wrong"},
    )
    mismatch_controller.adapters["hermes"] = mismatch_adapter
    mismatch_kwargs = {**strict_kwargs, "object_refs": refs("postcondition-mismatch")}
    mismatch_approval = approval_for(mismatch_controller, "execution_control", nonce="postcondition-mismatch", **mismatch_kwargs)
    mismatch = public(mismatch_controller.execute("execution_control", **mismatch_kwargs, approval=mismatch_approval))
    require(mismatch.get("status") == "degraded" and mismatch.get("reason_code") == "reconciliation_required", "postcondition mismatch was promoted to success", failures)
    require(public(mismatch.get("output") or {}).get("reason_code") == "postcondition_mismatch", "postcondition mismatch reason was not preserved", failures)
    require(mismatch.get("receipt") is None, "postcondition mismatch emitted a success receipt", failures)
    try:
        mismatch_controller.execute("execution_control", **mismatch_kwargs, approval=mismatch_approval)
        failures.append("postcondition-mismatched consumed action was silently retried")
    except Exception:
        pass
    require(mismatch_adapter.call_count == 1, "postcondition mismatch triggered more than one side effect", failures)

    digest_mismatch_controller = make_controller(fabric)
    digest_mismatch_controller.adapters["hermes"] = ObservingAdapter(
        "hermes", strict_action["expected_outcome"], corrupt_action_hash=True,
    )
    digest_kwargs = {**strict_kwargs, "object_refs": refs("executed-digest-mismatch")}
    digest_approval = approval_for(digest_mismatch_controller, "execution_control", nonce="executed-digest-mismatch", **digest_kwargs)
    digest_mismatch = public(digest_mismatch_controller.execute("execution_control", **digest_kwargs, approval=digest_approval))
    require(digest_mismatch.get("status") == "degraded" and digest_mismatch.get("reason_code") == "reconciliation_required", "adapter action-digest mismatch was promoted to success", failures)
    require(public(digest_mismatch.get("output") or {}).get("reason_code") == "executed_action_hash_mismatch", "adapter action-digest mismatch reason was not preserved", failures)

    invalid_evidence_fields = {
        "verifier_id": PostconditionEvidence(True, 123, "runtime-observation-invalid-verifier", digest({"ok": True})),  # type: ignore[arg-type]
        "source_ref": PostconditionEvidence(True, "mis-postcondition-verifier-goai-01", 123, digest({"ok": True})),  # type: ignore[arg-type]
        "observation_hash": PostconditionEvidence(True, "mis-postcondition-verifier-goai-01", "runtime-observation-invalid-hash", 123),  # type: ignore[arg-type]
    }
    for index, (field, invalid_evidence) in enumerate(invalid_evidence_fields.items()):
        evidence_store = AuthorityClaimStore()
        evidence_adapter = ObservingAdapter("hermes", strict_action["expected_outcome"])
        evidence_controller = MultiModelController(
            fabric,
            {
                "qwenpaw": OfflineAdapter("qwenpaw"),
                "openclaw": OfflineAdapter("openclaw"),
                "hermes": evidence_adapter,
            },
            approval_verifier=authority_verifier,
            approval_claimer=evidence_store.claim,
            postcondition_verifier=lambda _action, _output, _payload, value=invalid_evidence: value,
            clock=lambda: FIXED_NOW,
        )
        evidence_kwargs = {**strict_kwargs, "object_refs": refs(f"invalid-evidence-{index}")}
        evidence_approval = approval_for(
            evidence_controller, "execution_control", nonce=f"invalid-evidence-{index}", **evidence_kwargs,
        )
        try:
            evidence_decision = public(evidence_controller.execute(
                "execution_control", **evidence_kwargs, approval=evidence_approval,
            ))
        except Exception as exc:
            failures.append(f"invalid postcondition {field} escaped as {type(exc).__name__}")
            continue
        require(
            evidence_decision.get("status") == "degraded"
            and evidence_decision.get("reason_code") == "reconciliation_required",
            f"invalid postcondition {field} was not reconciled",
            failures,
        )
        require(evidence_adapter.call_count == 1, f"invalid postcondition {field} changed side-effect count", failures)

    malformed_actions = {
        "lone-surrogate": {
            **strict_action,
            "arguments": {"value": "\ud800"},
        },
    }
    nested: dict[str, Any] = {"leaf": True}
    for _ in range(2_000):
        nested = {"next": nested}
    malformed_actions["excessive-depth"] = {**strict_action, "arguments": nested}
    for label, malformed_action in malformed_actions.items():
        try:
            strict_controller.approval_binding(
                "execution_control",
                prepared_action_ref=f"prepared-action-goai-{label}",
                **{**strict_kwargs, "prepared_action": malformed_action, "object_refs": refs(f"malformed-{label}")},
            )
            failures.append(f"malformed prepared action {label} was accepted")
        except ControlDecisionError:
            pass
        except Exception as exc:
            failures.append(f"malformed prepared action {label} escaped as {type(exc).__name__}")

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

    synthetic_default = approval_for(
        controller, "execution_control", nonce="synthetic-default-reject",
        reviewer_type="benchmark_synthetic", **{**boundary_kwargs, "object_refs": refs("synthetic-default-reject")},
    )
    try:
        controller.execute(
            "execution_control",
            **{**boundary_kwargs, "object_refs": refs("synthetic-default-reject")},
            approval=synthetic_default,
        )
        failures.append("default production controller accepted a synthetic reviewer")
    except Exception as exc:
        require("reviewer type is not allowed" in str(exc), "default synthetic-reviewer rejection did not come from controller policy", failures)

    synthetic_store = AuthorityClaimStore()
    synthetic_controller = MultiModelController(
        fabric,
        {
            runtime: OfflineAdapter(runtime)
            for runtime in ("qwenpaw", "openclaw", "hermes")
        },
        approval_verifier=benchmark_authority_verifier,
        approval_claimer=synthetic_store.claim,
        postcondition_verifier=authoritative_postcondition_verifier,
        allowed_reviewer_types=("benchmark_synthetic",),
        clock=lambda: FIXED_NOW,
    )
    synthetic_kwargs = {
        **boundary_kwargs,
        "object_refs": refs("synthetic-explicit-accept"),
    }
    synthetic_approval = approval_for(
        synthetic_controller, "execution_control", nonce="synthetic-explicit-accept",
        reviewer_type="benchmark_synthetic", **synthetic_kwargs,
    )
    synthetic_decision = public(synthetic_controller.execute(
        "execution_control", **synthetic_kwargs, approval=synthetic_approval,
    ))
    synthetic_receipt = public(synthetic_decision.get("receipt") or {})
    require(synthetic_decision.get("status") == "succeeded", "explicit benchmark-synthetic controller did not accept its configured reviewer type", failures)
    require(synthetic_controller.allowed_reviewer_types == frozenset({"benchmark_synthetic"}), "synthetic reviewer type was not preserved in controller configuration", failures)
    require(synthetic_receipt.get("approval_reviewer_type") == "benchmark_synthetic", "synthetic reviewer type was not preserved in the handoff receipt", failures)
    require("benchmark_synthetic" in json.dumps(synthetic_decision, ensure_ascii=False, sort_keys=True), "serialized controller output did not distinguish synthetic authority", failures)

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

    rebound_store = AuthorityClaimStore()
    rebound_controller = make_controller(fabric, claim_store=rebound_store)
    rebound_first_kwargs = {
        "context": {"bounded_summary": "Stable approval identity first payload.", "redaction_status": "clean"},
        "object_refs": refs("stable-approval-first"), "requested_tool_scope": [],
        "skill_id": "submit-governed-experiment",
    }
    rebound_first = approval_for(
        rebound_controller, "execution_control", nonce="stable-approval-first", **rebound_first_kwargs,
    )
    require(
        public(rebound_controller.execute(
            "execution_control", **rebound_first_kwargs, approval=rebound_first,
        )).get("status") == "succeeded",
        "stable approval identity first execution failed",
        failures,
    )
    rebound_second_kwargs = {
        "context": {"bounded_summary": "Stable approval identity changed payload.", "redaction_status": "clean"},
        "object_refs": refs("stable-approval-second"), "requested_tool_scope": [],
        "skill_id": "submit-governed-experiment",
    }
    rebound_second = approval_for(
        rebound_controller, "execution_control", nonce="stable-approval-second", **rebound_second_kwargs,
    )
    rebound_second["approval_ref"] = rebound_first["approval_ref"]
    try:
        rebound_controller.execute(
            "execution_control", **rebound_second_kwargs, approval=rebound_second,
        )
        failures.append("one approval reference authorized multiple payload identities")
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
    require("arguments" not in serialized and "expected_outcome" not in serialized, "receipt exposed raw prepared-action content", failures)

    result = {
        "ok": not failures, "operation": "goai_m1_controller_smoke", "lane_count": len(CASES),
        "skill_count": len(fabric.skills), "primary_and_fallback_checked": True,
        "permission_intersection_checked": True, "explicit_empty_scope_preserved": True,
        "approval_payload_bound": True, "authority_execute_once_checked": True,
        "prepared_action_digest_bound": True, "authoritative_postcondition_checked": True,
        "semantic_mismatch_reconciliation_checked": True,
        "opaque_model_self_report_rejected": True,
        "malformed_postcondition_evidence_reconciled": True,
        "malformed_prepared_action_failed_closed": True,
        "synthetic_reviewer_default_rejected": True,
        "synthetic_reviewer_explicitly_labeled": True,
        "unverified_prepared_action_failed_closed": True,
        "ambiguous_failure_retry_rejected": True, "skill_tool_allowlist_checked": True,
        "stable_approval_identity_execute_once_checked": True,
        "structured_outage_checked": True, "secret_leaked": False, "failures": failures,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
