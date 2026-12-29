"""Shared Gemini client for Twin and its reply judge."""

import os
from functools import lru_cache

from openai import OpenAI

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DRAFT_MAX_RETRIES = 4
JUDGE_MAX_RETRIES = 2


@lru_cache(maxsize=1)
def get_client() -> OpenAI:
    if not (api_key := os.getenv("GOOGLE_API_KEY")):
        raise RuntimeError("Set GOOGLE_API_KEY in .env to use the Digital Twin.")
    return OpenAI(base_url=GEMINI_BASE_URL, api_key=api_key, max_retries=DRAFT_MAX_RETRIES)
