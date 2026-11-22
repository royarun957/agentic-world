import json
from pathlib import Path
from pydantic import BaseModel, Field

TEST_FILE = str(Path(__file__).parent / "scenarios.jsonl")


class TestQuestion(BaseModel):
    """A test question with expected keywords and reference answer."""

    question: str = Field(description="The question to ask the RAG system")
    history: list[dict] = Field(default_factory=list, description="Earlier chat turns (for multi-turn scenarios)")
    expected_answer: str = Field(description="The expected answer for this question")
    must_contain: list[str] = Field(description="Keywords that must appear in retrieved context")
    category: str = Field(description="Question category (e.g., numeric_classification, fact_lookup, overrides_and_escalation, public_frameworks, multi_turn, unanswerable, out_of_scope, disclaimer, ambiguous)")


def load_tests() -> list[TestQuestion]:
    """Load test questions from JSONL file."""
    tests = []
    with open(TEST_FILE, "r", encoding="utf-8") as f:
        for line in f:
            data = json.loads(line.strip())
            tests.append(TestQuestion(**data))
    return tests