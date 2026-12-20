"""Live-only faithfulness feedback for Status Watcher reports."""

import asyncio
import json
import logging
from contextvars import Context
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal
from uuid import UUID

from langchain_core.messages import HumanMessage, SystemMessage
from langfuse import get_client
from langfuse.langchain import CallbackHandler
from langsmith import AsyncClient, get_current_run_tree, tracing_context
from langsmith.utils import LangSmithNotFoundError, tracing_is_enabled
from pydantic import BaseModel, Field

from .prompts import WATCHER_FAITHFULNESS_PROMPT
from .settings import LLMAsJudgeConfig, build_llm, get_settings

METRIC = "watcher_faithfulness"
logger = logging.getLogger(__name__)
_pending: set[asyncio.Task] = set()


class FaithfulnessGrade(BaseModel):
    score: Literal[0, 1]
    reason: str = Field(description="One sentence explaining the score with evidence")


@dataclass(frozen=True)
class LangSmithTarget:
    run_id: UUID
    trace_id: UUID
    project_name: str
    session_id: UUID | None = None


@dataclass(frozen=True)
class WatcherEvaluation:
    config: LLMAsJudgeConfig
    langsmith: LangSmithTarget | None
    langfuse_handler: CallbackHandler | None

    @classmethod
    def for_run(cls, callbacks: list) -> "WatcherEvaluation | None":
        settings = get_settings()
        if not settings.llm_as_judge.enabled:
            return None
        langsmith = None
        if settings.tracing.enabled and tracing_is_enabled() is True and (run := get_current_run_tree()):
            langsmith = LangSmithTarget(run.id, run.trace_id, run.session_name, run.session_id)
        handler = next((cb for cb in callbacks if isinstance(cb, CallbackHandler)), None)
        return cls(settings.llm_as_judge, langsmith, handler) if langsmith or handler else None

    def schedule(self, candidates: list[dict], reports_by_key: dict[str, dict]) -> None:
        # Snapshot the ID from this run's handler before handing off to another task.
        langfuse_id = self.langfuse_handler.last_trace_id if self.langfuse_handler else None
        if self.langsmith is None and langfuse_id is None:
            return
        work = [
            (candidate["key"], {
                "vendor_entry": candidate,
                "watcher_report": {"summary": report["summary"], "affected": report["affected"]},
            })
            for candidate in candidates
            if (report := reports_by_key.get(candidate["key"])) is not None
        ]
        if not work:
            return
        # Don't inherit tracing callbacks, LangGraph state, or an active agent span.
        task = asyncio.create_task(
            _evaluate_batch(work, self.config.timeout_seconds, self.langsmith, langfuse_id),
            context=Context(),
        )
        _pending.add(task)
        task.add_done_callback(_pending.discard, context=Context())


@lru_cache
def _judge():
    return build_llm(get_settings().llm_as_judge.llm).with_structured_output(FaithfulnessGrade)


async def judge_report(payload: str) -> FaithfulnessGrade:
    with tracing_context(enabled=False):
        return await _judge().ainvoke([
            SystemMessage(content=WATCHER_FAITHFULNESS_PROMPT),
            HumanMessage(content=payload),
        ])


async def _publish_langsmith(target: LangSmithTarget, grade: FaithfulnessGrade, key: str) -> None:
    async with AsyncClient() as client:
        session_id = target.session_id
        if session_id is None:
            # A newly created project might not be visible until trace ingestion.
            for attempt in range(4):
                try:
                    session_id = (await client.read_project(project_name=target.project_name)).id
                    break
                except LangSmithNotFoundError:
                    if attempt == 3:
                        raise
                    await asyncio.sleep(0.5 * 2**attempt)
        await client.create_feedback(
            run_id=target.run_id,
            trace_id=target.trace_id,
            session_id=session_id,
            key=METRIC,
            score=grade.score,
            comment=f"{key}: {grade.reason}",
            extra={"incident_key": key},
            feedback_source_type="model",
        )


async def _evaluate_one(key: str, payload: dict, langsmith: LangSmithTarget | None, langfuse_id: str | None) -> None:
    try:
        grade = await judge_report(json.dumps(payload))
    except Exception as exc:
        logger.warning("Watcher judge failed for %s (%s)", key, type(exc).__name__)
        return
    if langfuse_id:
        try:
            get_client().create_score(
                trace_id=langfuse_id, name=METRIC, value=grade.score, data_type="NUMERIC",
                comment=grade.reason, metadata={"incident_key": key},
            )
        except Exception as exc:
            logger.warning("Watcher Langfuse score failed for %s (%s)", key, type(exc).__name__)
    if langsmith:
        try:
            await _publish_langsmith(langsmith, grade, key)
        except Exception as exc:
            logger.warning("Watcher LangSmith feedback failed for %s (%s)", key, type(exc).__name__)


async def _evaluate_batch(
    work: list[tuple[str, dict]], timeout: float, langsmith: LangSmithTarget | None, langfuse_id: str | None
) -> None:
    remaining = iter(work)

    async def worker() -> None:
        for key, payload in remaining:
            await _evaluate_one(key, payload, langsmith, langfuse_id)

    try:
        async with asyncio.timeout(timeout), asyncio.TaskGroup() as group:
            for _ in range(min(4, len(work))):
                group.create_task(worker())
    except TimeoutError:
        logger.warning("Watcher evaluation timed out after %gs; unfinished scores were skipped", timeout)


async def drain_watcher_evaluations() -> None:
    """Wait for this loop's scores on CLI shutdown, after alerts have been handled."""
    loop = asyncio.get_running_loop()
    tasks = {task for task in _pending if task.get_loop() is loop}
    if tasks:
        # Each batch already enforces its own deadline, including worker cleanup.
        await asyncio.gather(*tasks)
