"""Strict, stdlib-only bindings for the GOAI M1 control fabric."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ControlFabricError(ValueError):
    pass


def _tuple(value: Any, path: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ControlFabricError(f"{path} must be a non-empty string list")
    return tuple(value)


def _object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ControlFabricError(f"cannot load {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ControlFabricError(f"{path} must contain a JSON object")
    return value


@dataclass(frozen=True, slots=True)
class IdentityBinding:
    agent_id: str
    model_profile: str
    runtime_preference: tuple[str, ...]
    allowed_tools: tuple[str, ...]
    permission_scopes: tuple[str, ...]
    skill_assignments: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SkillBinding:
    skill_id: str
    version: str
    content_hash: str
    side_effect_class: str
    approval_policy: str
    dependent_tools: tuple[str, ...]
    permission_scope: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LaneBinding:
    lane_id: str
    identity_id: str
    model_route: str


@dataclass(frozen=True, slots=True)
class RouteBinding:
    route_id: str
    primary_runtime: str
    fallback_runtime: str
    allowed_side_effects: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ControlFabric(Mapping[str, Any]):
    root: Path
    agentteams_version: str
    profile_id: str
    controller_identity: str
    lanes: Mapping[str, LaneBinding]
    identities: Mapping[str, IdentityBinding]
    skills: Mapping[str, SkillBinding]
    routes: Mapping[str, RouteBinding]

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)

    def __iter__(self) -> Iterator[str]:
        return iter(("root", "agentteams_version", "profile_id", "controller_identity", "lanes", "identities", "skills", "routes"))

    def __len__(self) -> int:
        return 8


def _resolve_root(root: Path | str) -> Path:
    candidate = Path(root).resolve()
    if (candidate / "docs/competitions/goai-2026/AGENT_IDENTITY_LIST.yaml").is_file():
        return candidate
    for parent in (candidate, *candidate.parents):
        if (parent / "profiles/goai-agent-infra/profile.yaml").is_file():
            return parent
    raise ControlFabricError("cannot resolve repository root")


def load_control_fabric(root: Path | str) -> ControlFabric:
    repo = _resolve_root(root)
    profile = _object(repo / "profiles/goai-agent-infra/profile.yaml")
    identity_doc = _object(repo / str(profile.get("agent_registry_ref")))
    skill_doc = _object(repo / str(profile.get("skill_registry_ref")))
    identities = {
        row["agent_id"]: IdentityBinding(
            row["agent_id"], row["model_profile"], _tuple(row["runtime_preference"], "runtime_preference"),
            _tuple(row["allowed_tools"], "allowed_tools"), _tuple(row["permission_scopes"], "permission_scopes"),
            _tuple(row["skill_assignments"], "skill_assignments"),
        ) for row in identity_doc.get("agents", [])
    }
    registry_rows = {row["skill_id"]: row for row in skill_doc.get("skills", [])}
    skills: dict[str, SkillBinding] = {}
    for skill_id, row in registry_rows.items():
        skill_file = repo / "skills/researchops" / skill_id / "SKILL.md"
        text = skill_file.read_text(encoding="utf-8")
        match = re.search(r"```researchops-skill-contract\s*(\{.*?\})\s*```", text, re.DOTALL)
        if not match:
            raise ControlFabricError(f"missing contract for {skill_id}")
        contract = json.loads(match.group(1))
        if contract.get("content_hash") != row.get("content_hash"):
            raise ControlFabricError(f"skill registry hash mismatch for {skill_id}")
        skills[skill_id] = SkillBinding(
            skill_id, row["version"], row["content_hash"], row["side_effect_class"], row["approval_policy"],
            _tuple(contract["dependent_tools"], f"{skill_id}.dependent_tools"),
            _tuple(contract["permission_scope"], f"{skill_id}.permission_scope"),
        )
    coordination = profile.get("coordination") or {}
    lanes = {row["lane_id"]: LaneBinding(row["lane_id"], row["primary_identity"], row["model_route"]) for row in coordination.get("lanes", [])}
    routes = {
        row["route_id"]: RouteBinding(
            row["route_id"], row["primary_runtime"], row["fallback_runtime"],
            _tuple(row["allowed_side_effects"], f"{row['route_id']}.allowed_side_effects"),
        )
        for row in (profile.get("model_routing") or {}).get("routes", [])
    }
    fabric = ControlFabric(repo, profile["agentteams"]["version_pin"], profile["profile_id"], coordination["controller_identity"], lanes, identities, skills, routes)
    errors = validate_control_fabric(fabric)
    if errors:
        raise ControlFabricError("; ".join(errors))
    return fabric


def validate_control_fabric(fabric: ControlFabric | Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    get = lambda key: getattr(fabric, key) if hasattr(fabric, key) else fabric[key]
    lanes, identities, skills, routes = get("lanes"), get("identities"), get("skills"), get("routes")
    if get("agentteams_version") != "v1.2.2": errors.append("AgentTeams version must be v1.2.2")
    if len(lanes) != 5: errors.append("control fabric must contain exactly five lanes")
    if get("controller_identity") not in identities: errors.append("controller identity is missing")
    for lane in lanes.values():
        if lane.identity_id not in identities: errors.append(f"lane {lane.lane_id} identity is missing")
        if lane.model_route not in routes: errors.append(f"lane {lane.lane_id} route is missing")
    for identity in identities.values():
        for skill_id in identity.skill_assignments:
            if skill_id not in skills: errors.append(f"identity {identity.agent_id} references missing skill {skill_id}")
    return errors
