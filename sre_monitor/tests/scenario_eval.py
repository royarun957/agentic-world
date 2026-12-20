"""Run all synthetic scenarios using the evaluation settings in sre_monitor/config.yaml."""

import argparse
import json
from contextlib import nullcontext
from functools import partial
from pathlib import Path
from statistics import mean

from langchain_core.runnables import RunnableConfig  # pyright: ignore[reportMissingImports]

from sre_monitor.backend.settings import LLMConfig, get_settings

DATASET_DIR = Path(__file__).with_name("datasets")
DATASETS = ("status_watcher", "triage")


def load_cases(dataset: str) -> list[dict]:
    if dataset not in DATASETS:
        raise ValueError(f"Unknown dataset: {dataset}")
    path = DATASET_DIR / f"{dataset}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def score_case(case: dict, actual: dict) -> tuple[str, str]:
    """Compare the predicted key and labels with the reference."""
    expected = {"key": case["input"]["key"], **case["expected"]}
    mismatches = [
        f"{field}: expected {value!r}, got {actual[field]!r}"
        if field in actual
        else f"{field}: missing (expected {value!r})"
        for field, value in expected.items()
        if field not in actual or actual[field] != value
    ]
    if mismatches:
        return "FAIL", "; ".join(mismatches)
    return "PASS", "reference matched"


def predict(
    dataset: str, incident: dict, *, langsmith: bool = False, config: RunnableConfig | None = None
) -> dict:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langsmith import tracing_context

    from sre_monitor.backend.agents import TriageReport, WatchReport
    from sre_monitor.backend.prompts import TRIAGE_PROMPT, WATCHER_PROMPT
    from sre_monitor.backend.settings import get_llm

    is_watcher = dataset == "status_watcher"
    schema, prompt = (WatchReport, WATCHER_PROMPT) if is_watcher else (TriageReport, TRIAGE_PROMPT)
    messages = [SystemMessage(content=prompt), HumanMessage(content=json.dumps([incident], indent=1))]
    with nullcontext() if langsmith else tracing_context(enabled=False):
        response = get_llm(evaluation=True).with_structured_output(schema).invoke(messages, config=config)
    if isinstance(response, WatchReport):
        decisions = response.reports
    elif isinstance(response, TriageReport):
        decisions = response.decisions
    else:
        raise ValueError(f"Expected a {schema.__name__} response")
    if len(decisions) != 1:
        raise ValueError(f"Expected one decision, got {len(decisions)}")
    return decisions[0].model_dump()


def evaluate_case(dataset: str, case: dict, *, rationale_judge: LLMConfig | None = None, **predict_options) -> dict:
    try:
        prediction = predict(dataset, case["input"], **predict_options)
        status, detail = score_case(case, prediction)
    except Exception as exc:
        prediction, status, detail = None, "ERROR", type(exc).__name__
    result = {
        "case_id": case["id"],
        "prediction": prediction,
        "passed": status == "PASS",
        "status": status,
        "detail": detail,
    }
    if dataset == "triage" and prediction is not None and rationale_judge is not None:
        from .rationale_eval import score_rationale

        try:
            result["rationale_relevancy"] = score_rationale(case["input"], prediction.get("rationale"), rationale_judge)
        except Exception as exc:
            result["rationale_relevancy"] = {"score": None, "reason": f"Judge error: {type(exc).__name__}"}
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    config = get_settings().evaluation

    counts = dict.fromkeys(("PASS", "FAIL", "ERROR"), 0)
    rationale_scores = []
    judge_errors = 0
    for dataset in DATASETS:
        cases = load_cases(dataset)
        task = partial(evaluate_case, dataset, rationale_judge=config.rationale_judge)
        if config.tracing == "local":
            results = [task(case) for case in cases]
        else:
            from .scenario_publish import publish_experiment

            results = publish_experiment(config.tracing, dataset, cases, task)
        by_id = {result["case_id"]: result for result in results if result and "case_id" in result}
        for case in cases:
            result = by_id.get(case["id"], {"status": "ERROR", "detail": "no experiment result returned"})
            status, detail = result["status"], result["detail"]
            counts[status] += 1
            if relevance := result.get("rationale_relevancy"):
                if relevance["score"] is None:
                    judge_errors += 1
                    detail += f" | rationale: {relevance['reason']}"
                else:
                    rationale_scores.append(relevance["score"])
                    detail += f" | rationale relevancy: {relevance['score']:.2f}"
            print(f"{status:5} {case['id']} ({case['category']}): {detail}", flush=True)

    print("\n" + " | ".join(f"{status} {count}" for status, count in counts.items()))
    if config.rationale_judge is not None:
        average = f"{mean(rationale_scores):.2f}" if rationale_scores else "not scored"
        print(f"Triage rationale relevancy: {average} ({len(rationale_scores)} scored, {judge_errors} judge errors)")
    return int(bool(counts["FAIL"] or counts["ERROR"]))


if __name__ == "__main__":
    raise SystemExit(main())
