"""Optional LLM adapter. The offline default replays the rules decision.

Real providers are called only when a credential or base URL is configured.
Any failure, including a channel outside the taxonomy, falls back to rules.
The eval gate does not call this adapter.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from murmur.classify.rules import Classification, RulesClassifier
from murmur.config import Settings
from murmur.pii import scrub
from murmur.taxonomy import CHANNEL_GROUPS

_PROMPT = """You normalize a B2B buyer's answer to "How did you hear about us?"
Return only JSON with keys channel_group, specific_source, confidence.
channel_group must be one of: {channels}.
specific_source is a short canonical name (podcast, community, "peer at Acme", "Google Ads").
confidence is a number from 0 to 1.
Prefer a named podcast, community, or person over a paid click when the buyer states both.
Answer:
{text}
"""


def prompt_for(text: str) -> str:
    return _PROMPT.format(channels=", ".join(CHANNEL_GROUPS), text=text)


def openai_request(text: str, model: str) -> tuple[str, dict[str, Any]]:
    body = {
        "model": model,
        "temperature": 0,
        "messages": [{"role": "user", "content": prompt_for(text)}],
    }
    return "https://api.openai.com/v1/chat/completions", body


def anthropic_request(text: str, model: str) -> tuple[str, dict[str, Any]]:
    body = {
        "model": model,
        "max_tokens": 300,
        "temperature": 0,
        "messages": [{"role": "user", "content": prompt_for(text)}],
    }
    return "https://api.anthropic.com/v1/messages", body


def ollama_request(text: str, model: str) -> tuple[str, dict[str, Any]]:
    body = {"model": model, "prompt": prompt_for(text), "stream": False, "format": "json"}
    return "/api/generate", body


def _extract_json(raw: str) -> dict[str, Any]:
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("model did not return JSON")
    parsed = json.loads(raw[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("model JSON was not an object")
    return parsed


def _post(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float = 30) -> str:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8")


class LLMClassifier:
    """Call a model only when configured. Any failure returns the rules answer.

    The mock provider exists so the adapter shape can be tested with no network.
    The eval gate never constructs this class.
    """

    def __init__(self, settings: Settings, fallback: RulesClassifier | None = None) -> None:
        self.settings = settings
        self.fallback = fallback or RulesClassifier()
        self.provider = settings.llm_provider

    def classify(self, text: str) -> Classification:
        cleaned = scrub(text or "")
        if self.provider == "mock":
            base = self.fallback.classify(cleaned)
            return Classification(
                channel_group=base.channel_group,
                specific_source=base.specific_source,
                confidence=base.confidence,
                verbatim_quote=base.verbatim_quote,
                method="llm_mock",
                evidence=base.evidence,
            )
        try:
            parsed = _extract_json(self._complete(cleaned))
            channel = str(parsed["channel_group"])
            if channel not in CHANNEL_GROUPS:
                raise ValueError(f"channel {channel} is outside the taxonomy")
            confidence = float(parsed.get("confidence", 0.5))
            confidence = max(0.0, min(1.0, confidence))
            source = str(parsed.get("specific_source") or "unspecified").strip()[:120]
            return Classification(
                channel_group=channel,
                specific_source=source,
                confidence=round(confidence, 2),
                verbatim_quote=cleaned,
                method=self.provider,
                evidence="llm",
            )
        except (ValueError, KeyError, urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            base = self.fallback.classify(cleaned)
            return Classification(
                channel_group=base.channel_group,
                specific_source=base.specific_source,
                confidence=base.confidence,
                verbatim_quote=base.verbatim_quote,
                method="rules_fallback",
                evidence=base.evidence,
            )

    def _complete(self, text: str) -> str:
        provider = self.provider
        if provider == "openai":
            if not self.settings.openai_api_key:
                raise ValueError("missing OpenAI key")
            url, body = openai_request(text, self.settings.openai_model)
            raw = _post(
                url,
                body,
                {
                    "Authorization": f"Bearer {self.settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
            )
            payload = json.loads(raw)
            return str(payload["choices"][0]["message"]["content"])
        if provider == "anthropic":
            if not self.settings.anthropic_api_key:
                raise ValueError("missing Anthropic key")
            url, body = anthropic_request(text, self.settings.anthropic_model)
            raw = _post(
                url,
                body,
                {
                    "x-api-key": self.settings.anthropic_api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
            )
            payload = json.loads(raw)
            return str(payload["content"][0]["text"])
        if provider == "ollama":
            path, body = ollama_request(text, self.settings.ollama_model)
            base = self.settings.ollama_base_url.rstrip("/")
            raw = _post(f"{base}{path}", body, {"Content-Type": "application/json"})
            payload = json.loads(raw)
            return str(payload.get("response", ""))
        raise ValueError(f"unknown LLM provider {provider}")


def build_classifier(settings: Settings) -> RulesClassifier | LLMClassifier:
    rules = RulesClassifier()
    if settings.classifier == "llm":
        return LLMClassifier(settings, rules)
    return rules
