from app.services.code_intel import analyze_python_project

def test_analyze_detects_function_and_risk(tmp_path):
    p = tmp_path / "mod.py"
    p.write_text("def add(a,b):\n    return a+b\n\ntry:\n    add(1,2)\nexcept:\n    pass\n", encoding="utf-8")
    res = analyze_python_project(str(tmp_path))
    assert res["summary"]["python_files_count"] == 1
    assert res["summary"]["functions_count"] == 1
    assert any(r["kind"] == "bare_except" for r in res["risks"])


def test_analyze_detects_syntax_error(tmp_path):
    p = tmp_path / "bad.py"
    p.write_text("def oops(:\n    pass\n", encoding="utf-8")
    res = analyze_python_project(str(tmp_path))
    assert res["summary"]["syntax_errors_count"] == 1
