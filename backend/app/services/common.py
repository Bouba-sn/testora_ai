from datetime import datetime, timezone
import hashlib
import json
import os
import re
from typing import Any, Dict, List

import httpx


class LLMProviderError(Exception):
    """Sanitized provider failure that never contains request credentials or bodies."""


class LLMService:
    """Gemini-first provider with Ollama and OpenAI-compatible fallbacks."""

    def __init__(self) -> None:
        from .. import config  # noqa: F401 - ensure .env loaded for standalone use

        self.gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        self.base_url = os.getenv("TESTORA_LLM_BASE_URL", "").strip().rstrip("/")
        self.compat_key = os.getenv("TESTORA_LLM_API_KEY", "").strip()
        self.compat_model = os.getenv("TESTORA_LLM_MODEL", "llama3.2").strip()
        self.ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "llama3.2").strip()
        self.ollama_enabled = os.getenv("OLLAMA_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}
        self.active_provider: str | None = None
        self.failures: List[Dict[str, str]] = []

    @property
    def configured_provider(self) -> str:
        if self.gemini_key:
            return f"gemini:{self.gemini_model}"
        if self.base_url:
            return f"openai-compatible:{self.compat_model}"
        if self.ollama_enabled:
            return f"ollama:{self.ollama_model}"
        return "local-heuristic"

    @property
    def provider(self) -> str:
        return self.active_provider or self.configured_provider

    @property
    def enabled(self) -> bool:
        return bool(self.gemini_key or self.base_url or self.ollama_enabled)

    def status(self) -> Dict[str, Any]:
        if self.active_provider == "local-heuristic":
            provider_status = "degraded" if self.failures else "local"
        elif self.active_provider:
            provider_status = "available"
        else:
            provider_status = "not_checked"
        gemini_failure = next(
            (failure["error"] for failure in self.failures if failure["provider"].startswith("gemini:")),
            "",
        )
        if "authentification refusée" in gemini_failure:
            gemini_key_status = "invalid"
        elif "quota ou limite" in gemini_failure:
            gemini_key_status = "quota_limited"
        else:
            gemini_key_status = "configured" if self.gemini_key else "missing"
        return {
            "provider": self.provider,
            "configured_provider": self.configured_provider,
            "active_provider": self.active_provider,
            "provider_status": provider_status,
            "enabled": self.enabled,
            "fallback_enabled": self.ollama_enabled,
            "gemini_key_status": gemini_key_status,
            "ollama": {
                "enabled": self.ollama_enabled,
                "model": self.ollama_model,
                "status": "active" if self.active_provider == f"ollama:{self.ollama_model}" else "not_checked",
            },
            "failures": list(self.failures),
        }

    async def generate(self, prompt: str) -> str:
        self.active_provider = None
        self.failures = []
        providers = []
        if self.gemini_key:
            providers.append((f"gemini:{self.gemini_model}", self._generate_gemini))
            if self.ollama_enabled:
                providers.append((f"ollama:{self.ollama_model}", self._generate_ollama))
            if self.base_url:
                providers.append((f"openai-compatible:{self.compat_model}", self._generate_compatible))
        else:
            if self.base_url:
                providers.append((f"openai-compatible:{self.compat_model}", self._generate_compatible))
            if self.ollama_enabled:
                providers.append((f"ollama:{self.ollama_model}", self._generate_ollama))

        for provider, generate in providers:
            try:
                result = await generate(prompt)
            except LLMProviderError as exc:
                self.failures.append({"provider": provider, "error": str(exc)})
                continue
            self.active_provider = provider
            return result

        self.active_provider = "local-heuristic"
        return ""

    async def _generate_gemini(self, prompt: str) -> str:
        try:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent"
                f"?key={self.gemini_key}"
            )
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048},
            }
            async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=5)) as client:
                r = await client.post(url, json=payload)
                self._raise_for_status("Gemini", r)
                data = r.json()
            parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", []) if isinstance(data, dict) else []
            text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text"))
            if not text.strip():
                raise LLMProviderError("réponse vide ou invalide")
            return text
        except httpx.TimeoutException as exc:
            raise LLMProviderError("délai d'attente dépassé") from exc
        except httpx.RequestError as exc:
            raise LLMProviderError("connexion impossible") from exc
        except ValueError as exc:
            raise LLMProviderError("réponse JSON invalide") from exc

    async def _generate_ollama(self, prompt: str) -> str:
        try:
            payload = {
                "model": self.ollama_model,
                "messages": [
                    {"role": "system", "content": "Tu es TESTORA, agent IA d'assurance qualité logicielle. Réponds en JSON valide quand demandé."},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "options": {"temperature": 0.2},
            }
            async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=2)) as client:
                response = await client.post(f"{self.ollama_base_url}/api/chat", json=payload)
                self._raise_for_status("Ollama", response)
                data = response.json()
            message = data.get("message", {}) if isinstance(data, dict) else {}
            text = message.get("content", "") if isinstance(message, dict) else ""
            if not isinstance(text, str) or not text.strip():
                raise LLMProviderError("réponse vide ou invalide")
            return text
        except httpx.TimeoutException as exc:
            raise LLMProviderError("délai d'attente dépassé") from exc
        except httpx.RequestError as exc:
            raise LLMProviderError("service indisponible ou connexion impossible") from exc
        except ValueError as exc:
            raise LLMProviderError("réponse JSON invalide") from exc

    async def _generate_compatible(self, prompt: str) -> str:
        try:
            headers = {"Content-Type": "application/json"}
            if self.compat_key:
                headers["Authorization"] = f"Bearer {self.compat_key}"
            payload = {
                "model": self.compat_model,
                "messages": [
                    {"role": "system", "content": "Tu es TESTORA, agent IA d'assurance qualité logicielle. Réponds en JSON valide quand demandé."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
            }
            async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=5)) as client:
                response = await client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
                self._raise_for_status("Fournisseur compatible", response)
                data = response.json()
            choices = data.get("choices", []) if isinstance(data, dict) else []
            content = choices[0].get("message", {}).get("content") if choices and isinstance(choices[0], dict) else None
            if not isinstance(content, str) or not content.strip():
                raise LLMProviderError("réponse vide ou invalide")
            return content
        except httpx.TimeoutException as exc:
            raise LLMProviderError("délai d'attente dépassé") from exc
        except httpx.RequestError as exc:
            raise LLMProviderError("connexion impossible") from exc
        except ValueError as exc:
            raise LLMProviderError("réponse JSON invalide") from exc

    @staticmethod
    def _raise_for_status(provider: str, response: httpx.Response) -> None:
        if response.is_success:
            return
        if response.status_code == 429:
            detail = "quota ou limite de requêtes atteint"
        elif response.status_code in (401, 403):
            detail = "authentification refusée (clé invalide ou accès non autorisé)"
        elif response.status_code == 404:
            detail = "modèle ou endpoint introuvable"
        else:
            detail = f"erreur HTTP {response.status_code}"
        raise LLMProviderError(f"{provider}: {detail}")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat() + "Z"


def make_fingerprint(*parts: str) -> str:
    base = "||".join((p or "").strip().lower() for p in parts)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]


def normalize_error_message(msg: str) -> str:
    msg = re.sub(r"\s+", " ", msg or "").strip()
    msg = re.sub(r"0x[0-9a-fA-F]+", "0xADDR", msg)
    msg = re.sub(r"line \d+", "line N", msg, flags=re.I)
    msg = re.sub(r"\b\d+\b", "N", msg)
    return msg[:500]


def extract_json_block(text: str) -> Any:
    if not text:
        return None
    # try direct
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.S)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            return None
    # find first { or [
    for opener, closer in [("{", "}"), ("[", "]")]:
        s = text.find(opener)
        e = text.rfind(closer)
        if s != -1 and e != -1 and e > s:
            try:
                return json.loads(text[s : e + 1])
            except Exception:
                continue
    return None
