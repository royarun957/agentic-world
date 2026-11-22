"""Answer evaluation backend using LangChain's openevals LLM-as-a-judge evaluators."""

from openevals.llm import create_llm_as_judge
from openevals.prompts import (
    CORRECTNESS_PROMPT,
    RAG_GROUNDEDNESS_PROMPT,
    RAG_HELPFULNESS_PROMPT,
    RAG_RETRIEVAL_RELEVANCE_PROMPT,
)

from eval_types import MetricResult
from test_runner import TestQuestion

JUDGE_MODEL = "openai:gpt-5.1"
COMPLETENESS_PASS_THRESHOLD = 0.7

COMPLETENESS_PROMPT = """You are an expert evaluator assessing how complete an answer is.

Compare the answer to the reference answer. Judge ONLY completeness: does the answer include
all of the information in the reference answer?
- Score 1.0 only if every piece of information in the reference answer is present.
- Score lower in proportion to how much of the reference answer is missing.
- Score 0.0 if the answer contains none of it.
- Do not penalise extra information, and do not judge whether the answer is correct.

<question>
{inputs}
</question>

<answer>
{outputs}
</answer>

<reference_answer>
{reference_outputs}
</reference_answer>
"""

# Each judge returns {"key", "score", "comment"}. The prebuilt prompts score True/False;
# completeness is continuous (0-1).
correctness_judge = create_llm_as_judge(
    prompt=CORRECTNESS_PROMPT, feedback_key="correctness", model=JUDGE_MODEL
)
completeness_judge = create_llm_as_judge(
    prompt=COMPLETENESS_PROMPT, feedback_key="completeness", model=JUDGE_MODEL, continuous=True
)
helpfulness_judge = create_llm_as_judge(
    prompt=RAG_HELPFULNESS_PROMPT, feedback_key="helpfulness", model=JUDGE_MODEL
)
groundedness_judge = create_llm_as_judge(
    prompt=RAG_GROUNDEDNESS_PROMPT, feedback_key="groundedness", model=JUDGE_MODEL
)
retrieval_relevance_judge = create_llm_as_judge(
    prompt=RAG_RETRIEVAL_RELEVANCE_PROMPT, feedback_key="retrieval_relevance", model=JUDGE_MODEL
)


def _result(r: dict, passed: bool | None = None) -> MetricResult:
    score = float(r["score"])
    return MetricResult(
        score=score, passed=bool(r["score"]) if passed is None else passed, reason=r["comment"]
    )


def score_answer(test: TestQuestion, generated_answer: str, retrieved_docs: list) -> dict[str, MetricResult]:
    """Score an already-generated answer with the openevals judges."""
    context = "\n\n".join(doc.page_content for doc in retrieved_docs)

    completeness = completeness_judge(
        inputs=test.question, outputs=generated_answer, reference_outputs=test.expected_answer
    )
    return {
        "correctness": _result(
            correctness_judge(
                inputs=test.question,
                outputs=generated_answer,
                reference_outputs=test.expected_answer,
            )
        ),
        "completeness": _result(
            completeness, passed=completeness["score"] >= COMPLETENESS_PASS_THRESHOLD
        ),
        "helpfulness": _result(helpfulness_judge(inputs=test.question, outputs=generated_answer)),
        "groundedness": _result(groundedness_judge(context=context, outputs=generated_answer)),
        "retrieval_relevance": _result(
            retrieval_relevance_judge(inputs=test.question, context=context)
        ),
    }
