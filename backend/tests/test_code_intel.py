from app.services.code_intel import analyze_python_project
from app.services.test_designer import generate_pytest_script
from types import SimpleNamespace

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


def test_generated_scenarios_are_skipped_instead_of_reported_as_passed(tmp_path):
    case = SimpleNamespace(
        test_id="TC-001",
        name="Création nominale",
        type="functional",
        requirement_req_id="REQ-001",
        preconditions="",
        test_data="",
        steps=[],
        expected_result="Le compte est créé",
    )
    script_path = generate_pytest_script(
        SimpleNamespace(id=42),
        [case],
        str(tmp_path),
    )

    script = (tmp_path / "project_42" / "generated_tests" / "test_testora_generated.py").read_text(encoding="utf-8")
    assert script_path.endswith("test_testora_generated.py")
    assert "pytest.skip(" in script
    assert "assert True" not in script
    assert "xfail" not in script
