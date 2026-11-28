"""Run the scenarios as a LangSmith experiment, so results can be browsed in the LangSmith UI.

Used via `uv run tests/evals.py --langsmith [--limit N] [--workers N] [--refresh]`.
Needs LANGSMITH_API_KEY (and LANGSMITH_ENDPOINT if not the US region) in .env.
Each scenario is one dataset example; the pipeline runs once per example, and both the
retrieval metrics and the openevals judges score that same run (no double retrieval).
"""

import sys
from pathlib import Path
from types import SimpleNamespace

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

load_dotenv(override=True)

from langsmith import Client, evaluate  # noqa: E402

import answer_eval_openevals as judges  # noqa: E402
from retrieval_eval import calculate_mrr, calculate_ndcg  # noqa: E402
from src.answer import answer_question  # noqa: E402
from test_runner import load_tests  # noqa: E402

DATASET_NAME = "rag-incident-leveling-scenarios"


def sync_dataset(client: Client, refresh: bool = False):
    """Create the dataset from scenarios.jsonl (or rebuild it with --refresh)."""
    if client.has_dataset(dataset_name=DATASET_NAME):
        if not refresh:
            return client.read_dataset(dataset_name=DATASET_NAME)
        client.delete_dataset(dataset_name=DATASET_NAME)

    tests = load_tests()
    dataset = client.create_dataset(
        DATASET_NAME, description="Incident-leveling RAG scenarios (tests/scenarios.jsonl)"
    )
    client.create_examples(
        dataset_id=dataset.id,
        inputs=[{"question": t.question, "history": t.history} for t in tests],
        outputs=[
            {"expected_answer": t.expected_answer, "must_contain": t.must_contain} for t in tests
        ],
        metadata=[{"category": t.category, "row": i} for i, t in enumerate(tests)],
    )
    print(f"Created dataset '{DATASET_NAME}' with {len(tests)} examples")
    return dataset


def target(inputs: dict) -> dict:
    """The system under test: the full RAG pipeline."""
    answer, docs = answer_question(inputs["question"], inputs.get("history") or [])
    return {
        "answer": answer,
        "context": [{"source": d.metadata.get("source", ""), "text": d.page_content} for d in docs],
    }


def _docs(outputs: dict):
    return [SimpleNamespace(page_content=c["text"]) for c in outputs["context"]]


def _context(outputs: dict) -> str:
    return "\n\n".join(c["text"] for c in outputs["context"])


# ---- Retrieval evaluators (deterministic) ----
def keyword_coverage(outputs: dict, reference_outputs: dict) -> dict:
    keywords = reference_outputs["must_contain"]
    if not keywords:
        return {"key": "keyword_coverage", "score": 1.0, "comment": "no keywords required"}
    docs = _docs(outputs)
    found = [k for k in keywords if calculate_mrr(k, docs) > 0]
    missing = [k for k in keywords if k not in found]
    return {
        "key": "keyword_coverage",
        "score": len(found) / len(keywords),
        "comment": f"missing: {missing}" if missing else "all keywords retrieved",
    }


def mrr(outputs: dict, reference_outputs: dict) -> dict:
    keywords = reference_outputs["must_contain"]
    docs = _docs(outputs)
    score = sum(calculate_mrr(k, docs) for k in keywords) / len(keywords) if keywords else 0.0
    return {"key": "mrr", "score": score}


def ndcg(outputs: dict, reference_outputs: dict) -> dict:
    keywords = reference_outputs["must_contain"]
    docs = _docs(outputs)
    score = sum(calculate_ndcg(k, docs) for k in keywords) / len(keywords) if keywords else 0.0
    return {"key": "ndcg", "score": score}


# ---- Answer evaluators (LLM judges). Each is traced as its own run in the UI. ----
def correctness(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    return judges.correctness_judge(
        inputs=inputs["question"],
        outputs=outputs["answer"],
        reference_outputs=reference_outputs["expected_answer"],
    )


def completeness(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    r = judges.completeness_judge(
        inputs=inputs["question"],
        outputs=outputs["answer"],
        reference_outputs=reference_outputs["expected_answer"],
    )
    return {**r, "comment": r["comment"]}


def helpfulness(inputs: dict, outputs: dict) -> dict:
    return judges.helpfulness_judge(inputs=inputs["question"], outputs=outputs["answer"])


def groundedness(outputs: dict) -> dict:
    return judges.groundedness_judge(context=_context(outputs), outputs=outputs["answer"])


def retrieval_relevance(inputs: dict, outputs: dict) -> dict:
    return judges.retrieval_relevance_judge(inputs=inputs["question"], context=_context(outputs))


EVALUATORS = [
    keyword_coverage,
    mrr,
    ndcg,
    correctness,
    completeness,
    helpfulness,
    groundedness,
    retrieval_relevance,
]


def run_langsmith(
    limit: int | None = None, workers: int = 1, prefix: str = "rag-incident", refresh: bool = False
) -> str:
    """Run the scenarios as a LangSmith experiment and return its name."""
    client = Client()
    dataset = sync_dataset(client, refresh)

    data = DATASET_NAME
    if limit:
        data = list(client.list_examples(dataset_id=dataset.id, limit=limit))

    results = evaluate(
        target,
        data=data,
        evaluators=EVALUATORS,
        experiment_prefix=prefix,
        max_concurrency=workers,
        client=client,
        metadata={"model": judges.JUDGE_MODEL},
    )
    print(f"\nExperiment: {results.experiment_name}")
    return results.experiment_name
