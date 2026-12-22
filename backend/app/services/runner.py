import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, Any, List, Tuple

from .common import normalize_error_message


def run_pytest(target_path: str, cwd: str = None, timeout_s: int = 120) -> Dict[str, Any]:
    target = Path(target_path)
    if not target.exists():
        return {
            "status": "error",
            "command": "",
            "stdout": "",
            "stderr": f"Cible de test introuvable: {target_path}",
            "summary": {"passed": 0, "failed": 0, "errors": 1, "skipped": 0, "total": 0},
            "failures": [{"test_name": "collection", "message": f"Cible introuvable: {target_path}", "file_path": str(target), "line": None}],
        }

    report_path = target.parent / ".testora-report.json"
    cmd = [sys.executable, "-m", "pytest", str(target), "-q", "--maxfail=50", f"--json-report", f"--json-report-file={report_path}"]
    # If pytest-json-report not installed, fallback to plain pytest
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    try:
        proc = subprocess.run(cmd, cwd=cwd or str(target.parent), capture_output=True, text=True, timeout=timeout_s, env=env)
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
        used_json = report_path.exists()
    except subprocess.TimeoutExpired as e:
        return {
            "status": "error",
            "command": " ".join(cmd),
            "stdout": (e.stdout or "") if isinstance(e.stdout, str) else "",
            "stderr": f"Timeout: exécution dépassée ({timeout_s}s).",
            "summary": {"passed": 0, "failed": 0, "errors": 1, "skipped": 0, "total": 0},
            "failures": [{"test_name": "timeout", "message": f"Timeout après {timeout_s}s", "file_path": str(target), "line": None}],
        }
    except Exception as e:
        return {
            "status": "error",
            "command": " ".join(cmd),
            "stdout": "",
            "stderr": str(e),
            "summary": {"passed": 0, "failed": 0, "errors": 1, "skipped": 0, "total": 0},
            "failures": [{"test_name": "runner", "message": str(e), "file_path": str(target), "line": None}],
        }

    failures: List[Dict[str, Any]] = []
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
                outcome = t.get("outcome")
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

    status = "passed" if (summary.get("failed", 0) == 0 and summary.get("errors", 0) == 0 and code == 0) else "failed"
    if code != 0 and summary.get("total", 0) == 0 and not failures:
        status = "error"
        failures.append({"test_name": "collection", "message": normalize_error_message(stderr or stdout), "raw_message": (stderr or stdout)[:4000], "file_path": str(target), "line": None, "outcome": "error"})
    return {
        "status": status,
        "command": " ".join(cmd),
        "stdout": stdout[-15000:],
        "stderr": stderr[-15000:],
        "summary": summary,
        "failures": failures,
    }
