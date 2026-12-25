import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ["TESTORA_DB_URL"] = "sqlite:///:memory:"
os.environ["TESTORA_RUNNER_MODE"] = "local"
os.environ["GEMINI_API_KEY"] = ""
os.environ["OLLAMA_ENABLED"] = "false"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app import models  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.services.auth import get_current_user  # noqa: E402
from app.services.code_intel import extract_function_signatures, read_function_source  # noqa: E402
from app.services.test_designer import (  # noqa: E402
    validate_generated_test_code,
    generate_real_test_for_requirement,
)
from app.services.autonomous import run_agent_loop  # noqa: E402
from app.services.patcher import propose_and_verify_patch  # noqa: E402
from app.services.llm import AIOrchestrator  # noqa: E402

Base.metadata.create_all(bind=engine)
app.dependency_overrides[get_current_user] = lambda: models.User(
    id=1, email="legacy-tests@testora.local", email_verified=True
)
client = TestClient(app)


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.prompts = []
        self.enabled = True
        self.provider = "fake-llm"

    async def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if not self.responses:
            return ""
        return self.responses.pop(0)


def test_extract_function_signatures_omits_bodies(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "auth.py").write_text(
        "def is_valid_email(email: str) -> bool:\n"
        '    """Check email format."""\n'
        "    SECRET_INTERNAL_IMPL = '@' in email\n"
        "    return SECRET_INTERNAL_IMPL\n",
        encoding="utf-8",
    )
    sigs = extract_function_signatures(str(tmp_path))
    assert len(sigs) == 1
    assert sigs[0]["module"] == "src.auth"
    assert sigs[0]["name"] == "is_valid_email"
    assert "SECRET_INTERNAL_IMPL" not in sigs[0]["signature"]
    assert "email: str" in sigs[0]["signature"]
    assert "-> bool" in sigs[0]["signature"]

    # Reading body is only via explicit helper and stays inside root
    body = read_function_source(str(tmp_path), "src/auth.py", "is_valid_email")
    assert "SECRET_INTERNAL_IMPL" in body["code"]
    blocked = read_function_source(str(tmp_path), "../outside.py", "foo")
    assert "error" in blocked


def test_validate_generated_test_code_rejects_empty_and_unsafe_code():
    allowed = {"src.auth"}
    assert "syntaxe" in validate_generated_test_code("def test_bad(:\n pass", allowed)
    assert "importer" in validate_generated_test_code("def test_x():\n    x = 1\n    assert x == 1\n", allowed)
    assert "interdit" in validate_generated_test_code("import os\nfrom src.auth import is_valid_email\ndef test_x():\n    assert is_valid_email('a@b.com')\n", allowed)
    assert "interdit" in validate_generated_test_code("from src.auth import is_valid_email\ndef test_x():\n    open('x')\n    assert is_valid_email('a@b.com')\n", allowed)
    assert "ne vérifie rien" in validate_generated_test_code("from src.auth import is_valid_email\ndef test_empty():\n    assert True\n", allowed)
    assert "ignore" in validate_generated_test_code("import pytest\nfrom src.auth import is_valid_email\ndef test_skip():\n    pytest.skip('later')\n", allowed)
    assert validate_generated_test_code(
        "from src.auth import is_valid_email\n"
        "def test_req_001_email():\n"
        "    assert is_valid_email('a@b') is False\n",
        allowed,
    ) == ""
    assert validate_generated_test_code(
        "import pytest\n"
        "from src.auth import register_user\n"
        "def test_req_001_invalid():\n"
        "    with pytest.raises(ValueError):\n"
        "        register_user('alice', 'a@b', 'strongpass1')\n",
        allowed,
    ) == ""


def test_generate_real_test_retries_with_feedback_and_catches_email_bug(tmp_path, monkeypatch):
    # Project WITHOUT any manual tests/test_auth.py
    src = tmp_path / "src"
    src.mkdir()
    (src / "__init__.py").write_text("", encoding="utf-8")
    (src / "auth.py").write_text(
        "def is_valid_email(email: str) -> bool:\n"
        "    return '@' in (email or '')\n",
        encoding="utf-8",
    )
    sigs = extract_function_signatures(str(tmp_path))

    # 1st attempt: invalid JSON, 2nd: empty assert True, 3rd: real test catching bug!
    fake = FakeLLM([
        "not json",
        json.dumps({"code": "from src.auth import is_valid_email\ndef test_req_001_empty():\n    assert True\n"}),
        json.dumps({"code": (
            "from src.auth import is_valid_email\n"
            "def test_req_001_rejects_bad_email():\n"
            "    assert is_valid_email('user@example.com') is True\n"
            "    assert is_valid_email('a@b') is False\n"
        )}),
    ])
    code, reason = asyncio.run(
        generate_real_test_for_requirement(fake, "Refuser un email invalide comme 'a@b'.", "REQ-001", sigs)
    )
    assert code is not None and reason == ""
    assert len(fake.prompts) == 3
    assert "JSON invalide" in fake.prompts[1]
    assert "ne vérifie rien" in fake.prompts[2]
    # Body must NEVER leak into the prompt
    assert "return '@' in" not in fake.prompts[0]


def test_agent_loop_blocks_body_read_before_failure_and_respects_negation():
    project = SimpleNamespace(id=999, name="NegTest", source_path="")
    with SessionLocal() as db:
        fake = FakeLLM([
            json.dumps({"thought": "Je veux lire le code avant tout.", "tool": "lire_fonction", "args": {"file": "a.py", "function": "f"}}),
            json.dumps({"thought": "J'essaie d'exécuter malgré l'interdiction.", "tool": "executer_tests", "args": {}}),
            json.dumps({"done": True, "answer": "Je n'ai lancé aucun test."}),
        ])
        actions, trace, answer = asyncio.run(
            run_agent_loop(db, project, "N'exécute pas les tests, explique-moi seulement.", llm=fake, max_steps=5)
        )
    assert answer == "Je n'ai lancé aucun test."
    assert len(trace) == 3
    assert actions[0]["tool"] == "lire_fonction" and actions[0]["status"] == "skipped"
    assert actions[1]["tool"] == "executer_tests" and actions[1]["status"] == "skipped"


def test_patcher_proves_fix_on_isolated_copy_without_modifying_original(tmp_path):
    src = tmp_path / "src"
    tests_dir = tmp_path / "tests"
    src.mkdir()
    tests_dir.mkdir()
    (src / "__init__.py").write_text("", encoding="utf-8")
    orig_file = src / "auth.py"
    orig_content = (
        "def is_valid_email(email: str) -> bool:\n"
        "    return '@' in (email or '')\n"
    )
    orig_file.write_text(orig_content, encoding="utf-8")
    (tests_dir / "test_email.py").write_text(
        "from src.auth import is_valid_email\n"
        "def test_email():\n"
        "    assert is_valid_email('alice@example.com') is True\n"
        "    assert is_valid_email('a@b') is False\n",
        encoding="utf-8",
    )

    fixed_content = (
        "import re\n"
        "def is_valid_email(email: str) -> bool:\n"
        "    return bool(re.match(r'^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$', email or ''))\n"
    )

    with SessionLocal() as db:
        proj = models.Project(name="PatchDemo", source_path=str(tmp_path))
        db.add(proj)
        db.commit()
        db.refresh(proj)
        anom = models.Anomaly(
            project_id=proj.id,
            test_name="test_email",
            message="AssertionError: 'a@b' accepted",
            file_path="src/auth.py",
            probable_cause="Regex email manquante",
        )
        db.add(anom)
        db.commit()
        db.refresh(anom)

        res = asyncio.run(propose_and_verify_patch(db, proj, anom, patched_code=fixed_content, target_file_rel="src/auth.py"))

    assert res["proven"] is True
    assert res["before"]["status"] == "failed"
    assert res["after"]["status"] == "passed"
    assert res["original_modified"] is False
    assert "-    return '@' in (email or '')" in res["diff"]
    # Original file on disk must be completely untouched!
    assert orig_file.read_text(encoding="utf-8") == orig_content


def test_list_json_from_llm_does_not_crash(monkeypatch):
    orch = AIOrchestrator()

    async def fake_list_spec(prompt):
        return json.dumps([{"type": "functional", "title": "Valider email", "description": "Refuser a@b", "priority": "high"}])

    monkeypatch.setattr(orch.llm, "generate", fake_list_spec)
    res = asyncio.run(orch.analyze_spec("Refuser a@b"))
    assert len(res["data"]["requirements"]) == 1

    async def fake_list_diag(prompt):
        return json.dumps([{"error_type": "AssertionError", "probable_cause": "Bad email check", "severity": "high"}])

    monkeypatch.setattr(orch.llm, "generate", fake_list_diag)
    diag = asyncio.run(orch.diagnose("AssertionError"))
    assert diag["probable_cause"] == "Bad email check"


def test_code_analyze_rejects_path_outside_project(tmp_path):
    proj_dir = tmp_path / "app"
    other_dir = tmp_path / "app-private"
    proj_dir.mkdir()
    other_dir.mkdir()
    (proj_dir / "main.py").write_text("x = 1\n", encoding="utf-8")
    (other_dir / "secret.py").write_text("secret = 1\n", encoding="utf-8")

    r = client.post("/projects", json={"name": "PathCheck", "source_path": str(proj_dir)})
    pid = r.json()["id"]
    blocked = client.get(f"/projects/{pid}/code/analyze", params={"path": str(other_dir)})
    assert blocked.status_code == 403


def test_source_path_blocked_in_multi_user_mode_and_project_rename_delete(monkeypatch, tmp_path):
    # Multi-user mode blocks arbitrary local source_path creation
    monkeypatch.setenv("AUTH_LOCAL_MODE", "false")
    monkeypatch.delenv("TESTORA_ALLOW_SOURCE_ROOTS", raising=False)
    blocked = client.post("/projects", json={"name": "EvilPath", "source_path": str(tmp_path)})
    assert blocked.status_code == 403

    # Allowlisted root works even in multi-user mode
    allowed_dir = tmp_path / "allowed"
    allowed_dir.mkdir()
    monkeypatch.setenv("TESTORA_ALLOW_SOURCE_ROOTS", str(allowed_dir))
    ok = client.post("/projects", json={"name": "AllowedPath", "source_path": str(allowed_dir)})
    assert ok.status_code == 200, ok.text
    pid = ok.json()["id"]

    # Rename & delete project
    renamed = client.patch(f"/projects/{pid}", json={"name": "RenamedProject"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "RenamedProject"
    deleted = client.delete(f"/projects/{pid}")
    assert deleted.status_code == 200 and deleted.json()["deleted"] is True
    assert client.get(f"/projects/{pid}").status_code == 404


def test_rate_limiter_returns_429_when_limit_exceeded(monkeypatch):
    from fastapi import HTTPException
    from app.services.rate_limit import enforce_rate_limit, reset_rate_limits

    reset_rate_limits()
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    fake_req = SimpleNamespace(headers={}, client=SimpleNamespace(host="10.0.0.1"))
    enforce_rate_limit(fake_req, "unit-scope", max_requests=2, window_s=60)
    enforce_rate_limit(fake_req, "unit-scope", max_requests=2, window_s=60)
    try:
        enforce_rate_limit(fake_req, "unit-scope", max_requests=2, window_s=60)
        assert False, "Expected HTTP 429"
    except HTTPException as exc:
        assert exc.status_code == 429
    finally:
        reset_rate_limits()
