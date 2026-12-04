"""Configuration-gated adapters for OpenAI-compatible text providers.

This adapter is deliberately not part of the Concierge answer path yet. The
current application composes visitor answers solely from approved evidence;
callers must opt in to this client explicitly once a grounded generation
contract is approved.
"""
from __future__ import annotations

import asyncio
from typing import Any, Literal, Protocol

from app.config import settings


class LLMNotConfiguredError(RuntimeError):
    """Raised before any network call when the selected provider lacks a key."""


class _Client(Protocol):
    responses: Any
    chat: Any


class LLMClient:
    """Minimal async wrapper for OpenAI Responses and SovereignEG Chat APIs."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        provider: Literal["openai", "sovereign"] | None = None,
        client: _Client | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        self._provider = provider or settings.llm_provider
        provider_key = (
            settings.openai_api_key if self._provider == "openai" else settings.sovereign_api
        )
        configured_key = api_key if api_key is not None else (
            provider_key.get_secret_value() if provider_key else None
        )
        self._api_key = configured_key
        self._model = model or (
            settings.openai_model if self._provider == "openai" else settings.sovereign_model
        )
        self._client = client
        self._timeout_seconds = timeout_seconds or settings.llm_generation_timeout_seconds

    @property
    def is_configured(self) -> bool:
        """Whether this instance can make a provider request."""
        return bool(self._api_key)

    @property
    def provider(self) -> Literal["openai", "sovereign"]:
        """Provider identifier safe for operational logs."""
        return self._provider

    def _get_client(self) -> _Client:
        if not self.is_configured:
            variable = "OPENAI_API_KEY" if self._provider == "openai" else "SOVEREIGN_API"
            raise LLMNotConfiguredError(f"{self._provider.title()} is not configured; set {variable} before enabling generation.")
        if self._client is None:
            from openai import AsyncOpenAI

            kwargs: dict[str, str] = {"api_key": self._api_key}
            if self._provider == "sovereign":
                kwargs["base_url"] = settings.sovereign_base_url
            self._client = AsyncOpenAI(**kwargs)
        return self._client

    async def generate(self, prompt: str, system_prompt: str | None = None) -> dict[str, str]:
        """Generate text within the configured provider-call deadline."""
        return await asyncio.wait_for(
            self._generate_request(prompt, system_prompt=system_prompt),
            timeout=self._timeout_seconds,
        )

    async def _generate_request(self, prompt: str, system_prompt: str | None = None) -> dict[str, str]:
        """Perform the provider request after configuration and timeout checks."""
        client = self._get_client()
        if self._provider == "openai":
            request: dict[str, Any] = {"model": self._model, "input": prompt}
            if system_prompt:
                request["instructions"] = system_prompt
            response = await client.responses.create(**request)
            content = response.output_text
        else:
            messages: list[dict[str, str]] = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            response = await client.chat.completions.create(model=self._model, messages=messages)
            content = response.choices[0].message.content
        return {"content": content, "model": self._model}
