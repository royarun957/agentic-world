import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch
from uuid import uuid4, uuid5

from langsmith.evaluation.evaluator import EvaluationResult

from sre_monitor.tests import scenario_eval, scenario_publish


class ScenarioPublishTests(unittest.TestCase):
    def setUp(self):
        self.cases = scenario_eval.load_cases("status_watcher")[:2]
        self.triage_cases = scenario_eval.load_cases("triage")[:2]

    def evaluate_case(self, case, **kwargs):
        actual = {"key": case["input"]["key"], **case["expected"]}
        if case["id"] == self.triage_cases[1]["id"]:
            actual["severity"] = "SEV4"
            relevance = {"score": None, "reason": "Judge error: TimeoutError"}
        else:
            relevance = {"score": 0.75, "reason": "Mostly relevant"}
        with patch.object(scenario_eval, "predict", return_value=actual):
            result = scenario_eval.evaluate_case("triage", case, **kwargs)
        return {**result, "rationale_relevancy": relevance}

    def test_langsmith_seeds_empty_dataset_and_reuses_uploaded_examples(self):
        client = Mock()
        name = "sre-monitor-status-watcher"
        dataset_id = uuid4()
        client.read_dataset.return_value = SimpleNamespace(id=dataset_id)
        uploaded = {}

        def list_examples(*, dataset_id):
            return iter(uploaded.values())

        def create_examples(*, dataset_id, examples):
            for example in examples:
                uploaded[example["id"]] = SimpleNamespace(
                    id=example["id"],
                    inputs=example["inputs"],
                    outputs=example["reference_outputs"],
                    metadata=example["metadata"],
                )

        client.list_examples.side_effect = list_examples
        client.create_examples.side_effect = create_examples

        first = scenario_publish._sync_langsmith(client, name, self.cases)
        second = scenario_publish._sync_langsmith(client, name, self.cases)

        self.assertEqual([row.id for row in first], [uuid5(dataset_id, case["id"]) for case in self.cases])
        self.assertEqual(second, first)
        self.assertEqual(client.list_examples.call_args_list, [call(dataset_id=dataset_id)] * 3)
        client.create_examples.assert_called_once()
        client.update_examples.assert_not_called()

    def test_langsmith_updates_existing_examples_without_deletion(self):
        client = Mock()
        dataset_id = uuid4()
        first_id, second_id = (uuid5(dataset_id, case["id"]) for case in self.cases)
        first = SimpleNamespace(
            id=first_id,
            inputs=self.cases[0]["input"],
            outputs={"expected": self.cases[0]["expected"], "negative_control": None},
            metadata={"annotation": "keep", "is_negative_control": False},
        )
        second = SimpleNamespace(id=second_id)
        unrelated = SimpleNamespace(id=uuid4())
        client.read_dataset.return_value = SimpleNamespace(id=dataset_id)
        client.list_examples.side_effect = [[first, unrelated], [second, unrelated, first]]

        rows = scenario_publish._sync_langsmith(client, "sre-monitor-status-watcher", self.cases)

        self.assertEqual(rows, [first, second])
        update, = client.update_examples.call_args.kwargs["updates"]
        create, = client.create_examples.call_args.kwargs["examples"]
        self.assertEqual(update["id"], first_id)
        self.assertEqual(update["metadata"]["annotation"], "keep")
        self.assertNotIn("is_negative_control", update["metadata"])
        self.assertEqual(update["outputs"], self.cases[0]["expected"])
        self.assertEqual(create["id"], second_id)
        self.assertEqual(create["reference_outputs"], self.cases[1]["expected"])
        client.delete_dataset.assert_not_called()
        client.delete_example.assert_not_called()

    def test_langsmith_records_scores_and_uses_experiment_tracing(self):
        client = Mock()
        examples = [SimpleNamespace(inputs=case["input"]) for case in self.triage_cases]

        def experiment(target, *, data, evaluators, metadata, **kwargs):
            self.assertEqual(data, examples)
            self.assertEqual(metadata["model"], "openai:eval-model")
            rows = []
            for example, (accuracy, status) in zip(data, ((1, "PASS"), (0, "FAIL")), strict=True):
                result = target(example.inputs)
                score, outcome, *relevance = [EvaluationResult(**entry) for entry in evaluators[0](result)["results"]]
                self.assertEqual(score.key, "accuracy")
                self.assertEqual(score.score, accuracy)
                self.assertEqual(outcome.value, status)
                self.assertEqual([(r.key, r.score, r.comment) for r in relevance], [
                    ("rationale_relevancy", 0.75, "Mostly relevant")
                ] if accuracy else [])
                rows.append({"run": SimpleNamespace(outputs=result)})
            return rows

        task = Mock(side_effect=self.evaluate_case)
        with (
            patch("langsmith.Client", return_value=client),
            patch("langsmith.evaluate", side_effect=experiment),
            patch("sre_monitor.backend.tracing.configure_langsmith"),
            patch.object(scenario_publish, "_sync_langsmith", return_value=examples),
            patch.object(scenario_publish, "model_label", return_value="openai:eval-model") as label,
        ):
            outcomes = scenario_publish.publish_experiment("langsmith", "triage", self.triage_cases, task)
        self.assertEqual([outcome["status"] for outcome in outcomes], ["PASS", "FAIL"])
        self.assertTrue(all(call.kwargs == {"langsmith": True} for call in task.call_args_list))
        label.assert_called_once_with(evaluation=True)
        client.flush.assert_called_once()

    def test_langfuse_records_scores_and_uses_stable_dataset_item_ids(self):
        client, handler = Mock(), Mock()
        client.api.datasets.get.return_value = SimpleNamespace(id=str(uuid4()))
        client.create_dataset_item.side_effect = lambda **kwargs: SimpleNamespace(**kwargs)

        def experiment(*, task, data, evaluators, metadata, **kwargs):
            self.assertEqual(metadata["model"], "openai:eval-model")
            rows = []
            for item, case, (accuracy, status) in zip(data, self.triage_cases, ((1, "PASS"), (0, "FAIL")), strict=True):
                self.assertEqual(item.expected_output, case["expected"])
                result = task(item=item)
                score, outcome, *relevance = evaluators[0](output=result)
                self.assertEqual(score.name, "accuracy")
                self.assertEqual(score.value, accuracy)
                self.assertEqual(outcome.value, status)
                self.assertEqual([(r.name, r.value, r.comment) for r in relevance], [
                    ("rationale_relevancy", 0.75, "Mostly relevant")
                ] if accuracy else [])
                rows.append(SimpleNamespace(output=result))
            return SimpleNamespace(item_results=rows, dataset_run_url="https://example.test/experiment")

        client.run_experiment.side_effect = experiment
        task = Mock(side_effect=self.evaluate_case)
        with (
            patch.dict(os.environ, {"LANGFUSE_PUBLIC_KEY": "test-key", "LANGFUSE_SECRET_KEY": "test-secret"}),
            patch("langfuse.get_client", return_value=client),
            patch("langfuse.langchain.CallbackHandler", return_value=handler),
            patch.object(scenario_publish, "model_label", return_value="openai:eval-model") as label,
            patch("builtins.print"),
        ):
            outcomes = scenario_publish.publish_experiment("langfuse", "triage", self.triage_cases, task)
            scenario_publish.publish_experiment("langfuse", "triage", self.triage_cases, task)

        self.assertEqual([outcome["status"] for outcome in outcomes], ["PASS", "FAIL"])
        self.assertTrue(all(call.kwargs == {"config": {"callbacks": [handler]}} for call in task.call_args_list))
        self.assertEqual(label.call_args_list, [call(evaluation=True)] * 2)
        item_ids = [call.kwargs["id"] for call in client.create_dataset_item.call_args_list]
        self.assertEqual(item_ids[:2], item_ids[2:])
        self.assertNotEqual(item_ids[0], item_ids[1])
        self.assertEqual(client.flush.call_count, 2)


if __name__ == "__main__":
    unittest.main()
