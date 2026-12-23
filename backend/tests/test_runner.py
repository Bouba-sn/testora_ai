import json
import subprocess
from pathlib import Path

from app.services.runner import run_pytest


def test_runner_does_not_expose_server_environment_secrets_or_write_reports_into_project(tmp_path, monkeypatch):
    monkeypatch.setenv("TESTORA_RUNNER_MODE", "local")
    monkeypatch.setenv("TESTORA_TEST_SECRET", "must-not-reach-user-code")
    test_file = tmp_path / "test_env.py"
    test_file.write_text(
        "import os\n"
        "def test_server_secret_is_not_visible():\n"
        "    assert 'TESTORA_TEST_SECRET' not in os.environ\n",
        encoding="utf-8",
    )

    result = run_pytest(str(test_file), cwd=str(tmp_path))

    assert result["status"] == "passed"
    assert result["summary"]["passed"] == 1
    assert not list(tmp_path.glob(".testora-report-*.json"))


def test_docker_runner_isolates_project_and_never_mounts_secret_files(tmp_path, monkeypatch):
    monkeypatch.setenv("TESTORA_RUNNER_MODE", "docker")
    monkeypatch.setenv("GEMINI_API_KEY", "never-pass-to-container")
    monkeypatch.setattr("app.services.runner.shutil.which", lambda _: "docker.exe")

    source = tmp_path / "source"
    source.mkdir()
    (source / "app.py").write_text("value = 1\n", encoding="utf-8")
    (source / ".env").write_text("SECRET=do-not-mount\n", encoding="utf-8")
    (source / ".aws").mkdir()
    (source / ".aws" / "credentials").write_text("secret=do-not-mount\n", encoding="utf-8")
    generated = tmp_path / "workspace" / "generated_tests"
    generated.mkdir(parents=True)
    test_file = generated / "test_generated.py"
    test_file.write_text("def test_pending(): pass\n", encoding="utf-8")
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        if command[1] == "run":
            assert "--network=none" in command
            assert "--read-only" in command
            assert "--memory=512m" in command
            assert "--pids-limit=64" in command
            assert "--cap-drop=ALL" in command
            assert "--security-opt=no-new-privileges:true" in command
            assert "GEMINI_API_KEY" not in kwargs["env"]
            project_mount = command[command.index("--mount") + 1]
            staged_project = Path(project_mount.split("source=", 1)[1].split(",target=", 1)[0])
            assert (staged_project / "app.py").is_file()
            assert not (staged_project / ".env").exists()
            assert not (staged_project / ".aws").exists()
            return subprocess.CompletedProcess(command, 0, stdout="1 skipped", stderr="")
        if command[1] == "cp":
            Path(command[-1]).write_text(json.dumps({
                "summary": {"passed": 0, "failed": 0, "error": 0, "skipped": 1, "total": 1},
                "tests": [{"nodeid": "test_generated.py::test_pending", "outcome": "skipped"}],
            }), encoding="utf-8")
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr("app.services.runner.subprocess.run", fake_run)
    result = run_pytest(str(generated), project_root=str(source))

    assert result["execution_mode"] == "docker"
    assert result["status"] == "not_verified", result.get("stderr")
    assert result["summary"]["skipped"] == 1
    assert any(command[1:3] == ["rm", "-f"] for command in commands)


def test_docker_is_default_and_does_not_fall_back_to_host_execution(monkeypatch, tmp_path):
    monkeypatch.setenv("TESTORA_RUNNER_MODE", "docker")
    monkeypatch.setattr("app.services.runner._find_docker_cli", lambda: "")
    monkeypatch.setattr(
        "app.services.runner.subprocess.run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("local execution attempted")),
    )
    target = tmp_path / "test_untrusted.py"
    target.write_text("def test_nothing(): pass\n", encoding="utf-8")

    result = run_pytest(str(target))

    assert result["execution_mode"] == "docker"
    assert result["status"] == "error"
    assert "refuse l'exécution locale non isolée" in result["stderr"]


def test_docker_cli_is_found_in_standard_per_user_install(monkeypatch, tmp_path):
    from app.services.runner import _find_docker_cli

    cli = tmp_path / "Programs" / "DockerDesktop" / "resources" / "bin" / "docker.exe"
    cli.parent.mkdir(parents=True)
    cli.write_text("", encoding="utf-8")
    monkeypatch.setattr("app.services.runner.shutil.which", lambda _: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert _find_docker_cli() == str(cli)
