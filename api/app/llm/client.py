import asyncio
import logging
import random
import time
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.core.errors import (
    LLMRateLimitedError,
    LLMSchemaError,
    LLMTimeoutError,
    LLMUpstreamError,
    MissingGeminiKeyError,
)
from app.core.logging import log_event
from app.schemas.common import TokenUsage

logger = logging.getLogger("smart_tutor.llm")
T = TypeVar("T", bound=BaseModel)


class GeminiAsyncClient:
    """Thread/concurrency-safe wrapper around google-genai AsyncClient.

    Supports Free-Tier friendly rate spacing, semaphore concurrency cap,
    explicit timeout, exponential backoff retry, and per-request API key override
    without touching any global state.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._default_client: genai.Client | None = (
            genai.Client(api_key=settings.gemini_api_key.strip())
            if settings.gemini_api_key.strip()
            else None
        )
        self._semaphore = asyncio.Semaphore(settings.max_llm_concurrency)
        self._rate_lock = asyncio.Lock()
        self._last_call_ts: float = 0.0

    def close(self) -> None:
        if self._default_client is not None:
            try:
                self._default_client.close()
            except Exception:
                pass
            self._default_client = None

    def _resolve_client(self, api_key_override: str | None = None) -> tuple[genai.Client, bool]:
        if api_key_override and api_key_override.strip():
            return genai.Client(api_key=api_key_override.strip()), True
        if self._default_client is None:
            raise MissingGeminiKeyError()
        return self._default_client, False

    async def _throttle(self) -> None:
        min_gap = self._settings.llm_min_interval_sec
        if min_gap <= 0:
            return
        async with self._rate_lock:
            now = time.monotonic()
            elapsed = now - self._last_call_ts
            if elapsed < min_gap:
                await asyncio.sleep(min_gap - elapsed)
            self._last_call_ts = time.monotonic()

    @staticmethod
    def _extract_usage(response) -> tuple[int, int]:
        meta = getattr(response, "usage_metadata", None)
        if meta is None:
            return 0, 0
        inp = int(getattr(meta, "prompt_token_count", 0) or 0)
        out = int(getattr(meta, "candidates_token_count", 0) or 0)
        return inp, out

    @staticmethod
    def _is_retryable(exc: Exception) -> tuple[bool, bool]:
        """Return (retryable, is_rate_limit)."""
        msg = str(exc).lower()
        code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
        if code in (429,) or "429" in msg or "resource_exhausted" in msg or "rate limit" in msg:
            return True, True
        if code in (500, 502, 503, 504) or any(k in msg for k in ("503", "500", "unavailable", "timeout", "deadline")):
            return True, False
        if code in (400, 401, 403, 404) or any(k in msg for k in ("api_key_invalid", "permission_denied", "unauthenticated")):
            return False, False
        return False, False

    async def generate_text(
        self,
        contents,
        *,
        model: str | None = None,
        temperature: float = 0.3,
        api_key_override: str | None = None,
        usage: TokenUsage | None = None,
        stage: str = "generate_text",
    ) -> str:
        response = await self._call_with_retry(
            contents=contents,
            config=types.GenerateContentConfig(temperature=temperature),
            model=model or self._settings.default_gemini_model,
            api_key_override=api_key_override,
            usage=usage,
            stage=stage,
        )
        return (getattr(response, "text", None) or "").strip()

    async def generate_structured(
        self,
        contents,
        *,
        response_schema: type[T],
        model: str | None = None,
        temperature: float = 0.2,
        api_key_override: str | None = None,
        usage: TokenUsage | None = None,
        stage: str = "generate_structured",
    ) -> T:
        response = await self._call_with_retry(
            contents=contents,
            config=types.GenerateContentConfig(
                temperature=temperature,
                response_mime_type="application/json",
                response_schema=response_schema,
            ),
            model=model or self._settings.default_gemini_model,
            api_key_override=api_key_override,
            usage=usage,
            stage=stage,
        )
        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise LLMSchemaError("Gemini trả về phản hồi rỗng thay vì JSON.")
        try:
            return response_schema.model_validate_json(raw_text)
        except ValidationError as exc:
            raise LLMSchemaError(f"JSON không khớp schema {response_schema.__name__}: {exc}") from exc

    async def _call_with_retry(
        self,
        *,
        contents,
        config: types.GenerateContentConfig,
        model: str,
        api_key_override: str | None,
        usage: TokenUsage | None,
        stage: str,
    ):
        client, owns_client = self._resolve_client(api_key_override)
        max_retries = self._settings.llm_max_retries
        timeout_sec = self._settings.llm_timeout_sec
        try:
            async with self._semaphore:
                for attempt in range(max_retries + 1):
                    await self._throttle()
                    start = time.perf_counter()
                    try:
                        response = await asyncio.wait_for(
                            client.aio.models.generate_content(
                                model=model,
                                contents=contents,
                                config=config,
                            ),
                            timeout=timeout_sec,
                        )
                        latency_ms = round((time.perf_counter() - start) * 1000, 2)
                        inp_tok, out_tok = self._extract_usage(response)
                        if usage is not None:
                            usage.add(inp_tok, out_tok, 1)
                        log_event(
                            logger,
                            "llm_call_ok",
                            stage=stage,
                            model=model,
                            latency_ms=latency_ms,
                            input_tokens=inp_tok,
                            output_tokens=out_tok,
                            attempt=attempt + 1,
                        )
                        return response
                    except asyncio.TimeoutError as exc:
                        if attempt >= max_retries:
                            raise LLMTimeoutError() from exc
                        delay = min(16.0, (2 ** attempt) + random.uniform(0.1, 0.5))
                        await asyncio.sleep(delay)
                    except Exception as exc:
                        retryable, is_rate_limit = self._is_retryable(exc)
                        if retryable and attempt < max_retries:
                            delay = min(20.0, (2 ** attempt) * (1.5 if is_rate_limit else 1.0) + random.uniform(0.1, 0.6))
                            log_event(
                                logger,
                                "llm_call_retry",
                                stage=stage,
                                model=model,
                                attempt=attempt + 1,
                                delay_sec=round(delay, 2),
                                error=str(exc)[:180],
                            )
                            await asyncio.sleep(delay)
                            continue
                        if is_rate_limit:
                            raise LLMRateLimitedError(str(exc)) from exc
                        raise LLMUpstreamError(str(exc)) from exc
        finally:
            if owns_client:
                try:
                    client.close()
                except Exception:
                    pass
