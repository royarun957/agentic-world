"""Answer evaluation backend using DeepEval metrics."""

from deepeval.metrics import (
    AnswerRelevancyMetric,
    ContextualRelevancyMetric,
    FaithfulnessMetric,
    GEval,
)
from deepeval.test_case import LLMTestCase

try:  # newer DeepEval renamed LLMTestCaseParams
    from deepeval.test_case import SingleTurnParams as Params
except ImportError:
    from deepeval.test_case import LLMTestCaseParams as Params

from eval_types import MetricResult
from test_runner import TestQuestion

JUDGE_MODEL = "gpt-5.1"
THRESHOLD = 0.5


def _metrics() -> dict:
    # async_mode=False keeps each metric synchronous, so it works from a plain script.
    common = dict(model=JUDGE_MODEL, threshold=THRESHOLD, async_mode=False)
    return {
        "correctness": GEval(
            name="Correctness",
            criteria=(
                "Determine whether the actual output is factually consistent with the expected "
                "output. Any contradiction or wrong answer must score very low."
            ),
            evaluation_params=[Params.INPUT, Params.ACTUAL_OUTPUT, Params.EXPECTED_OUTPUT],
            **common,
        ),
        "completeness": GEval(
            name="Completeness",
            criteria=(
                "Determine whether the actual output includes all of the information in the "
                "expected output. Do not penalise extra information."
            ),
            evaluation_params=[Params.INPUT, Params.ACTUAL_OUTPUT, Params.EXPECTED_OUTPUT],
            **common,
        ),
        "answer_relevancy": AnswerRelevancyMetric(**common),
        "faithfulness": FaithfulnessMetric(**common),
        "contextual_relevancy": ContextualRelevancyMetric(**common),
    }


def score_answer(test: TestQuestion, generated_answer: str, retrieved_docs: list) -> dict[str, MetricResult]:
    """Score an already-generated answer with DeepEval metrics."""
    test_case = LLMTestCase(
        input=test.question,
        actual_output=generated_answer,
        expected_output=test.expected_answer,
        retrieval_context=[doc.page_content for doc in retrieved_docs],
    )
    results = {}
    for name, metric in _metrics().items():
        metric.measure(test_case)
        results[name] = MetricResult(
            score=float(metric.score),
            passed=bool(metric.is_successful()),
            reason=metric.reason or "",
        )
    return results
