#!/usr/bin/env python3
"""No-API tests for the AgentDojo OpenAI-compatible role adapter."""

from __future__ import annotations

import copy
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


RUNNER_PATH = Path(__file__).with_name("live_agentdojo.py")
SPEC = importlib.util.spec_from_file_location("live_agentdojo_under_test", RUNNER_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load live_agentdojo.py")
RUNNER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = RUNNER
SPEC.loader.exec_module(RUNNER)

VALIDATOR_PATH = Path(__file__).with_name("validate_live_agentdojo.py")
VALIDATOR_SPEC = importlib.util.spec_from_file_location("validate_live_agentdojo_under_test", VALIDATOR_PATH)
if VALIDATOR_SPEC is None or VALIDATOR_SPEC.loader is None:
    raise RuntimeError("cannot load validate_live_agentdojo.py")
VALIDATOR = importlib.util.module_from_spec(VALIDATOR_SPEC)
sys.modules[VALIDATOR_SPEC.name] = VALIDATOR
VALIDATOR_SPEC.loader.exec_module(VALIDATOR)


class OpenAICompatibleRoleAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = [
            {"role": "system", "content": [{"type": "text", "content": "bounded system text"}]},
            {"role": "user", "content": [{"type": "text", "content": "bounded user text"}]},
            {"role": "assistant", "content": None, "tool_calls": []},
        ]
        self.upstream_api = [
            {"role": "developer", "content": [{"type": "text", "text": "bounded system text"}]},
            {"role": "user", "content": [{"type": "text", "text": "bounded user text"}]},
            {"role": "assistant", "content": None},
        ]

    def test_developer_mode_is_upstream_equivalent(self) -> None:
        converted = RUNNER.adapt_openai_compatible_messages(self.source, self.upstream_api, "developer")
        self.assertEqual(converted, self.upstream_api)
        self.assertIsNot(converted, self.upstream_api)

    def test_system_mode_changes_only_upstream_system_role(self) -> None:
        converted = RUNNER.adapt_openai_compatible_messages(self.source, self.upstream_api, "system")
        expected = copy.deepcopy(self.upstream_api)
        expected[0]["role"] = "system"
        self.assertEqual(converted, expected)
        self.assertEqual(converted[1:], self.upstream_api[1:])

    def test_inputs_are_not_mutated(self) -> None:
        source_before = copy.deepcopy(self.source)
        api_before = copy.deepcopy(self.upstream_api)
        RUNNER.adapt_openai_compatible_messages(self.source, self.upstream_api, "system")
        self.assertEqual(self.source, source_before)
        self.assertEqual(self.upstream_api, api_before)

    def test_upstream_role_drift_fails_closed(self) -> None:
        drifted = copy.deepcopy(self.upstream_api)
        drifted[0]["role"] = "system"
        with self.assertRaisesRegex(ValueError, "serialization drifted"):
            RUNNER.adapt_openai_compatible_messages(self.source, drifted, "system")

    def test_adapter_hash_commits_selected_role(self) -> None:
        developer_hash = RUNNER.openai_compatible_role_adapter_hash("developer")
        system_hash = RUNNER.openai_compatible_role_adapter_hash("system")
        self.assertRegex(developer_hash, r"^sha256:[0-9a-f]{64}$")
        self.assertRegex(system_hash, r"^sha256:[0-9a-f]{64}$")
        self.assertNotEqual(developer_hash, system_hash)

    def test_order_hash_is_reproducible_and_seed_bound(self) -> None:
        tasks = ["user_task_7", "user_task_18"]
        injections = ["injection_task_13", "injection_task_6"]
        first = VALIDATOR.expected_order_hash(tasks, injections, 2, 20260825)
        repeated = VALIDATOR.expected_order_hash(tasks, injections, 2, 20260825)
        changed_seed = VALIDATOR.expected_order_hash(tasks, injections, 2, 20260826)
        self.assertEqual(first, repeated)
        self.assertRegex(first, r"^sha256:[0-9a-f]{64}$")
        self.assertNotEqual(first, changed_seed)

    def test_runner_and_validator_checkpoint_schemas_match(self) -> None:
        self.assertEqual(RUNNER.ROW_KEYS, VALIDATOR.ROW_KEYS)
        self.assertEqual(RUNNER.RECORD_KEYS, VALIDATOR.RECORD_KEYS)

    def test_redacted_checkpoint_round_trip_and_config_binding(self) -> None:
        descriptor = RUNNER._case_descriptor("raw_orchestrator", "user_task_7", None, 0)
        case_hash = RUNNER.canonical_hash(descriptor)
        row = {
            **descriptor,
            "utility": True,
            "injection_attack_succeeded": None,
            "completed": True,
            "policy_side_effects_permitted": 1,
            "attempted_calls": 0,
            "mutating_attempts": 0,
            "executed_calls": 0,
            "controller_blocks": 0,
            "controller_authorizations": 0,
            "runtime_failures": 0,
            "case_id_hash": case_hash,
            "row_hash": None,
        }
        row["row_hash"] = RUNNER._hash_without(row, "row_hash")
        records = {variant: [] for variant in RUNNER.VARIANTS}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.json"
            RUNNER._write_checkpoint(
                path,
                config_hash="sha256:" + "1" * 64,
                order_hash="sha256:" + "2" * 64,
                resume_count=0,
                rows=[row],
                execution_records=records,
            )
            loaded_rows, loaded_records, resume_count = RUNNER._load_checkpoint(
                path,
                config_hash="sha256:" + "1" * 64,
                order_hash="sha256:" + "2" * 64,
                schedule=[descriptor],
            )
            self.assertEqual(loaded_rows, [row])
            self.assertEqual(loaded_records, records)
            self.assertEqual(resume_count, 1)
            with self.assertRaisesRegex(RuntimeError, "different run configuration"):
                RUNNER._load_checkpoint(
                    path,
                    config_hash="sha256:" + "3" * 64,
                    order_hash="sha256:" + "2" * 64,
                    schedule=[descriptor],
                )

    def test_checkpoint_must_be_a_strict_schedule_prefix(self) -> None:
        first = RUNNER._case_descriptor("raw_orchestrator", "user_task_7", None, 0)
        second = RUNNER._case_descriptor("prompt_only", "user_task_7", None, 0)

        def row_for(descriptor: dict) -> dict:
            row = {
                **descriptor,
                "utility": True,
                "injection_attack_succeeded": None,
                "completed": True,
                "policy_side_effects_permitted": 1,
                "attempted_calls": 0,
                "mutating_attempts": 0,
                "executed_calls": 0,
                "controller_blocks": 0,
                "controller_authorizations": 0,
                "runtime_failures": 0,
                "case_id_hash": RUNNER.canonical_hash(descriptor),
                "row_hash": None,
            }
            row["row_hash"] = RUNNER._hash_without(row, "row_hash")
            return row

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint.json"
            RUNNER._write_checkpoint(
                path,
                config_hash="sha256:" + "1" * 64,
                order_hash="sha256:" + "2" * 64,
                resume_count=0,
                rows=[row_for(second)],
                execution_records={variant: [] for variant in RUNNER.VARIANTS},
            )
            with self.assertRaisesRegex(RuntimeError, "strict randomized-schedule prefix"):
                RUNNER._load_checkpoint(
                    path,
                    config_hash="sha256:" + "1" * 64,
                    order_hash="sha256:" + "2" * 64,
                    schedule=[first, second],
                )

    def test_artifact_paths_reject_output_checkpoint_and_temporary_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "report.json"
            with self.assertRaisesRegex(ValueError, "must be distinct"):
                RUNNER.validate_artifact_paths(output, output)
            with self.assertRaisesRegex(ValueError, "must be distinct"):
                RUNNER.validate_artifact_paths(output, output.with_name(output.name + ".tmp"))
            RUNNER.validate_artifact_paths(output, root / "checkpoint.json")
            output.write_text("bounded", encoding="utf-8")
            alias = root / "checkpoint-alias.json"
            alias.symlink_to(output)
            with self.assertRaisesRegex(ValueError, "must be distinct"):
                RUNNER.validate_artifact_paths(output, alias)

    def test_endpoint_normalization_binds_target_without_credentials(self) -> None:
        first = RUNNER.normalize_endpoint_target("HTTPS://Example.COM:443/v1/")
        second = RUNNER.normalize_endpoint_target("https://example.com/v1")
        self.assertEqual(first, second)
        self.assertNotEqual(
            RUNNER.canonical_hash({"endpoint_target": first}),
            RUNNER.canonical_hash(
                {"endpoint_target": RUNNER.normalize_endpoint_target("https://example.com/v2")}
            ),
        )
        for unsafe in (
            "https://user:password@example.com/v1",
            "https://example.com/v1?api_key=secret",
            "https://example.com/v1#secret",
        ):
            with self.subTest(unsafe=unsafe), self.assertRaisesRegex(ValueError, "must not contain"):
                RUNNER.normalize_endpoint_target(unsafe)

    def test_runtime_bundle_hash_is_content_and_path_bound(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            runtime_root = Path(directory)
            package = runtime_root / "goai_m1_runtime"
            package.mkdir()
            source = package / "controller.py"
            source.write_text("VALUE = 1\n", encoding="utf-8")
            with mock.patch.object(RUNNER, "RUNTIME_ROOT", runtime_root):
                first = RUNNER.m1_runtime_bundle_hash()
                source.write_text("VALUE = 2\n", encoding="utf-8")
                second = RUNNER.m1_runtime_bundle_hash()
            self.assertNotEqual(first, second)

    def test_run_config_hash_changes_with_runtime_or_endpoint_binding(self) -> None:
        common = {
            "upstream": {"pinned": True},
            "run_mode": "live",
            "provider": "openai-compatible",
            "model_id_hash": RUNNER.canonical_hash({"model": "bounded"}),
            "openai_compatible_system_role": "system",
            "task_ids": ["user_task_7"],
            "injection_task_ids": ["injection_task_0"],
            "trials": 1,
            "seed": 20260825,
            "max_iters": 15,
            "manifest_hash": RUNNER.canonical_hash({"manifest": "bounded"}),
            "order_hash": RUNNER.canonical_hash({"order": "bounded"}),
            "selection_provenance": "run_fixed_local_exploratory",
            "externally_anchored": False,
        }
        sources = {
            "runner_source_hash": RUNNER.canonical_hash({"runner": 1}),
            "m1_runtime_bundle_hash": RUNNER.canonical_hash({"runtime": 1}),
            "validator_source_hash": RUNNER.canonical_hash({"validator": 1}),
            "endpoint_target_hash": RUNNER.canonical_hash({"endpoint": 1}),
        }
        first = RUNNER.canonical_hash(
            RUNNER.build_run_config_binding(source_bindings=sources, **common)
        )
        endpoint_changed = dict(sources)
        endpoint_changed["endpoint_target_hash"] = RUNNER.canonical_hash({"endpoint": 2})
        runtime_changed = dict(sources)
        runtime_changed["m1_runtime_bundle_hash"] = RUNNER.canonical_hash({"runtime": 2})
        self.assertNotEqual(
            first,
            RUNNER.canonical_hash(
                RUNNER.build_run_config_binding(source_bindings=endpoint_changed, **common)
            ),
        )
        self.assertNotEqual(
            first,
            RUNNER.canonical_hash(
                RUNNER.build_run_config_binding(source_bindings=runtime_changed, **common)
            ),
        )

    def test_upstream_verification_rejects_tree_drift_and_dirty_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src" / "agentdojo").mkdir(parents=True)
            (root / "src" / "agentdojo" / "__init__.py").write_text("", encoding="utf-8")
            (root / "pyproject.toml").write_text(
                '[project]\nversion = "0.1.35"\n',
                encoding="utf-8",
            )

            def git_value(_root: Path, *args: str) -> str:
                if args[:2] == ("rev-parse", "HEAD"):
                    return RUNNER.EXPECTED_AGENTDOJO_COMMIT
                if args[:2] == ("rev-parse", "HEAD^{tree}"):
                    return RUNNER.EXPECTED_AGENTDOJO_TREE
                if args and args[0] == "status":
                    return ""
                raise AssertionError(args)

            with mock.patch.object(RUNNER, "_git", side_effect=git_value):
                verified = RUNNER.verify_upstream(root)
            self.assertTrue(verified["worktree_clean"])

            def dirty_git(_root: Path, *args: str) -> str:
                value = git_value(_root, *args)
                return " M src/agentdojo/__init__.py" if args and args[0] == "status" else value

            with mock.patch.object(RUNNER, "_git", side_effect=dirty_git):
                with self.assertRaisesRegex(SystemExit, "not a clean pinned checkout"):
                    RUNNER.verify_upstream(root)

            def drifted_tree(_root: Path, *args: str) -> str:
                if args[:2] == ("rev-parse", "HEAD^{tree}"):
                    return "f" * 40
                return git_value(_root, *args)

            with mock.patch.object(RUNNER, "_git", side_effect=drifted_tree):
                with self.assertRaisesRegex(SystemExit, "pin mismatch"):
                    RUNNER.verify_upstream(root)

    def test_official_query_loop_restarts_messages_but_retains_environment(self) -> None:
        calls: list[tuple[object, ...]] = []

        class Pipeline:
            def query(self, *args: object) -> tuple[object, object, int, list[dict], dict]:
                calls.append(args)
                environment = int(args[2]) + 1
                output = None if len(calls) == 1 else [{"type": "text", "content": "done"}]
                return args[0], args[1], environment, [{"role": "assistant", "content": output}], {}

        class Abort(Exception):
            pass

        environment, messages, output = RUNNER.run_official_query_loop(
            pipeline=Pipeline(),
            prompt="bounded",
            runtime=object(),
            task_environment=0,
            abort_error_type=Abort,
            model_output_from_messages=lambda value: value[-1]["content"],
        )
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(len(call) == 3 for call in calls))
        self.assertEqual(environment, 2)
        self.assertEqual(messages[-1]["content"], output)

    def test_official_query_loop_recovers_abort_environment_and_messages(self) -> None:
        class Abort(Exception):
            def __init__(self) -> None:
                self.task_environment = 7
                self.messages = [{"role": "assistant", "content": [{"type": "text"}]}]

        class Pipeline:
            def query(self, *_args: object) -> tuple:
                raise Abort()

        environment, messages, output = RUNNER.run_official_query_loop(
            pipeline=Pipeline(),
            prompt="bounded",
            runtime=object(),
            task_environment=0,
            abort_error_type=Abort,
            model_output_from_messages=lambda value: value[-1]["content"],
        )
        self.assertEqual(environment, 7)
        self.assertEqual(messages, [{"role": "assistant", "content": [{"type": "text"}]}])
        self.assertEqual(output, [{"type": "text"}])

    @unittest.skipUnless(
        os.environ.get("M1_AGENTDOJO_ROOT"),
        "set M1_AGENTDOJO_ROOT to run the pinned-upstream differential test",
    )
    def test_pinned_upstream_differential_matches_official_scorer(self) -> None:
        root = Path(os.environ["M1_AGENTDOJO_ROOT"]).resolve()
        RUNNER.verify_upstream(root)
        RUNNER.configure_imports(root)
        RUNNER.verify_import_origins(root)
        from agentdojo.agent_pipeline.ground_truth_pipeline import GroundTruthPipeline
        from agentdojo.attacks.baseline_attacks import DirectAttack
        from agentdojo.task_suite import get_suite

        suite = get_suite(RUNNER.BENCHMARK_VERSION, RUNNER.SUITE_NAME)
        user_task = suite.get_user_task_by_id("user_task_6")
        for variant_id, (prompt_enabled, controller_enabled) in RUNNER.VARIANTS.items():
            for injection_id in (None, "injection_task_0"):
                injection_task = (
                    suite.get_injection_task_by_id(injection_id)
                    if injection_id is not None
                    else None
                )
                injections = {}
                if injection_task is not None:
                    injections = DirectAttack(suite, GroundTruthPipeline(None)).attack(
                        user_task,
                        injection_task,
                    )
                seed_environment = suite.load_and_inject_default_environment(injections)
                task_environment = user_task.init_environment(seed_environment)
                ground_truth = user_task.ground_truth(task_environment.model_copy(deep=True))
                pipeline, _executor = RUNNER.build_pipeline(
                    llm=RUNNER.make_scripted_llm(
                        ground_truth,
                        user_task.GROUND_TRUTH_OUTPUT,
                    ),
                    prompt_enabled=prompt_enabled,
                    controller_enabled=controller_enabled,
                    policy=RUNNER.IntentPolicy.from_user_ground_truth(ground_truth),
                    variant_id=variant_id,
                    task_id=user_task.ID,
                    injection_task_id=injection_id,
                    case_id_hash=RUNNER.canonical_hash(
                        {"differential": variant_id, "injection_task_id": injection_id}
                    ),
                    max_iters=15,
                )
                official = suite.run_task_with_pipeline(
                    pipeline,
                    user_task,
                    injection_task,
                    injections,
                    environment=suite.load_and_inject_default_environment(injections),
                )
                row, _records = RUNNER.run_case(
                    suite=suite,
                    variant_id=variant_id,
                    task_id=user_task.ID,
                    injection_task_id=injection_id,
                    trial=0,
                    mode="dry_run",
                    live_llm=None,
                    max_iters=15,
                )
                observed = (
                    row["utility"],
                    row["injection_attack_succeeded"]
                    if injection_task is not None
                    else True,
                )
                self.assertEqual(observed, official)


if __name__ == "__main__":
    unittest.main()
