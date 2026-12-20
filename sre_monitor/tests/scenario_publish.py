"""Publish scenario datasets and scores using the configured experiment backend."""

import os
from uuid import NAMESPACE_URL, uuid5

from sre_monitor.backend.settings import model_label


def _dataset_name(dataset: str) -> str:
    return f"sre-monitor-{dataset.replace('_', '-')}"


def _metadata(case: dict) -> dict:
    return {
        "scenario_id": case["id"],
        "category": case["category"],
    }


def _sync_langsmith(client, name: str, cases: list[dict]):
    from langsmith.utils import LangSmithNotFoundError

    try:
        dataset = client.read_dataset(dataset_name=name)
    except LangSmithNotFoundError:
        dataset = client.create_dataset(name, description="Synthetic SRE Monitor evaluation scenarios")
    desired = {
        uuid5(dataset.id, case["id"]): (case["input"], case["expected"], _metadata(case))
        for case in cases
    }

    def list_current():
        # LangSmith returns 404 for an ID-filtered query when none of the IDs exist.
        return {row.id: row for row in client.list_examples(dataset_id=dataset.id) if row.id in desired}

    current = list_current()
    creates, updates = [], []
    for example_id, (inputs, outputs, metadata) in desired.items():
        row = current.get(example_id)
        common = {"id": example_id, "inputs": inputs, "metadata": metadata}
        if row is None:
            creates.append({**common, "reference_outputs": outputs})
        else:
            existing_metadata = row.metadata or {}
            merged = {**existing_metadata, **metadata}
            merged.pop("is_negative_control", None)
            if (row.inputs, row.outputs, existing_metadata) != (inputs, outputs, merged):
                updates.append({**common, "outputs": outputs, "metadata": merged})
    if creates:
        client.create_examples(dataset_id=dataset.id, examples=creates)
    if updates:
        client.update_examples(dataset_id=dataset.id, updates=updates)
    if creates or updates:
        current = list_current()
    if missing := desired.keys() - current.keys():
        raise RuntimeError(f"LangSmith dataset {name!r} is missing {len(missing)} examples after sync")
    return [current[example_id] for example_id in desired]


def _run_langsmith(name: str, cases: list[dict], task) -> list[dict]:
    from langsmith import Client, evaluate

    from sre_monitor.backend.tracing import configure_langsmith

    configure_langsmith()
    client = Client()
    if not client.api_key:
        raise RuntimeError("LangSmith evaluation requires LANGSMITH_API_KEY.")
    examples = _sync_langsmith(client, name, cases)
    by_key = {case["input"]["key"]: case for case in cases}

    def target(inputs: dict) -> dict:
        return task(by_key[inputs["key"]], langsmith=True)

    def feedback(outputs: dict) -> dict:
        scores = [
            {"key": "accuracy", "score": int(outputs["passed"]), "comment": outputs["detail"]},
            {"key": "scenario_status", "value": outputs["status"]},
        ]
        relevance = outputs.get("rationale_relevancy")
        if relevance is not None and relevance["score"] is not None:
            scores.append({"key": "rationale_relevancy", "score": relevance["score"], "comment": relevance["reason"]})
        return {"results": scores}

    try:
        results = evaluate(
            target,
            data=examples,
            evaluators=[feedback],
            experiment_prefix=name,
            client=client,
            metadata={"model": model_label(evaluation=True)},
            max_concurrency=0,
        )
        return [row["run"].outputs for row in results if row["run"].outputs]
    finally:
        client.flush()


def _run_langfuse(name: str, cases: list[dict], task) -> list[dict]:
    from langfuse import Evaluation, get_client
    from langfuse.api.commons.errors.not_found_error import NotFoundError
    from langfuse.langchain import CallbackHandler

    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        raise RuntimeError("Langfuse evaluation requires LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY.")
    client = get_client()
    try:
        dataset = client.api.datasets.get(name)
    except NotFoundError:
        dataset = client.create_dataset(name=name, description="Synthetic SRE Monitor evaluation scenarios")
    items = [
        client.create_dataset_item(
            dataset_name=name,
            id=str(uuid5(NAMESPACE_URL, f"{dataset.id}/{case['id']}")),
            input=case["input"],
            expected_output=case["expected"],
            metadata=_metadata(case),
        )
        for case in cases
    ]
    by_key = {case["input"]["key"]: case for case in cases}
    handler = CallbackHandler()

    def target(*, item, **kwargs) -> dict:
        return task(by_key[item.input["key"]], config={"callbacks": [handler]})

    def feedback(*, output: dict, **kwargs) -> list[Evaluation]:
        scores = [
            Evaluation(name="accuracy", value=int(output["passed"]), comment=output["detail"]),
            Evaluation(name="scenario_status", value=output["status"], data_type="CATEGORICAL"),
        ]
        relevance = output.get("rationale_relevancy")
        if relevance is not None and relevance["score"] is not None:
            scores.append(
                Evaluation(name="rationale_relevancy", value=relevance["score"], comment=relevance["reason"])
            )
        return scores

    try:
        result = client.run_experiment(
            name=name,
            data=items,
            task=target,
            evaluators=[feedback],
            metadata={"model": model_label(evaluation=True)},
            max_concurrency=1,
        )
        print(f"Langfuse experiment: {result.dataset_run_url or result.experiment_id}")
        return [row.output for row in result.item_results if row.output]
    finally:
        client.flush()


def publish_experiment(backend: str, dataset: str, cases: list[dict], task) -> list[dict]:
    publish = {"langsmith": _run_langsmith, "langfuse": _run_langfuse}[backend]
    return publish(_dataset_name(dataset), cases, task)
