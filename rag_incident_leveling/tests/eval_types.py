"""Result type shared by every answer-evaluation backend, so their output is comparable."""

from pydantic import BaseModel, Field


class MetricResult(BaseModel):
    """One metric from one backend."""

    score: float = Field(description="0-1 score (True/False judges are mapped to 1.0/0.0)")
    passed: bool = Field(description="Whether the metric met its pass condition")
    reason: str = Field(description="The judge's explanation")
