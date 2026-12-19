"""One place that knows about model providers. Everything else gets a LangChain chat model."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

from backend.config import get_settings

Effort = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class Provider:
    needs_key: bool  # False for local or offline models
    default: str  # model used when LLM_MODEL is empty: a mid tier, good enough and affordable
    prefixes: tuple[str, ...]  # a model name for this provider starts with one of these; () = any


# The table in .env.example and docs/setup.md mirrors this one.
PROVIDERS = {
    "anthropic": Provider(True, "claude-sonnet-5-5", ("claude-",)),
    "openai": Provider(True, "gpt-6.2-sol", ("gpt-", "o")),
    "gemini": Provider(True, "gemini-3.8-flash", ("gemini-",)),
    "ollama": Provider(False, "qwen3", ()),
    "fake": Provider(False, "fake", ()),
}


def model_name() -> str:
    s = get_settings()
    p = PROVIDERS.get(s.llm_provider)
    return s.llm_model or (p.default if p else "")


def config_problem() -> str | None:
    """One line saying what is wrong with the model settings in .env, or None when they look right."""
    s = get_settings()
    p = PROVIDERS.get(s.llm_provider)
    if p is None:
        return f"LLM_PROVIDER '{s.llm_provider}' is unknown. Use one of: {', '.join(PROVIDERS)}."
    if p.needs_key and not s.llm_api_key:
        return f"LLM_PROVIDER is {s.llm_provider}, but LLM_API_KEY is empty in .env. Add your {s.llm_provider} key there."
    model = model_name()
    if p.prefixes and not model.startswith(p.prefixes):
        return (f"LLM_MODEL '{model}' doesn't fit LLM_PROVIDER {s.llm_provider} (its model names start with "
                f"{' or '.join(p.prefixes)}). Leave it empty for {p.default}, or see the table in .env.example.")
    return None


@lru_cache
def _limiter() -> InMemoryRateLimiter | None:
    """One limiter for every model call, so a free tier's requests-per-minute cap holds."""
    rpm = get_settings().llm_rpm
    return InMemoryRateLimiter(requests_per_second=rpm / 60, check_every_n_seconds=0.2) if rpm else None


@lru_cache
def get_llm(effort: Effort = "medium") -> BaseChatModel:
    s = get_settings()
    if problem := config_problem():
        raise RuntimeError(problem)
    model = model_name()
    match s.llm_provider:
        case "anthropic":
            from langchain_anthropic import ChatAnthropic
            return ChatAnthropic(model=model, api_key=s.llm_api_key, max_tokens=16000,
                                 output_config={"effort": effort}, max_retries=2, timeout=120)
        case "openai":
            from langchain_openai import ChatOpenAI
            return ChatOpenAI(model=model, api_key=s.llm_api_key, max_retries=2, timeout=120)
        case "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(model=model, google_api_key=s.llm_api_key,
                                          max_retries=2, timeout=120, rate_limiter=_limiter())
        case "ollama":
            from langchain_ollama import ChatOllama
            return ChatOllama(model=model, base_url=s.ollama_base_url)
        case "fake":  # offline tests and UI work, see fake_llm.py
            from .fake_llm import FakeChatModel
            return FakeChatModel()  # type: ignore[return-value]
        case other:
            raise RuntimeError(f"unknown LLM_PROVIDER '{other}'")


def structured(schema: type, effort: Effort = "medium"):
    """Schema-constrained output via the provider's native JSON-schema mode."""
    return get_llm(effort).with_structured_output(schema, method="json_schema")
