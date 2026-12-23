import os
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional

from .project_language import php_test_files, phpunit_runner
from .runner import (
    SANDBOX_IMAGE,
    _copy_tree_limited,
    _find_docker_cli,
    _remove_docker_container,
    _runner_error,
)


def run_php_project(
    project_root: str,
    test_path: Optional[str] = None,
    timeout_s: int = 120,
) -> Dict[str, Any]:
    root = Path(project_root).resolve()
    if not root.is_dir():
        return _php_error(str(root), f"Dossier source du projet introuvable: {root}")
    target = Path(test_path).resolve() if test_path else None
    if target and (not target.exists() or not _is_within(target, root)):
        return _php_error(str(target), "Chemin de test non autorisé ou introuvable pour ce projet.")

    suite_command = phpunit_runner(str(root))
    mode = os.getenv("TESTORA_RUNNER_MODE", "docker").strip().lower()
    if mode == "local":
        if suite_command:
            return _run_phpunit_local(root, suite_command, timeout_s, target)
        return _run_php_lint_local(root, timeout_s)
    if mode != "docker":
        return _runner_error(
            str(root),
            f"Mode d'exécution TESTORA_RUNNER_MODE invalide: {mode!r}. Valeurs autorisées: docker, local.",
            mode,
        )

    if suite_command:
        return _run_phpunit_docker(root, suite_command, timeout_s, target)
    return _run_php_lint_docker(root, timeout_s)


def _php_error(target: str, message: str, mode: str = "docker") -> Dict[str, Any]:
    result = _runner_error(target, message, mode)
    result["tool"] = "phpunit"
    return result


def _runtime_env() -> Dict[str, str]:
    allowed = {
        "path", "systemroot", "windir", "temp", "tmp", "pathext",
        "userprofile", "homedrive", "homepath",
    }
    return {key: value for key, value in os.environ.items() if key.lower() in allowed}


def _phpunit_result(
    root: Path,
    command: List[str],
    stdout: str,
    stderr: str,
    exit_code: int,
    report_path: Optional[Path],
    execution_mode: str,
) -> Dict[str, Any]:
    summary = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0, "total": 0}
    failures = []
    report_error = ""
    if report_path and report_path.is_file():
        try:
            document = ET.parse(report_path).getroot()
            for case in document.iter("testcase"):
                summary["total"] += 1
                error = case.find("error")
                failure = case.find("failure")
                skipped = case.find("skipped")
                if error is not None:
                    summary["errors"] += 1
                    node = error
                    outcome = "error"
                elif failure is not None:
                    summary["failed"] += 1
                    node = failure
                    outcome = "failed"
                elif skipped is not None:
                    summary["skipped"] += 1
                    continue
                else:
                    summary["passed"] += 1
                    continue
                message = node.attrib.get("message") or (node.text or "").strip()
                failures.append({
                    "test_name": f"{case.attrib.get('class', '')}::{case.attrib.get('name', 'unknown')}",
                    "message": message[:1000],
                    "raw_message": message[:4000],
                    "file_path": case.attrib.get("file", ""),
                    "line": None,
                    "outcome": outcome,
                })
        except (ET.ParseError, OSError) as exc:
            report_error = f"Rapport PHPUnit illisible: {exc}"

    if report_error:
        stderr = (stderr + "\n" + report_error).strip()
    if summary["failed"] or summary["errors"]:
        status = "failed"
    elif summary["passed"]:
        status = "passed"
    elif exit_code:
        status = "error"
    else:
        status = "not_verified"

    if exit_code and summary["total"] == 0:
        status = "error"
        failures.append({
            "test_name": "phpunit",
            "message": (stderr or stdout or "PHPUnit n'a pas pu exécuter la suite.")[-1000:],
            "raw_message": (stderr or stdout)[-4000:],
            "file_path": str(root),
            "line": None,
            "outcome": "error",
        })
    return {
        "status": status,
        "tool": "phpunit",
        "execution_mode": execution_mode,
        "command": subprocess.list2cmdline(command),
        "stdout": stdout[-15000:],
        "stderr": stderr[-15000:],
        "summary": summary,
        "failures": failures,
        "verification_scope": "phpunit",
    }


def _run_phpunit_local(
    root: Path,
    suite_command: List[str],
    timeout_s: int,
    target: Optional[Path] = None,
) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="testora-phpunit-") as temp_name:
        report = Path(temp_name) / "report.xml"
        command = [*suite_command, f"--log-junit={report}"]
        if target:
            command.append(str(target))
        try:
            proc = subprocess.run(
                command,
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=timeout_s,
                env=_runtime_env(),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return _php_error(str(root), f"Impossible d'exécuter PHPUnit: {exc}", "local")
        result = _phpunit_result(root, command, proc.stdout, proc.stderr, proc.returncode, report, "local")
        if result["status"] == "error" and not php_test_files(str(root)):
            result["verification_scope"] = "none"
        return result


def _run_phpunit_docker(
    root: Path,
    suite_command: List[str],
    timeout_s: int,
    target: Optional[Path] = None,
) -> Dict[str, Any]:
    docker = _find_docker_cli()
    if not docker:
        return _php_error(
            str(root),
            "Docker CLI introuvable. TESTORA refuse l'exécution PHP locale non isolée; démarrez Docker Desktop.",
        )
    image = os.getenv("TESTORA_SANDBOX_IMAGE", SANDBOX_IMAGE).strip()
    if not image:
        return _php_error(str(root), "TESTORA_SANDBOX_IMAGE ne peut pas être vide.")

    container = f"testora-php-{uuid.uuid4().hex[:20]}"
    env = _runtime_env()
    command = [
        docker, "run",
        "--name", container,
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
    ]
    stdout = ""
    stderr = ""
    exit_code = 125
    try:
        with tempfile.TemporaryDirectory(prefix="testora-php-sandbox-") as temp_name:
            staged = Path(temp_name) / "project"
            staged.mkdir()
            _copy_tree_limited(root, staged, [0, 0])
            if "," in str(staged):
                return _php_error(str(root), "Les chemins Docker ne peuvent pas contenir de virgule.")
            report = Path(temp_name) / "report.xml"
            container_report = "/tmp/testora-phpunit.xml"
            container_command = [
                *phpunit_runner(str(root), in_container=True),
                f"--log-junit={container_report}",
            ]
            if target:
                container_command.append("/project/" + target.relative_to(root).as_posix())
            command.extend([
                "--mount", f"type=bind,source={staged},target=/project,readonly",
                image,
                *container_command,
            ])
            try:
                proc = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=timeout_s,
                    env=env,
                )
                stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
            except subprocess.TimeoutExpired as exc:
                cleanup_error = _remove_docker_container(docker, container, env)
                message = f"Timeout Docker : exécution PHP dépassée ({timeout_s}s)."
                if cleanup_error:
                    message += f" {cleanup_error}"
                return _php_error(str(root), message)
            except OSError as exc:
                return _php_error(str(root), f"Impossible de démarrer Docker: {exc}")

            try:
                copied = subprocess.run(
                    [docker, "cp", f"{container}:{container_report}", str(report)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    env=env,
                )
            except (OSError, subprocess.TimeoutExpired):
                copied = None
            cleanup_error = _remove_docker_container(docker, container, env)
            report_path = report if copied and copied.returncode == 0 and report.is_file() else None
            if exit_code == 125 and report_path is None:
                message = stderr.strip() or stdout.strip() or "Docker n'a pas pu démarrer le conteneur PHP."
                return _php_error(str(root), message[-4000:])
            result = _phpunit_result(root, command, stdout, stderr, exit_code, report_path, "docker")
            if cleanup_error:
                result["stderr"] = (result.get("stderr", "") + "\n" + cleanup_error).strip()[-15000:]
                if result["status"] == "passed":
                    result["status"] = "error"
            return result
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return _php_error(str(root), str(exc))


def _php_source_files(root: Path) -> List[Path]:
    skipped = {"vendor", ".git", "node_modules", ".venv", "venv", "build", "dist"}
    files = []
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if name.lower() not in skipped]
        current_path = Path(current)
        for name in names:
            if name.lower().endswith(".php"):
                files.append(current_path / name)
    return files[:5000]


def _lint_script() -> str:
    return (
        "import pathlib, subprocess, sys\n"
        "root = pathlib.Path(sys.argv[1])\n"
        "skip = {'vendor', '.git', 'node_modules', '.venv', 'venv', 'build', 'dist'}\n"
        "files = []\n"
        "for current, dirs, names in __import__('os').walk(root, followlinks=False):\n"
        "    dirs[:] = [name for name in dirs if name.lower() not in skip]\n"
        "    files.extend(pathlib.Path(current) / name for name in names if name.lower().endswith('.php'))\n"
        "if len(files) > 5000: sys.exit('Trop de fichiers PHP à vérifier (max 5000).')\n"
        "if not files: sys.exit('Aucun fichier PHP trouvé à vérifier.')\n"
        "failed = 0\n"
        "for file in files:\n"
        "    result = subprocess.run(['php', '-l', str(file)], capture_output=True, text=True)\n"
        "    print(result.stdout or result.stderr, end='')\n"
        "    failed += result.returncode != 0\n"
        "sys.exit(1 if failed else 0)\n"
    )


def _php_lint_result(root: Path, command: List[str], stdout: str, stderr: str, code: int, mode: str) -> Dict[str, Any]:
    files = _php_source_files(root)
    checked = stdout.count("No syntax errors detected")
    syntax_errors = max(0, len(files) - checked) if files else 0
    failures = []
    if syntax_errors:
        failures.append({
            "test_name": "php-lint",
            "message": (stderr or stdout or "Erreur de syntaxe PHP détectée.")[-1000:],
            "raw_message": (stderr + "\n" + stdout)[-4000:],
            "file_path": str(root),
            "line": None,
            "outcome": "failed",
        })
    return {
        "status": "failed" if code and syntax_errors else "not_verified" if code == 0 else "error",
        "tool": "php-lint",
        "execution_mode": mode,
        "command": subprocess.list2cmdline(command),
        "stdout": stdout[-15000:],
        "stderr": stderr[-15000:],
        "summary": {
            "passed": 0,
            "failed": syntax_errors,
            "errors": 0 if syntax_errors else int(code != 0),
            "skipped": 0,
            "php_files_checked": checked,
            "total": checked,
        },
        "failures": failures,
        "verification_scope": "syntax-only",
        "note": "Aucune suite PHPUnit/Pest détectée; cette vérification syntaxique ne teste pas le comportement de l'application.",
    }


def _run_php_lint_local(root: Path, timeout_s: int) -> Dict[str, Any]:
    if not _php_source_files(root):
        return _php_error(str(root), "Aucun fichier PHP à analyser.")
    command = [sys.executable, "-c", _lint_script(), str(root)]
    try:
        proc = subprocess.run(
            command,
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=_runtime_env(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _php_error(str(root), f"Impossible d'exécuter php -l: {exc}", "local")
    return _php_lint_result(root, command, proc.stdout, proc.stderr, proc.returncode, "local")


def _run_php_lint_docker(root: Path, timeout_s: int) -> Dict[str, Any]:
    docker = _find_docker_cli()
    if not docker:
        return _php_error(
            str(root),
            "Docker CLI introuvable. TESTORA refuse l'exécution PHP locale non isolée; démarrez Docker Desktop.",
        )
    image = os.getenv("TESTORA_SANDBOX_IMAGE", SANDBOX_IMAGE).strip()
    if not image:
        return _php_error(str(root), "TESTORA_SANDBOX_IMAGE ne peut pas être vide.")
    container = f"testora-php-lint-{uuid.uuid4().hex[:16]}"
    env = _runtime_env()
    with tempfile.TemporaryDirectory(prefix="testora-php-lint-") as temp_name:
        staged = Path(temp_name) / "project"
        staged.mkdir()
        try:
            _copy_tree_limited(root, staged, [0, 0])
            if "," in str(staged):
                return _php_error(str(root), "Les chemins Docker ne peuvent pas contenir de virgule.")
            command = [
                docker, "run", "--name", container, "--pull=never",
                "--network=none", "--read-only",
                "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=128m",
                "--memory=512m", "--memory-swap=512m", "--cpus=1",
                "--pids-limit=64", "--cap-drop=ALL",
                "--security-opt=no-new-privileges:true",
                "--user=10001:10001", "--workdir=/project",
                "--mount", f"type=bind,source={staged},target=/project,readonly",
                image, "python", "-c", _lint_script(), "/project",
            ]
            try:
                proc = subprocess.run(
                    command, capture_output=True, text=True, timeout=timeout_s, env=env
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                cleanup_error = _remove_docker_container(docker, container, env)
                message = f"Impossible d'exécuter la vérification PHP isolée: {exc}"
                if cleanup_error:
                    message += f" {cleanup_error}"
                return _php_error(str(root), message)
            cleanup_error = _remove_docker_container(docker, container, env)
            result = _php_lint_result(root, command, proc.stdout, proc.stderr, proc.returncode, "docker")
            if cleanup_error:
                result["stderr"] = (result["stderr"] + "\n" + cleanup_error).strip()
                if result["status"] == "not_verified":
                    result["status"] = "error"
            return result
        except (OSError, ValueError) as exc:
            return _php_error(str(root), str(exc))
