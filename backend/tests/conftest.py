"""Ensure pytest NEVER writes test projects or generated tests into real TESTORA data."""
import atexit
import os
import shutil
import tempfile

_TMP_WS = tempfile.mkdtemp(prefix="testora-pytest-ws-")
atexit.register(lambda: shutil.rmtree(_TMP_WS, ignore_errors=True))

os.environ["TESTORA_DB_URL"] = "sqlite:///:memory:"
os.environ["TESTORA_WORKSPACE"] = _TMP_WS
os.environ.setdefault("TESTORA_RUNNER_MODE", "local")
os.environ.setdefault("AUTH_LOCAL_MODE", "true")
os.environ["GEMINI_API_KEY"] = ""
os.environ["OLLAMA_ENABLED"] = "false"
os.environ["TESTORA_LLM_BASE_URL"] = ""
os.environ["TESTORA_LLM_API_KEY"] = ""
