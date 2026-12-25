import asyncio
import json

import httpx

from app.services import common
from app.services.common import LLMProviderError, LLMService


def test_openai_compatible_provider_calls_configured_free_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("TESTORA_LLM_BASE_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setenv("TESTORA_LLM_API_KEY", "sensitive-test-key")
    monkeypatch.setenv("TESTORA_LLM_MODEL", "provider/model:free")
    monkeypatch.setenv("OLLAMA_ENABLED", "false")
    captured = {}

    def handle_request(request):
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers.get("Authorization")
        captured["payload"] = request.read().decode("utf-8")
        return httpx.Response(200, json={"choices": [{"message": {"content": "Réponse du modèle"}}]})

    async_client = httpx.AsyncClient

    def mock_async_client(*args, **kwargs):
        return async_client(transport=httpx.MockTransport(handle_request), *args, **kwargs)

    monkeypatch.setattr(common.httpx, "AsyncClient", mock_async_client)
    service = LLMService()

    result = asyncio.run(service.generate("prompt de test"))

    assert result == "Réponse du modèle"
    assert captured["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured["authorization"] == "Bearer sensitive-test-key"
    assert json.loads(captured["payload"])["model"] == "provider/model:free"
    assert service.status()["active_provider"] == "openai-compatible:provider/model:free"
    assert "sensitive-test-key" not in repr(service.status())


def test_gemini_quota_falls_back_to_ollama_without_exposing_credentials(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "sensitive-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("OLLAMA_ENABLED", "true")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5")
    monkeypatch.delenv("TESTORA_LLM_BASE_URL", raising=False)
    service = LLMService()

    async def gemini_failure(prompt):
        raise LLMProviderError("quota ou limite de requêtes atteint")

    async def ollama_success(prompt):
        return "Ollama response"

    monkeypatch.setattr(service, "_generate_gemini", gemini_failure)
    monkeypatch.setattr(service, "_generate_ollama", ollama_success)
    result = asyncio.run(service.generate("prompt"))

    assert result == "Ollama response"
    assert service.status()["active_provider"] == "ollama:qwen2.5"
    assert service.status()["failures"] == [{
        "provider": "gemini:gemini-3.5-flash-lite",
        "error": "quota ou limite de requêtes atteint",
    }]
    assert "sensitive-test-key" not in repr(service.status())


def test_gemini_quota_falls_back_to_compatible_provider_before_ollama(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "sensitive-gemini-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("TESTORA_LLM_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("TESTORA_LLM_API_KEY", "sensitive-groq-key")
    monkeypatch.setenv("TESTORA_LLM_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setenv("OLLAMA_ENABLED", "true")
    service = LLMService()
    calls = []

    async def gemini_limited(prompt):
        calls.append("gemini")
        raise LLMProviderError("quota ou limite de requêtes atteint")

    async def compatible_success(prompt):
        calls.append("compatible")
        return "Groq response"

    async def ollama_unexpected(prompt):
        calls.append("ollama")
        return "Ollama response"

    monkeypatch.setattr(service, "_generate_gemini", gemini_limited)
    monkeypatch.setattr(service, "_generate_compatible", compatible_success)
    monkeypatch.setattr(service, "_generate_ollama", ollama_unexpected)

    result = asyncio.run(service.generate("prompt"))

    assert result == "Groq response"
    assert calls == ["gemini", "compatible"]
    assert service.status()["active_provider"] == "openai-compatible:openai/gpt-oss-20b"
    assert service.status()["failures"] == [{
        "provider": "gemini:gemini-3.5-flash-lite",
        "error": "quota ou limite de requêtes atteint",
    }]


def test_health_reports_provider_configuration_without_claiming_availability(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "sensitive-test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("OLLAMA_ENABLED", "true")
    service = LLMService()

    status = service.status()

    assert status["configured_provider"] == "gemini:gemini-3.5-flash-lite"
    assert status["active_provider"] is None
    assert status["provider_status"] == "not_checked"
    assert status["gemini_key_status"] == "configured"
    assert "sensitive-test-key" not in repr(status)


def test_unavailable_providers_are_reported_as_degraded(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "sensitive-test-key")
    monkeypatch.setenv("OLLAMA_ENABLED", "true")
    service = LLMService()

    async def unavailable(prompt):
        raise LLMProviderError("service indisponible ou connexion impossible")

    monkeypatch.setattr(service, "_generate_gemini", unavailable)
    monkeypatch.setattr(service, "_generate_ollama", unavailable)
    assert asyncio.run(service.generate("prompt")) == ""

    assert service.status()["active_provider"] == "local-heuristic"
    assert service.status()["provider_status"] == "degraded"
