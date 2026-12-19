"""Bounded RuntimeEvent projection and deterministic TraceBundle validation."""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any


SHA256_RE = re.compile(r"^(?:sha256:)?([a-f0-9]{64})$")
REFERENCE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:#-]{7,159}$")
SENSITIVE_KEY = re.compile(r"(?i)(raw.?prompt|raw.?response|transcript|hidden.?reasoning|token.?stream|private.?key|credential|authorization|password|api.?key|url|uri|path|body)")
SENSITIVE_VALUE = re.compile(
    r"(?i)(authorization\s*[:=]|bearer\s+[a-z0-9._~+/=-]{8,}|"
    + r"(?<![a-z0-9])" + "s" + r"k-[a-z0-9._-]{8,}|(?<![a-z0-9])agt" + r"(?:ok|sess)_[a-z0-9._-]{8,}|"
    + "nt" + r"n_[a-z0-9._-]{8,}|github_pat_[a-z0-9_]{8,}|xox[a-z]-[a-z0-9-]{8,}|"
    + r"(?:https?|ssh)://|-----BEGIN .*PRIVATE KEY-----|"
    + r"(?:^|[\s=:""'(])/(?:[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*)|"
    + r"\\\\[A-Za-z0-9._-]+\\[A-Za-z0-9.$_-]+|[A-Za-z]:\\)"
)
STATUS_MAP = {
    "completed": "succeeded", "succeeded": "succeeded", "success": "succeeded",
    "pending": "pending", "prepared": "prepared", "waiting_approval": "pending",
    "running": "running", "failed": "failed", "error": "failed", "blocked": "blocked",
    "degraded": "degraded", "unknown": "unknown", "cancelled": "cancelled",
    "canceled": "cancelled", "unavailable": "degraded",
}
TRACE_SCHEMA_VERSION = 2
APPROVAL_REVIEWER_TYPES = frozenset({"human", "benchmark_synthetic"})
APPROVAL_TRIPLE_FIELDS = ("prepared_action_ref", "approval_ref", "action_hash")
EXECUTION_EVIDENCE_FIELDS = (
    "prepared_action_hash",
    "approval_reviewer_type",
    "postcondition_verifier_id",
    "postcondition_source_ref",
    "postcondition_observation_hash",
)
EVENT_FIELDS = frozenset({"schema_version", "namespace_owner", "source_contract", "upstream_event_contract", "sequence", "event_id", "event_type", "occurred_at", "source_system", "source_object_type", "source_object_id", "workspace_id", "project_id", "task_id", "plan_id", "run_id", "parent_event_id", "correlation_id", "idempotency_key", "summary", "status", "risk_level", "prepared_action_ref", "approval_ref", "action_hash", "prepared_action_hash", "approval_reviewer_type", "postcondition_verifier_id", "postcondition_source_ref", "postcondition_observation_hash", "external_refs", "artifact_refs", "redaction", "payload_hash"})
BUNDLE_FIELDS = frozenset({"schema_version", "trace_id", "workspace_id", "project_id", "root_task_id", "root_plan_id", "root_run_id", "protocol_hash", "agentteams_refs", "ordered_events", "object_links", "approval_receipts", "artifact_manifest", "evaluations", "claim_gate", "memory_candidates", "redaction_report", "source_manifest", "bundle_hash", "generated_at", "replay_state", "canonical"})
RECORD_FIELDS = {
    "external reference": frozenset({"system", "type", "id", "content_hash"}),
    "artifact reference": frozenset({"artifact_id", "kind", "content_hash"}),
    "event redaction": frozenset({"applied", "policy", "violation_codes", "safe_to_persist"}),
    "AgentTeams refs": frozenset({"version", "team_id", "conversation_refs"}),
    "conversation reference": frozenset({"conversation_id", "lane_id", "controller_agent_id", "model_route_id", "context_hash"}),
    "object link": frozenset({"source_system", "source_type", "source_id", "relation", "target_system", "target_type", "target_id", "link_hash"}),
    "approval receipt": frozenset({"approval_id", "prepared_action_id", "action_hash", "decision", "reviewer_type", "reviewer_id", "requested_by_agent_id", "executor_agent_id", "decided_at", "expires_at"}),
    "artifact manifest item": frozenset({"artifact_id", "artifact_type", "content_hash", "metadata_hash", "size_bytes"}),
    "evaluation": frozenset({"evaluation_id", "evaluator_id", "verdict", "summary", "evidence_refs", "content_hash"}),
    "claim gate": frozenset({"status", "permitted_claim_levels", "blocking_reason_codes", "evaluator_id", "evaluated_at", "content_hash"}),
    "memory candidate": frozenset({"memory_candidate_id", "summary", "source_refs", "content_hash", "invalidation_rule_code", "review_status", "canonical"}),
    "redaction report": frozenset({"applied", "policy", "scan_status", "finding_codes", "report_hash"}),
    "source manifest item": frozenset({"system", "object_type", "object_id", "content_hash"}),
}


class TraceValidationError(ValueError):
    pass


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def content_hash(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value)).hexdigest()


def _sha(value: Any) -> str:
    match = SHA256_RE.fullmatch(str(value or ""))
    if not match:
        raise TraceValidationError("hash must be a strict lowercase SHA-256 digest")
    return "sha256:" + match.group(1)


def _time(value: Any) -> dt.datetime | None:
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(dt.timezone.utc)


def sensitive_issues(value: Any, path: str = "$") -> list[str]:
    issues: list[str] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            if SENSITIVE_KEY.search(str(key)) and key not in {"payload_hash", "content_hash", "metadata_hash", "context_hash", "action_hash", "report_hash", "link_hash"}:
                issues.append(f"{path}: forbidden sensitive key {key!r}")
            issues.extend(sensitive_issues(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            issues.extend(sensitive_issues(child, f"{path}[{index}]"))
    elif isinstance(value, str) and SENSITIVE_VALUE.search(value):
        issues.append(f"{path}: forbidden sensitive value")
    return issues


def _closed_record(value: Any, fields: frozenset[str], label: str) -> list[str]:
    if not isinstance(value, Mapping):
        return [f"{label} must be an object"]
    unknown = sorted(set(value) - fields)
    missing = sorted(fields - set(value))
    issues: list[str] = []
    if unknown:
        issues.append(f"{label} contains unknown fields: {', '.join(unknown)}")
    if missing:
        issues.append(f"{label} is missing fields: {', '.join(missing)}")
    return issues


def project_runtime_event(row: Mapping[str, Any], *, sequence: int = 0, root: Mapping[str, Any] | None = None) -> dict[str, Any]:
    required = ("runtime_event_id", "event_type", "source_system", "source_object_type", "source_object_id", "workspace_id", "project_id", "task_id", "plan_id", "run_id", "correlation_id", "idempotency_key", "created_at", "risk_level")
    missing = [key for key in required if not row.get(key)]
    if missing:
        raise TraceValidationError("runtime source is missing: " + ", ".join(missing))
    if root:
        pairs = (("workspace_id", "workspace_id"), ("project_id", "project_id"), ("task_id", "root_task_id"), ("plan_id", "root_plan_id"), ("run_id", "root_run_id"))
        for event_key, root_key in pairs:
            if str(row[event_key]) != str(root[root_key]):
                raise TraceValidationError(f"runtime source {event_key} does not match trace root")
    summary = str(row.get("output_summary") or row.get("input_summary") or "Bounded runtime state observed.")
    if not summary or len(summary) > 800:
        raise TraceValidationError("event summary is empty or exceeds 800 characters")
    event = {
        "schema_version": TRACE_SCHEMA_VERSION,
        "namespace_owner": "agentops_mis",
        "source_contract": "normalized_projection",
        "upstream_event_contract": False,
        "sequence": sequence,
        "event_id": str(row["runtime_event_id"]),
        "event_type": str(row["event_type"]),
        "occurred_at": str(row["created_at"]),
        "source_system": str(row["source_system"]),
        "source_object_type": str(row["source_object_type"]),
        "source_object_id": str(row["source_object_id"]),
        "workspace_id": str(row["workspace_id"]),
        "project_id": str(row["project_id"]),
        "task_id": str(row["task_id"]),
        "plan_id": str(row["plan_id"]),
        "run_id": str(row["run_id"]),
        "parent_event_id": row.get("parent_event_id"),
        "correlation_id": str(row["correlation_id"]),
        "idempotency_key": str(row["idempotency_key"]),
        "summary": summary,
        "status": STATUS_MAP.get(str(row.get("status") or "").lower(), "unknown"),
        "risk_level": str(row["risk_level"]),
        "prepared_action_ref": row.get("prepared_action_ref"),
        "approval_ref": row.get("approval_ref"),
        "action_hash": _sha(row["action_hash"]) if row.get("action_hash") else None,
        "prepared_action_hash": _sha(row["prepared_action_hash"]) if row.get("prepared_action_hash") else None,
        "approval_reviewer_type": row.get("approval_reviewer_type"),
        "postcondition_verifier_id": row.get("postcondition_verifier_id"),
        "postcondition_source_ref": row.get("postcondition_source_ref"),
        "postcondition_observation_hash": _sha(row["postcondition_observation_hash"]) if row.get("postcondition_observation_hash") else None,
        "external_refs": copy.deepcopy(list(row.get("external_refs") or [])),
        "artifact_refs": copy.deepcopy(list(row.get("artifact_refs") or [])),
        "redaction": {"applied": True, "policy": "bounded-projection-v1", "violation_codes": [], "safe_to_persist": True},
        "payload_hash": _sha(row.get("raw_payload_hash") or content_hash({"id": row["runtime_event_id"], "status": row.get("status")})),
    }
    issues = validate_runtime_event(event)
    if issues:
        raise TraceValidationError("; ".join(issues))
    return event


def project_runtime_events(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    root = snapshot
    rows = sorted(
        list(snapshot.get("runtime_events") or []),
        key=lambda row: (str(row.get("created_at") or ""), str(row.get("source_object_type") or ""), str(row.get("source_object_id") or ""), str(row.get("runtime_event_id") or "")),
    )
    events = [project_runtime_event(row, sequence=index, root=root) for index, row in enumerate(rows)]
    ids = [event["event_id"] for event in events]
    keys = [event["idempotency_key"] for event in events]
    if len(ids) != len(set(ids)) or len(keys) != len(set(keys)):
        raise TraceValidationError("runtime event identity or idempotency conflict")
    return events


def validate_runtime_event(event: Mapping[str, Any]) -> list[str]:
    issues = sensitive_issues(event)
    issues.extend(_closed_record(event, EVENT_FIELDS, "runtime event"))
    if event.get("schema_version") != TRACE_SCHEMA_VERSION:
        issues.append(
            "runtime event schema_version is unsupported; v1 action evidence cannot be "
            "implicitly upgraded, so re-project the source snapshot as v2"
        )
    required = set(EVENT_FIELDS)
    missing = sorted(required - set(event))
    if missing:
        issues.append("missing event fields: " + ", ".join(missing))
    triple = [event.get(field) for field in APPROVAL_TRIPLE_FIELDS]
    if any(value is not None for value in triple) and not all(value is not None for value in triple):
        issues.append("approval triple must be all-null or all-non-null")
    if event.get("risk_level") in {"high", "critical"} and not all(value is not None for value in triple):
        issues.append("high-risk event requires PreparedAction, Approval, and action hash")
    prepared_hash = event.get("prepared_action_hash")
    reviewer_type = event.get("approval_reviewer_type")
    postcondition = [
        event.get("postcondition_verifier_id"),
        event.get("postcondition_source_ref"),
        event.get("postcondition_observation_hash"),
    ]
    if any(value is not None for value in postcondition) and not all(value is not None for value in postcondition):
        issues.append("postcondition evidence must be all-null or all-non-null")
    if (prepared_hash is not None or reviewer_type is not None or any(value is not None for value in postcondition)) and not all(value is not None for value in triple):
        issues.append("execution evidence requires a complete approval triple")
    if all(value is not None for value in triple) and (prepared_hash is None or reviewer_type is None):
        issues.append("approval triple requires prepared-action hash and reviewer type")
    succeeded_with_authority = event.get("status") == "succeeded" and (
        event.get("risk_level") == "critical" or all(value is not None for value in triple)
    )
    if succeeded_with_authority and any(
        event.get(field) is None for field in EXECUTION_EVIDENCE_FIELDS
    ):
        issues.append(
            "succeeded governed action requires prepared-action, reviewer, and postcondition evidence"
        )
    if event.get("risk_level") not in {"low", "medium", "high", "critical"}:
        issues.append("risk level must use the closed lowercase enum")
    if reviewer_type is not None and reviewer_type not in APPROVAL_REVIEWER_TYPES:
        issues.append("approval reviewer type must be human or benchmark_synthetic")
    for field in (
        "event_id", "source_object_id", "workspace_id", "project_id", "task_id", "plan_id",
        "run_id", "parent_event_id", "correlation_id", "prepared_action_ref", "approval_ref",
        "postcondition_verifier_id", "postcondition_source_ref",
    ):
        value = event.get(field)
        if value is not None and REFERENCE_RE.fullmatch(str(value)) is None:
            issues.append(f"{field} is not a valid bounded reference")
    for field in ("action_hash", "prepared_action_hash", "postcondition_observation_hash", "payload_hash"):
        value = event.get(field)
        if value is not None and SHA256_RE.fullmatch(str(value)) is None:
            issues.append(f"{field} is not a strict lowercase SHA-256 digest")
    if _time(event.get("occurred_at")) is None:
        issues.append("event occurrence time must be timezone-aware ISO-8601")
    if event.get("parent_event_id") == event.get("event_id"):
        issues.append("event cannot be its own parent")
    redaction = event.get("redaction")
    issues.extend(_closed_record(redaction, RECORD_FIELDS["event redaction"], "event redaction"))
    for row in event.get("external_refs") or []:
        issues.extend(_closed_record(row, RECORD_FIELDS["external reference"], "external reference"))
    for row in event.get("artifact_refs") or []:
        issues.extend(_closed_record(row, RECORD_FIELDS["artifact reference"], "artifact reference"))
    if not isinstance(redaction, Mapping) or redaction.get("applied") is not True or redaction.get("safe_to_persist") is not True:
        issues.append("event redaction must be explicitly applied and safe to persist")
    return issues


def _sort_records(records: Any, fields: Sequence[str]) -> Any:
    if not isinstance(records, list):
        return records
    return sorted(records, key=lambda row: canonical_json([row.get(field) for field in fields]))


def normalized_trace_projection(bundle: Mapping[str, Any]) -> dict[str, Any]:
    value = copy.deepcopy(dict(bundle))
    value.pop("bundle_hash", None)
    value.pop("generated_at", None)
    for event in value.get("ordered_events") or []:
        event["external_refs"] = _sort_records(event.get("external_refs"), ("system", "type", "id", "content_hash"))
        event["artifact_refs"] = _sort_records(event.get("artifact_refs"), ("artifact_id", "kind", "content_hash"))
    value["ordered_events"] = _sort_records(value.get("ordered_events"), ("sequence", "occurred_at", "event_id"))
    agentteams = value.get("agentteams_refs")
    if isinstance(agentteams, dict):
        agentteams["conversation_refs"] = _sort_records(agentteams.get("conversation_refs"), ("conversation_id", "lane_id", "controller_agent_id", "model_route_id", "context_hash"))
    specs = {
        "object_links": ("source_system", "source_type", "source_id", "relation", "target_system", "target_type", "target_id", "link_hash"),
        "approval_receipts": ("approval_id", "prepared_action_id", "action_hash"),
        "artifact_manifest": ("artifact_id", "content_hash", "metadata_hash"),
        "evaluations": ("evaluation_id", "content_hash"),
        "memory_candidates": ("memory_candidate_id", "content_hash"),
        "source_manifest": ("system", "object_type", "object_id", "content_hash"),
    }
    for field, keys in specs.items():
        value[field] = _sort_records(value.get(field), keys)
    for item in value.get("evaluations") or []:
        item["evidence_refs"] = sorted(item.get("evidence_refs") or [])
    for item in value.get("memory_candidates") or []:
        item["source_refs"] = sorted(item.get("source_refs") or [])
    for field in ("permitted_claim_levels", "blocking_reason_codes"):
        if isinstance(value.get("claim_gate"), dict):
            value["claim_gate"][field] = sorted(value["claim_gate"].get(field) or [])
    if isinstance(value.get("redaction_report"), dict):
        value["redaction_report"]["finding_codes"] = sorted(value["redaction_report"].get("finding_codes") or [])
    return value


def build_trace_bundle(snapshot: Mapping[str, Any], *, generated_at: str | None = None) -> dict[str, Any]:
    events = project_runtime_events(snapshot)
    bundle = {
        "schema_version": TRACE_SCHEMA_VERSION,
        "trace_id": snapshot["trace_id"], "workspace_id": snapshot["workspace_id"], "project_id": snapshot["project_id"],
        "root_task_id": snapshot["root_task_id"], "root_plan_id": snapshot["root_plan_id"], "root_run_id": snapshot["root_run_id"],
        "protocol_hash": snapshot.get("protocol_hash"), "agentteams_refs": copy.deepcopy(snapshot["agentteams_refs"]),
        "ordered_events": events, "object_links": copy.deepcopy(list(snapshot.get("object_links") or [])),
        "approval_receipts": copy.deepcopy(list(snapshot.get("approval_receipts") or [])),
        "artifact_manifest": copy.deepcopy(list(snapshot.get("artifact_manifest") or [])),
        "evaluations": copy.deepcopy(list(snapshot.get("evaluations") or [])), "claim_gate": copy.deepcopy(snapshot["claim_gate"]),
        "memory_candidates": copy.deepcopy(list(snapshot.get("memory_candidates") or [])), "redaction_report": copy.deepcopy(snapshot["redaction_report"]),
        "source_manifest": copy.deepcopy(list(snapshot["source_manifest"])),
        "generated_at": generated_at or dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "replay_state": snapshot.get("replay_state", "partial"), "canonical": False,
    }
    bundle["bundle_hash"] = content_hash(normalized_trace_projection(bundle))
    issues = validate_trace_bundle(bundle)
    if issues:
        raise TraceValidationError("; ".join(issues))
    return bundle


def validate_trace_bundle(bundle: Mapping[str, Any]) -> list[str]:
    issues = sensitive_issues(bundle)
    if bundle.get("schema_version") != TRACE_SCHEMA_VERSION:
        issues.append(
            "TraceBundle schema_version is unsupported; v1 bundles are immutable legacy "
            "evidence and must be re-projected from source records as v2"
        )
    unknown_bundle_fields = sorted(set(bundle) - BUNDLE_FIELDS)
    required_bundle_fields = BUNDLE_FIELDS - {"protocol_hash"}
    missing_bundle_fields = sorted(required_bundle_fields - set(bundle))
    if unknown_bundle_fields:
        issues.append("TraceBundle contains unknown fields: " + ", ".join(unknown_bundle_fields))
    if missing_bundle_fields:
        issues.append("TraceBundle is missing fields: " + ", ".join(missing_bundle_fields))
    agentteams = bundle.get("agentteams_refs") or {}
    issues.extend(_closed_record(agentteams, RECORD_FIELDS["AgentTeams refs"], "AgentTeams refs"))
    record_lists = (
        ("conversation reference", agentteams.get("conversation_refs") or []),
        ("object link", bundle.get("object_links") or []),
        ("approval receipt", bundle.get("approval_receipts") or []),
        ("artifact manifest item", bundle.get("artifact_manifest") or []),
        ("evaluation", bundle.get("evaluations") or []),
        ("memory candidate", bundle.get("memory_candidates") or []),
        ("source manifest item", bundle.get("source_manifest") or []),
    )
    for label, rows in record_lists:
        for row in rows:
            issues.extend(_closed_record(row, RECORD_FIELDS[label], label))
    issues.extend(_closed_record(bundle.get("claim_gate") or {}, RECORD_FIELDS["claim gate"], "claim gate"))
    issues.extend(_closed_record(bundle.get("redaction_report") or {}, RECORD_FIELDS["redaction report"], "redaction report"))
    expected = content_hash(normalized_trace_projection(bundle))
    if bundle.get("bundle_hash") != expected:
        issues.append("bundle hash mismatch")
    events = list(bundle.get("ordered_events") or [])
    event_ids = [event.get("event_id") for event in events]
    idempotency_keys = [event.get("idempotency_key") for event in events]
    if len(event_ids) != len(set(event_ids)):
        issues.append("event IDs must be unique")
    if len(idempotency_keys) != len(set(idempotency_keys)):
        issues.append("event idempotency keys must be unique")
    if [event.get("sequence") for event in events] != list(range(len(events))):
        issues.append("event sequence must be dense from zero")
    by_id = {event.get("event_id"): event for event in events}
    approval_rows = list(bundle.get("approval_receipts") or [])
    approval_by_id = {row.get("approval_id"): row for row in approval_rows}
    artifact_rows = list(bundle.get("artifact_manifest") or [])
    artifacts = {row.get("artifact_id"): row for row in artifact_rows}
    if len(approval_by_id) != len(approval_rows):
        issues.append("approval receipt identities must be unique")
    for receipt in approval_rows:
        for field in (
            "approval_id", "prepared_action_id", "reviewer_id",
            "requested_by_agent_id", "executor_agent_id",
        ):
            if REFERENCE_RE.fullmatch(str(receipt.get(field) or "")) is None:
                issues.append(f"approval receipt {field} is not a valid bounded reference")
        if SHA256_RE.fullmatch(str(receipt.get("action_hash") or "")) is None:
            issues.append("approval receipt action hash is invalid")
        if receipt.get("reviewer_type") not in APPROVAL_REVIEWER_TYPES:
            issues.append("approval receipt reviewer type must be human or benchmark_synthetic")
        if receipt.get("decision") not in {"approved", "rejected", "expired", "cancelled"}:
            issues.append("approval receipt decision is invalid")
        decided, expires = _time(receipt.get("decided_at")), _time(receipt.get("expires_at"))
        if decided is None or expires is None or decided >= expires:
            issues.append("approval receipt must have a valid non-empty authority window")
    if len(artifacts) != len(artifact_rows):
        issues.append("artifact manifest identities must be unique")
    source_rows = list(bundle.get("source_manifest") or [])
    sources = {
        (row.get("system"), row.get("object_type"), row.get("object_id")): row
        for row in source_rows
    }
    if len(sources) != len(source_rows):
        issues.append("source manifest identities must be unique")
    for source in source_rows:
        if not SHA256_RE.fullmatch(str(source.get("content_hash") or "")):
            issues.append("source manifest content hash is invalid")
    root_pairs = (("workspace_id", "workspace_id"), ("project_id", "project_id"), ("task_id", "root_task_id"), ("plan_id", "root_plan_id"), ("run_id", "root_run_id"))
    for event in events:
        issues.extend(validate_runtime_event(event))
        for event_key, root_key in root_pairs:
            if event.get(event_key) != bundle.get(root_key):
                issues.append(f"event {event_key} does not match bundle root")
        source = sources.get((event.get("source_system"), event.get("source_object_type"), event.get("source_object_id")))
        if source is None or source.get("content_hash") != event.get("payload_hash"):
            issues.append("event source is not closed by an exact source-manifest hash")
        for ref in event.get("external_refs") or []:
            source_ref = sources.get((ref.get("system"), ref.get("type"), ref.get("id")))
            if source_ref is None or source_ref.get("content_hash") != ref.get("content_hash"):
                issues.append("event external reference is not closed by an exact source-manifest hash")
        parent = event.get("parent_event_id")
        if parent is not None:
            if parent not in by_id or by_id[parent].get("sequence", 10**9) >= event.get("sequence", -1):
                issues.append("parent event must exist and precede its child")
        for ref in event.get("artifact_refs") or []:
            item = artifacts.get(ref.get("artifact_id"))
            if item is None or item.get("content_hash") != ref.get("content_hash"):
                issues.append("event artifact reference is not closed by the manifest")
        approval_id = event.get("approval_ref")
        if approval_id:
            receipt = approval_by_id.get(approval_id)
            if receipt is None or receipt.get("prepared_action_id") != event.get("prepared_action_ref") or receipt.get("action_hash") != event.get("action_hash"):
                issues.append("event approval reference is not closed by an exact receipt")
            elif receipt.get("reviewer_type") != event.get("approval_reviewer_type"):
                issues.append("event reviewer type is not closed by the approval receipt")
            elif event.get("status") in {"running", "succeeded"} and receipt.get("decision") != "approved":
                issues.append("executed event cannot use a rejected or expired approval")
            elif event.get("status") in {"running", "succeeded"}:
                decided, occurred, expires = _time(receipt.get("decided_at")), _time(event.get("occurred_at")), _time(receipt.get("expires_at"))
                if decided is None or occurred is None or expires is None or not decided <= occurred < expires:
                    issues.append("executed event is outside the approval window")
                if (
                    not receipt.get("requested_by_agent_id")
                    or not receipt.get("executor_agent_id")
                    or receipt.get("requested_by_agent_id") != receipt.get("executor_agent_id")
                    or receipt.get("reviewer_id") == receipt.get("requested_by_agent_id")
                ):
                    issues.append("executed event requires a distinct authority reviewer and requester")
        if event.get("prepared_action_ref"):
            prepared_rows = [
                row for row in source_rows
                if row.get("object_type") == "PreparedAction"
                and row.get("object_id") == event.get("prepared_action_ref")
            ]
            if len(prepared_rows) != 1 or prepared_rows[0].get("content_hash") != event.get("prepared_action_hash"):
                issues.append("prepared action is not closed by an exact source-manifest hash")
        if event.get("postcondition_verifier_id"):
            verifier_rows = [
                row for row in source_rows
                if row.get("object_type") == "PostconditionVerifier"
                and row.get("object_id") == event.get("postcondition_verifier_id")
            ]
            if len(verifier_rows) != 1:
                issues.append("postcondition verifier is not closed by the source manifest")
        if event.get("postcondition_source_ref"):
            observation_rows = [
                row for row in source_rows
                if row.get("object_type") == "PostconditionObservation"
                and row.get("object_id") == event.get("postcondition_source_ref")
            ]
            if len(observation_rows) != 1 or observation_rows[0].get("content_hash") != event.get("postcondition_observation_hash"):
                issues.append("postcondition observation is not closed by an exact source-manifest hash")
    consumed_approvals = [
        (event.get("approval_ref"), event.get("prepared_action_ref"), event.get("action_hash"))
        for event in events if event.get("status") in {"running", "succeeded"} and event.get("approval_ref")
    ]
    if len(consumed_approvals) != len(set(consumed_approvals)):
        issues.append("an approved prepared action may be consumed only once")

    event_refs = {str(item) for item in event_ids if item}
    artifact_refs = {str(item) for item in artifacts if item}
    approval_refs = {str(item) for item in approval_by_id if item}
    source_refs = {str(row.get("object_id")) for row in source_rows if row.get("object_id")}
    root_refs = {
        str(bundle.get(name)) for name in
        ("trace_id", "workspace_id", "project_id", "root_task_id", "root_plan_id", "root_run_id")
        if bundle.get(name)
    }
    evaluation_rows = list(bundle.get("evaluations") or [])
    evaluation_refs = {str(row.get("evaluation_id")) for row in evaluation_rows if row.get("evaluation_id")}
    if len(evaluation_refs) != len(evaluation_rows):
        issues.append("evaluation identities must be unique")
    closed_evidence_refs = event_refs | artifact_refs | approval_refs | source_refs | root_refs
    for evaluation in evaluation_rows:
        for ref in evaluation.get("evidence_refs") or []:
            if str(ref) not in closed_evidence_refs:
                issues.append("evaluation evidence reference is not closed by the trace")
    for memory in bundle.get("memory_candidates") or []:
        for ref in memory.get("source_refs") or []:
            if str(ref) not in closed_evidence_refs | evaluation_refs:
                issues.append("memory candidate source reference is not closed by the trace")

    typed_refs = {
        (str(row.get("system")), str(row.get("object_type")), str(row.get("object_id")))
        for row in source_rows
    }
    typed_refs.update(
        (str(event.get("source_system")), str(event.get("source_object_type")), str(event.get("source_object_id")))
        for event in events
    )
    for link in bundle.get("object_links") or []:
        source_ref = (str(link.get("source_system")), str(link.get("source_type")), str(link.get("source_id")))
        target_ref = (str(link.get("target_system")), str(link.get("target_type")), str(link.get("target_id")))
        if source_ref not in typed_refs or target_ref not in typed_refs:
            issues.append("object link endpoint is not closed by a typed source reference")

    agentteams_refs = bundle.get("agentteams_refs") or {}
    if agentteams_refs.get("version") != "v1.2.2":
        issues.append("AgentTeams version must be v1.2.2")
    team_id = agentteams_refs.get("team_id")
    if REFERENCE_RE.fullmatch(str(team_id or "")) is None or sources.get(("agentteams", "Team", team_id)) is None:
        issues.append("AgentTeams team is not closed by the source manifest")
    conversations = list(agentteams_refs.get("conversation_refs") or [])
    conversation_ids = [row.get("conversation_id") for row in conversations]
    lane_ids = [row.get("lane_id") for row in conversations]
    if len(conversation_ids) != len(set(conversation_ids)) or len(lane_ids) != len(set(lane_ids)):
        issues.append("AgentTeams conversation and lane references must be unique")
    for conversation in conversations:
        if any(
            REFERENCE_RE.fullmatch(str(conversation.get(key) or "")) is None
            for key in ("conversation_id", "lane_id", "controller_agent_id", "model_route_id")
        ) or SHA256_RE.fullmatch(str(conversation.get("context_hash") or "")) is None:
            issues.append("AgentTeams conversation contains an invalid reference or context hash")
        conversation_source = sources.get(("agentteams", "Conversation", conversation.get("conversation_id")))
        lane_source = sources.get(("agentteams", "Lane", conversation.get("lane_id")))
        agent_source = sources.get(("agentteams", "Agent", conversation.get("controller_agent_id")))
        route_source = sources.get(("agentteams", "ModelRoute", conversation.get("model_route_id")))
        if conversation_source is None or conversation_source.get("content_hash") != conversation.get("context_hash"):
            issues.append("AgentTeams conversation context is not closed by the source manifest")
        if lane_source is None or agent_source is None or route_source is None:
            issues.append("AgentTeams lane, controller, or model route is not closed by the source manifest")
    redaction = bundle.get("redaction_report") or {}
    if redaction.get("applied") is not True or redaction.get("scan_status") != "clean":
        if bundle.get("replay_state") == "complete":
            issues.append("complete replay requires an applied clean redaction report")
    gate = bundle.get("claim_gate") or {}
    synthetic_executed = [
        event.get("event_id") for event in events
        if event.get("status") in {"running", "succeeded"}
        and event.get("approval_reviewer_type") == "benchmark_synthetic"
    ]
    if synthetic_executed and gate.get("status") == "allowed":
        issues.append(
            "benchmark_synthetic approval cannot satisfy the production human-review claim gate"
        )
    if gate.get("status") == "allowed" and "final_scientific" in (gate.get("permitted_claim_levels") or []):
        controller_ids = {row.get("controller_agent_id") for row in conversations}
        independent_pass = any(
            row.get("verdict") == "pass"
            and row.get("evaluator_id") not in controller_ids
            and bool(row.get("evidence_refs"))
            for row in evaluation_rows
        )
        protocol_hash = bundle.get("protocol_hash")
        protocol_closed = bool(SHA256_RE.fullmatch(str(protocol_hash or ""))) and any(
            row.get("content_hash") == protocol_hash for row in source_rows
        )
        governed_succeeded = [
            event for event in events
            if event.get("status") == "succeeded" and event.get("approval_ref") is not None
        ]
        human_authority_closed = all(
            event.get("approval_reviewer_type") == "human" for event in governed_succeeded
        )
        if not independent_pass or not protocol_closed or not human_authority_closed or gate.get("blocking_reason_codes") or bundle.get("replay_state") != "complete":
            issues.append(
                "final scientific claim requires independent passing evidence, protocol closure, "
                "human authority for governed actions, and complete replay"
            )
    if any(event.get("status") == "unknown" for event in events) and bundle.get("replay_state") == "complete":
        issues.append("unknown event cannot produce a complete replay")
    if bundle.get("canonical") is not False:
        issues.append("TraceBundle must remain non-canonical")
    for memory in bundle.get("memory_candidates") or []:
        if memory.get("canonical") is not False:
            issues.append("replay memory output must remain candidate-only")
    return issues
