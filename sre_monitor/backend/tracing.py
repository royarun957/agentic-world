"""Tracing for workflow runs: LangSmith and Langfuse as config.yaml's `tracing` section says, DeepEval always.

LangSmith needs no callback: LangChain and LangGraph trace to it whenever LANGSMITH_TRACING is
true, so this module sets that (and the project) from config.yaml's `tracing` section on import.
"""

import os

from deepeval.integrations.langchain import CallbackHandler

from .settings import get_settings, model_label


def configure_langsmith() -> None:
    """Point LangSmith at the project in config.yaml, or turn it off. Overrides .env."""
    tracing = get_settings().tracing
    os.environ["LANGSMITH_TRACING"] = str(tracing.enabled).lower()
    os.environ["LANGSMITH_PROJECT"] = tracing.project
    # LangSmith rejects every trace when a project and an agent address are both set,
    # and the shared .env carries an agent address for other projects.
    for name in ("LANGSMITH_AGENT_ID", "LANGSMITH_AGENT_ENVIRONMENT"):
        os.environ.pop(name, None)


configure_langsmith()

deepeval_callback = CallbackHandler()


def _langfuse_handler():
    """Langfuse's LangChain callback, or None when config.yaml turns it off or its keys aren't in .env."""
    if not get_settings().tracing.langfuse:
        return None
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return None
    from langfuse.langchain import CallbackHandler as LangfuseCallbackHandler

    return LangfuseCallbackHandler()


def trace_config(mode: str, dry_run: bool) -> dict:
    """Runnable config with the trace callbacks, plus the name and tags Langfuse shows for the run."""
    # Keep last_trace_id local to this invocation, even if workflows overlap.
    langfuse_callback = _langfuse_handler()
    callbacks = [deepeval_callback] + ([langfuse_callback] if langfuse_callback else [])
    return {
        "callbacks": callbacks,
        "run_name": f"SRE Monitor - {mode.replace('_', ' ').title()}",
        "metadata": {
            "langfuse_tags": ["sre-monitor", mode, model_label()],
            "dry_run": dry_run,
        },
    }
