"""DeepEval Answer Relevancy for the Triage rationale."""

import json

from deepeval.metrics import AnswerRelevancyMetric
from deepeval.models import GeminiModel, OpenAIModel
from deepeval.test_case import LLMTestCase

from sre_monitor.backend.settings import LLMConfig


def score_rationale(incident: dict, rationale: str | None, config: LLMConfig) -> dict:
    if not rationale or not rationale.strip():
        return {"score": 0.0, "reason": "The prediction did not provide a rationale."}

    if config.provider == "openai":
        options = {"reasoning_effort": config.reasoning_effort} if config.reasoning_effort is not None else {}
        judge = OpenAIModel(model=config.openai_model, generation_kwargs=options)
    else:
        judge = GeminiModel(model=config.gemini_model)

    test_case = LLMTestCase(
        input="Explain the severity, global impact and notification priority of this incident in one sentence.\n\n"
        + json.dumps(incident, indent=2),
        actual_output=rationale,
    )
    metric = AnswerRelevancyMetric(model=judge, eval_mode="llm", async_mode=False)
    score = metric.measure(test_case, _show_indicator=False)
    return {"score": score, "reason": metric.reason}
