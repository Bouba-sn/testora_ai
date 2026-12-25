"""TESTORA Local Bridge (MVP).

Service local sécurisé entre l'extension IDE et les ressources locales.
- Expose une API locale (localhost uniquement)
- Limite l'accès aux répertoires explicitement autorisés (ALLOW_ROOTS)
- Relaye les requêtes vers le backend TESTORA central
- Permet de lire un fichier local autorisé et d'exécuter des tests localement (pytest) dans un périmètre autorisé

NOTE: MVP. Renforcer l'authentification (token local) et l'isolation (Docker) en production.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

API_URL = os.getenv("TESTORA_API_URL", "http://127.0.0.1:8000").rstrip("/")
ALLOW_ROOTS = [Path(p).resolve() for p in os.getenv("TESTORA_ALLOW_ROOTS", "").split(";") if p.strip()]
LOCAL_TOKEN = os.getenv("TESTORA_LOCAL_TOKEN", "").strip()  # optional simple auth

app = FastAPI(title="TESTORA Local Bridge", version="0.1.0")


def _check_token(token: Optional[str]):
    if LOCAL_TOKEN and token != LOCAL_TOKEN:
        raise HTTPException(401, "Token local invalide")


def _is_allowed(path: str) -> bool:
    if not ALLOW_ROOTS:
        # safe default: deny until configured
        return False
    p = Path(path).resolve()
    return any(p.is_relative_to(root) for root in ALLOW_ROOTS)


class ReadFileReq(BaseModel):
    path: str
    token: Optional[str] = None


class RunPytestReq(BaseModel):
    path: str
    cwd: Optional[str] = None
    timeout_s: int = 120
    token: Optional[str] = None


class ProxyReq(BaseModel):
    method: str = "GET"
    path: str
    body: Optional[dict] = None
    token: Optional[str] = None
    authorization: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "ok", "api_url": API_URL, "allow_roots": [str(r) for r in ALLOW_ROOTS], "auth_required": bool(LOCAL_TOKEN)}


@app.post("/fs/read")
def read_file(req: ReadFileReq):
    _check_token(req.token)
    if not _is_allowed(req.path):
        raise HTTPException(403, "Chemin non autorisé (configurez TESTORA_ALLOW_ROOTS)")
    p = Path(req.path)
    if not p.exists() or not p.is_file():
        raise HTTPException(404, "Fichier introuvable")
    # size guard
    data = p.read_text(encoding="utf-8", errors="ignore")
    if len(data) > 200_000:
        data = data[:200_000] + "\n...[tronqué]"
    return {"path": str(p), "content": data}


@app.post("/tests/run")
def run_pytest(req: RunPytestReq):
    _check_token(req.token)
    if not _is_allowed(req.path):
        raise HTTPException(403, "Chemin non autorisé")
    cwd = req.cwd or str(Path(req.path).parent)
    if not _is_allowed(cwd):
        raise HTTPException(403, "CWD non autorisé")
    runtime_env = {"path", "systemroot", "windir", "temp", "tmp", "pathext"}
    env = {k: v for k, v in os.environ.items() if k.lower() in runtime_env}
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    cmd = [sys.executable, "-m", "pytest", req.path, "-q"]
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=req.timeout_s, env=env)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Timeout exécution tests")
    return {"command": " ".join(cmd), "code": proc.returncode, "stdout": proc.stdout[-15000:], "stderr": proc.stderr[-15000:]}


@app.post("/proxy")
async def proxy(req: ProxyReq):
    _check_token(req.token)
    if not req.path.startswith("/"):
        raise HTTPException(400, "Chemin invalide")
    url = f"{API_URL}{req.path}"
    headers = {"Authorization": req.authorization} if req.authorization else {}
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.request(req.method.upper(), url, json=req.body, headers=headers)
    return {"status_code": r.status_code, "body": r.json() if r.headers.get("content-type","" ).startswith("application/json") else r.text}


if __name__ == "__main__":
    import uvicorn
    # Localhost only by default
    uvicorn.run(app, host="127.0.0.1", port=8765)
