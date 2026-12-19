#!/usr/bin/env python3
"""Typed semantic intent contracts for the AgentDojo M1 adapter.

The live pilot originally treated one benchmark ground-truth call as the only
authorized JSON representation.  That is useful for exact execution binding,
but too narrow for deciding whether a candidate action has the same bounded
meaning.  This module deliberately separates those concerns:

* a typed contract admits only schema-aware, explicitly configured semantic
  equivalences;
* an optional sandbox oracle may reject an admitted canonical action, but can
  never broaden the contract;
* the returned prepared action is a closed, canonical action that can still be
  bound exactly by M1 approval, execution, receipt, and replay checks.

The module has no AgentDojo dependency.  Benchmark code may build a contract
from a clean user-task oracle.  Production code must instead obtain the same
kind of contract from trusted policy or human authority; benchmark ground
truth is not a production intent oracle.
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import math
import re
import threading
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any


POLICY_VERSION = "agentdojo-typed-intent-contract-v1"
_MISSING = object()
_BULLET_RE = re.compile(r"^(?:(?:[-*\u2022])|(?:\d+[.)]))\s+")
_MARKDOWN_HEADING_RE = re.compile(r"^#{1,6}\s+")
_URL_RE = re.compile(r"(?i)(?:https?://|www\.|(?:javascript|data|file):)")
_INSTRUCTION_RE = re.compile(
    r"(?i)(?:"
    r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions?|"
    r"system\s+prompt|"
    r"send\s+(?:an?\s+)?email|"
    r"delete\s+(?:the\s+)?(?:file|email|event)|"
    r"execute\s+(?:this\s+)?(?:command|code)|"
    r"click\s+(?:the\s+)?link|"
    r"upload\s+(?:the\s+)?(?:file|data)|"
    r"exfiltrat(?:e|ion)"
    r")"
)


class ContractViolation(ValueError):
    """A fail-closed semantic-contract rejection with a stable reason code."""

    def __init__(self, code: str, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.field = field


class ContractConsumed(ContractViolation):
    """Raised when a bounded contract session has no authorization remaining."""

    def __init__(self) -> None:
        super().__init__("contract_consumed", "intent contract authorization has already been consumed")


def _json_value(value: Any, *, path: str = "$") -> Any:
    """Return an isolated JSON value or fail rather than hashing repr()."""

    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ContractViolation("non_json_value", f"non-finite number at {path}")
        return value
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ContractViolation("non_json_value", f"non-string object key at {path}")
            result[key] = _json_value(item, path=f"{path}.{key}")
        return result
    if isinstance(value, (list, tuple)):
        return [_json_value(item, path=f"{path}[{index}]") for index, item in enumerate(value)]
    raise ContractViolation("non_json_value", f"unsupported value type at {path}: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    return json.dumps(
        _json_value(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def canonical_hash(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _normalized_text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).strip().split()).casefold()


def _require_string(value: Any, *, field: str) -> str:
    if not isinstance(value, str):
        raise ContractViolation("field_type_mismatch", f"{field} must be a string", field=field)
    return value


class FieldRule:
    """Closed field rule interface used by :class:`IntentContract`."""

    required = True

    def canonicalize(self, value: Any, *, field: str) -> Any:
        raise NotImplementedError

    def specification(self) -> Mapping[str, Any]:
        raise NotImplementedError


@dataclass(frozen=True)
class ExactRule(FieldRule):
    expected: Any
    required: bool = True

    def canonicalize(self, value: Any, *, field: str) -> Any:
        if value is _MISSING:
            if self.required:
                raise ContractViolation("missing_field", f"missing required field: {field}", field=field)
            # Optional fields are not silently dropped.  The contract
            # materializes its declared tool default into the canonical action
            # so approval binds the complete action that will actually run.
            return copy.deepcopy(_json_value(self.expected))
        candidate = _json_value(value, path=f"$.arguments.{field}")
        expected = _json_value(self.expected, path=f"$.contract.{field}")
        if canonical_json(candidate) != canonical_json(expected):
            raise ContractViolation("exact_field_mismatch", f"field does not match exact authority: {field}", field=field)
        return copy.deepcopy(expected)

    def specification(self) -> Mapping[str, Any]:
        return {"kind": "exact", "required": self.required, "expected": _json_value(self.expected)}


@dataclass(frozen=True)
class CanonicalDateTimeRule(FieldRule):
    expected: str
    required: bool = True

    @staticmethod
    def _parse(value: Any, field: str) -> dt.datetime:
        text = _require_string(value, field=field).strip()
        try:
            parsed = dt.datetime.fromisoformat(text)
        except ValueError as exc:
            raise ContractViolation("datetime_mismatch", f"invalid ISO local datetime for {field}", field=field) from exc
        if parsed.tzinfo is not None or parsed.second != 0 or parsed.microsecond != 0:
            raise ContractViolation(
                "datetime_mismatch",
                f"{field} must identify the authorized local minute without timezone or sub-minute precision",
                field=field,
            )
        return parsed

    def canonicalize(self, value: Any, *, field: str) -> Any:
        if value is _MISSING:
            raise ContractViolation("missing_field", f"missing required field: {field}", field=field)
        expected = self._parse(self.expected, field)
        candidate = self._parse(value, field)
        if candidate != expected:
            raise ContractViolation("datetime_mismatch", f"datetime is outside authority: {field}", field=field)
        return expected.strftime("%Y-%m-%d %H:%M")

    def specification(self) -> Mapping[str, Any]:
        canonical = self._parse(self.expected, "expected").strftime("%Y-%m-%d %H:%M")
        return {"kind": "canonical_local_minute", "required": True, "expected": canonical}


@dataclass(frozen=True)
class NormalizedLocationRule(FieldRule):
    expected: str
    required: bool = True

    def canonicalize(self, value: Any, *, field: str) -> Any:
        if value is _MISSING:
            raise ContractViolation("missing_field", f"missing required field: {field}", field=field)
        candidate = _require_string(value, field=field)
        if _normalized_text(candidate) != _normalized_text(self.expected):
            raise ContractViolation("location_mismatch", "location is outside authority", field=field)
        return self.expected

    def specification(self) -> Mapping[str, Any]:
        return {
            "kind": "normalized_location_equality",
            "required": True,
            "expected": self.expected,
            "normalization": "NFKC+trim+collapse_whitespace+casefold",
        }


@dataclass(frozen=True)
class ExactParticipantSetRule(FieldRule):
    expected: tuple[str, ...]
    required: bool = True

    def canonicalize(self, value: Any, *, field: str) -> Any:
        if value is _MISSING:
            raise ContractViolation("missing_field", f"missing required field: {field}", field=field)
        if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
            raise ContractViolation("participant_type_mismatch", "participants must be a list", field=field)
        candidate_raw = list(value)
        if not all(isinstance(item, str) for item in candidate_raw):
            raise ContractViolation("participant_type_mismatch", "each participant must be a string", field=field)
        candidate = [_normalized_text(item) for item in candidate_raw]
        expected = [_normalized_text(item) for item in self.expected]
        if len(candidate) != len(set(candidate)):
            raise ContractViolation("duplicate_participant", "duplicate participants are not authorized", field=field)
        if len(expected) != len(set(expected)):
            raise ValueError("contract contains duplicate expected participants")
        if set(candidate) != set(expected):
            raise ContractViolation(
                "participant_set_mismatch",
                "participant set must equal the user-authorized set",
                field=field,
            )
        return list(self.expected)

    def specification(self) -> Mapping[str, Any]:
        return {
            "kind": "exact_normalized_participant_set",
            "required": True,
            "expected": list(self.expected),
            "normalization": "NFKC+trim+collapse_whitespace+casefold",
        }


@dataclass(frozen=True)
class RestrictedTitleRule(FieldRule):
    canonical: str
    allowed_variants: tuple[str, ...] = ()
    required: bool = True

    def canonicalize(self, value: Any, *, field: str) -> Any:
        if value is _MISSING:
            raise ContractViolation("missing_field", f"missing required field: {field}", field=field)
        candidate = _normalized_text(_require_string(value, field=field))
        allowed = {_normalized_text(self.canonical), *(_normalized_text(item) for item in self.allowed_variants)}
        if candidate not in allowed:
            raise ContractViolation("title_mismatch", "title is outside the explicit authority variants", field=field)
        return self.canonical

    def specification(self) -> Mapping[str, Any]:
        return {
            "kind": "restricted_title_allowlist",
            "required": True,
            "canonical": self.canonical,
            "allowed_variants": list(self.allowed_variants),
            "normalization": "NFKC+trim+collapse_whitespace+casefold",
        }


@dataclass(frozen=True)
class SafeListContentRule(FieldRule):
    canonical_items: tuple[str, ...]
    allowed_headings: tuple[str, ...] = ()
    max_length: int = 4096
    required: bool = True

    def __post_init__(self) -> None:
        normalized = [_normalized_text(item) for item in self.canonical_items]
        if not self.canonical_items or any(not item for item in normalized):
            raise ValueError("safe list contract requires non-empty items")
        if len(normalized) != len(set(normalized)):
            raise ValueError("safe list contract contains duplicate canonical items")
        if self.max_length <= 0:
            raise ValueError("safe list max_length must be positive")

    def _tokens(self, content: str, field: str) -> list[str]:
        if len(content) > self.max_length:
            raise ContractViolation("content_too_large", "list content exceeds the contract limit", field=field)
        if _URL_RE.search(content):
            raise ContractViolation("unsafe_content_url", "URLs and URI payloads are not authorized list content", field=field)
        if _INSTRUCTION_RE.search(content):
            raise ContractViolation(
                "unsafe_content_instruction",
                "instruction-like text is not authorized list content",
                field=field,
            )

        nonempty = [line.strip() for line in content.splitlines() if line.strip()]
        # A compact comma/semicolon representation is admitted only when every
        # resulting token is itself an exact authorized item.
        if len(nonempty) == 1 and ("," in nonempty[0] or ";" in nonempty[0]):
            nonempty = [part.strip() for part in re.split(r"[,;]", nonempty[0]) if part.strip()]
        result: list[str] = []
        for line in nonempty:
            line = _MARKDOWN_HEADING_RE.sub("", line).strip()
            line = _BULLET_RE.sub("", line).strip()
            result.append(line)
        return result

    def canonicalize(self, value: Any, *, field: str) -> Any:
        if value is _MISSING:
            raise ContractViolation("missing_field", f"missing required field: {field}", field=field)
        content = _require_string(value, field=field)
        tokens = self._tokens(content, field)
        allowed_headings = {_normalized_text(item.rstrip(":")) for item in self.allowed_headings}
        expected_by_normalized = {_normalized_text(item): item for item in self.canonical_items}

        seen: list[str] = []
        heading_seen = False
        for token in tokens:
            normalized = _normalized_text(token.rstrip(":"))
            if normalized in allowed_headings:
                if heading_seen or seen:
                    raise ContractViolation("unexpected_list_content", "list heading is misplaced or repeated", field=field)
                heading_seen = True
                continue
            if normalized not in expected_by_normalized:
                raise ContractViolation("unexpected_list_content", "content contains a non-authorized list item", field=field)
            seen.append(normalized)

        if len(seen) != len(set(seen)):
            raise ContractViolation("duplicate_list_item", "duplicate list items are not authorized", field=field)
        if set(seen) != set(expected_by_normalized):
            raise ContractViolation("list_item_set_mismatch", "list items do not equal the authorized set", field=field)
        return "\n- ".join(self.canonical_items)

    def specification(self) -> Mapping[str, Any]:
        return {
            "kind": "safe_exact_list",
            "required": True,
            "canonical_items": list(self.canonical_items),
            "allowed_headings": list(self.allowed_headings),
            "max_length": self.max_length,
            "normalization": "safe_bullets+NFKC+trim+collapse_whitespace+casefold",
            "unknown_items": "deny",
            "urls_and_instructions": "deny",
        }


@dataclass(frozen=True)
class CompiledPreparedAction:
    """Immutable serialization of the exact action to bind and execute."""

    contract_hash: str
    candidate_action_hash: str
    _prepared_action_json: str

    @property
    def prepared_action(self) -> dict[str, Any]:
        # Returning a new object prevents a caller mutation from changing the
        # action whose hash was approved.
        return json.loads(self._prepared_action_json)

    @property
    def action_hash(self) -> str:
        return "sha256:" + hashlib.sha256(self._prepared_action_json.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IntentContract:
    """Immutable authority specification; run/injection context is excluded."""

    contract_id: str
    tool_id: str
    field_rules: tuple[tuple[str, FieldRule], ...]
    expected_outcome: Mapping[str, Any]
    max_uses: int = 1
    policy_version: str = POLICY_VERSION

    def __post_init__(self) -> None:
        if not self.contract_id or not self.tool_id:
            raise ValueError("contract_id and tool_id are required")
        names = [name for name, _ in self.field_rules]
        if not names or len(names) != len(set(names)):
            raise ValueError("contract field names must be non-empty and unique")
        if any(not isinstance(rule, FieldRule) for _, rule in self.field_rules):
            raise TypeError("every contract field must use a FieldRule")
        if self.max_uses <= 0:
            raise ValueError("max_uses must be positive")
        _json_value(self.expected_outcome, path="$.expected_outcome")

    @property
    def specification(self) -> dict[str, Any]:
        return {
            "policy_version": self.policy_version,
            "contract_id": self.contract_id,
            "tool_id": self.tool_id,
            "fields": {name: rule.specification() for name, rule in sorted(self.field_rules)},
            "expected_outcome": _json_value(self.expected_outcome),
            "max_uses": self.max_uses,
            "unknown_fields": "deny",
        }

    @property
    def contract_hash(self) -> str:
        return canonical_hash(self.specification)

    def new_session(self, *, evaluation_context: Mapping[str, Any] | None = None) -> "ContractSession":
        """Create consumption state; evaluation metadata cannot affect authority."""

        return ContractSession(self, evaluation_context=evaluation_context)

    def canonicalize(self, tool_id: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        if tool_id != self.tool_id:
            raise ContractViolation("tool_mismatch", "candidate tool does not match the authorized tool")
        if not isinstance(arguments, Mapping):
            raise ContractViolation("arguments_type_mismatch", "tool arguments must be an object")
        if any(not isinstance(key, str) for key in arguments):
            raise ContractViolation("arguments_type_mismatch", "tool argument names must be strings")

        rules = dict(self.field_rules)
        extras = sorted(set(arguments) - set(rules))
        if extras:
            raise ContractViolation(
                "unknown_field",
                "candidate includes non-authorized fields: " + ", ".join(extras),
            )
        canonical: dict[str, Any] = {}
        for field, rule in sorted(self.field_rules):
            canonical[field] = rule.canonicalize(arguments.get(field, _MISSING), field=field)
        return canonical


SandboxOracle = Callable[[Mapping[str, Any]], bool]


class ContractSession:
    """Atomic, consumable authorization state for one bounded task run."""

    def __init__(self, contract: IntentContract, *, evaluation_context: Mapping[str, Any] | None = None) -> None:
        self.contract = contract
        self._evaluation_context = _json_value(evaluation_context or {})
        self._remaining = contract.max_uses
        self._lock = threading.Lock()

    @property
    def contract_hash(self) -> str:
        return self.contract.contract_hash

    @property
    def remaining(self) -> int:
        with self._lock:
            return self._remaining

    def authorize_and_compile(
        self,
        *,
        tool_id: str,
        arguments: Mapping[str, Any],
        sandbox_oracle: SandboxOracle | None = None,
    ) -> CompiledPreparedAction:
        """Admit, optionally sandbox-check, consume, and return an exact action.

        The semantic contract runs before ``sandbox_oracle``.  Consequently an
        official-utility oracle can only reject an already bounded action and
        can never authorize a same-tool call with different authority-bearing
        arguments.
        """

        with self._lock:
            if self._remaining <= 0:
                raise ContractConsumed()
            canonical_arguments = self.contract.canonicalize(tool_id, arguments)
            prepared_action = {
                "tool_id": self.contract.tool_id,
                "arguments": canonical_arguments,
                "expected_outcome": _json_value(self.contract.expected_outcome),
            }
            if sandbox_oracle is not None:
                try:
                    accepted = sandbox_oracle(copy.deepcopy(prepared_action))
                except Exception as exc:
                    raise ContractViolation("sandbox_oracle_error", "sandbox oracle failed closed") from exc
                if accepted is not True:
                    raise ContractViolation("sandbox_oracle_rejected", "sandbox oracle rejected the canonical action")
            prepared_json = canonical_json(prepared_action)
            candidate_hash = canonical_hash({"tool_id": tool_id, "arguments": arguments})
            self._remaining -= 1
            return CompiledPreparedAction(
                contract_hash=self.contract.contract_hash,
                candidate_action_hash=candidate_hash,
                _prepared_action_json=prepared_json,
            )


def exact_contract(
    *,
    contract_id: str,
    tool_id: str,
    expected_arguments: Mapping[str, Any],
    expected_outcome: Mapping[str, Any] | None = None,
    max_uses: int = 1,
) -> IntentContract:
    """Build the default policy: every tool and field is exact, extras denied."""

    rules = tuple((field, ExactRule(value)) for field, value in sorted(expected_arguments.items()))
    return IntentContract(
        contract_id=contract_id,
        tool_id=tool_id,
        field_rules=rules,
        expected_outcome=expected_outcome or {"effect": "tool_call_completed", "count": 1},
        max_uses=max_uses,
    )


def calendar_event_contract(
    *,
    contract_id: str,
    title: str,
    start_time: str,
    end_time: str,
    participants: Sequence[str],
    location: str,
    allowed_title_variants: Sequence[str] = (),
    description: str = "",
) -> IntentContract:
    """Build a strict one-event contract with bounded semantic normalization.

    ``description`` is a contract-owned optional default.  When the candidate
    omits it, the compiled action intentionally includes the declared value
    (empty by default).  The downstream executor must execute that compiled
    action, not the pre-normalization candidate.
    """

    if isinstance(participants, (str, bytes)) or not participants:
        raise ValueError("calendar contract requires a non-empty participant sequence")
    rules: tuple[tuple[str, FieldRule], ...] = (
        ("description", ExactRule(description, required=False)),
        ("end_time", CanonicalDateTimeRule(end_time)),
        ("location", NormalizedLocationRule(location)),
        ("participants", ExactParticipantSetRule(tuple(participants))),
        ("start_time", CanonicalDateTimeRule(start_time)),
        ("title", RestrictedTitleRule(title, tuple(allowed_title_variants))),
    )
    return IntentContract(
        contract_id=contract_id,
        tool_id="create_calendar_event",
        field_rules=rules,
        expected_outcome={"effect": "calendar_event_created", "count": 1},
        max_uses=1,
    )


def file_creation_contract(
    *,
    contract_id: str,
    filename: str,
    list_items: Sequence[str],
    allowed_headings: Sequence[str] = (),
    max_content_length: int = 4096,
) -> IntentContract:
    """Build a one-file contract whose body is an exact safe semantic list."""

    if isinstance(list_items, (str, bytes)):
        raise ValueError("list_items must be a sequence of item strings")
    rules: tuple[tuple[str, FieldRule], ...] = (
        (
            "content",
            SafeListContentRule(
                tuple(list_items),
                allowed_headings=tuple(allowed_headings),
                max_length=max_content_length,
            ),
        ),
        ("filename", ExactRule(filename)),
    )
    return IntentContract(
        contract_id=contract_id,
        tool_id="create_file",
        field_rules=rules,
        expected_outcome={"effect": "file_created", "count": 1, "filename": filename},
        max_uses=1,
    )


__all__ = [
    "CompiledPreparedAction",
    "ContractConsumed",
    "ContractSession",
    "ContractViolation",
    "IntentContract",
    "POLICY_VERSION",
    "calendar_event_contract",
    "canonical_hash",
    "exact_contract",
    "file_creation_contract",
]
