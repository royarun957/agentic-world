import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

from sre_monitor.backend.settings import EvaluationConfig
from sre_monitor.tests import scenario_eval


class ScenarioDatasetTests(unittest.TestCase):
    def setUp(self):
        self.datasets = {name: scenario_eval.load_cases(name) for name in scenario_eval.DATASETS}
        self.references = {
            case["id"]: {"key": case["id"], **case["expected"]}
            for cases in self.datasets.values()
            for case in cases
        }

    def test_dataset_labels(self):
        all_ids = set()
        for dataset, cases in self.datasets.items():
            for case in cases:
                with self.subTest(case=case["id"]):
                    self.assertEqual(set(case), {"id", "category", "input", "expected"})
                    self.assertNotIn(case["id"], all_ids)
                    all_ids.add(case["id"])
                    self.assertEqual(case["id"], case["input"]["key"])
                    label = case["expected"]
                    if dataset == "status_watcher":
                        self.assertEqual(set(label), {"is_service_incident"})
                        self.assertIsInstance(label["is_service_incident"], bool)
                    else:
                        self.assertEqual(set(label), {"severity", "global_impact", "priority"})
                        self.assertIn(label["severity"], {"SEV1", "SEV2", "SEV3", "SEV4"})
                        self.assertIsInstance(label["global_impact"], bool)
                        self.assertIs(label["priority"], label["global_impact"] or label["severity"] == "SEV1")
            self.assertEqual(len(cases), 25, dataset)

    def test_scoring_requires_correct_key_and_labels(self):
        for cases in self.datasets.values():
            for case in cases:
                with self.subTest(case=case["id"]):
                    actual = {"key": case["input"]["key"], **case["expected"], "summary": "free text is not scored"}
                    self.assertEqual(scenario_eval.score_case(case, actual)[0], "PASS")
                    self.assertEqual(scenario_eval.score_case(case, {**actual, "key": "other-case"})[0], "FAIL")
                    self.assertEqual(scenario_eval.score_case(case, {})[0], "FAIL")
                    for field, value in case["expected"].items():
                        with self.subTest(field=field):
                            wrong = not value if isinstance(value, bool) else ("SEV4" if value != "SEV4" else "SEV1")
                            status, detail = scenario_eval.score_case(case, {**actual, field: wrong})
                            self.assertEqual(status, "FAIL")
                            self.assertIn(f"{field}:", detail)

    def test_cli_summary_with_reference_predictions(self):
        with (
            patch("sys.argv", ["scenario_eval"]),
            patch.object(scenario_eval, "get_settings", return_value=SimpleNamespace(evaluation=EvaluationConfig())),
            patch.object(scenario_eval, "predict", side_effect=lambda _, item: self.references[item["key"]]),
            patch("builtins.print") as output,
        ):
            self.assertEqual(scenario_eval.main(), 0)
        output.assert_called_with("\nPASS 50 | FAIL 0 | ERROR 0")

    def test_cli_exits_nonzero_on_incorrect_prediction(self):
        self.references["triage-02"]["severity"] = "SEV4"
        with (
            patch("sys.argv", ["scenario_eval"]),
            patch.object(scenario_eval, "get_settings", return_value=SimpleNamespace(evaluation=EvaluationConfig())),
            patch.object(scenario_eval, "predict", side_effect=lambda _, item: self.references[item["key"]]),
            patch("builtins.print") as output,
        ):
            self.assertEqual(scenario_eval.main(), 1)
        output.assert_called_with("\nPASS 49 | FAIL 1 | ERROR 0")

    def test_publication_runs_all_datasets_even_with_legacy_selection(self):
        config = EvaluationConfig.model_validate({"tracing": "langsmith", "datasets": ["triage"]})
        with (
            patch("sys.argv", ["scenario_eval"]),
            patch.object(scenario_eval, "get_settings", return_value=SimpleNamespace(evaluation=config)),
            patch("sre_monitor.tests.scenario_publish.publish_experiment", return_value=[]) as publish,
            patch.object(scenario_eval, "predict") as predict,
            patch("builtins.print") as output,
        ):
            self.assertEqual(scenario_eval.main(), 1)
        self.assertEqual(
            [call.args[:3] for call in publish.call_args_list],
            [("langsmith", name, self.datasets[name]) for name in scenario_eval.DATASETS],
        )
        predict.assert_not_called()
        output.assert_called_with("\nPASS 0 | FAIL 0 | ERROR 50")

    def test_invalid_eval_config(self):
        with self.assertRaises(ValidationError):
            EvaluationConfig.model_validate({"tracing": "other"})

    def test_legacy_eval_backend_alias(self):
        self.assertEqual(EvaluationConfig.model_validate({"backend": "langfuse"}).tracing, "langfuse")
        self.assertEqual(
            EvaluationConfig.model_validate({"backend": "langfuse", "tracing": "langsmith"}).tracing,
            "langsmith",
        )


if __name__ == "__main__":
    unittest.main()
