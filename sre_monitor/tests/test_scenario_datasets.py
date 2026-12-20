import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from pydantic import ValidationError

from sre_monitor.backend import settings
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

    def test_scenario_prediction_uses_separate_model(self):
        from sre_monitor.backend.agents import WatchReport

        config = settings.Settings.model_validate({
            "services": [],
            "llm": {"provider": "openai", "openai_model": "workflow-model", "reasoning_effort": "none"},
            "evaluation": {"llm": {"provider": "openai", "openai_model": "eval-model"}},
        })
        case = self.datasets["status_watcher"][0]
        workflow_model, eval_model = Mock(), Mock()
        eval_model.with_structured_output.return_value.invoke.return_value = WatchReport.model_validate({
            "reports": [{**self.references[case["id"]], "summary": "API outage", "affected": ["Core API"]}],
        })
        settings.get_llm.cache_clear()
        self.addCleanup(settings.get_llm.cache_clear)
        with (
            patch.object(settings, "get_settings", return_value=config),
            patch("langchain_openai.ChatOpenAI", side_effect=[workflow_model, eval_model]) as build,
        ):
            self.assertIs(settings.get_llm(), workflow_model)
            actual = scenario_eval.predict("status_watcher", case["input"])
            self.assertEqual(settings.model_label(evaluation=True), "openai:eval-model")
            self.assertEqual(settings.model_label(), "openai:workflow-model")
        self.assertEqual(scenario_eval.score_case(case, actual)[0], "PASS")
        self.assertEqual(build.call_args_list, [
            call(model="workflow-model", reasoning_effort="none"),
            call(model="eval-model", reasoning_effort=None),
        ])
        workflow_model.with_structured_output.assert_not_called()

    def test_evaluation_defaults_to_workflow_model(self):
        config = settings.Settings(
            services=[], llm=settings.LLMConfig(provider="gemini", gemini_model="workflow-model"),
        )
        settings.get_llm.cache_clear()
        self.addCleanup(settings.get_llm.cache_clear)
        with (
            patch.object(settings, "get_settings", return_value=config),
            patch("langchain_google_genai.ChatGoogleGenerativeAI") as build,
        ):
            settings.get_llm(evaluation=True)
            self.assertEqual(settings.model_label(evaluation=True), settings.model_label())
        build.assert_called_once_with(model="workflow-model", temperature=0)

    def test_rationale_only_is_passed_to_answer_relevancy_metric(self):
        from sre_monitor.tests import rationale_eval

        incident = self.datasets["triage"][1]["input"]
        rationale = "The core API is severely degraded across one region."
        judge = settings.LLMConfig(provider="gemini", gemini_model="gemini-judge")
        with (
            patch.object(rationale_eval, "GeminiModel") as model,
            patch.object(rationale_eval, "AnswerRelevancyMetric") as metric,
        ):
            metric.return_value.measure.return_value = 0.75
            metric.return_value.reason = "One statement is unrelated."
            score = rationale_eval.score_rationale(incident, rationale, judge)
            self.assertEqual(rationale_eval.score_rationale(incident, "   ", judge)["score"], 0.0)
        model.assert_called_once_with(model="gemini-judge")
        metric.assert_called_once_with(model=model.return_value, eval_mode="llm", async_mode=False)
        test_case = metric.return_value.measure.call_args.args[0]
        self.assertEqual(test_case.actual_output, rationale)
        self.assertIn(incident["summary"], test_case.input)
        self.assertIsNone(test_case.expected_output)
        self.assertEqual(score, {"score": 0.75, "reason": "One statement is unrelated."})

    def test_rationale_is_triage_only_and_does_not_change_accuracy(self):
        triage = self.datasets["triage"][1]
        watcher = self.datasets["status_watcher"][0]
        judge = settings.LLMConfig()
        with (
            patch.object(scenario_eval, "predict", side_effect=[
                {**self.references[triage["id"]], "severity": "SEV4", "rationale": "Rationale text"},
                {**self.references[triage["id"]], "rationale": "Rationale text"},
                self.references[watcher["id"]],
            ]),
            patch("sre_monitor.tests.rationale_eval.score_rationale", side_effect=[
                {"score": 1.0, "reason": "Relevant"},
                TimeoutError,
            ]) as score,
        ):
            wrong_label = scenario_eval.evaluate_case("triage", triage, rationale_judge=judge)
            judge_error = scenario_eval.evaluate_case("triage", triage, rationale_judge=judge)
            skipped = scenario_eval.evaluate_case("status_watcher", watcher, rationale_judge=judge)
        self.assertEqual(wrong_label["status"], "FAIL")
        self.assertEqual(wrong_label["rationale_relevancy"]["score"], 1.0)
        self.assertEqual(judge_error["status"], "PASS")
        self.assertIsNone(judge_error["rationale_relevancy"]["score"])
        self.assertEqual(judge_error["rationale_relevancy"]["reason"], "Judge error: TimeoutError")
        self.assertNotIn("rationale_relevancy", skipped)
        self.assertEqual(score.call_args_list, [call(triage["input"], "Rationale text", judge)] * 2)


if __name__ == "__main__":
    unittest.main()
