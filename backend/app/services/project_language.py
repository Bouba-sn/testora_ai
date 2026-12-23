import os
from pathlib import Path
from typing import Dict, List, Optional


SKIP_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "node_modules", ".next",
    "dist", "build", "vendor",
}


def project_file_counts(root_path: str) -> Dict[str, int]:
    root = Path(root_path)
    counts = {"php": 0, "python": 0}
    if not root.is_dir():
        return counts

    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if name.lower() not in SKIP_DIRS]
        for name in files:
            suffix = Path(name).suffix.lower()
            if suffix == ".php":
                counts["php"] += 1
            elif suffix == ".py":
                counts["python"] += 1
    return counts


def detect_project_languages(root_path: str) -> List[str]:
    counts = project_file_counts(root_path)
    return [language for language in ("php", "python") if counts[language]]


def detect_primary_language(root_path: str) -> Optional[str]:
    counts = project_file_counts(root_path)
    if not any(counts.values()):
        return None
    if counts["php"] > counts["python"]:
        return "php"
    return "python"


def php_test_files(root_path: str) -> List[Path]:
    root = Path(root_path)
    tests = []
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if name.lower() not in SKIP_DIRS and name.lower() != "vendor"]
        current_path = Path(current)
        in_tests_dir = any(part.lower() in {"test", "tests"} for part in current_path.relative_to(root).parts)
        for name in files:
            if Path(name).suffix.lower() != ".php":
                continue
            if name.lower().endswith("test.php") or name.lower().startswith("test_") or in_tests_dir:
                tests.append(current_path / name)
    return tests


def phpunit_runner(root_path: str, in_container: bool = False) -> Optional[List[str]]:
    root = Path(root_path)
    php_tests = php_test_files(root_path)
    if not php_tests:
        return None

    for relative in ("vendor/bin/pest", "vendor/bin/phpunit"):
        candidate = root / relative
        if candidate.is_file():
            runner_path = f"/project/{Path(relative).as_posix()}" if in_container else str(candidate)
            return ["php", runner_path]

    if any((root / name).is_file() for name in ("phpunit.xml", "phpunit.xml.dist")):
        return ["phpunit"]
    return None
