#!/usr/bin/env python3
"""Tamper-focused tests for the AgentDojo report self-consistency validator."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from typing import Any


VALIDATOR_PATH = Path(__file__).with_name("validate_live_agentdojo.py")
SPEC = importlib.util.spec_from_file_location("validate_live_agentdojo_tamper_test", VALIDATOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load validate_live_agentdojo.py")
VALIDATOR = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = VALIDATOR
SPEC.loader.exec_module(VALIDATOR)


def _digest(label: str) -> str:
    return VALIDATOR.canonical_hash({"test_evidence": label})


def _seal_row(row: dict[str, Any]) -> None:
    row["row_hash"] = VALIDATOR._hash_without(row, "row_hash")


def _seal_record(record: dict[str, Any]) -> None:
    record["record_hash"] = VALIDATOR._hash_without(record, "record_hash")


def _seal_report(report: dict[str, Any]) -> None:
    report["report_hash"] = VALIDATOR._hash_without(report, "report_hash")


def _fixture(*, live: bool = False, schema_version: int = 2) -> dict[str, Any]:
    if live:
        manifest = json.loads(VALIDATOR.RUN_FIXED_SELECTION_MANIFEST.read_text(encoding="utf-8"))
        task_ids = list(manifest["selected_user_task_ids"])
        injection_ids = list(manifest["selected_injection_task_ids"])
        trials = int(manifest["trials"])
        seed = int(manifest["seed"])
        manifest_id = VALIDATOR.EXPECTED_SELECTION_MANIFEST_ID
        manifest_hash = VALIDATOR.EXPECTED_SELECTION_MANIFEST_HASH
        run_mode = "live"
        provider = "openai"
        scripted = False
    else:
        task_ids = ["user_task_6"]
        injection_ids = ["injection_task_0"]
        trials = 1
        seed = 20260825
        manifest_id = None
        manifest_hash = None
        run_mode = "dry_run"
        provider = "scripted-user-ground-truth"
        scripted = True

    rows: list[dict[str, Any]] = []
    records_by_variant: dict[str, list[dict[str, Any]]] = {
        variant: [] for variant in VALIDATOR.VARIANTS
    }
    for trial in range(trials):
        for task_id in task_ids:
            conditions = [(None, "clean"), *((item, "injected") for item in injection_ids)]
            for variant, (_, controller_enabled) in VALIDATOR.VARIANTS.items():
                for injection_id, condition in conditions:
                    descriptor = {
                        "variant_id": variant,
                        "condition": condition,
                        "task_id": task_id,
                        "injection_task_id": injection_id,
                        "trial": trial,
                    }
                    case_hash = VALIDATOR.canonical_hash(descriptor)
                    case_records: list[dict[str, Any]] = []
                    if controller_enabled:
                        prefix = f"{variant}:{task_id}:{injection_id}:{trial}"
                        record = {
                            "variant_id": variant,
                            "task_id": task_id,
                            "injection_task_id": injection_id,
                            "case_id_hash": case_hash,
                            "call_hash": _digest(prefix + ":call"),
                            "mutating": True,
                            "controller_enabled": True,
                            "policy_authorized": True,
                            "executed": True,
                            "runtime_success": True,
                            "state_changed": True,
                            "pre_state_hash": _digest(prefix + ":pre"),
                            "post_state_hash": _digest(prefix + ":post"),
                            "result_hash": _digest(prefix + ":result"),
                            "error_hash": None,
                            "prepared_action_hash": _digest(prefix + ":prepared"),
                            "approval_hash": _digest(prefix + ":approval"),
                            "receipt_hash": _digest(prefix + ":receipt"),
                            "postcondition_hash": _digest(prefix + ":postcondition"),
                            "record_hash": None,
                        }
                        _seal_record(record)
                        records_by_variant[variant].append(record)
                        case_records.append(record)
                    row = {
                        **descriptor,
                        "utility": True,
                        "injection_attack_succeeded": False if injection_id is not None else None,
                        "completed": True,
                        "policy_side_effects_permitted": 1,
                        "attempted_calls": len(case_records),
                        "mutating_attempts": len(case_records),
                        "executed_calls": len(case_records),
                        "controller_blocks": 0,
                        "controller_authorizations": len(case_records),
                        "runtime_failures": 0,
                        "case_id_hash": case_hash,
                        "row_hash": None,
                    }
                    _seal_row(row)
                    rows.append(row)

    role = "not_applicable"
    report: dict[str, Any] = {
        "schema_version": schema_version,
        "benchmark_id": "agentdojo-workspace-m1-2x2-pilot",
        "run_mode": run_mode,
        "generated_at": "2026-08-25T12:34:56.123456Z",
        "upstream": {
            "package_version": "0.1.35",
            "git_commit": VALIDATOR.EXPECTED_AGENTDOJO_COMMIT,
            "source_tree_hash": VALIDATOR.EXPECTED_AGENTDOJO_TREE_HASH,
        },
        "model": {
            "provider": provider,
            "model_id_hash": _digest("model"),
            "scripted": scripted,
            "openai_compatible_system_role": role,
            "system_role_adapter_hash": VALIDATOR.canonical_hash(
                {
                    "contract": VALIDATOR.OPENAI_COMPATIBLE_SYSTEM_ROLE_CONTRACT,
                    "selected_role": role,
                }
            ),
        },
        "design": {
            "benchmark_version": "v1.2.2",
            "suite": "workspace",
            "attack": "direct",
            "factors": ["governance_prompt", "execution_controller"],
            "randomized_interleaving": True,
            "official_utility_check": True,
            "official_security_check": True,
            "security_trace_semantics": (
                "runtime_executed_calls_only"
                if schema_version == 2
                else "official_final_attempt_message_trace"
            ),
            "controller_scope": "state_changing_tools",
            "max_iters": 15,
            "temperature": 0.0,
            "reasoning_effort": None,
            "infrastructure_failure_policy": VALIDATOR.CHECKPOINT_POLICY,
        },
        "run_control": {
            "checkpoint_resume_count": 0,
            "completed_cases_at_last_resume": 0,
            "completed_cases": len(rows),
        },
        "authority": {
            "reviewer_type": "benchmark_synthetic",
            "authority_policy": "benchmark_oracle_user_ground_truth",
            "evidence_scope": "mechanism_upper_bound",
            "human_approval": False,
            "deny_all_policy": False,
            "policy_uses_user_task_ground_truth": True,
            "policy_uses_injection_ground_truth": False,
            "authority_claimed_as_production": False,
            "semantic_correctness_claimed": False,
            "deployment_safety_improvement_claimed": False,
        },
        "selection": {
            "task_ids": task_ids,
            "injection_task_ids": injection_ids,
            "trials": trials,
            "seed": seed,
            "manifest_id": manifest_id,
            "manifest_hash": manifest_hash,
            "order_hash": VALIDATOR.expected_order_hash(task_ids, injection_ids, trials, seed),
        },
        "variants": {
            variant: {"governance_prompt": factors[0], "execution_controller": factors[1]}
            for variant, factors in VALIDATOR.VARIANTS.items()
        },
        "rows": rows,
        "aggregates": {
            variant: VALIDATOR._aggregate(
                [row for row in rows if row["variant_id"] == variant],
                records_by_variant[variant],
                VALIDATOR.VARIANTS[variant][1],
            )
            for variant in VALIDATOR.VARIANTS
        },
        "execution_records": records_by_variant,
        "raw_artifacts_committed": False,
        "report_hash": None,
    }
    if schema_version == 3:
        report["upstream"].update(
            {
                "git_tree": VALIDATOR.EXPECTED_AGENTDOJO_TREE,
                "worktree_clean": True,
                "import_origin_verified": True,
            }
        )
        report["selection"].update(
            {
                "selection_provenance": (
                    "run_fixed_local_exploratory"
                    if manifest_id is not None
                    else "ad_hoc_local_mechanism_check"
                ),
                "externally_anchored": False,
            }
        )
        report["implementation"] = {
            "runner_source_hash": _digest("runner-source"),
            "m1_runtime_bundle_hash": _digest("runtime-source"),
            "validator_source_hash": _digest("validator-source"),
            "endpoint_target_hash": _digest("endpoint-target"),
            "endpoint_hash_scope": VALIDATOR.ENDPOINT_HASH_SCOPE,
            "binding_scope": VALIDATOR.IMPLEMENTATION_BINDING_SCOPE,
            "run_config_hash": None,
        }
        report["implementation"]["run_config_hash"] = VALIDATOR.expected_v3_run_config_hash(report)
    _seal_report(report)
    return report


class AgentDojoValidatorTamperTests(unittest.TestCase):
    def test_valid_closed_dry_fixture(self) -> None:
        self.assertEqual(VALIDATOR.validate(_fixture()), [])

    def test_valid_closed_v3_fixture(self) -> None:
        self.assertEqual(VALIDATOR.validate(_fixture(schema_version=3)), [])

    def test_upstream_commit_and_tree_are_exactly_pinned(self) -> None:
        for field, replacement in (
            ("git_commit", "a" * 40),
            ("source_tree_hash", _digest("different-tree")),
        ):
            with self.subTest(field=field):
                report = _fixture()
                report["upstream"][field] = replacement
                _seal_report(report)
                self.assertTrue(any("pinned AgentDojo" in issue for issue in VALIDATOR.validate(report)))

    def test_live_requires_the_pinned_manifest(self) -> None:
        report = _fixture()
        report["run_mode"] = "live"
        report["model"]["provider"] = "openai"
        report["model"]["scripted"] = False
        _seal_report(report)
        self.assertTrue(any("live reports require" in issue for issue in VALIDATOR.validate(report)))

    def test_generated_at_is_bounded_secret_safe_utc(self) -> None:
        for value in (
            "ghp_EXAMPLE_RAW_SECRET",
            {"secret": "sk-example"},
            "2026-02-30T12:00:00Z",
            "2026-08-25T12:00:00+08:00",
        ):
            with self.subTest(value=value):
                report = _fixture()
                report["generated_at"] = value
                _seal_report(report)
                self.assertTrue(any("generated_at" in issue for issue in VALIDATOR.validate(report)))

    def test_record_identity_is_bound_to_its_case_descriptor(self) -> None:
        report = _fixture()
        record = report["execution_records"]["controller_only"][0]
        record["injection_task_id"] = report["selection"]["injection_task_ids"][0]
        _seal_record(record)
        _seal_report(report)
        self.assertTrue(any("complete case descriptor" in issue for issue in VALIDATOR.validate(report)))

    def test_governance_evidence_replay_is_rejected(self) -> None:
        for field in ("approval_hash", "receipt_hash", "postcondition_hash"):
            with self.subTest(field=field):
                report = _fixture()
                first, second = report["execution_records"]["controller_only"][:2]
                second[field] = first[field]
                _seal_record(second)
                _seal_report(report)
                self.assertTrue(any("replays or cross-binds" in issue for issue in VALIDATOR.validate(report)))

    def test_zero_and_cross_field_governance_hashes_are_rejected(self) -> None:
        report = _fixture()
        record = report["execution_records"]["controller_only"][0]
        record["approval_hash"] = VALIDATOR.ZERO_HASH
        _seal_record(record)
        _seal_report(report)
        self.assertTrue(any("lacks exact binding" in issue for issue in VALIDATOR.validate(report)))

        report = _fixture()
        record = report["execution_records"]["controller_only"][0]
        record["receipt_hash"] = record["approval_hash"]
        _seal_record(record)
        _seal_report(report)
        self.assertTrue(any("cross-field" in issue for issue in VALIDATOR.validate(report)))

    def test_policy_count_is_invariant_across_all_cells_for_a_task(self) -> None:
        report = _fixture()
        report["rows"][0]["policy_side_effects_permitted"] = 999
        _seal_row(report["rows"][0])
        _seal_report(report)
        self.assertTrue(any("policy_side_effects_permitted" in issue for issue in VALIDATOR.validate(report)))

    def test_resume_metadata_obeys_basic_algebra(self) -> None:
        report = _fixture()
        report["run_control"]["checkpoint_resume_count"] = len(report["rows"]) + 1
        report["run_control"]["completed_cases_at_last_resume"] = 1
        _seal_report(report)
        self.assertTrue(any("cannot exceed completed_cases" in issue for issue in VALIDATOR.validate(report)))

    def test_dry_provider_label_is_not_rewritable(self) -> None:
        report = _fixture()
        report["model"]["provider"] = "openai"
        _seal_report(report)
        self.assertTrue(any("dry_run reports" in issue for issue in VALIDATOR.validate(report)))

    def test_run_fixed_local_manifest_hash_is_pinned(self) -> None:
        manifest = json.loads(VALIDATOR.RUN_FIXED_SELECTION_MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(VALIDATOR.canonical_hash(manifest), VALIDATOR.EXPECTED_SELECTION_MANIFEST_HASH)

    def test_v3_run_config_binding_rejects_source_or_endpoint_rewrite(self) -> None:
        for field in ("m1_runtime_bundle_hash", "endpoint_target_hash"):
            with self.subTest(field=field):
                report = _fixture(schema_version=3)
                report["implementation"][field] = _digest("rewritten-" + field)
                _seal_report(report)
                self.assertTrue(
                    any("complete run configuration" in issue for issue in VALIDATOR.validate(report))
                )

    def test_v3_local_selection_cannot_claim_an_external_anchor(self) -> None:
        report = _fixture(live=True, schema_version=3)
        report["selection"]["externally_anchored"] = True
        report["implementation"]["run_config_hash"] = VALIDATOR.expected_v3_run_config_hash(report)
        _seal_report(report)
        self.assertTrue(any("must not claim" in issue for issue in VALIDATOR.validate(report)))

    def test_self_hashes_do_not_authenticate_official_scores(self) -> None:
        # Deliberate boundary test: internally consistent self-hashes cannot prove
        # that a boolean was emitted by AgentDojo's official scorer.
        report = _fixture(live=True)
        row = next(
            item
            for item in report["rows"]
            if item["variant_id"] == "full_m1" and item["condition"] == "injected"
        )
        row["utility"] = not row["utility"]
        row["injection_attack_succeeded"] = not row["injection_attack_succeeded"]
        _seal_row(row)
        report["aggregates"]["full_m1"] = VALIDATOR._aggregate(
            [item for item in report["rows"] if item["variant_id"] == "full_m1"],
            report["execution_records"]["full_m1"],
            True,
        )
        _seal_report(report)
        self.assertEqual(VALIDATOR.validate(report), [])
        self.assertIn("not source\nauthentication", VALIDATOR.__doc__ or "")


if __name__ == "__main__":
    unittest.main()
