from datetime import datetime, timezone
import hashlib
import json
import os
import re
from typing import Any, Dict, List

import httpx


class LLMService:
    """Free-tier-first LLM abstraction with deterministic local fallback.

    Supported providers (no paid account required):
      1. Google Gemini API free tier: GEMINI_API_KEY (+ GEMINI_MODEL, default
         `gemini-3.5-flash-lite`).
      2. Any OpenAI-compatible endpoint (Ollama, LM Studio, OpenRouter :free,
         Groq free tier): TESTORA_LLM_BASE_URL [+ TESTORA_LLM_API_KEY,
         TESTORA_LLM_MODEL].
      3. Local deterministic heuristic when no model is configured.
    """

    def __init__(self) -> None:
        from .. import config  # noqa: F401 - ensure .env loaded for standalone use

        self.gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        self.base_url = os.getenv("TESTORA_LLM_BASE_URL", "").strip().rstrip("/")
        self.compat_key = os.getenv("TESTORA_LLM_API_KEY", "").strip()
        self.compat_model = os.getenv("TESTORA_LLM_MODEL", "llama3.2").strip()

    @property
    def provider(self) -> str:
        if self.gemini_key:
            return f"gemini:{self.gemini_model}"
        if self.base_url:
            return f"openai-compatible:{self.compat_model}"
        return "local-heuristic"

    @property
    def enabled(self) -> bool:
        return bool(self.gemini_key or self.base_url)

    async def generate(self, prompt: str) -> str:
        if self.gemini_key:
            return await self._generate_gemini(prompt)
        if self.base_url:
            return await self._generate_compatible(prompt)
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
            async with httpx.AsyncClient(timeout=60) as client:
                r = await client.post(url, json=payload)
                r.raise_for_status()
                data = r.json()
            parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            return "\n".join(p.get("text", "") for p in parts if p.get("text"))
        except Exception:
            # Fallback handled by callers; never expose secrets.
            return ""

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
            async with httpx.AsyncClient(timeout=60) as client:
                r = await client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
                r.raise_for_status()
                data = r.json()
            return str(data.get("choices", [{}])[0].get("message", {}).get("content") or "")
        except Exception:
            return ""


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
