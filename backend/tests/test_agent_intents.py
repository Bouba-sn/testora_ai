import asyncio
from types import SimpleNamespace

from app.routers import tests as tests_router
from app.services.autonomous import execute_intents


def test_explicit_no_run_request_is_respected(monkeypatch):
    calls = []

    async def run_tests(**kwargs):
        calls.append("run")

    monkeypatch.setattr(tests_router, "run_tests", run_tests)
    actions = asyncio.run(execute_intents(
        db=object(),
        project=SimpleNamespace(id=1, source_path=""),
        message="Ne lance pas les tests, explique-moi seulement les problèmes.",
    ))

    assert actions == []
    assert calls == []


def test_generate_tests_without_running_them(monkeypatch):
    calls = []

    def generate_tests(**kwargs):
        calls.append("generate")
        return {"generated_count": 1}

    async def run_tests(**kwargs):
        calls.append("run")

    monkeypatch.setattr(tests_router, "generate_tests", generate_tests)
    monkeypatch.setattr(tests_router, "run_tests", run_tests)
    actions = asyncio.run(execute_intents(
        db=object(),
        project=SimpleNamespace(id=1, source_path=""),
        message="Génère des tests sans les exécuter.",
    ))

    assert [action["tool"] for action in actions] == ["generate-tests"]
    assert calls == ["generate"]


def test_pedagogical_test_question_does_not_trigger_generation(monkeypatch):
    calls = []

    def generate_tests(**kwargs):
        calls.append("generate")

    monkeypatch.setattr(tests_router, "generate_tests", generate_tests)
    actions = asyncio.run(execute_intents(
        db=object(),
        project=SimpleNamespace(id=1, source_path=""),
        message="Comment créer un bon test ?",
    ))

    assert actions == []
    assert calls == []


def test_database_write_instruction_prevents_test_generation(monkeypatch):
    calls = []

    def generate_tests(**kwargs):
        calls.append("generate")

    monkeypatch.setattr(tests_router, "generate_tests", generate_tests)
    actions = asyncio.run(execute_intents(
        db=object(),
        project=SimpleNamespace(id=1, source_path=""),
        message="Génère et exécute les tests, mais ne touche pas à la base de données.",
        context={"spec_text": "Exigence à analyser"},
    ))

    assert actions == []
    assert calls == []
