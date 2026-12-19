"""Pure read-only TraceBundle fact replay."""
from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

from .trace import TraceValidationError, content_hash, validate_trace_bundle


def replay_trace_bundle(bundle: Mapping[str, Any]) -> dict[str, Any]:
    issues = validate_trace_bundle(bundle)
    if issues:
        raise TraceValidationError("; ".join(issues))
    events = copy.deepcopy(list(bundle.get("ordered_events") or []))
    state_by_object: dict[str, dict[str, Any]] = {}
    for event in events:
        key = f"{event['source_system']}:{event['source_object_type']}:{event['source_object_id']}"
        state_by_object[key] = {
            "status": event["status"], "sequence": event["sequence"],
            "event_id": event["event_id"], "payload_hash": event["payload_hash"],
            "prepared_action_hash": event["prepared_action_hash"],
            "approval_reviewer_type": event["approval_reviewer_type"],
            "postcondition_verifier_id": event["postcondition_verifier_id"],
            "postcondition_source_ref": event["postcondition_source_ref"],
            "postcondition_observation_hash": event["postcondition_observation_hash"],
        }
    facts = {
        "trace_id": bundle["trace_id"], "bundle_hash": bundle["bundle_hash"],
        "replay_state": bundle["replay_state"], "events": events,
        "object_states": {key: state_by_object[key] for key in sorted(state_by_object)},
        "claim_gate": copy.deepcopy(bundle["claim_gate"]),
        "memory_candidates": copy.deepcopy(list(bundle.get("memory_candidates") or [])),
        "runtime_calls": 0, "authority_writes": 0, "prepared_action_resumes": 0,
        "canonical_memory_promotions": 0,
    }
    facts["facts_hash"] = content_hash({key: value for key, value in facts.items() if key != "facts_hash"})
    return facts
