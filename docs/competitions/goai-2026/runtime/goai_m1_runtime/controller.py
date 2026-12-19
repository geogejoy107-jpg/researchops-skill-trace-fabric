"""Deterministic five-lane controller with authority-verified approval receipts."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Any, Callable, Mapping, Sequence

from .bindings import ControlFabric, ControlFabricError
from .trace import sensitive_issues


class ControlDecisionError(ControlFabricError):
    pass


REF_KEYS = frozenset({"workspace_id", "project_id", "task_id", "plan_id", "run_id", "correlation_id", "idempotency_key"})
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:#-]{7,159}$")
SHA256_RE = re.compile(r"^sha256:[a-f0-9]{64}$")
REVIEWER_TYPE_RE = re.compile(r"^[a-z][a-z0-9_]{2,31}$")
PREPARED_ACTION_FIELDS = frozenset({"tool_id", "arguments", "expected_outcome"})
MAX_PREPARED_ACTION_BYTES = 32_768
SIDE_EFFECT_COMPATIBILITY = {
    "none": {"none"},
    "read_only": {"read_only"},
    "internal_authority_write": {"internal_authority_write_with_mis_gate"},
    "external_compute": {"external_compute_with_mis_gate"},
}


def _hash(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _utc(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ControlDecisionError("approval time must be RFC3339") from exc
    if parsed.tzinfo is None:
        raise ControlDecisionError("approval time must include a timezone")
    return parsed.astimezone(dt.timezone.utc)


def _bounded_context(value: Mapping[str, Any]) -> dict[str, Any]:
    allowed = {"bounded_summary", "correlation_id", "idempotency_key", "risk_level", "redaction_status", "workspace_id", "task_ref", "plan_ref", "run_ref"}
    unknown = set(value) - allowed
    if unknown:
        raise ControlDecisionError("unbounded context fields: " + ", ".join(sorted(unknown)))
    summary = value.get("bounded_summary")
    if not isinstance(summary, str) or not 1 <= len(summary) <= 800:
        raise ControlDecisionError("bounded_summary must contain between 1 and 800 characters")
    if value.get("redaction_status") != "clean" or sensitive_issues(value):
        raise ControlDecisionError("context failed the semantic redaction gate")
    return {key: value[key] for key in sorted(value)}


def _object_refs(value: Mapping[str, Any]) -> dict[str, str]:
    if set(value) != REF_KEYS:
        raise ControlDecisionError("immutable object references must use the exact closed key set")
    refs = {str(key): str(item) for key, item in sorted(value.items())}
    if any(REF_RE.fullmatch(item) is None for item in refs.values()) or sensitive_issues(refs):
        raise ControlDecisionError("immutable object references are invalid or sensitive")
    return refs


def _prepared_action(value: Mapping[str, Any] | None, tool_scope: Sequence[str]) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, Mapping) or set(value) != PREPARED_ACTION_FIELDS:
        raise ControlDecisionError("prepared action must use the exact closed field set")
    try:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        raw_size = len(raw.encode("utf-8"))
        canonical = json.loads(raw)
    except (TypeError, ValueError, UnicodeError, RecursionError, json.JSONDecodeError) as exc:
        raise ControlDecisionError("prepared action must be canonical JSON") from exc
    if raw_size > MAX_PREPARED_ACTION_BYTES:
        raise ControlDecisionError("prepared action exceeds the 32768-byte bound")
    tool_id = canonical.get("tool_id")
    if not isinstance(tool_id, str) or not tool_id:
        raise ControlDecisionError("prepared action tool_id must be a non-empty string")
    if tuple(tool_scope) != (tool_id,):
        raise ControlDecisionError("one prepared action must bind exactly one routed tool")
    if not isinstance(canonical.get("arguments"), dict):
        raise ControlDecisionError("prepared action arguments must be a JSON object")
    if not isinstance(canonical.get("expected_outcome"), dict) or not canonical["expected_outcome"]:
        raise ControlDecisionError("prepared action expected_outcome must be a non-empty JSON object")
    try:
        contains_sensitive_material = bool(sensitive_issues(canonical))
    except RecursionError as exc:
        raise ControlDecisionError("prepared action nesting exceeds the supported bound") from exc
    if contains_sensitive_material:
        raise ControlDecisionError("prepared action contains a sensitive key or value; use opaque references")
    return canonical


@dataclass(frozen=True, slots=True)
class RouteSelection:
    route_id: str
    selected_runtime: str | None
    fallback: bool
    tool_scope: tuple[str, ...]
    permission_scopes: tuple[str, ...]
    status: str
    reason_code: str | None = None

    def to_dict(self) -> dict[str, Any]: return asdict(self)


@dataclass(frozen=True, slots=True)
class PostconditionEvidence:
    """Evidence returned by a trusted, non-model authoritative-state verifier."""

    matched: bool
    verifier_id: str
    source_ref: str
    observation_hash: str

    def to_dict(self) -> dict[str, Any]: return asdict(self)


@dataclass(frozen=True, slots=True)
class HandoffReceipt:
    receipt_id: str
    lane_id: str
    identity_id: str
    selected_runtime: str
    skill_id: str
    skill_version: str
    skill_hash: str
    context_hash: str
    object_refs: Mapping[str, str]
    tool_scope: tuple[str, ...]
    permission_scopes: tuple[str, ...]
    prepared_action_ref: str | None
    approval_ref: str | None
    action_hash: str | None
    redaction_status: str
    prepared_action_hash: str | None = None
    postcondition_verifier_id: str | None = None
    postcondition_source_ref: str | None = None
    postcondition_observation_hash: str | None = None
    approval_reviewer_type: str | None = None

    def to_dict(self) -> dict[str, Any]: return asdict(self)


@dataclass(frozen=True, slots=True)
class ControllerDecision:
    status: str
    lane_id: str
    identity_id: str
    route_id: str
    selected_runtime: str | None
    fallback: bool
    tool_scope: tuple[str, ...]
    permission_scopes: tuple[str, ...]
    skill_id: str
    context_hash: str
    object_refs: Mapping[str, str]
    output: Mapping[str, Any]
    receipt: HandoffReceipt | None
    reason_code: str | None = None

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["receipt"] = self.receipt.to_dict() if self.receipt else None
        return value


class OfflineAdapter:
    def __init__(self, runtime_id: str, *, available: bool = True, tool_scope: Sequence[str] | None = None) -> None:
        self.runtime_id, self.available = runtime_id, bool(available)
        self.tool_scope = None if tool_scope is None else tuple(dict.fromkeys(tool_scope))
        self.call_count = 0

    def execute(self, *, lane_id: str, skill_id: str, context_hash: str, object_refs: Mapping[str, str], tool_scope: Sequence[str], prepared_action: Mapping[str, Any] | None = None) -> dict[str, Any]:
        if not self.available: raise ControlDecisionError(f"runtime unavailable: {self.runtime_id}")
        self.call_count += 1
        result_input = {"lane_id": lane_id, "skill_id": skill_id, "context_hash": context_hash, "object_refs": object_refs, "tool_scope": list(tool_scope)}
        result = {"adapter": "deterministic_offline", "runtime_id": self.runtime_id, "status": "succeeded", "result_hash": _hash(result_input), "raw_output_omitted": True}
        if prepared_action is not None:
            prepared_action_hash = _hash(prepared_action)
            result["result_hash"] = _hash({**result_input, "prepared_action_hash": prepared_action_hash})
            result["executed_action_hash"] = prepared_action_hash
        return result


class MultiModelController:
    def __init__(
        self,
        fabric: ControlFabric,
        adapters: Mapping[str, OfflineAdapter] | None = None,
        *,
        approval_verifier: Callable[[Mapping[str, Any], Mapping[str, Any]], bool] | None = None,
        approval_claimer: Callable[[str, Mapping[str, Any], Mapping[str, Any]], bool] | None = None,
        postcondition_verifier: Callable[[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]], PostconditionEvidence] | None = None,
        allowed_reviewer_types: Sequence[str] = ("human",),
        clock: Callable[[], dt.datetime] | None = None,
        mis_permission_cap: Sequence[str] | None = None,
        lane_permission_caps: Mapping[str, Sequence[str]] | None = None,
    ) -> None:
        self.fabric = fabric
        runtime_ids = {runtime for route in fabric.routes.values() for runtime in (route.primary_runtime, route.fallback_runtime)}
        self.adapters = dict(adapters or {runtime: OfflineAdapter(runtime) for runtime in runtime_ids})
        self.approval_verifier = approval_verifier
        self.approval_claimer = approval_claimer
        self.postcondition_verifier = postcondition_verifier
        reviewer_types = tuple(dict.fromkeys(allowed_reviewer_types))
        if not reviewer_types or any(not isinstance(item, str) or REVIEWER_TYPE_RE.fullmatch(item) is None for item in reviewer_types):
            raise ControlDecisionError("allowed_reviewer_types must be a non-empty list of lowercase reviewer type IDs")
        self.allowed_reviewer_types = frozenset(reviewer_types)
        self.clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))
        all_permissions = {scope for identity in fabric.identities.values() for scope in identity.permission_scopes}
        self.mis_permission_cap = set(mis_permission_cap) if mis_permission_cap is not None else all_permissions
        self.lane_permission_caps = {key: set(value) for key, value in (lane_permission_caps or {}).items()}

    def route(self, lane_id: str, *, skill_id: str | None = None, requested_tool_scope: Sequence[str] | None = None, preferred_runtime: str | None = None, force_primary_unavailable: bool = False) -> RouteSelection:
        if lane_id not in self.fabric.lanes: raise ControlDecisionError(f"unknown lane: {lane_id}")
        lane, identity = self.fabric.lanes[lane_id], self.fabric.identities[self.fabric.lanes[lane_id].identity_id]
        selected_skill = skill_id or identity.skill_assignments[0]
        if selected_skill not in identity.skill_assignments or selected_skill not in self.fabric.skills: raise ControlDecisionError("skill is not assigned to lane identity")
        skill = self.fabric.skills[selected_skill]
        skill_tools = set(skill.dependent_tools)
        default_tools = tuple(tool for tool in identity.allowed_tools if tool in skill_tools)
        requested = tuple(dict.fromkeys(default_tools if requested_tool_scope is None else requested_tool_scope))
        if not set(requested).issubset(identity.allowed_tools): raise ControlDecisionError("requested tool IDs exceed the identity allowlist")
        if not set(requested).issubset(skill_tools): raise ControlDecisionError("requested tool IDs exceed the Skill dependency allowlist")
        lane_cap = self.lane_permission_caps.get(lane_id, set(identity.permission_scopes))
        permissions = tuple(sorted(set(identity.permission_scopes) & set(skill.permission_scope) & lane_cap & self.mis_permission_cap))
        if skill.permission_scope and not permissions:
            raise ControlDecisionError("effective permission intersection is empty")
        route = self.fabric.routes[lane.model_route]
        compatible = SIDE_EFFECT_COMPATIBILITY.get(skill.side_effect_class, set()) & set(route.allowed_side_effects)
        if not compatible: raise ControlDecisionError("Skill side effect is incompatible with the route policy")
        if preferred_runtime and preferred_runtime not in {route.primary_runtime, route.fallback_runtime}: raise ControlDecisionError("runtime is outside the lane route")
        primary = preferred_runtime or route.primary_runtime
        adapter = self.adapters.get(primary)
        primary_available = bool(adapter and adapter.available and not force_primary_unavailable)
        selected, fallback = (primary, False) if primary_available else (route.fallback_runtime, True)
        selected_adapter = self.adapters.get(selected)
        if not selected_adapter or not selected_adapter.available:
            return RouteSelection(route.route_id, None, True, (), permissions, "blocked", "no_compatible_runtime")
        narrowed = requested if selected_adapter.tool_scope is None else tuple(item for item in requested if item in selected_adapter.tool_scope)
        return RouteSelection(route.route_id, selected, fallback, narrowed, permissions, "ready")

    def _action_payload(self, *, prepared_action_ref: str, prepared_action_hash: str | None, lane_id: str, identity_id: str, selection: RouteSelection, skill_id: str, skill_hash: str, context_hash: str, refs: Mapping[str, str]) -> dict[str, Any]:
        payload = {"prepared_action_ref": prepared_action_ref, "lane_id": lane_id, "identity_id": identity_id, "runtime_id": selection.selected_runtime, "skill_id": skill_id, "skill_hash": skill_hash, "tool_scope": list(selection.tool_scope), "permission_scopes": list(selection.permission_scopes), "context_hash": context_hash, "object_refs": refs}
        if prepared_action_hash is not None:
            payload["prepared_action_hash"] = prepared_action_hash
        return payload

    def approval_binding(self, lane_id: str, *, context: Mapping[str, Any], object_refs: Mapping[str, Any], prepared_action_ref: str, requested_tool_scope: Sequence[str] | None = None, skill_id: str | None = None, preferred_runtime: str | None = None, force_primary_unavailable: bool = False, prepared_action: Mapping[str, Any] | None = None) -> dict[str, Any]:
        safe_context, refs = _bounded_context(context), _object_refs(object_refs)
        lane, identity = self.fabric.lanes[lane_id], self.fabric.identities[self.fabric.lanes[lane_id].identity_id]
        selected_skill = skill_id or identity.skill_assignments[0]
        skill = self.fabric.skills[selected_skill]
        selection = self.route(lane_id, skill_id=selected_skill, requested_tool_scope=requested_tool_scope, preferred_runtime=preferred_runtime, force_primary_unavailable=force_primary_unavailable)
        if selection.status != "ready": raise ControlDecisionError("cannot prepare approval without a compatible runtime")
        if REF_RE.fullmatch(prepared_action_ref) is None or sensitive_issues(prepared_action_ref): raise ControlDecisionError("prepared action reference is invalid")
        canonical_action = _prepared_action(prepared_action, selection.tool_scope)
        if canonical_action is not None and skill.approval_policy == "not_required":
            raise ControlDecisionError("prepared actions are supported only for approval-gated skills")
        if skill.side_effect_class in {"internal_authority_write", "external_compute"} and selection.tool_scope and canonical_action is None:
            raise ControlDecisionError("an exact prepared action is required for a side-effecting tool scope")
        if canonical_action is not None and self.postcondition_verifier is None:
            raise ControlDecisionError("a trusted postcondition verifier is required for a prepared action")
        prepared_action_hash = _hash(canonical_action) if canonical_action is not None else None
        context_hash = _hash({"context": safe_context, "object_refs": refs, "skill_id": selected_skill, "skill_hash": skill.content_hash})
        payload = self._action_payload(prepared_action_ref=prepared_action_ref, prepared_action_hash=prepared_action_hash, lane_id=lane_id, identity_id=lane.identity_id, selection=selection, skill_id=selected_skill, skill_hash=skill.content_hash, context_hash=context_hash, refs=refs)
        return {**payload, "action_hash": _hash(payload)}

    def execute(self, lane_id: str, *, context: Mapping[str, Any], object_refs: Mapping[str, Any], requested_tool_scope: Sequence[str] | None = None, skill_id: str | None = None, preferred_runtime: str | None = None, approval: Mapping[str, Any] | None = None, force_primary_unavailable: bool = False, prepared_action: Mapping[str, Any] | None = None) -> ControllerDecision:
        safe_context, refs = _bounded_context(context), _object_refs(object_refs)
        lane, identity = self.fabric.lanes[lane_id], self.fabric.identities[self.fabric.lanes[lane_id].identity_id]
        selected_skill = skill_id or identity.skill_assignments[0]
        skill = self.fabric.skills[selected_skill]
        selection = self.route(lane_id, skill_id=selected_skill, requested_tool_scope=requested_tool_scope, preferred_runtime=preferred_runtime, force_primary_unavailable=force_primary_unavailable)
        context_hash = _hash({"context": safe_context, "object_refs": refs, "skill_id": selected_skill, "skill_hash": skill.content_hash})
        if selection.status != "ready":
            return ControllerDecision("blocked", lane_id, lane.identity_id, selection.route_id, None, True, (), selection.permission_scopes, selected_skill, context_hash, refs, {"status": "blocked", "reason_code": selection.reason_code}, None, selection.reason_code)
        canonical_action = _prepared_action(prepared_action, selection.tool_scope)
        if canonical_action is not None and skill.approval_policy == "not_required":
            raise ControlDecisionError("prepared actions are supported only for approval-gated skills")
        if skill.side_effect_class in {"internal_authority_write", "external_compute"} and selection.tool_scope and canonical_action is None:
            raise ControlDecisionError("an exact prepared action is required for a side-effecting tool scope")
        if canonical_action is not None and self.postcondition_verifier is None:
            raise ControlDecisionError("a trusted postcondition verifier is required for a prepared action")
        prepared_action_hash = _hash(canonical_action) if canonical_action is not None else None
        prepared_action_ref = approval_ref = action_hash = approval_reviewer_type = None
        claim_key = None
        payload: dict[str, Any] | None = None
        if skill.approval_policy != "not_required":
            if approval is None or self.approval_verifier is None or self.approval_claimer is None: raise ControlDecisionError("authority-verified and atomically claimed approval is required for this skill")
            required = {"prepared_action_ref", "approval_ref", "decision", "action_hash", "reviewer_type", "reviewer_id", "requested_by_agent_id", "executor_agent_id", "decided_at", "expires_at"}
            if set(approval) != required or approval.get("decision") != "approved": raise ControlDecisionError("invalid closed approval receipt")
            if sensitive_issues(approval) or any(
                REF_RE.fullmatch(str(approval.get(key) or "")) is None
                for key in ("prepared_action_ref", "approval_ref", "reviewer_id", "requested_by_agent_id", "executor_agent_id")
            ):
                raise ControlDecisionError("approval receipt contains invalid or sensitive references")
            reviewer_type = approval.get("reviewer_type")
            if not isinstance(reviewer_type, str) or reviewer_type not in self.allowed_reviewer_types:
                raise ControlDecisionError("approval reviewer type is not allowed by controller policy")
            if approval.get("requested_by_agent_id") != lane.identity_id or approval.get("executor_agent_id") != lane.identity_id:
                raise ControlDecisionError("approval requester and executor must match the prepared lane identity")
            if approval.get("reviewer_id") == approval.get("requested_by_agent_id"):
                raise ControlDecisionError("self approval is forbidden")
            prepared_action_ref = str(approval["prepared_action_ref"])
            payload = self._action_payload(prepared_action_ref=prepared_action_ref, prepared_action_hash=prepared_action_hash, lane_id=lane_id, identity_id=lane.identity_id, selection=selection, skill_id=selected_skill, skill_hash=skill.content_hash, context_hash=context_hash, refs=refs)
            action_hash = _hash(payload)
            if approval.get("action_hash") != action_hash: raise ControlDecisionError("approval action hash does not match the execution payload")
            now_value = self.clock()
            if now_value.tzinfo is None: raise ControlDecisionError("trusted clock must be timezone-aware")
            now = now_value.astimezone(dt.timezone.utc)
            if not _utc(str(approval["decided_at"])) <= now < _utc(str(approval["expires_at"])): raise ControlDecisionError("approval is outside its trusted execution window")
            if not self.approval_verifier(approval, payload): raise ControlDecisionError("MIS approval receipt verification failed")
            approval_ref = str(approval["approval_ref"])
            approval_reviewer_type = reviewer_type
            # Approval receipt identity, rather than mutable execution fields,
            # is the stable authority consume-once key.
            claim_key = _hash({"approval_ref": approval_ref})
            if not self.approval_claimer(claim_key, approval, payload):
                raise ControlDecisionError("authority rejected duplicate or conflicting prepared-action consumption")
        if canonical_action is not None and payload is None:
            raise ControlDecisionError("prepared action lost its approval payload")
        try:
            adapter_kwargs = {"lane_id": lane_id, "skill_id": selected_skill, "context_hash": context_hash, "object_refs": refs, "tool_scope": selection.tool_scope}
            if canonical_action is not None:
                adapter_kwargs["prepared_action"] = json.loads(json.dumps(canonical_action, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False))
            output = self.adapters[str(selection.selected_runtime)].execute(**adapter_kwargs)
        except Exception:
            return ControllerDecision("degraded", lane_id, lane.identity_id, selection.route_id, selection.selected_runtime, selection.fallback, selection.tool_scope, selection.permission_scopes, selected_skill, context_hash, refs, {"status": "degraded", "reason_code": "runtime_execution_failed"}, None, "runtime_execution_failed")
        postcondition = None
        if canonical_action is not None:
            if not isinstance(output, Mapping) or output.get("executed_action_hash") != prepared_action_hash:
                return ControllerDecision("degraded", lane_id, lane.identity_id, selection.route_id, selection.selected_runtime, selection.fallback, selection.tool_scope, selection.permission_scopes, selected_skill, context_hash, refs, {"status": "unknown", "reason_code": "executed_action_hash_mismatch", "prepared_action_hash": prepared_action_hash}, None, "reconciliation_required")
            try:
                postcondition = self.postcondition_verifier(canonical_action, output, payload)  # type: ignore[misc]
            except Exception:
                postcondition = None
            if (
                not isinstance(postcondition, PostconditionEvidence)
                or not isinstance(postcondition.matched, bool)
                or not isinstance(postcondition.verifier_id, str)
                or not isinstance(postcondition.source_ref, str)
                or not isinstance(postcondition.observation_hash, str)
                or REF_RE.fullmatch(postcondition.verifier_id) is None
                or REF_RE.fullmatch(postcondition.source_ref) is None
                or SHA256_RE.fullmatch(postcondition.observation_hash) is None
                or bool(sensitive_issues(postcondition.to_dict()))
            ):
                return ControllerDecision("degraded", lane_id, lane.identity_id, selection.route_id, selection.selected_runtime, selection.fallback, selection.tool_scope, selection.permission_scopes, selected_skill, context_hash, refs, {"status": "unknown", "reason_code": "postcondition_evidence_invalid", "prepared_action_hash": prepared_action_hash}, None, "reconciliation_required")
            if not postcondition.matched:
                return ControllerDecision("degraded", lane_id, lane.identity_id, selection.route_id, selection.selected_runtime, selection.fallback, selection.tool_scope, selection.permission_scopes, selected_skill, context_hash, refs, {"status": "unknown", "reason_code": "postcondition_mismatch", "prepared_action_hash": prepared_action_hash, "postcondition": postcondition.to_dict()}, None, "reconciliation_required")
        receipt_input = {"lane": lane_id, "runtime": selection.selected_runtime, "skill": selected_skill, "context_hash": context_hash, "refs": refs, "scope": selection.tool_scope, "approval": approval_ref, "action_hash": action_hash}
        if prepared_action_hash is not None:
            receipt_input.update({"prepared_action_hash": prepared_action_hash, "postcondition": postcondition.to_dict() if postcondition else None})
        if approval_reviewer_type not in {None, "human"}:
            receipt_input["approval_reviewer_type"] = approval_reviewer_type
        receipt_id = "handoff_" + _hash(receipt_input)[7:31]
        receipt = HandoffReceipt(
            receipt_id=receipt_id,
            lane_id=lane_id,
            identity_id=lane.identity_id,
            selected_runtime=str(selection.selected_runtime),
            skill_id=selected_skill,
            skill_version=skill.version,
            skill_hash=skill.content_hash,
            context_hash=context_hash,
            object_refs=refs,
            tool_scope=selection.tool_scope,
            permission_scopes=selection.permission_scopes,
            prepared_action_ref=prepared_action_ref,
            approval_ref=approval_ref,
            action_hash=action_hash,
            redaction_status="clean",
            prepared_action_hash=prepared_action_hash,
            postcondition_verifier_id=postcondition.verifier_id if postcondition else None,
            postcondition_source_ref=postcondition.source_ref if postcondition else None,
            postcondition_observation_hash=postcondition.observation_hash if postcondition else None,
            approval_reviewer_type=approval_reviewer_type,
        )
        return ControllerDecision("succeeded", lane_id, lane.identity_id, selection.route_id, selection.selected_runtime, selection.fallback, selection.tool_scope, selection.permission_scopes, selected_skill, context_hash, refs, output, receipt)

    run_lane = execute
