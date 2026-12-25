import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Dict, Any, List

from .. import config  # noqa: F401 - load local runner settings
from .common import normalize_error_message


SANDBOX_IMAGE = "testora-python-sandbox:latest"
MAX_SNAPSHOT_FILES = 5000
MAX_SNAPSHOT_BYTES = 100 * 1024 * 1024
MAX_SNAPSHOT_FILE_BYTES = 10 * 1024 * 1024
SKIP_SNAPSHOT_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".next",
    ".aws", ".azure", ".docker", ".gnupg", ".kube", ".ssh",
}
SECRET_FILE_NAMES = {
    ".env", ".npmrc", ".pypirc", ".netrc", ".git-credentials",
    "credentials.json", "service-account.json", "id_rsa", "id_ed25519",
}
SECRET_FILE_SUFFIXES = (".pem", ".key", ".pfx", ".p12", ".secret")


def run_pytest(
    target_path: str,
    cwd: str = None,
    timeout_s: int = 120,
    project_root: str = None,
) -> Dict[str, Any]:
    mode = os.getenv("TESTORA_RUNNER_MODE", "docker").strip().lower()
    if mode == "local":
        return _run_pytest_local(target_path, cwd, timeout_s)
    if mode != "docker":
        return _runner_error(
            target_path,
            f"Mode d'exécution TESTORA_RUNNER_MODE invalide: {mode!r}. Valeurs autorisées: docker, local.",
            mode,
        )
    return _run_pytest_docker(target_path, project_root or cwd, timeout_s)


def _runner_error(target_path: str, message: str, mode: str) -> Dict[str, Any]:
    return {
        "status": "error",
        "execution_mode": mode,
        "runner_error": True,
        "command": "",
        "stdout": "",
        "stderr": message,
        "summary": {"passed": 0, "failed": 0, "errors": 1, "skipped": 0, "total": 0},
        "failures": [{"test_name": "runner", "message": message, "file_path": target_path, "line": None}],
    }


def _is_secret_file(path: Path) -> bool:
    name = path.name.lower()
    return name in SECRET_FILE_NAMES or name.startswith(".env.") or name.endswith(SECRET_FILE_SUFFIXES)


def _copy_file_limited(source: Path, destination: Path, totals: List[int]) -> None:
    source_stat = source.stat()
    if not stat.S_ISREG(source_stat.st_mode):
        return
    if source_stat.st_size > MAX_SNAPSHOT_FILE_BYTES:
        raise ValueError(f"Fichier trop volumineux pour le sandbox (max 10 Mo): {source.name}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    copied = 0
    with source.open("rb") as src, destination.open("wb") as dst:
        while True:
            chunk = src.read(64 * 1024)
            if not chunk:
                break
            copied += len(chunk)
            totals[0] += len(chunk)
            if copied > MAX_SNAPSHOT_FILE_BYTES or totals[0] > MAX_SNAPSHOT_BYTES:
                raise ValueError("Instantané du projet trop volumineux pour le sandbox (max 100 Mo)")
            dst.write(chunk)
    totals[1] += 1
    if totals[1] > MAX_SNAPSHOT_FILES:
        raise ValueError("Trop de fichiers pour le sandbox (max 5000)")


def _copy_tree_limited(source: Path, destination: Path, totals: List[int]) -> None:
    source = source.resolve()
    if not source.is_dir():
        raise ValueError(f"Dossier de projet ou de tests introuvable: {source}")
    destination.mkdir(parents=True, exist_ok=True)
    for root, dirs, files in os.walk(source, followlinks=False):
        root_path = Path(root)
        dirs[:] = [
            name for name in dirs
            if name.lower() not in SKIP_SNAPSHOT_DIRS
            and not (root_path / name).is_symlink()
        ]
        relative = root_path.relative_to(source)
        (destination / relative).mkdir(parents=True, exist_ok=True)
        for name in files:
            source_file = root_path / name
            if source_file.is_symlink() or _is_secret_file(source_file):
                continue
            _copy_file_limited(source_file, destination / relative / name, totals)


def _find_docker_cli() -> str:
    docker = shutil.which("docker")
    if docker:
        return docker
    if os.name != "nt":
        return ""
    install_roots = []
    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        install_roots.append(Path(local_app_data) / "Programs" / "DockerDesktop")
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        program_files = os.getenv(variable)
        if program_files:
            install_roots.append(Path(program_files) / "Docker" / "Docker")
    for root in install_roots:
        candidate = root / "resources" / "bin" / "docker.exe"
        if candidate.is_file():
            return str(candidate)
    return ""


def _run_pytest_docker(target_path: str, project_root: str, timeout_s: int) -> Dict[str, Any]:
    docker = _find_docker_cli()
    if not docker:
        return _runner_error(
            target_path,
            "Docker CLI introuvable. TESTORA refuse l'exécution locale non isolée; installez/démarrez Docker Desktop et ajoutez docker au PATH.",
            "docker",
        )

    target = Path(target_path).resolve()
    source = Path(project_root).resolve() if project_root else None
    if source and not source.is_dir():
        return _runner_error(target_path, f"Dossier source du projet introuvable: {source}", "docker")
    if not target.exists():
        return _runner_error(target_path, f"Cible de test introuvable: {target}", "docker")

    image = os.getenv("TESTORA_SANDBOX_IMAGE", SANDBOX_IMAGE).strip()
    if not image:
        return _runner_error(target_path, "TESTORA_SANDBOX_IMAGE ne peut pas être vide.", "docker")
    container_name = f"testora-run-{uuid.uuid4().hex[:20]}"
    runtime_env = {"path", "systemroot", "windir", "temp", "tmp", "pathext", "userprofile", "homedrive", "homepath"}
    docker_env = {key: value for key, value in os.environ.items() if key.lower() in runtime_env}
    stdout = ""
    stderr = ""
    exit_code = 125
    command: List[str] = []

    try:
        with tempfile.TemporaryDirectory(prefix="testora-sandbox-") as temp_name:
            temp_root = Path(temp_name)
            staged_project = temp_root / "project"
            staged_project.mkdir()
            totals = [0, 0]
            if source:
                _copy_tree_limited(source, staged_project, totals)

            if source:
                try:
                    relative_target = target.relative_to(source)
                    container_target = "/project/" + relative_target.as_posix()
                    target_mount = None
                except ValueError:
                    relative_target = None
                    staged_tests = temp_root / "tests"
                    if target.is_dir():
                        _copy_tree_limited(target, staged_tests, totals)
                        container_target = "/tests"
                    else:
                        staged_tests.mkdir()
                        _copy_file_limited(target, staged_tests / target.name, totals)
                        container_target = f"/tests/{target.name}"
                    target_mount = staged_tests
            else:
                staged_tests = temp_root / "tests"
                if target.is_dir():
                    _copy_tree_limited(target, staged_tests, totals)
                    container_target = "/tests"
                else:
                    staged_tests.mkdir()
                    _copy_file_limited(target, staged_tests / target.name, totals)
                    container_target = f"/tests/{target.name}"
                target_mount = staged_tests

            mounts = [f"type=bind,source={staged_project},target=/project,readonly"]
            if target_mount:
                mounts.append(f"type=bind,source={target_mount},target=/tests,readonly")
            if any("," in str(path) for path in (staged_project, target_mount) if path):
                return _runner_error(target_path, "Les chemins Docker ne peuvent pas contenir de virgule.", "docker")

            command = [
                docker, "run",
                "--name", container_name,
                "--pull=never",
                "--network=none",
                "--read-only",
                "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=128m",
                "--memory=512m",
                "--memory-swap=512m",
                "--cpus=1",
                "--pids-limit=64",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges:true",
                "--user=10001:10001",
                "--workdir=/project",
                "--mount", mounts[0],
            ]
            if target_mount:
                command.extend(["--mount", mounts[1]])
            command.extend([
                "--env", "PYTHONUTF8=1",
                "--env", "PYTHONPATH=/project",
                "--env", "PYTHONDONTWRITEBYTECODE=1",
                image,
                "python", "-m", "pytest", container_target, "-q", "--maxfail=50",
                "-p", "no:cacheprovider",
                "--json-report", "--json-report-file=/tmp/testora-report.json",
            ])
            try:
                proc = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=timeout_s,
                    env=docker_env,
                )
                stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
            except subprocess.TimeoutExpired as exc:
                stdout = exc.stdout if isinstance(exc.stdout, str) else ""
                stderr = f"Timeout Docker : exécution dépassée ({timeout_s}s)."
                cleanup_error = _remove_docker_container(docker, container_name, docker_env)
                if cleanup_error:
                    stderr += f" {cleanup_error}"
                return _runner_error(target_path, stderr, "docker")
            except OSError as exc:
                return _runner_error(target_path, f"Impossible de démarrer Docker: {exc}", "docker")

            host_report = temp_root / "report.json"
            try:
                copied = subprocess.run(
                    [docker, "cp", f"{container_name}:/tmp/testora-report.json", str(host_report)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    env=docker_env,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                copied = None
                copy_error = f"Impossible de récupérer le rapport pytest du conteneur: {exc}"
            else:
                copy_error = copied.stderr.strip()
            cleanup_error = _remove_docker_container(docker, container_name, docker_env)
            if copied and copied.returncode == 0 and host_report.is_file():
                result = _parse_pytest_result(
                    target_path,
                    command,
                    stdout,
                    stderr,
                    exit_code,
                    host_report,
                    execution_mode="docker",
                )
            elif exit_code == 125 or (
                not (copied and copied.returncode == 0 and host_report.is_file())
                and any(tok in (stderr + stdout).lower() for tok in (
                    "dockerdesktoplinuxengine",
                    "cannot connect to the docker daemon",
                    "failed to connect to the docker api",
                    "is the docker daemon running",
                ))
            ):
                message = stderr.strip() or stdout.strip() or "Docker n'a pas pu démarrer le conteneur de test."
                result = _runner_error(
                    target_path,
                    "Docker est arrêté ou inaccessible. Démarrez Docker Desktop (ou définissez explicitement TESTORA_RUNNER_MODE=local pour le développement local). Détail : "
                    + message[-2000:],
                    "docker",
                )
            else:
                if copy_error:
                    stderr = (stderr + "\n" + copy_error).strip()
                result = _parse_pytest_result(
                    target_path,
                    command,
                    stdout,
                    stderr,
                    exit_code,
                    None,
                    execution_mode="docker",
                )
            if cleanup_error:
                result["stderr"] = (result.get("stderr", "") + "\n" + cleanup_error).strip()[-15000:]
                if result.get("status") == "passed":
                    result["status"] = "error"
            return result
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return _runner_error(target_path, str(exc), "docker")


def _remove_docker_container(docker: str, container_name: str, env: Dict[str, str]) -> str:
    try:
        removed = subprocess.run(
            [docker, "rm", "-f", container_name],
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
        )
        if removed.returncode not in (0, 1):
            return removed.stderr.strip() or "Nettoyage du conteneur impossible."
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"Nettoyage du conteneur impossible: {exc}"
    return ""


def _parse_pytest_result(
    target_path: str,
    command: List[str],
    stdout: str,
    stderr: str,
    code: int,
    report_path: Path = None,
    execution_mode: str = "local",
) -> Dict[str, Any]:
    failures: List[Dict[str, Any]] = []
    test_outcomes: Dict[str, str] = {}
    summary = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0, "total": 0}
    if report_path and report_path.is_file():
        try:
            data = json.loads(report_path.read_text(encoding="utf-8", errors="ignore"))
            stats = data.get("summary", {})
            summary = {
                "passed": int(stats.get("passed", 0) or 0),
                "failed": int(stats.get("failed", 0) or 0),
                "errors": int(stats.get("error", 0) or 0),
                "skipped": int(stats.get("skipped", 0) or 0),
                "total": int(stats.get("total", 0) or 0),
            }
            for test in data.get("tests", []):
                outcome = str(test.get("outcome") or "").lower()
                nodeid = str(test.get("nodeid") or "")
                if nodeid:
                    test_outcomes[nodeid] = outcome
                if outcome not in ("failed", "error"):
                    continue
                call = test.get("call", {}) or {}
                crash = call.get("crash", {}) or {}
                longrepr = call.get("longrepr") or ""
                message = crash.get("message") or (
                    longrepr[:1000] if isinstance(longrepr, str) else str(longrepr)[:1000]
                )
                failures.append({
                    "test_name": test.get("nodeid", "unknown"),
                    "message": normalize_error_message(str(message)),
                    "raw_message": str(message)[:4000],
                    "file_path": crash.get("path") or test.get("nodeid", "").split("::")[0],
                    "line": crash.get("lineno"),
                    "outcome": outcome,
                })
        except (OSError, ValueError, TypeError):
            report_path = None

    if not report_path or not report_path.is_file():
        output = stdout + "\n" + stderr

        def count(label: str) -> int:
            match = re.search(r"(\d+)\s+" + label, output)
            return int(match.group(1)) if match else 0

        summary = {
            "passed": count("passed"),
            "failed": count("failed"),
            "errors": count("error") + count("errors"),
            "skipped": count("skipped"),
            "total": 0,
        }
        summary["total"] = sum(summary.values())
        for block in re.split(r"\n=+\n", output):
            if "FAILED" not in block and "ERROR" not in block:
                continue
            match = re.search(r"(FAILED|ERROR)\s+([^\s]+)", block)
            test_name = match.group(2) if match else "test"
            message_match = re.search(r"(E\s+.+)", block)
            message = message_match.group(1) if message_match else block.strip()[:500]
            file_match = re.search(r"([\w./\\-]+\.py):(\d+)", block)
            failures.append({
                "test_name": test_name,
                "message": normalize_error_message(message),
                "raw_message": block.strip()[:4000],
                "file_path": file_match.group(1) if file_match else "",
                "line": int(file_match.group(2)) if file_match else None,
                "outcome": "failed" if "FAILED" in block else "error",
            })

    if summary["failed"] or summary["errors"] or code != 0:
        status = "failed"
    elif summary["passed"]:
        status = "passed"
    else:
        status = "not_verified"
    if code != 0 and summary["total"] == 0 and not failures:
        status = "error"
        failures.append({
            "test_name": "collection",
            "message": normalize_error_message(stderr or stdout),
            "raw_message": (stderr or stdout)[:4000],
            "file_path": target_path,
            "line": None,
            "outcome": "error",
        })
    return {
        "status": status,
        "execution_mode": execution_mode,
        "command": subprocess.list2cmdline(command),
        "stdout": stdout[-15000:],
        "stderr": stderr[-15000:],
        "summary": summary,
        "failures": failures,
        "test_outcomes": test_outcomes,
    }


def _run_pytest_local(target_path: str, cwd: str = None, timeout_s: int = 120) -> Dict[str, Any]:
    target = Path(target_path)
    if not target.exists():
        return {
            "status": "error",
            "execution_mode": "local",
            "runner_error": True,
            "command": "",
            "stdout": "",
            "stderr": f"Cible de test introuvable: {target_path}",
            "summary": {"passed": 0, "failed": 0, "errors": 1, "skipped": 0, "total": 0},
            "failures": [{"test_name": "collection", "message": f"Cible introuvable: {target_path}", "file_path": str(target), "line": None}],
            "test_outcomes": {},
        }

    report_path = Path(tempfile.gettempdir()) / f"testora-report-{uuid.uuid4().hex}.json"
    cmd = [sys.executable, "-m", "pytest", str(target), "-q", "--maxfail=50", f"--json-report", f"--json-report-file={report_path}"]
    # If pytest-json-report not installed, fallback to plain pytest
    runtime_env = {"path", "systemroot", "windir", "temp", "tmp", "pathext"}
    env = {key: value for key, value in os.environ.items() if key.lower() in runtime_env}
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if cwd:
        env["PYTHONPATH"] = str(Path(cwd).resolve())
    try:
        proc = subprocess.run(cmd, cwd=cwd or str(target.parent), capture_output=True, text=True, timeout=timeout_s, env=env)
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
        used_json = report_path.exists()
    except subprocess.TimeoutExpired as e:
        if report_path.exists():
            report_path.unlink()
        return {
            "status": "error",
            "execution_mode": "local",
            "runner_error": True,
            "command": " ".join(cmd),
            "stdout": (e.stdout or "") if isinstance(e.stdout, str) else "",
            "stderr": f"Timeout: exécution dépassée ({timeout_s}s).",
            "summary": {"passed": 0, "failed": 0, "errors": 1, "skipped": 0, "total": 0},
            "failures": [{"test_name": "timeout", "message": f"Timeout après {timeout_s}s", "file_path": str(target), "line": None}],
        }
    except Exception as e:
        if report_path.exists():
            report_path.unlink()
        return {
            "status": "error",
            "execution_mode": "local",
            "runner_error": True,
            "command": " ".join(cmd),
            "stdout": "",
            "stderr": str(e),
            "summary": {"passed": 0, "failed": 0, "errors": 1, "skipped": 0, "total": 0},
            "failures": [{"test_name": "runner", "message": str(e), "file_path": str(target), "line": None}],
        }

    failures: List[Dict[str, Any]] = []
    test_outcomes: Dict[str, str] = {}
    summary = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0, "total": 0}
    if used_json:
        try:
            data = json.loads(report_path.read_text(encoding="utf-8", errors="ignore"))
            s = data.get("summary", {})
            summary = {
                "passed": int(s.get("passed", 0) or 0),
                "failed": int(s.get("failed", 0) or 0),
                "errors": int(s.get("error", 0) or 0),
                "skipped": int(s.get("skipped", 0) or 0),
                "total": int(s.get("total", 0) or 0),
            }
            for t in data.get("tests", []):
                outcome = str(t.get("outcome") or "").lower()
                nodeid = str(t.get("nodeid") or "")
                if nodeid:
                    test_outcomes[nodeid] = outcome
                if outcome in ("failed", "error"):
                    call = t.get("call", {}) or {}
                    crash = call.get("crash", {}) or {}
                    longrepr = call.get("longrepr") or ""
                    msg = crash.get("message") or (longrepr[:1000] if isinstance(longrepr, str) else str(longrepr)[:1000])
                    failures.append({
                        "test_name": t.get("nodeid", "unknown"),
                        "message": normalize_error_message(str(msg)),
                        "raw_message": str(msg)[:4000],
                        "file_path": crash.get("path") or (t.get("nodeid", "").split("::")[0]),
                        "line": crash.get("lineno"),
                        "outcome": outcome,
                    })
        except Exception:
            used_json = False
        finally:
            if report_path.exists():
                report_path.unlink()

    if not used_json:
        # plain pytest fallback parse
        # rerun without json-report args if first run failed due to unknown plugin
        if "unrecognized arguments: --json-report" in stderr or "no plugin named" in stderr.lower():
            cmd2 = [sys.executable, "-m", "pytest", str(target), "-q", "--maxfail=50"]
            try:
                proc = subprocess.run(cmd2, cwd=cwd or str(target.parent), capture_output=True, text=True, timeout=timeout_s, env=env)
                stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
                cmd = cmd2
            except Exception:
                pass
        out = stdout + "\n" + stderr
        # summary line like: "1 failed, 2 passed in 0.10s" or "2 passed in 0.03s"
        import re
        def grab(label):
            m = re.search(r"(\d+)\s+" + label, out)
            return int(m.group(1)) if m else 0
        summary = {
            "passed": grab("passed"),
            "failed": grab("failed"),
            "errors": grab("error") + grab("errors"),
            "skipped": grab("skipped"),
            "total": 0,
        }
        summary["total"] = sum(summary.values())
        # basic failure extraction
        for block in re.split(r"\n=+\n", out):
            if "FAILED" in block or "ERROR" in block:
                m = re.search(r"(FAILED|ERROR)\s+([^\s]+)", block)
                name = m.group(2) if m else "test"
                # try to capture assertion/message
                msg_match = re.search(r"(E\s+.+)", block)
                msg = msg_match.group(1) if msg_match else block.strip()[:500]
                file_match = re.search(r"([\w./\\-]+\.py):(\d+)", block)
                failures.append({
                    "test_name": name,
                    "message": normalize_error_message(msg),
                    "raw_message": block.strip()[:4000],
                    "file_path": file_match.group(1) if file_match else "",
                    "line": int(file_match.group(2)) if file_match else None,
                    "outcome": "failed" if "FAILED" in block else "error",
                })

    if summary.get("failed", 0) or summary.get("errors", 0) or code != 0:
        status = "failed"
    elif summary.get("passed", 0) > 0:
        status = "passed"
    else:
        status = "not_verified"
    if code != 0 and summary.get("total", 0) == 0 and not failures:
        status = "error"
        failures.append({"test_name": "collection", "message": normalize_error_message(stderr or stdout), "raw_message": (stderr or stdout)[:4000], "file_path": str(target), "line": None, "outcome": "error"})
    return {
        "status": status,
        "execution_mode": "local",
        "runner_error": False,
        "command": " ".join(cmd),
        "stdout": stdout[-15000:],
        "stderr": stderr[-15000:],
        "summary": summary,
        "failures": failures,
        "test_outcomes": test_outcomes,
    }
