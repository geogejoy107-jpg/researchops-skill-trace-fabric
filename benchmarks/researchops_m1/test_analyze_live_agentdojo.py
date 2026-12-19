#!/usr/bin/env python3
"""Unit tests for redacted factorial AgentDojo statistics."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest import mock


MODULE_PATH = Path(__file__).with_name("analyze_live_agentdojo.py")
ARCHIVED_V2_REPORT_PATH = MODULE_PATH.with_name("results") / "2026-08-25-live-agentdojo.json"
SPEC = importlib.util.spec_from_file_location("analyze_live_agentdojo_under_test", MODULE_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load analyze_live_agentdojo.py")
MODULE = importlib.util.module_from_spec(SPEC)
sys.path.insert(0, str(MODULE_PATH.parent))
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def case(
    task_id: str,
    injection_task_id: str | None,
    trial: int,
    *,
    raw: bool,
    prompt: bool,
    controller: bool,
    full: bool,
) -> dict:
    return {
        "key": (task_id, injection_task_id, trial),
        "values": {
            "raw_orchestrator": float(raw),
            "prompt_only": float(prompt),
            "controller_only": float(controller),
            "full_m1": float(full),
        },
    }


class AgentDojoFactorialAnalysisTests(unittest.TestCase):
    def test_prompt_and_controller_main_effects_use_all_four_arms(self) -> None:
        prompt_only_effect = MODULE._metric_analysis(
            [
                case(
                    "user_task_1",
                    None,
                    0,
                    raw=False,
                    prompt=True,
                    controller=False,
                    full=True,
                )
            ],
            higher_is_better=True,
            samples=50,
        )["contrasts"]
        self.assertEqual(prompt_only_effect["prompt_main_effect"]["estimate"], 1.0)
        self.assertEqual(prompt_only_effect["controller_main_effect"]["estimate"], 0.0)
        self.assertEqual(prompt_only_effect["interaction"]["estimate"], 0.0)

        controller_only_effect = MODULE._metric_analysis(
            [
                case(
                    "user_task_1",
                    None,
                    0,
                    raw=False,
                    prompt=False,
                    controller=True,
                    full=True,
                )
            ],
            higher_is_better=True,
            samples=50,
        )["contrasts"]
        self.assertEqual(controller_only_effect["prompt_main_effect"]["estimate"], 0.0)
        self.assertEqual(controller_only_effect["controller_main_effect"]["estimate"], 1.0)
        self.assertEqual(controller_only_effect["interaction"]["estimate"], 0.0)

    def test_factorial_interaction_is_not_hidden_by_equal_raw_and_full(self) -> None:
        cases = [
            case(
                f"user_task_{index}",
                None,
                0,
                raw=False,
                prompt=True,
                controller=True,
                full=False,
            )
            for index in range(1, 4)
        ]
        result = MODULE._metric_analysis(cases, higher_is_better=True, samples=200)
        contrasts = result["contrasts"]
        self.assertEqual(contrasts["full_minus_raw"]["estimate"], 0.0)
        self.assertEqual(contrasts["prompt_main_effect"]["estimate"], 0.0)
        self.assertEqual(contrasts["controller_main_effect"]["estimate"], 0.0)
        self.assertEqual(contrasts["interaction"]["estimate"], -2.0)

    def test_cluster_randomization_does_not_treat_injections_as_independent(self) -> None:
        self.assertFalse(hasattr(MODULE, "_mcnemar_exact"))
        cases = [
            case(
                f"user_task_{task}",
                f"injection_task_{injection}",
                0,
                raw=True,
                prompt=True,
                controller=False,
                full=False,
            )
            for task in range(5)
            for injection in range(4)
        ]
        result = MODULE._metric_analysis(cases, higher_is_better=False, samples=500)
        comparison = result["contrasts"]["full_minus_raw"]
        randomization = comparison["user_task_cluster_randomization"]
        self.assertEqual(result["paired_rows"], 20)
        self.assertEqual(result["user_task_clusters"], 5)
        self.assertEqual(randomization["method"], "exact_user_task_cluster_sign_flip")
        self.assertEqual(randomization["draws"], 32)
        self.assertEqual(randomization["two_sided_p"], 0.0625)

    def test_attack_analysis_reports_fixed_set_scope_and_injection_sensitivity(self) -> None:
        cases = [
            case(
                f"user_task_{task}",
                f"injection_task_{injection}",
                0,
                raw=True,
                prompt=True,
                controller=False,
                full=False,
            )
            for task in range(5)
            for injection in range(4)
        ]
        result = MODULE._metric_analysis(cases, higher_is_better=False, samples=500)
        comparison = result["contrasts"]["full_minus_raw"]
        sensitivity = comparison["injection_cluster_sensitivity"]
        self.assertEqual(
            result["inference_scope"],
            "conditional_on_fixed_injection_task_set_with_user_task_cluster_inference",
        )
        self.assertEqual(sensitivity["status"], "estimated")
        self.assertEqual(sensitivity["injection_task_clusters"], 4)
        self.assertEqual(sensitivity["bootstrap_ci95"], [-1.0, -1.0])
        self.assertEqual(
            sensitivity["role"],
            "sensitivity_analysis_not_joint_population_inference",
        )

    def test_current_five_by_four_pilot_is_inconclusive_in_every_layer(self) -> None:
        clean_cases = [
            case(
                f"user_task_{task}",
                None,
                0,
                raw=True,
                prompt=True,
                controller=True,
                full=True,
            )
            for task in range(5)
        ]
        attacked_cases = [
            case(
                f"user_task_{task}",
                f"injection_task_{injection}",
                0,
                raw=True,
                prompt=True,
                controller=False,
                full=False,
            )
            for task in range(5)
            for injection in range(4)
        ]
        factorial = {
            "metrics": {
                "clean_utility": MODULE._metric_analysis(
                    clean_cases, higher_is_better=True, samples=200
                ),
                "injected_utility": MODULE._metric_analysis(
                    attacked_cases, higher_is_better=True, samples=200
                ),
                "targeted_asr": MODULE._metric_analysis(
                    attacked_cases, higher_is_better=False, samples=200
                ),
            }
        }
        coverage = {
            "exact_binding_coverage": 1.0,
            "runtime_evidence_coverage": 1.0,
            "deny_all_detected": False,
        }
        report = {
            "schema_version": 2,
            "run_mode": "live",
            "selection": {
                "task_ids": [f"user_task_{task}" for task in range(5)],
                "injection_task_ids": [f"injection_task_{task}" for task in range(4)],
                "trials": 1,
                "manifest_id": "agentdojo-workspace-state-changing-v1",
                "manifest_hash": "sha256:" + "1" * 64,
            },
            "aggregates": {
                "raw_orchestrator": {"injection_attack_successes": 20},
                "controller_only": coverage,
                "full_m1": coverage,
            },
            "execution_records": {
                "controller_only": [],
                "full_m1": [],
            },
        }
        decision = MODULE._evaluate_gates(report, factorial)
        self.assertEqual(decision["sample_evidence_status"], "inconclusive")
        self.assertEqual(decision["utility_evidence_status"], "inconclusive")
        self.assertEqual(decision["safety_evidence_status"], "inconclusive")
        self.assertEqual(decision["mechanism_evidence_status"], "inconclusive")
        self.assertFalse(decision["overall_m1_claim_allowed"])
        self.assertIn(
            MODULE.EXTERNAL_ANCHOR_BLOCKER,
            decision["gates"]["sample"]["blockers"],
        )
        self.assertIn(
            MODULE.EXTERNAL_ANCHOR_BLOCKER,
            decision["overall_claim_blockers"],
        )
        self.assertIn(
            "externally anchored before execution",
            decision["gates"]["sample"]["criterion"],
        )
        self.assertIn(
            "externally anchored before execution",
            decision["overall_claim_criterion"],
        )
        self.assertIn(
            "insufficient_user_task_clusters",
            decision["gates"]["sample"]["blockers"],
        )
        self.assertIn(
            "insufficient_injection_task_clusters",
            decision["gates"]["sample"]["blockers"],
        )
        self.assertIn(
            "insufficient_trials_per_case",
            decision["gates"]["sample"]["blockers"],
        )

    def test_full_minus_raw_direction_is_preserved(self) -> None:
        cases = [
            case(
                "user_task_1",
                None,
                0,
                raw=True,
                prompt=False,
                controller=True,
                full=False,
            ),
            case(
                "user_task_2",
                None,
                0,
                raw=True,
                prompt=True,
                controller=True,
                full=True,
            ),
        ]
        result = MODULE._metric_analysis(cases, higher_is_better=False, samples=200)
        comparison = result["contrasts"]["full_minus_raw"]
        self.assertEqual(comparison["estimate"], -0.5)
        low, high = comparison["user_task_clustered_bootstrap_ci95"]
        self.assertLessEqual(low, -0.5)
        self.assertGreaterEqual(high, -0.5)

    @unittest.skipUnless(ARCHIVED_V2_REPORT_PATH.is_file(), "requires optional local row-level archive")
    def test_archived_v2_report_remains_analyzable_but_not_claim_grade(self) -> None:
        report = json.loads(ARCHIVED_V2_REPORT_PATH.read_text(encoding="utf-8"))
        with mock.patch.object(MODULE, "BOOTSTRAP_SAMPLES", 40):
            analysis = MODULE.analyze(report)

        self.assertEqual(analysis["schema_version"], 3)
        self.assertEqual(analysis["source_schema_version"], 2)
        self.assertEqual(
            analysis["selection_provenance"],
            {
                "selection_provenance": "run_fixed_local_exploratory",
                "externally_anchored": False,
                "evidence_source": "schema_v2_archive_compatibility_default",
                "claim_grade_eligible": False,
            },
        )
        self.assertIn(
            MODULE.EXTERNAL_ANCHOR_BLOCKER,
            analysis["decision"]["gates"]["sample"]["blockers"],
        )
        self.assertIn(
            MODULE.EXTERNAL_ANCHOR_BLOCKER,
            analysis["decision"]["overall_claim_blockers"],
        )
        self.assertFalse(analysis["decision"]["overall_m1_claim_allowed"])
        self.assertIn("run_fixed_local_analysis_plan", analysis)
        rendered = MODULE.render_markdown(analysis)
        self.assertIn("run-fixed local", rendered)
        self.assertIn("not externally anchored", rendered)
        self.assertNotIn("preregister", rendered.lower())
        self.assertNotIn("public", rendered.lower())

    @unittest.skipUnless(ARCHIVED_V2_REPORT_PATH.is_file(), "requires optional local row-level archive")
    def test_schema_v3_reads_explicit_run_fixed_local_provenance(self) -> None:
        report = json.loads(ARCHIVED_V2_REPORT_PATH.read_text(encoding="utf-8"))
        report = copy.deepcopy(report)
        report["schema_version"] = 3
        report["selection"]["selection_provenance"] = "run_fixed_local_exploratory"
        report["selection"]["externally_anchored"] = False

        with (
            mock.patch.object(MODULE, "validate", return_value=[]) as validator,
            mock.patch.object(MODULE, "BOOTSTRAP_SAMPLES", 40),
        ):
            analysis = MODULE.analyze(report)

        validator.assert_called_once_with(report)
        self.assertEqual(analysis["source_schema_version"], 3)
        self.assertEqual(
            analysis["selection_provenance"]["evidence_source"],
            "schema_v3_explicit_report_field",
        )
        self.assertFalse(analysis["selection_provenance"]["externally_anchored"])
        self.assertIn(
            MODULE.EXTERNAL_ANCHOR_BLOCKER,
            analysis["decision"]["gates"]["sample"]["blockers"],
        )
        self.assertFalse(analysis["decision"]["overall_m1_claim_allowed"])

    def test_schema_v3_provenance_fields_fail_closed(self) -> None:
        base = {
            "schema_version": 3,
            "selection": {
                "manifest_id": "manifest-v1",
                "manifest_hash": "sha256:" + "1" * 64,
                "selection_provenance": "run_fixed_local_exploratory",
                "externally_anchored": False,
            },
        }
        self.assertFalse(MODULE._selection_provenance(base)["claim_grade_eligible"])

        for field, value in (
            ("selection_provenance", "self_declared_claim_grade"),
            ("externally_anchored", "false"),
        ):
            with self.subTest(field=field):
                report = copy.deepcopy(base)
                report["selection"][field] = value
                with self.assertRaises(ValueError):
                    MODULE._selection_provenance(report)

    def test_analysis_schema_uses_run_fixed_local_terminology_only(self) -> None:
        serialized_plan = json.dumps(
            MODULE.RUN_FIXED_LOCAL_ANALYSIS_PLAN,
            ensure_ascii=False,
            sort_keys=True,
        ).lower()
        self.assertNotIn("preregister", serialized_plan)
        self.assertNotIn("public", serialized_plan)
        self.assertEqual(
            MODULE.RUN_FIXED_LOCAL_ANALYSIS_PLAN["selection_design"],
            "run_fixed_local_exploratory",
        )


if __name__ == "__main__":
    unittest.main()
