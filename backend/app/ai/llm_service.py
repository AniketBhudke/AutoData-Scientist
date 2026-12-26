"""Provider-independent LLM access. All providers implement `complete(system, user)`.

`offline` returns None so callers fall back to deterministic rule-based logic - the whole platform
therefore works without any API key (useful for demos, tests and air-gapped deployments).
"""
import json
import logging
import re
from functools import lru_cache

import httpx

from app.core.config import settings

log = logging.getLogger("intellipulse.llm")


class LLMProvider:
    name = "base"
    is_offline = False

    def complete(self, system: str, user: str, json_mode: bool = False) -> str | None:
        raise NotImplementedError


class OfflineProvider(LLMProvider):
    name, is_offline = "offline", True

    def complete(self, system, user, json_mode=False):
        return None


class OpenAICompatProvider(LLMProvider):
    """OpenAI, Ollama (http://localhost:11434/v1), vLLM, Groq, LM Studio... anything speaking /chat/completions."""

    def __init__(self, name: str, base_url: str, api_key: str | None):
        self.name, self.base_url, self.api_key = name, base_url.rstrip("/"), api_key

    def complete(self, system, user, json_mode=False):
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        body = {"model": settings.LLM_MODEL, "temperature": settings.LLM_TEMPERATURE,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode and self.name == "openai":
            body["response_format"] = {"type": "json_object"}
        r = httpx.post(f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=settings.LLM_TIMEOUT)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def complete(self, system, user, json_mode=False):
        r = httpx.post("https://api.anthropic.com/v1/messages", timeout=settings.LLM_TIMEOUT,
                       headers={"x-api-key": settings.LLM_API_KEY or "", "anthropic-version": "2023-06-01"},
                       json={"model": settings.LLM_MODEL, "max_tokens": 1500, "temperature": settings.LLM_TEMPERATURE,
                             "system": system, "messages": [{"role": "user", "content": user}]})
        r.raise_for_status()
        return "".join(b.get("text", "") for b in r.json()["content"])


@lru_cache
def get_llm() -> LLMProvider:
    p = settings.LLM_PROVIDER.lower()
    if p == "openai":
        return OpenAICompatProvider("openai", settings.LLM_BASE_URL or "https://api.openai.com/v1", settings.LLM_API_KEY)
    if p == "ollama":
        return OpenAICompatProvider("ollama", settings.LLM_BASE_URL or "http://localhost:11434/v1", None)
    if p == "anthropic":
        return AnthropicProvider()
    return OfflineProvider()


def safe_complete(system: str, user: str, json_mode=False) -> str | None:
    """Never raises: provider outages degrade to the rule-based path."""
    llm = get_llm()
    if llm.is_offline:
        return None
    try:
        return llm.complete(system, user, json_mode)
    except Exception as exc:
        log.warning("LLM call failed (%s): %s", llm.name, exc)
        return None


def parse_json(text: str | None) -> dict | None:
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
