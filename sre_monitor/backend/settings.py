import os
import ssl
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from langchain_core.language_models import BaseChatModel
from pydantic import AliasChoices, BaseModel, Field, field_validator

PROJECT_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PROJECT_DIR.parent  # repository root, where the shared .env lives
load_dotenv(REPO_ROOT / ".env", override=True)
load_dotenv(PROJECT_DIR / ".env", override=True)


class LLMConfig(BaseModel):
    provider: Literal["gemini", "openai"] = "gemini"
    gemini_model: str = "gemini-3.5-flash-lite"
    openai_model: str = "gpt-5.4-mini"
    reasoning_effort: str | None = None  # openai only; None leaves the model's default

    @field_validator("provider", mode="before")
    @classmethod
    def normalise_provider(cls, value: str) -> str:
        value = str(value).strip().lower()
        return {"chatgpt": "openai", "gpt": "openai", "google": "gemini"}.get(value, value)


class MonitorConfig(BaseModel):
    poll_interval_minutes: float = 2
    daily_review_hour: int = 9
    lookback_hours: int = 24
    alert_active_on_first_run: bool = True
    max_postmortem_incidents: int = 15


class VerificationConfig(BaseModel):
    enabled: bool = True
    severities: list[Literal["SEV1", "SEV2", "SEV3", "SEV4"]] = ["SEV1", "SEV2"]
    results_per_query: int = 5


class HumanReviewConfig(BaseModel):
    enabled: bool = False


class TracingConfig(BaseModel):
    enabled: bool = True  # LangSmith
    project: str = "SRE Monitor"
    langfuse: bool = True


class EvaluationConfig(BaseModel):
    tracing: Literal["local", "langsmith", "langfuse"] = Field(
        default="local", validation_alias=AliasChoices("tracing", "backend")
    )
    llm: LLMConfig | None = None
    rationale_judge: LLMConfig | None = None


class LLMAsJudgeConfig(BaseModel):
    enabled: bool = False
    llm: LLMConfig = Field(default_factory=LLMConfig)
    timeout_seconds: float = Field(default=20, gt=0, allow_inf_nan=False)


class EmailConfig(BaseModel):
    recipients: list[str] = []
    priority_recipients: list[str] = []
    dry_run: bool = False


class ServiceConfig(BaseModel):
    name: str
    url: str
    type: Literal["auto", "statuspage", "rss", "zscaler"] = "auto"
    feed_url: str | None = None
    cloud: str | None = None  # zscaler only: the Trust Portal cloud id, for example zsn


class Settings(BaseModel):
    llm: LLMConfig = LLMConfig()
    monitor: MonitorConfig = MonitorConfig()
    verification: VerificationConfig = VerificationConfig()
    human_review: HumanReviewConfig = Field(default_factory=HumanReviewConfig)
    tracing: TracingConfig = TracingConfig()
    evaluation: EvaluationConfig = Field(default_factory=EvaluationConfig)
    llm_as_judge: LLMAsJudgeConfig = Field(
        default_factory=LLMAsJudgeConfig,
        validation_alias=AliasChoices("llm_as_judge", "watcher_evaluation"),
    )
    email: EmailConfig = EmailConfig()
    services: list[ServiceConfig]


@lru_cache
def get_settings() -> Settings:
    path = Path(os.getenv("SRE_CONFIG", PROJECT_DIR / "config.yaml"))
    data = yaml.safe_load(path.read_text()) or {}
    if provider := os.getenv("SRE_LLM_PROVIDER"):
        data.setdefault("llm", {})["provider"] = provider
    settings = Settings(**data)
    if (ca_bundle := os.getenv("CA_BUNDLE")) and Path(ca_bundle).is_file():
        os.environ.setdefault("SSL_CERT_FILE", ca_bundle)
        os.environ.setdefault("REQUESTS_CA_BUNDLE", ca_bundle)
    return settings


def ssl_context() -> ssl.SSLContext:
    get_settings()
    cafile = os.getenv("SSL_CERT_FILE")
    return ssl.create_default_context(cafile=cafile if cafile and Path(cafile).exists() else None)


def _llm_config(*, evaluation: bool) -> LLMConfig:
    settings = get_settings()
    if evaluation and settings.evaluation.llm is not None:
        return settings.evaluation.llm
    return settings.llm


def model_label(*, evaluation: bool = False) -> str:
    llm = _llm_config(evaluation=evaluation)
    model = llm.gemini_model if llm.provider == "gemini" else llm.openai_model
    return f"{llm.provider}:{model}"


@lru_cache
def get_llm(*, evaluation: bool = False) -> BaseChatModel:
    """Return the shared workflow model, or the model configured for evaluations."""
    return build_llm(_llm_config(evaluation=evaluation))


def build_llm(llm: LLMConfig) -> BaseChatModel:
    if llm.provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=llm.openai_model, reasoning_effort=llm.reasoning_effort)
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=llm.gemini_model, temperature=0)
