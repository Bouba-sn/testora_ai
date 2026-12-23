import asyncio

from app.services.common import LLMProviderError, LLMService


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
