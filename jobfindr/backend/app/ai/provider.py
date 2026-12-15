"""LLM provider adapters. Selected with AI_PROVIDER (none | anthropic | openai_compatible). Model names come from AI_MODEL, never hard-coded."""
import json
import re
from dataclasses import dataclass
from typing import Optional, Type, TypeVar
import httpx
from pydantic import BaseModel, ValidationError
from ..config import settings

T = TypeVar("T", bound=BaseModel)

class LLMError(Exception): ...

@dataclass
class LLMResult:
    text: str
    tokens_in: int
    tokens_out: int
    model: str
    provider: str

class LLMProvider:
    name = "base"
    def complete(self, system: str, user: str, max_tokens: int = 1200) -> LLMResult: raise NotImplementedError

class AnthropicProvider(LLMProvider):
    name = "anthropic"
    def complete(self, system, user, max_tokens=1200):
        r = httpx.post((settings.ai_base_url or "https://api.anthropic.com") + "/v1/messages", timeout=60,
                       headers={"x-api-key": settings.ai_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                       json={"model": settings.ai_model, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": user}]})
        if r.status_code >= 400:
            raise LLMError(f"provider returned HTTP {r.status_code}")
        d = r.json()
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
        u = d.get("usage", {})
        return LLMResult(text, u.get("input_tokens", 0), u.get("output_tokens", 0), settings.ai_model, self.name)

class OpenAICompatibleProvider(LLMProvider):
    name = "openai_compatible"
    def complete(self, system, user, max_tokens=1200):
        r = httpx.post((settings.ai_base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions", timeout=60,
                       headers={"Authorization": f"Bearer {settings.ai_api_key}"},
                       json={"model": settings.ai_model, "max_tokens": max_tokens, "temperature": 0.2,
                             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        if r.status_code >= 400:
            raise LLMError(f"provider returned HTTP {r.status_code}")
        d = r.json()
        u = d.get("usage", {})
        return LLMResult(d["choices"][0]["message"]["content"], u.get("prompt_tokens", 0), u.get("completion_tokens", 0), settings.ai_model, self.name)

def get_provider() -> Optional[LLMProvider]:
    if settings.ai_provider == "none" or not settings.ai_api_key or not settings.ai_model:
        return None
    return {"anthropic": AnthropicProvider, "openai_compatible": OpenAICompatibleProvider}.get(settings.ai_provider, lambda: None)()

def parse_json_output(text: str, model: Type[T]) -> T:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise LLMError("no JSON in model output")
    try:
        return model.model_validate(json.loads(m.group(0)))
    except (ValueError, ValidationError) as e:
        raise LLMError("model output failed validation") from e
