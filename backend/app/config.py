"""Zero-dependency local .env loader for TESTORA backend.

Loads `backend/.env` first, then the repository root `.env`.
Existing process environment variables always take precedence.
"""
import os
from pathlib import Path


def load_local_env() -> None:
    here = Path(__file__).resolve().parent
    for candidate in (here.parent / ".env", here.parent.parent / ".env"):
        if not candidate.is_file():
            continue
        try:
            for raw in candidate.read_text(encoding="utf-8-sig").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
        except OSError:
            continue


load_local_env()
