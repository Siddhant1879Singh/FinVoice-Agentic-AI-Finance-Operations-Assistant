"""Centralized LLM provider abstraction supporting OpenAI, Gemini, and offline fallback."""

from dataclasses import dataclass
import time
from typing import Any, Type

from pydantic import BaseModel

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class LLMCallResult:
    content: str
    parsed: BaseModel | None = None
    model_name: str = "deterministic-local"
    provider: str = "local"
    tokens_used: int = 0
    latency_ms: float = 0.0
    used_live_llm: bool = False


class LLMProviderService:
    """Centralized wrapper around OpenAI and Google Gemini via LangChain."""

    def __init__(self):
        self.settings = get_settings()

    def active_provider_info(self) -> dict[str, Any]:
        provider = self.settings.primary_llm_provider
        has_openai = bool(self.settings.openai_api_key)
        has_gemini = bool(self.settings.google_api_key)
        active = "local_fallback"
        model = "deterministic-grounded"
        if provider == "openai" and has_openai:
            active = "openai"
            model = self.settings.openai_model
        elif provider == "gemini" and has_gemini:
            active = "gemini"
            model = self.settings.gemini_model
        elif has_openai:
            active = "openai"
            model = self.settings.openai_model
        elif has_gemini:
            active = "gemini"
            model = self.settings.gemini_model

        return {
            "configured_primary": provider,
            "active_provider": active,
            "active_model": model,
            "openai_configured": has_openai,
            "gemini_configured": has_gemini,
        }

    def _get_chat_model(self, model_override: str | None = None):
        info = self.active_provider_info()
        if info["active_provider"] == "openai":
            from langchain_openai import ChatOpenAI

            return (
                ChatOpenAI(
                    model=model_override or self.settings.openai_model,
                    api_key=self.settings.openai_api_key,
                    temperature=self.settings.llm_temperature,
                    timeout=self.settings.llm_timeout_seconds,
                    max_retries=self.settings.llm_max_retries,
                ),
                "openai",
                model_override or self.settings.openai_model,
            )
        if info["active_provider"] == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return (
                ChatGoogleGenerativeAI(
                    model=model_override or self.settings.gemini_model,
                    google_api_key=self.settings.google_api_key,
                    temperature=self.settings.llm_temperature,
                    timeout=self.settings.llm_timeout_seconds,
                ),
                "gemini",
                model_override or self.settings.gemini_model,
            )
        return None, "local", "deterministic-grounded"

    def invoke_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        fallback_text: str,
        model_override: str | None = None,
    ) -> LLMCallResult:
        started = time.perf_counter()
        llm, provider, model_name = self._get_chat_model(model_override=model_override)
        if llm is None:
            elapsed = (time.perf_counter() - started) * 1000.0
            approx_tokens = max(12, len((system_prompt + user_prompt + fallback_text).split()))
            return LLMCallResult(
                content=fallback_text,
                model_name=model_name,
                provider=provider,
                tokens_used=approx_tokens,
                latency_ms=round(elapsed, 2),
                used_live_llm=False,
            )

        try:
            from langchain_core.messages import HumanMessage, SystemMessage

            response = llm.invoke([SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)])
            elapsed = (time.perf_counter() - started) * 1000.0
            usage = getattr(response, "usage_metadata", None) or {}
            tokens = int(usage.get("total_tokens", 0)) if isinstance(usage, dict) else 0
            text = str(response.content).strip() if response.content else fallback_text
            return LLMCallResult(
                content=text,
                model_name=model_name,
                provider=provider,
                tokens_used=tokens or max(20, len(text.split()) * 2),
                latency_ms=round(elapsed, 2),
                used_live_llm=True,
            )
        except Exception as exc:
            logger.warning("Live LLM call failed (%s), falling back to grounded synthesis: %s", provider, exc)
            elapsed = (time.perf_counter() - started) * 1000.0
            return LLMCallResult(
                content=fallback_text,
                model_name=f"{model_name}-fallback",
                provider="local",
                tokens_used=0,
                latency_ms=round(elapsed, 2),
                used_live_llm=False,
            )

    def invoke_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: Type[BaseModel],
        *,
        fallback_obj: BaseModel,
        model_override: str | None = None,
    ) -> LLMCallResult:
        started = time.perf_counter()
        llm, provider, model_name = self._get_chat_model(model_override=model_override)
        if llm is None:
            elapsed = (time.perf_counter() - started) * 1000.0
            return LLMCallResult(
                content=fallback_obj.model_dump_json(),
                parsed=fallback_obj,
                model_name=model_name,
                provider=provider,
                tokens_used=max(10, len(user_prompt.split())),
                latency_ms=round(elapsed, 2),
                used_live_llm=False,
            )

        try:
            from langchain_core.messages import HumanMessage, SystemMessage

            structured_llm = llm.with_structured_output(schema)
            parsed = structured_llm.invoke(
                [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
            )
            elapsed = (time.perf_counter() - started) * 1000.0
            return LLMCallResult(
                content=parsed.model_dump_json(),
                parsed=parsed,
                model_name=model_name,
                provider=provider,
                tokens_used=max(30, len(user_prompt.split()) * 2),
                latency_ms=round(elapsed, 2),
                used_live_llm=True,
            )
        except Exception as exc:
            logger.warning("Structured LLM call failed (%s), using deterministic fallback: %s", provider, exc)
            elapsed = (time.perf_counter() - started) * 1000.0
            return LLMCallResult(
                content=fallback_obj.model_dump_json(),
                parsed=fallback_obj,
                model_name=f"{model_name}-fallback",
                provider="local",
                tokens_used=0,
                latency_ms=round(elapsed, 2),
                used_live_llm=False,
            )


def get_llm_service() -> LLMProviderService:
    return LLMProviderService()
