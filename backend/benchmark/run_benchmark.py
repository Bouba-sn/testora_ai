"""Evaluate TESTORA's spec-driven test generator across the 15-program corpus.

Usage (from repository root):
    TESTORA_RUNNER_MODE=local py backend/benchmark/run_benchmark.py
"""
import asyncio
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benchmark.programs import BENCHMARK_CASES  # noqa: E402
from app.services.code_intel import extract_function_signatures  # noqa: E402
from app.services.common import LLMService  # noqa: E402
from app.services.runner import run_pytest  # noqa: E402
from app.services.test_designer import generate_real_test_for_requirement  # noqa: E402


async def evaluate() -> None:
    llm = LLMService()
    if not llm.enabled:
        print("Aucun modèle IA configuré. Définissez GEMINI_API_KEY ou OLLAMA_ENABLED=true.")
        return

    found = 0
    missed = 0
    not_generated = 0
    false_alerts = 0
    correct_ok = 0
    rows = []

    with tempfile.TemporaryDirectory(prefix="testora-bench-") as tmp:
        base = Path(tmp)
        for case in BENCHMARK_CASES:
            proj = base / case["id"]
            proj.mkdir()
            (proj / "app.py").write_text(case["code"], encoding="utf-8")
            sigs = extract_function_signatures(str(proj))
            code, reason = await generate_real_test_for_requirement(llm, case["spec"], case["id"].upper(), sigs)
            if not code:
                not_generated += 1
                rows.append((case["id"], "bug" if case["buggy"] else "correct", "non généré", reason))
                continue
            test_file = proj / "test_generated.py"
            test_file.write_text(code + "\n", encoding="utf-8")
            res = run_pytest(str(test_file), cwd=str(proj), timeout_s=30, project_root=str(proj))
            status = res.get("status")
            if case["buggy"]:
                if status in ("failed", "error"):
                    found += 1
                    verdict = "bug trouvé"
                else:
                    missed += 1
                    verdict = f"bug manqué ({status})"
            else:
                if status == "passed":
                    correct_ok += 1
                    verdict = "validé"
                else:
                    false_alerts += 1
                    verdict = f"fausse alerte ({status})"
            rows.append((case["id"], "bug" if case["buggy"] else "correct", status, verdict))

    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    print(f"\n### Résultats du benchmark TESTORA ({date_str} — modèle : `{llm.configured_provider}`)\n")
    print(f"- **Bugs trouvés** : {found} / 10")
    print(f"- **Bugs manqués** : {missed} / 10")
    print(f"- **Fausses alertes** : {false_alerts} / 5")
    print(f"- **Programmes corrects validés** : {correct_ok} / 5")
    print(f"- **Non générés** : {not_generated} / 15\n")
    print("| Programme | Attendu | Statut pytest | Verdict |")
    print("| --- | --- | --- | --- |")
    for cid, expected, status, verdict in rows:
        print(f"| `{cid}` | {expected} | `{status}` | {verdict} |")


if __name__ == "__main__":
    asyncio.run(evaluate())
