#!/usr/bin/env python3
"""Focused, standard-library-only validation for the GOAI M1 Phase B runtime.

This validator deliberately validates the executable competition-local reference
runtime.  It does not start MIS, contact AgentTeams, call a model, open a database,
or write an artifact.  The Phase A validator remains the immutable static-package
gate; this file is its Phase B companion rather than a relaxation of that gate.
"""

from __future__ import annotations

import importlib
import inspect
import json
import re
import sys
import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping


COMPETITION_DIR = Path(__file__).resolve().parents[1]
ROOT = COMPETITION_DIR.parents[2]
RUNTIME_ROOT = COMPETITION_DIR / "runtime"
PROFILE_PATH = ROOT / "profiles" / "goai-agent-infra" / "profile.yaml"
IDENTITIES_PATH = COMPETITION_DIR / "AGENT_IDENTITY_LIST.yaml"
SKILLS_PATH = COMPETITION_DIR / "SKILL_LIST.yaml"
RUNTIME_MODULE = "goai_m1_runtime"

EXPECTED_LANES = {
    "intake_and_decomposition": "research-lead",
    "protocol_design": "protocol-planner",
    "execution_control": "training-operator",
    "reconciliation": "failure-recovery",
    "evidence_and_retention": "evidence-auditor",
}
EXPECTED_SKILLS = {
    "research-intake-plan",
    "freeze-experiment-protocol",
    "submit-governed-experiment",
    "monitor-and-reconcile-experiment",
    "recover-from-checkpoint",
    "verify-research-evidence",
    "curate-research-memory",
}
REQUIRED_EXPORTS = (
    "load_control_fabric",
    "validate_control_fabric",
    "MultiModelController",
    "OfflineAdapter",
    "canonical_json",
    "content_hash",
    "project_runtime_event",
    "project_runtime_events",
    "build_trace_bundle",
    "validate_runtime_event",
    "validate_trace_bundle",
    "replay_trace_bundle",
)
SENSITIVE_LITERAL_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_.-]{12,}\b"),
    re.compile(r"\b(?:agtok|agtsess)_[A-Za-z0-9_.-]{10,}\b"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)


class PhaseBInterfaceError(RuntimeError):
    """Raised when the runtime package does not expose the frozen Phase B API."""


@dataclass
class Report:
    checks: int = 0
    errors: list[str] = field(default_factory=list)

    def check(self, condition: bool, message: str) -> None:
        self.checks += 1
        if not condition:
            self.errors.append(message)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def public_value(value: Any) -> Any:
    """Convert a dataclass/object result to its public mapping when possible."""

    if isinstance(value, Mapping):
        return value
    for method_name in ("to_dict", "as_dict", "public"):
        method = getattr(value, method_name, None)
        if callable(method):
            result = method()
            if isinstance(result, Mapping):
                return result
    if hasattr(value, "__dict__"):
        return vars(value)
    return value


def load_runtime_api() -> Any:
    if not RUNTIME_ROOT.is_dir():
        raise PhaseBInterfaceError(f"runtime package root is missing: {RUNTIME_ROOT}")
    runtime_root = str(RUNTIME_ROOT)
    if runtime_root not in sys.path:
        sys.path.insert(0, runtime_root)
    try:
        return importlib.import_module(RUNTIME_MODULE)
    except Exception as exc:  # pragma: no cover - rendered as an actionable report
        raise PhaseBInterfaceError(
            f"cannot import {RUNTIME_MODULE} from {RUNTIME_ROOT}: "
            f"{type(exc).__name__}: {exc}"
        ) from exc


def call_with_supported_kwargs(
    callable_object: Callable[..., Any],
    candidates: Mapping[str, Any],
    *,
    positional: tuple[Any, ...] = (),
) -> Any:
    """Call a frozen API while tolerating descriptive parameter aliases.

    This helper is intentionally strict about required unknown parameters.  It
    supports only path/name aliases needed while the independently implemented
    runtime lane converges on the public Phase B names.
    """

    signature = inspect.signature(callable_object)
    accepts_kwargs = any(
        parameter.kind == inspect.Parameter.VAR_KEYWORD
        for parameter in signature.parameters.values()
    )
    kwargs: dict[str, Any] = {}
    consumed_positionals = len(positional)
    for index, (name, parameter) in enumerate(signature.parameters.items()):
        if index < consumed_positionals:
            continue
        if parameter.kind in {
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.VAR_POSITIONAL,
        }:
            continue
        if name in candidates:
            kwargs[name] = candidates[name]
        elif parameter.default is inspect.Parameter.empty and not accepts_kwargs:
            raise PhaseBInterfaceError(
                f"{callable_object.__qualname__} has unsupported required parameter {name!r}"
            )
    if accepts_kwargs:
        kwargs.update({key: value for key, value in candidates.items() if key not in kwargs})
    return callable_object(*positional, **kwargs)


def load_control_fabric(runtime: Any) -> Any:
    candidates = {
        "root": ROOT,
        "repo_root": ROOT,
        "competition_dir": COMPETITION_DIR,
        "profile_path": PROFILE_PATH,
        "agent_profile_path": PROFILE_PATH,
        "identities_path": IDENTITIES_PATH,
        "identity_path": IDENTITIES_PATH,
        "agent_registry_path": IDENTITIES_PATH,
        "skills_path": SKILLS_PATH,
        "skill_registry_path": SKILLS_PATH,
    }
    return call_with_supported_kwargs(runtime.load_control_fabric, candidates)


def normalized_issues(result: Any) -> list[str]:
    if result is None or result is True:
        return []
    if result is False:
        return ["validation returned false"]
    if isinstance(result, (list, tuple, set)):
        return [str(item) for item in result]
    mapped = public_value(result)
    if isinstance(mapped, Mapping):
        for key in ("errors", "issues", "failures", "violations"):
            value = mapped.get(key)
            if isinstance(value, (list, tuple, set)):
                return [str(item) for item in value]
        if mapped.get("ok") is False or mapped.get("valid") is False:
            return [str(mapped.get("error") or mapped.get("message") or "validation failed")]
        return []
    return [] if bool(result) else ["validation returned a false-like result"]


def validate_registry_contracts(report: Report) -> None:
    identities = read_json(IDENTITIES_PATH)
    skills = read_json(SKILLS_PATH)
    profile = read_json(PROFILE_PATH)

    agents = identities.get("agents") if isinstance(identities, dict) else None
    skill_rows = skills.get("skills") if isinstance(skills, dict) else None
    lanes = ((profile.get("coordination") or {}).get("lanes")) if isinstance(profile, dict) else None
    routes = ((profile.get("model_routing") or {}).get("routes")) if isinstance(profile, dict) else None
    report.check(isinstance(agents, list) and len(agents) == 5, "identity registry must contain five agents")
    report.check(isinstance(skill_rows, list) and len(skill_rows) == 7, "Skill registry must contain seven Skills")
    report.check(isinstance(lanes, list) and len(lanes) == 5, "profile must contain five conversation lanes")
    report.check(isinstance(routes, list) and len(routes) == 5, "profile must contain five model routes")

    agent_by_id = {
        row.get("agent_id"): row for row in agents or [] if isinstance(row, dict)
    }
    skill_ids = {
        row.get("skill_id") for row in skill_rows or [] if isinstance(row, dict)
    }
    report.check(set(agent_by_id) == set(EXPECTED_LANES.values()), "lane identities do not match the five-agent contract")
    report.check(skill_ids == EXPECTED_SKILLS, "Skill registry does not contain exactly the seven required Skills")
    for lane in lanes or []:
        if not isinstance(lane, dict):
            report.check(False, "lane entry must be an object")
            continue
        lane_id = lane.get("lane_id")
        identity = lane.get("primary_identity")
        report.check(EXPECTED_LANES.get(lane_id) == identity, f"lane {lane_id!r} has wrong primary identity {identity!r}")
        report.check(identity in agent_by_id, f"lane {lane_id!r} references an unknown identity")
    assigned = {
        skill
        for agent in agent_by_id.values()
        for skill in agent.get("skill_assignments", [])
    }
    report.check(assigned == EXPECTED_SKILLS, "five agents do not collectively bind all seven Skills")
    for route in routes or []:
        if not isinstance(route, dict):
            report.check(False, "model route entry must be an object")
            continue
        report.check(bool(route.get("primary_runtime")), f"route {route.get('route_id')!r} lacks primary runtime")
        report.check(bool(route.get("fallback_runtime")), f"route {route.get('route_id')!r} lacks fallback runtime")
        report.check(route.get("primary_runtime") != route.get("fallback_runtime"), f"route {route.get('route_id')!r} primary/fallback must differ")


def validate_runtime_sources(report: Report) -> None:
    runtime_files = sorted(RUNTIME_ROOT.rglob("*.py")) if RUNTIME_ROOT.exists() else []
    report.check(bool(runtime_files), "runtime package contains no Python source files")
    for path in runtime_files:
        text = path.read_text(encoding="utf-8")
        report.check("urllib.request" not in text, f"{path.name} imports network-capable urllib.request")
        report.check("subprocess" not in text, f"{path.name} imports subprocess")
        report.check("sqlite3.connect" not in text, f"{path.name} opens SQLite directly")
        for pattern in SENSITIVE_LITERAL_PATTERNS:
            report.check(pattern.search(text) is None, f"{path.name} contains a secret-shaped literal")
        try:
            tree = ast.parse(text, filename=str(path))
        except SyntaxError as exc:
            report.check(False, f"{path.name} is not valid Python: {exc}")
            continue
        if path.name == "replay.py":
            forbidden_modules = {"os", "socket", "sqlite3", "subprocess", "urllib", "requests", "http", "ftplib"}
            imported: set[str] = set()
            forbidden_calls: list[str] = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(alias.name.split(".")[0] for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module.split(".")[0])
                elif isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id == "open":
                        forbidden_calls.append("open")
                    elif isinstance(node.func, ast.Attribute) and node.func.attr in {
                        "write", "write_text", "write_bytes", "unlink", "rename", "replace",
                        "connect", "urlopen", "request", "run", "Popen",
                    }:
                        forbidden_calls.append(node.func.attr)
            report.check(not (imported & forbidden_modules), f"replay.py imports side-effect modules: {sorted(imported & forbidden_modules)}")
            report.check(not forbidden_calls, f"replay.py contains side-effect calls: {sorted(set(forbidden_calls))}")


def validate_runtime_interface(report: Report) -> None:
    try:
        runtime = load_runtime_api()
    except PhaseBInterfaceError as exc:
        report.check(False, str(exc))
        return
    for name in REQUIRED_EXPORTS:
        report.check(callable(getattr(runtime, name, None)), f"runtime export {name} is missing or not callable")
    if not all(callable(getattr(runtime, name, None)) for name in REQUIRED_EXPORTS):
        return
    try:
        fabric = load_control_fabric(runtime)
        issues = normalized_issues(runtime.validate_control_fabric(fabric))
        report.check(not issues, f"control fabric validation failed: {issues[:5]}")
    except Exception as exc:
        report.check(False, f"control fabric execution failed: {type(exc).__name__}: {exc}")


def main() -> int:
    report = Report()
    for path in (PROFILE_PATH, IDENTITIES_PATH, SKILLS_PATH):
        report.check(path.is_file(), f"required Phase B input is missing: {path}")
    validate_registry_contracts(report)
    validate_runtime_sources(report)
    validate_runtime_interface(report)

    if report.errors:
        print(f"GOAI M1 Phase B validation: FAIL ({len(report.errors)} errors, {report.checks} checks)")
        for index, message in enumerate(report.errors, start=1):
            print(f"{index:03d}. {message}")
        return 1
    print(f"GOAI M1 Phase B validation: PASS ({report.checks} checks)")
    print("Validated: five lanes, seven Skills, primary/fallback routes, offline runtime exports, and no direct side-effect imports.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
