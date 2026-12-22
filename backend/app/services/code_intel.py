import ast
import os
from pathlib import Path
from typing import Dict, Any, List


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
