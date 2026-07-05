"""Gemini API client — sync methods for Celery; async for Phase 4.

File retained as openrouter.py per project manifest; all calls use Google AI Studio.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from app.core.config import settings

MAX_RETRIES = 2
RETRY_BACKOFF_SECONDS = 1.0


def _model_resource(model: str) -> str:
    return model if model.startswith("models/") else f"models/{model}"


class GeminiClient:
    def __init__(self) -> None:
        self.base_url = settings.GEMINI_BASE_URL.rstrip("/")
        self.api_key = settings.GEMINI_API_KEY

    def embed_texts_sync(
        self,
        texts: list[str],
        model: str | None = None,
    ) -> list[list[float]]:
        if not texts:
            return []
        embedding_model = _model_resource(model or settings.GEMINI_EMBEDDING_MODEL)
        payload = {
            "requests": [
                {
                    "model": embedding_model,
                    "content": {"parts": [{"text": text}]},
                }
                for text in texts
            ]
        }
        data = self._post_sync(
            f"/{embedding_model}:batchEmbedContents",
            payload,
        )
        return [item["values"] for item in data.get("embeddings", [])]

    def chat_completion_sync(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.0,
    ) -> str:
        chat_model = _model_resource(model or settings.GEMINI_MODEL)
        payload = self._build_chat_payload(messages, temperature)
        data = self._post_sync(f"/{chat_model}:generateContent", payload)
        return self._extract_text(data)

    async def chat_completion(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.0,
    ) -> str:
        chat_model = _model_resource(model or settings.GEMINI_MODEL)
        payload = self._build_chat_payload(messages, temperature)
        data = await self._post(f"/{chat_model}:generateContent", payload)
        return self._extract_text(data)

    async def embed_texts(
        self,
        texts: list[str],
        model: str | None = None,
    ) -> list[list[float]]:
        if not texts:
            return []
        embedding_model = _model_resource(model or settings.GEMINI_EMBEDDING_MODEL)
        payload = {
            "requests": [
                {
                    "model": embedding_model,
                    "content": {"parts": [{"text": text}]},
                }
                for text in texts
            ]
        }
        data = await self._post(
            f"/{embedding_model}:batchEmbedContents",
            payload,
        )
        return [item["values"] for item in data.get("embeddings", [])]

    def _build_chat_payload(
        self,
        messages: list[dict[str, str]],
        temperature: float,
    ) -> dict[str, Any]:
        system_parts: list[str] = []
        contents: list[dict[str, Any]] = []

        for message in messages:
            role = message["role"]
            text = message["content"]
            if role == "system":
                system_parts.append(text)
            elif role == "assistant":
                contents.append({"role": "model", "parts": [{"text": text}]})
            else:
                contents.append({"role": "user", "parts": [{"text": text}]})

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": temperature},
        }
        if system_parts:
            payload["systemInstruction"] = {
                "parts": [{"text": "\n".join(system_parts)}]
            }
        return payload

    def _extract_text(self, data: dict[str, Any]) -> str:
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini returned no candidates")
        parts = candidates[0].get("content", {}).get("parts", [])
        if not parts:
            raise RuntimeError("Gemini returned empty content")
        return parts[0].get("text", "")

    def _retry_delay(self, exc: Exception, attempt: int) -> float:
        if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
            retry_after = exc.response.headers.get("Retry-After")
            if retry_after:
                try:
                    return float(retry_after)
                except ValueError:
                    pass
            return RETRY_BACKOFF_SECONDS * (attempt + 1) * 5
        return RETRY_BACKOFF_SECONDS * (attempt + 1)

    def _post_sync(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        last_error: Exception | None = None
        url = f"{self.base_url}{path}?key={self.api_key}"
        for attempt in range(MAX_RETRIES + 1):
            try:
                with httpx.Client(timeout=60.0) as client:
                    response = client.post(
                        url,
                        json=payload,
                        headers={"Content-Type": "application/json"},
                    )
                    response.raise_for_status()
                    return response.json()
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt < MAX_RETRIES:
                    time.sleep(self._retry_delay(exc, attempt))
        raise RuntimeError(f"Gemini request failed: {last_error}") from last_error

    async def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        last_error: Exception | None = None
        url = f"{self.base_url}{path}?key={self.api_key}"
        for attempt in range(MAX_RETRIES + 1):
            try:
                async with httpx.AsyncClient(timeout=60.0) as client:
                    response = await client.post(
                        url,
                        json=payload,
                        headers={"Content-Type": "application/json"},
                    )
                    response.raise_for_status()
                    return response.json()
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt < MAX_RETRIES:
                    time.sleep(self._retry_delay(exc, attempt))
        raise RuntimeError(f"Gemini request failed: {last_error}") from last_error


# Backward-compatible aliases (file name retained per DESIGN.md manifest)
OpenRouterClient = GeminiClient
OpenAIClient = GeminiClient


def get_gemini_client() -> GeminiClient:
    return GeminiClient()


get_openai_client = get_gemini_client
get_openrouter_client = get_gemini_client