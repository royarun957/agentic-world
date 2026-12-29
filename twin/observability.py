"""Configure LangSmith tracing for Twin chat turns."""

import logging
import os
from functools import lru_cache

from langsmith import Client, agent_address, tracing_context

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _client(api_key: str, endpoint: str | None) -> Client:
    return Client(api_key=api_key, api_url=endpoint, omit_traced_runtime_info=True)


def twin_tracing():
    """Keep Twin's destination and tracing toggle scoped to one chat turn."""
    api_key = os.getenv("TWIN_LANGSMITH_API_KEY", "").strip()
    agent_id = os.getenv("TWIN_LANGSMITH_AGENT_ID", "").strip()
    if api_key and agent_id:
        try:
            address = agent_address(agent_id, os.getenv("TWIN_LANGSMITH_AGENT_ENVIRONMENT") or "local")
            client = _client(api_key, os.getenv("TWIN_LANGSMITH_ENDPOINT") or None)
            return tracing_context(enabled=True, client=client, address=address, parent=False)
        except Exception as exc:
            logger.warning("Twin tracing configuration could not be loaded (%s)", type(exc).__name__)
    return tracing_context(enabled=False, parent=False)
