import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone

os.environ["TESTORA_DB_URL"] = "sqlite:///:memory:"
os.environ["TESTORA_RUNNER_MODE"] = "local"
os.environ["GEMINI_API_KEY"] = ""
os.environ["OLLAMA_ENABLED"] = "false"
os.environ["TESTORA_LLM_BASE_URL"] = ""
os.environ["TESTORA_LLM_API_KEY"] = ""

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import app  # noqa: E402
from app import models  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.services.auth import get_current_user  # noqa: E402

Base.metadata.create_all(bind=engine)
app.dependency_overrides[get_current_user] = lambda: models.User(
    id=1, email="legacy-tests@testora.local", email_verified=True
)
client = TestClient(app)


def test_full_agent_flow():
    # 0 root
    r = client.get("/")
    assert r.status_code == 200 and r.json()["name"] == "TESTORA"
    health = client.get("/health").json()
    assert health["llm"]["provider_status"] == "not_checked"
    assert health["llm"]["active_provider"] is None
    assert "GEMINI_API_KEY" not in repr(health)

    # 1 create project with demo sample source
    sample = Path(__file__).resolve().parents[2] / "samples" / "demo_project"
    r = client.post("/projects", json={"name": "Demo", "description": "Demo inscription", "source_path": str(sample)})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]

    # 2 analyze spec
    spec = (sample / "spec.txt").read_text(encoding="utf-8")
    r = client.post(f"/projects/{pid}/analyze-spec", json={"text": spec})
    assert r.status_code == 200, r.text
    assert r.json()["count"] > 0
    reqs = client.get(f"/projects/{pid}/requirements").json()
    assert len(reqs) >= 4

    # 3 code analysis
    r = client.get(f"/projects/{pid}/code/analyze")
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["python_files_count"] >= 1

    # 4 file diagnostics (IDE endpoint)
    r = client.post(f"/projects/{pid}/code/diagnostics", json={"filename": "bad.py", "content": "def oops(:\n    pass\n"})
    assert r.status_code == 200
    assert any(i["severity"] == "critical" for i in r.json()["issues"])

    # 5 generate tests
    r = client.post(f"/projects/{pid}/tests/generate", json={"target": "src/auth.py"})
    assert r.status_code == 200, r.text
    assert r.json()["generated_count"] > 0
    r = client.post(f"/projects/{pid}/tests/run", json={})
    assert r.status_code == 200, r.text
    assert "generated_tests" in r.json()["target"]
    assert r.json()["run"]["status"] == "not_verified"
    assert r.json()["run"]["summary"]["passed"] == 0
    assert r.json()["run"]["summary"]["skipped"] > 0
    tests = client.get(f"/projects/{pid}/tests").json()
    assert len(tests) > 0

    # 6 run real pytest on the demo project (should fail on intentional bug)
    r = client.post(f"/projects/{pid}/tests/run", json={"test_path": str(sample / "tests")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["run"]["status"] == "failed", body
    assert body["run"]["summary"]["failed"] >= 1
    assert len(body["anomalies"]) >= 1

    # 7 anomalies, memory and similarity search
    anomalies = client.get(f"/projects/{pid}/anomalies").json()
    assert len(anomalies) >= 1
    mem = client.get(f"/projects/{pid}/memory").json()
    assert len(mem) >= 1
    similar = client.post(f"/projects/{pid}/memory/search", json={"message": "AssertionError expected ValueError for invalid email"}).json()
    assert len(similar) >= 1

    # 8 memory suggestions remain unverified until explicitly validated.
    mid = mem[0]["id"]
    assert mem[0]["is_validated"] is False
    assert mem[0]["proposed_solution"] and not mem[0]["validated_solution"]
    r = client.post(f"/projects/{pid}/memory/{mid}/validate", json={"validated_solution": "Valider le format email avec une regex ou email-validator."})
    assert r.status_code == 200 and r.json()["is_validated"] is True

    # 8b freeform diagnosis auto-detects the technology (no list, no selection)
    r = client.post(f"/projects/{pid}/diagnose", json={
        "message": "java.lang.NullPointerException: Cannot invoke method on null at App.java:42",
        "source": "build CI",
    })
    assert r.status_code == 200, r.text
    diag = r.json()
    assert diag["severity"] in ("high", "medium", "critical")
    assert diag["detected_technology"] == "java"
    assert any(a["detected_technology"] == "java" for a in client.get(f"/projects/{pid}/anomalies").json())
    mem_all = client.get(f"/projects/{pid}/memory").json()
    assert any(m["language"] == "java" for m in mem_all)

    # 9 chat
    r = client.post("/chat", json={"project_id": pid, "message": "Prépare un rapport de qualité"})
    assert r.status_code == 200 and r.json()["answer"]

    # 10 report
    r = client.post(f"/projects/{pid}/reports")
    assert r.status_code == 200, r.text
    report = client.get(f"/projects/{pid}/reports/latest").json()
    assert report["requirements"]["total"] >= 4
    assert report["requirements"]["covered_by_tests"] >= 4
    assert report["anomalies"]["total"] >= 1

    # 11 summary
    summary = client.get(f"/projects/{pid}/summary").json()
    assert summary["counts"]["runs"] >= 1


def test_autonomous_cycle_without_validations():
    """A single chat request runs the full QA cycle autonomously."""
    sample = Path(__file__).resolve().parents[2] / "samples" / "demo_project"
    r = client.post("/projects", json={"name": "Autonome", "description": "Cycle complet", "source_path": str(sample)})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    spec = (sample / "spec.txt").read_text(encoding="utf-8")

    r = client.post("/chat", json={
        "project_id": pid,
        "message": "Exécute le cycle complet en autonomie : analyse, génération, exécution, diagnostic et rapport.",
        "context": {"spec_text": spec},
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["safety"]["mode"] == "autonomous"
    assert body["safety"]["requires_validation"] == []
    tools = {a["tool"]: a["status"] for a in body["actions"]}
    assert tools.get("analyze-spec") == "executed"
    assert tools.get("analyze-code") == "executed"
    assert tools.get("generate-tests") == "executed"
    assert tools.get("run-tests") == "executed"
    assert tools.get("report") == "executed"
    run_action = next(action for action in body["actions"] if action["tool"] == "run-tests")
    assert "generated_tests" in run_action["result"]["target"]
    assert "Actions exécutées automatiquement" in body["answer"]
    assert client.get(f"/projects/{pid}/reports").json()
    assert all(not m["is_validated"] for m in client.get(f"/projects/{pid}/memory").json())


def test_automatic_diagnosis_scans_project_without_error_message(tmp_path, monkeypatch):
    from app.services.llm import AIOrchestrator

    async def diagnose_issue(self, message, context=""):
        return {
            "severity": "high",
            "confidence": "confirmed",
            "probable_cause": "Erreur de syntaxe détectée.",
            "suggestion": "Corriger la syntaxe.",
            "technology": "python",
        }

    monkeypatch.setattr(AIOrchestrator, "diagnose", diagnose_issue)
    source = tmp_path / "source"
    source.mkdir()
    (source / "broken.py").write_text("def broken(:\n    pass\n", encoding="utf-8")

    r = client.post("/projects", json={"name": "Diagnostic automatique", "source_path": str(source)})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]

    r = client.post(f"/projects/{pid}/diagnose/automatic")
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["scanned_files_count"] == 1
    assert len(result["anomalies"]) == 1
    assert result["anomalies"][0]["file_path"] == "broken.py"
    assert result["anomalies"][0]["kind"] == "confirmed"


def test_test_lab_autonomous_without_target():
    """Test lab runs generation, execution, diagnosis and report without targeting a file/module."""
    sample = Path(__file__).resolve().parents[2] / "samples" / "demo_project"
    r = client.post("/projects", json={"name": "Labo", "description": "Sans ciblage", "source_path": str(sample)})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    r = client.post(f"/projects/{pid}/analyze-spec", json={"text": (sample / "spec.txt").read_text(encoding="utf-8")})
    assert r.status_code == 200

    r = client.post("/chat", json={
        "project_id": pid,
        "message": "Génère et exécute les tests automatiquement, diagnostique les échecs et génère le rapport qualité.",
        "context": {},
    })
    assert r.status_code == 200, r.text
    tools = {a["tool"]: a["status"] for a in r.json()["actions"]}
    assert tools.get("generate-tests") == "executed"
    assert tools.get("run-tests") == "executed"
    assert tools.get("report") == "executed"
    assert client.get(f"/projects/{pid}/runs").json()
    assert client.get(f"/projects/{pid}/reports/latest").json()


def test_project_upload_and_report_revue_detail(tmp_path, monkeypatch):
    """Any developer can upload a zip project and open a detailed revue report."""
    import io
    import zipfile

    monkeypatch.setenv("TESTORA_WORKSPACE", str(tmp_path / "workspace"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("mon-app/app.py", "def add(a, b):\n    return a + b\n")
        zf.writestr("../evil.txt", "should be ignored")
        zf.writestr("mon-app/.env", "SECRET=do-not-extract")
    buf.seek(0)

    r = client.post(
        "/projects/upload",
        data={"name": "Mon App", "description": "Import web"},
        files={"file": ("mon-app.zip", buf.getvalue(), "application/zip")},
    )
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    src = Path(r.json()["source_path"])
    assert (src / "app.py").is_file()
    assert not (src / ".env").exists()
    assert not (src.parents[1] / "evil.txt").exists()

    r = client.post(f"/projects/{pid}/reports")
    assert r.status_code == 200, r.text
    created = r.json()
    assert created["title"].startswith("Revue #")
    detail = client.get(f"/projects/{pid}/reports/{created['id']}")
    assert detail.status_code == 200
    assert detail.json()["content"]["project"]["name"] == "Mon App"


def test_docx_spec_upload_extracts_text_and_rejects_malformed_documents(monkeypatch):
    import io
    from docx import Document
    from app.services.llm import AIOrchestrator

    async def analyze_spec(self, text):
        assert "créer un compte utilisateur" in text
        return {
            "source": "test",
            "data": {
                "requirements": [{
                    "type": "functional",
                    "title": "Créer un compte utilisateur",
                    "description": "L'utilisateur peut créer un compte.",
                    "priority": "high",
                    "ambiguities": "",
                }],
                "missing_info": [],
            },
        }

    monkeypatch.setattr(AIOrchestrator, "analyze_spec", analyze_spec)
    project = client.post("/projects", json={"name": "DOCX"}).json()
    document = Document()
    document.add_paragraph("Le système doit créer un compte utilisateur.")
    buffer = io.BytesIO()
    document.save(buffer)

    uploaded = client.post(
        f"/projects/{project['id']}/analyze-spec/upload",
        files={"file": ("spec.docx", buffer.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["count"] == 1

    malformed = client.post(
        f"/projects/{project['id']}/analyze-spec/upload",
        files={"file": ("broken.docx", b"not a DOCX document", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert malformed.status_code == 400


def test_report_detail_contains_historical_requirements_tests_runs_and_anomalies():
    r = client.post("/projects", json={"name": "Historique détaillé"})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    before_report = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1)

    with SessionLocal() as db:
        db.add(models.Requirement(
            project_id=pid,
            req_id="REQ-REPORT",
            title="Créer un compte",
            description="Un compte utilisateur peut être créé.",
            priority="high",
        ))
        db.add(models.TestCase(
            project_id=pid,
            test_id="TC-REPORT",
            name="Création nominale",
            requirement_req_id="REQ-REPORT",
            preconditions="Utilisateur non inscrit",
            test_data="email valide",
            steps=["Saisir les informations", "Valider"],
            expected_result="Le compte est créé",
        ))
        db.add(models.TestRun(
            project_id=pid,
            status="failed",
            tool="pytest",
            command="pytest tests",
            summary={"failed": 1},
            created_at=before_report,
        ))
        db.add(models.Anomaly(
            project_id=pid,
            test_name="Création nominale",
            severity="high",
            message="La création échoue.",
            probable_cause="Validation incorrecte.",
            suggestion="Corriger la validation.",
            created_at=before_report,
        ))
        legacy_report = models.Report(
            project_id=pid,
            title="Rapport ancien",
            content={},
            created_at=before_report + timedelta(milliseconds=100),
        )
        db.add(legacy_report)
        db.commit()
        legacy_report_id = legacy_report.id

    created = client.post(f"/projects/{pid}/reports")
    assert created.status_code == 200, created.text
    report_id = created.json()["id"]
    future = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
    with SessionLocal() as db:
        db.add(models.TestRun(project_id=pid, status="passed", created_at=future))
        db.add(models.Anomaly(project_id=pid, message="Anomalie postérieure", created_at=future))
        db.commit()

    detail = client.get(f"/projects/{pid}/reports/{report_id}")
    assert detail.status_code == 200, detail.text
    content = detail.json()["content"]
    assert [item["req_id"] for item in content["requirement_details"]] == ["REQ-REPORT"]
    assert [item["test_id"] for item in content["test_cases"]] == ["TC-REPORT"]
    assert [item["summary"] for item in content["execution_history"]] == [{"failed": 1}]
    assert [item["message"] for item in content["anomaly_details"]] == ["La création échoue."]

    legacy_detail = client.get(f"/projects/{pid}/reports/{legacy_report_id}")
    assert legacy_detail.status_code == 200, legacy_detail.text
    legacy_content = legacy_detail.json()["content"]
    assert [item["summary"] for item in legacy_content["execution_history"]] == [{"failed": 1}]
    assert [item["message"] for item in legacy_content["anomaly_details"]] == ["La création échoue."]

