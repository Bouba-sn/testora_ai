import ast
import os
from pathlib import Path
from typing import Dict, Any, List
from .project_language import detect_project_languages, php_test_files


def _safe_rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except Exception:
        return str(path)


def analyze_python_project(root_path: str) -> Dict[str, Any]:
    root = Path(root_path)
    if not root.exists():
        return {"error": f"Chemin introuvable: {root_path}", "exists": False}

    py_files: List[Path] = []
    for p in root.rglob("*.py"):
        if any(part in {".venv", "venv", "__pycache__", "node_modules", ".git", "dist", "build"} for part in p.parts):
            continue
        py_files.append(p)

    functions = []
    classes = []
    syntax_errors = []
    risks = []
    test_files = []
    for p in py_files:
        rel = _safe_rel(p, root)
        if rel.startswith("tests") or os.path.basename(rel).startswith("test_"):
            test_files.append(rel)
        try:
            source = p.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            risks.append({"file": rel, "kind": "read_error", "message": str(e), "confidence": "confirmed"})
            continue
        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError as e:
            syntax_errors.append({
                "file": rel,
                "line": e.lineno,
                "message": f"SyntaxError: {e.msg}",
                "confidence": "confirmed",
            })
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.args]
                functions.append({"file": rel, "name": node.name, "args": args, "lineno": node.lineno})
            elif isinstance(node, ast.ClassDef):
                classes.append({"file": rel, "name": node.name, "lineno": node.lineno})
            elif isinstance(node, ast.ExceptHandler) and node.type is None:
                risks.append({"file": rel, "line": node.lineno, "kind": "bare_except", "message": "Exception capturée sans type précis (bare except).", "confidence": "probable"})
        if "print(" in source and "tests" not in rel:
            risks.append({"file": rel, "kind": "print_debug", "message": "Présence de print() pouvant indiquer du debug non nettoyé.", "confidence": "recommendation"})
        if "TODO" in source or "FIXME" in source:
            risks.append({"file": rel, "kind": "todo", "message": "Marqueur TODO/FIXME détecté.", "confidence": "recommendation"})

    public_funcs = [f for f in functions if not f["name"].startswith("_") and not f["file"].startswith("tests")]
    untested_hint = []
    tested_names = set()
    for tf in test_files:
        try:
            t = (root / tf).read_text(encoding="utf-8", errors="ignore")
            for f in public_funcs:
                if f["name"] in t:
                    tested_names.add((f["file"], f["name"]))
        except Exception:
            pass
    for f in public_funcs:
        if (f["file"], f["name"]) not in tested_names:
            untested_hint.append(f)

    return {
        "exists": True,
        "root": str(root),
        "languages_detected": ["python"] if py_files else [],
        "python_files": [_safe_rel(p, root) for p in py_files],
        "test_files": test_files,
        "functions": functions,
        "classes": classes,
        "syntax_errors": syntax_errors,
        "risks": risks,
        "untested_functions_hint": untested_hint[:50],
        "summary": {
            "python_files_count": len(py_files),
            "functions_count": len(functions),
            "classes_count": len(classes),
            "syntax_errors_count": len(syntax_errors),
            "risks_count": len(risks),
            "potentially_untested_count": len(untested_hint),
        },
    }


def _module_name_from_rel(rel: str) -> str:
    """Convert relative Python path like 'src/auth.py' -> 'src.auth'."""
    p = Path(rel)
    parts = list(p.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Build a readable Python function signature WITHOUT its body."""
    prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
    try:
        args_str = ast.unparse(node.args)
    except Exception:
        args_str = ", ".join(a.arg for a in node.args.args)
    ret_str = ""
    if node.returns is not None:
        try:
            ret_str = f" -> {ast.unparse(node.returns)}"
        except Exception:
            ret_str = ""
    doc = ast.get_docstring(node)
    sig = f"{prefix}{node.name}({args_str}){ret_str}:"
    if doc:
        first_line = doc.strip().splitlines()[0][:180]
        sig += f'\n    """{first_line}"""'
    return sig


def extract_function_signatures(root_path: str) -> List[Dict[str, Any]]:
    """Extract ONLY public function signatures (never bodies) for spec-driven testing."""
    root = Path(root_path).resolve()
    if not root.is_dir():
        return []
    skip = {".venv", "venv", "__pycache__", "node_modules", ".git", "dist", "build", "workspace", "tests"}
    signatures: List[Dict[str, Any]] = []
    for p in sorted(root.rglob("*.py")):
        if any(part in skip for part in p.parts):
            continue
        if p.name.startswith("test_") or p.name.endswith("_test.py"):
            continue
        rel = _safe_rel(p, root)
        if rel.startswith("tests"):
            continue
        try:
            source = p.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=rel)
        except (OSError, SyntaxError):
            continue
        module = _module_name_from_rel(rel)
        if not module:
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                signatures.append({
                    "file": rel.replace("\\", "/"),
                    "module": module,
                    "name": node.name,
                    "signature": _format_signature(node),
                    "lineno": node.lineno,
                })
    return signatures


def read_function_source(root_path: str, file_rel: str, func_name: str) -> Dict[str, Any]:
    """Safely read one function's implementation (used ONLY after a failure for diagnosis)."""
    root = Path(root_path).resolve()
    target = (root / file_rel).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        return {"error": f"Fichier introuvable ou hors projet: {file_rel}"}
    try:
        source = target.read_text(encoding="utf-8", errors="ignore")
        tree = ast.parse(source, filename=file_rel)
    except (OSError, SyntaxError) as exc:
        return {"error": str(exc)}
    lines = source.splitlines()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            end = getattr(node, "end_lineno", node.lineno + 30)
            snippet = "\n".join(lines[node.lineno - 1 : end])
            return {
                "file": file_rel.replace("\\", "/"),
                "name": func_name,
                "start_line": node.lineno,
                "end_line": end,
                "code": snippet[:4000],
            }
    return {"error": f"Fonction '{func_name}' introuvable dans {file_rel}"}


def analyze_project(root_path: str) -> Dict[str, Any]:
    """Report project languages and avoid presenting non-Python projects as Python."""
    root = Path(root_path)
    if not root.exists():
        return {"error": f"Chemin introuvable: {root_path}", "exists": False}

    languages = detect_project_languages(root_path)
    php_files = [
        str(path.relative_to(root))
        for path in root.rglob("*.php")
        if not any(part.lower() in {"vendor", ".git", "node_modules", "build", "dist"} for part in path.parts)
    ]
    php_tests = php_test_files(root_path)

    if "python" not in languages:
        return {
            "exists": True,
            "root": str(root),
            "languages_detected": languages,
            "python_files": [],
            "php_files": php_files,
            "test_files": [str(path.relative_to(root)) for path in php_tests],
            "functions": [],
            "classes": [],
            "syntax_errors": [],
            "risks": [],
            "untested_functions_hint": [],
            "analysis_scope": (
                "Inventaire PHP uniquement; l'analyse AST disponible ne prend pas encore en charge PHP."
                if "php" in languages else
                "Aucun fichier Python ou PHP détecté par l'analyseur."
            ),
            "summary": {
                "python_files_count": 0,
                "php_files_count": len(php_files),
                "php_test_files_count": len(php_tests),
                "functions_count": 0,
                "classes_count": 0,
                "syntax_errors_count": 0,
                "risks_count": 0,
                "potentially_untested_count": 0,
            },
        }

    result = analyze_python_project(root_path)
    result["languages_detected"] = languages
    result["php_files"] = php_files
    result["php_test_files"] = [str(path.relative_to(root)) for path in php_tests]
    result["summary"]["php_files_count"] = len(php_files)
    result["summary"]["php_test_files_count"] = len(php_tests)
    if "php" in languages:
        result["analysis_scope"] = "Analyse AST Python et inventaire PHP; les tests PHP sont exécutés séparément."
    return result
