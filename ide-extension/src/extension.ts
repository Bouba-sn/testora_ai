import * as vscode from "vscode";
import { spawn, type ChildProcess } from "node:child_process";
import * as fs from "node:fs";
import * as path from "node:path";

type DiagnosticIssue = { severity: string; kind: string; message: string; line: number; column?: number; suggestion?: string };
let extensionContext: vscode.ExtensionContext | undefined;

function getConfig() {
  const cfg = vscode.workspace.getConfiguration("testora");
  return {
    apiUrl: (cfg.get<string>("apiUrl") || "http://127.0.0.1:8000").replace(/\/$/, ""),
    projectId: cfg.get<number>("projectId") || 0,
    backendPath: cfg.get<string>("backendPath") || "",
    pythonPath: cfg.get<string>("pythonPath") || (process.platform === "win32" ? "py" : "python3"),
    autoStartBackend: cfg.get<boolean>("autoStartBackend") || false,
  };
}

function getLocalApiEndpoint(apiUrl: string): { hostname: string; port: number } {
  const url = new URL(apiUrl);
  if (url.protocol !== "http:" || !["localhost", "127.0.0.1", "[::1]"].includes(url.hostname) || (url.pathname !== "" && url.pathname !== "/")) {
    throw new Error("Le démarrage automatique nécessite une URL locale sans chemin, par exemple http://127.0.0.1:8000.");
  }
  return { hostname: url.hostname.replace(/^\[|\]$/g, ""), port: Number(url.port) || 80 };
}

function isConnectionUnavailable(error: unknown): boolean {
  if (error instanceof Error && error.name === "AbortError") return true;
  if (!(error instanceof TypeError)) return false;
  const cause = (error as Error & { cause?: unknown }).cause;
  if (!cause || typeof cause !== "object" || !("code" in cause)) return false;
  return cause.code === "ECONNREFUSED" || cause.code === "ECONNRESET";
}

async function isLocalBackendHealthy(apiUrl: string): Promise<boolean> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 1500);
  try {
    const response = await fetch(`${apiUrl}/health`, { signal: controller.signal });
    if (!response.ok) throw new Error(`Le backend local répond avec HTTP ${response.status}.`);
    return true;
  } catch (error) {
    if (isConnectionUnavailable(error)) return false;
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

function resolveBackendPath(configuredPath: string, extensionPath: string): string {
  const workspaceRoots = vscode.workspace.workspaceFolders?.map((folder) => folder.uri.fsPath) || [];
  const candidates = configuredPath
    ? [path.resolve(workspaceRoots[0] || extensionPath, configuredPath)]
    : [
        ...workspaceRoots.map((folder) => path.join(folder, "backend")),
        ...workspaceRoots.filter((folder) => path.basename(folder).toLowerCase() === "backend"),
        path.resolve(extensionPath, "..", "backend"),
      ];
  const backendPath = candidates.find((candidate) => fs.existsSync(path.join(candidate, "app", "main.py")));
  if (!backendPath) {
    throw new Error("Backend TESTORA introuvable. Définissez testora.backendPath vers le dossier contenant app/main.py.");
  }
  return backendPath;
}

function getPythonCommand(backendPath: string, pythonPath: string): { command: string; args: string[] } {
  const virtualEnvPython = process.platform === "win32"
    ? path.join(backendPath, ".venv", "Scripts", "python.exe")
    : path.join(backendPath, ".venv", "bin", "python");
  if (fs.existsSync(virtualEnvPython)) return { command: virtualEnvPython, args: [] };
  return path.basename(pythonPath).toLowerCase().replace(/\.exe$/, "") === "py"
    ? { command: pythonPath, args: ["-3"] }
    : { command: pythonPath, args: [] };
}

async function api(path: string, init?: { method?: string; body?: any }) {
  const { apiUrl } = getConfig();
  const token = await extensionContext?.secrets.get("testora.authToken");
  const res = await fetch(`${apiUrl}${path}`, {
    method: init?.method || "GET",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: init?.body ? JSON.stringify(init.body) : undefined,
  });
  const text = await res.text();
  let data: any = text;
  try { data = JSON.parse(text); } catch { /* keep text */ }
  if (!res.ok) {
    const error = new Error(typeof data === "string" ? data : JSON.stringify(data)) as Error & { status: number };
    error.status = res.status;
    throw error;
  }
  return data;
}

async function resolveProjectId(): Promise<number> {
  const { projectId } = getConfig();
  if (projectId) return projectId;
  // Autonomous discovery: link to the first available project without prompting.
  const projects = await api("/projects");
  const list = Array.isArray(projects) ? projects : [];
  if (list.length) return Number(list[0].id);
  throw new Error("Aucun projet TESTORA disponible. Créez un projet depuis l'interface Web.");
}

function severityToVs(s: string): vscode.DiagnosticSeverity {
  switch ((s || "").toLowerCase()) {
    case "critical":
    case "high": return vscode.DiagnosticSeverity.Error;
    case "medium": return vscode.DiagnosticSeverity.Warning;
    default: return vscode.DiagnosticSeverity.Information;
  }
}

export function activate(context: vscode.ExtensionContext) {
  extensionContext = context;
  const diagCollection = vscode.languages.createDiagnosticCollection("testora");
  context.subscriptions.push(diagCollection);

  const output = vscode.window.createOutputChannel("TESTORA");
  context.subscriptions.push(output);

  let backendProcess: ChildProcess | undefined;
  let backendStarting = false;

  async function startLocalBackend(showSuccess: boolean): Promise<void> {
    if (backendStarting) throw new Error("Le démarrage du backend TESTORA est déjà en cours.");
    backendStarting = true;
    try {
      const { apiUrl, backendPath: configuredPath, pythonPath } = getConfig();
      getLocalApiEndpoint(apiUrl);
      if (await isLocalBackendHealthy(apiUrl)) {
        if (showSuccess) vscode.window.showInformationMessage("TESTORA: le backend local est déjà démarré.");
        return;
      }
      if (backendProcess) throw new Error("Le démarrage du backend TESTORA est déjà en cours.");

      const backendPath = resolveBackendPath(configuredPath, context.extensionPath);
      const { hostname, port } = getLocalApiEndpoint(apiUrl);
      const { command, args } = getPythonCommand(backendPath, pythonPath);
      output.appendLine(`Démarrage du backend local dans ${backendPath}`);
      const child = spawn(command, [...args, "-m", "uvicorn", "app.main:app", "--host", hostname, "--port", String(port)], {
        cwd: backendPath,
        env: { ...process.env, PYTHONUNBUFFERED: "1" },
        stdio: ["ignore", "pipe", "pipe"],
        windowsHide: true,
      });
      backendProcess = child;
      let spawnError: Error | undefined;
      child.stdout?.on("data", (data: Buffer) => output.append(data.toString()));
      child.stderr?.on("data", (data: Buffer) => output.append(data.toString()));
      child.on("error", (error) => {
        spawnError = error;
        output.appendLine(`Erreur de démarrage du backend : ${error.message}`);
      });
      child.on("exit", (code, signal) => {
        output.appendLine(`Backend local arrêté (code ${code ?? "inconnu"}, signal ${signal ?? "aucun"}).`);
        if (backendProcess === child) backendProcess = undefined;
      });

      try {
        const deadline = Date.now() + 30000;
        while (Date.now() < deadline) {
          if (spawnError) throw spawnError;
          if (child.exitCode !== null || child.signalCode !== null) {
            throw new Error("Le processus backend s'est arrêté avant de devenir disponible. Consultez la sortie TESTORA.");
          }
          if (await isLocalBackendHealthy(apiUrl)) {
            output.appendLine(`Backend local disponible sur ${apiUrl}`);
            if (showSuccess) vscode.window.showInformationMessage("TESTORA: backend local démarré.");
            return;
          }
          await new Promise((resolve) => setTimeout(resolve, 500));
        }
        throw new Error("Le backend n'a pas répondu après 30 secondes. Vérifiez les dépendances Python et la sortie TESTORA.");
      } catch (error) {
        if (backendProcess === child) backendProcess = undefined;
        child.kill();
        throw error;
      }
    } finally {
      backendStarting = false;
    }
  }

  function stopLocalBackend(showSuccess: boolean): void {
    if (backendStarting) throw new Error("Attendez la fin du démarrage du backend avant de l'arrêter.");
    if (!backendProcess) {
      if (showSuccess) vscode.window.showInformationMessage("TESTORA: aucun backend local géré par l'extension n'est démarré.");
      return;
    }
    const child = backendProcess;
    backendProcess = undefined;
    if (!child.kill()) throw new Error("Impossible d'arrêter le processus backend TESTORA.");
    output.appendLine("Arrêt du backend local demandé.");
    if (showSuccess) vscode.window.showInformationMessage("TESTORA: arrêt du backend local demandé.");
  }

  context.subscriptions.push(new vscode.Disposable(() => {
    if (backendProcess) {
      backendProcess.kill();
      backendProcess = undefined;
    }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.startBackend", async () => {
    try {
      await startLocalBackend(true);
    } catch (error) {
      vscode.window.showErrorMessage(`TESTORA: démarrage du backend impossible. ${error instanceof Error ? error.message : String(error)}`);
    }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.stopBackend", () => {
    try {
      stopLocalBackend(true);
    } catch (error) {
      vscode.window.showErrorMessage(`TESTORA: arrêt du backend impossible. ${error instanceof Error ? error.message : String(error)}`);
    }
  }));

  if (getConfig().autoStartBackend) {
    void startLocalBackend(false).catch((error) => {
      vscode.window.showErrorMessage(`TESTORA: démarrage automatique du backend impossible. ${error instanceof Error ? error.message : String(error)}`);
    });
  }

  let panel: vscode.WebviewPanel | undefined;

  function post(msg: any) { panel?.webview.postMessage(msg); }

  context.subscriptions.push(vscode.window.registerUriHandler({
    async handleUri(uri) {
      if (uri.path !== "/auth-callback") return;
      const code = new URLSearchParams(uri.query).get("code");
      if (!code) {
        vscode.window.showErrorMessage("TESTORA: code de connexion Google manquant.");
        return;
      }
      try {
        const result = await api("/auth/google/exchange", {
          method: "POST",
          body: { code, client: "extension" },
        });
        await context.secrets.store("testora.authToken", result.access_token);
        post({ type: "authState", user: result.user });
        vscode.window.showInformationMessage(`TESTORA: connecté en tant que ${result.user.email}.`);
      } catch (error: any) {
        vscode.window.showErrorMessage(`TESTORA: connexion Google impossible. ${error.message || error}`);
      }
    },
  }));

  async function openPanel() {
    if (panel) { panel.reveal(); return; }
    panel = vscode.window.createWebviewPanel("testora", "TESTORA Assistant", vscode.ViewColumn.Beside, { enableScripts: true, retainContextWhenHidden: true });
    panel.onDidDispose(() => { panel = undefined; });
    panel.webview.html = getWebviewHtml(getConfig());
    async function syncAuthState() {
      const token = await context.secrets.get("testora.authToken");
      if (!token) {
        post({ type: "authState", user: null });
        return;
      }
      try {
        const user = await api("/auth/me");
        post({ type: "authState", user });
      } catch (error: any) {
        if (error.status === 401) {
          await context.secrets.delete("testora.authToken");
          post({ type: "authState", user: null });
        } else {
          post({ type: "authState", user: null });
          post({ type: "authError", text: `Impossible de vérifier la session : ${error.message || error}` });
        }
      }
    }
    panel.webview.onDidReceiveMessage(async (msg) => {
      try {
        if (msg.type === "ready") {
          await syncAuthState();
        } else if (msg.type === "login") {
          const result = await api("/auth/login", {
            method: "POST",
            body: { email: msg.email, password: msg.password },
          });
          await context.secrets.store("testora.authToken", result.access_token);
          post({ type: "authState", user: result.user });
        } else if (msg.type === "register") {
          const result = await api("/auth/register", {
            method: "POST",
            body: {
              email: msg.email,
              password: msg.password,
              password_confirmation: msg.password_confirmation,
            },
          });
          if (result.access_token) {
            await context.secrets.store("testora.authToken", result.access_token);
            post({ type: "authState", user: result.user });
          } else {
            post({ type: "authMessage", text: result.message });
          }
        } else if (msg.type === "googleLogin") {
          const { apiUrl } = getConfig();
          await vscode.env.openExternal(vscode.Uri.parse(`${apiUrl}/auth/google/start?client=extension`));
        } else if (msg.type === "logout") {
          let logoutError: string | undefined;
          try {
            await api("/auth/logout", { method: "POST" });
          } catch (error: any) {
            logoutError = error.message || String(error);
          }
          await context.secrets.delete("testora.authToken");
          post({ type: "authState", user: null });
          if (logoutError) {
            post({ type: "authError", text: `Session locale supprimée, mais la déconnexion serveur a échoué : ${logoutError}` });
          }
        } else if (msg.type === "chat") {
          const projectId = await resolveProjectId();
          const r = await api("/chat", { method: "POST", body: { project_id: projectId, message: msg.text, context: {} } });
          if (Array.isArray(r.agent_trace) && r.agent_trace.length) {
            output.appendLine("=== Journal de l'agent ===");
            for (const step of r.agent_trace) {
              output.appendLine(`${step.step}. [${step.tool}] ${step.observation || step.thought || ""}`);
            }
          }
          post({ type: "chatReply", text: r.answer });
        } else if (msg.type === "analyzeFile") {
          await vscode.commands.executeCommand("testora.analyzeFile");
        } else if (msg.type === "analyzeProject") {
          await vscode.commands.executeCommand("testora.analyzeProject");
        } else if (msg.type === "generateTests") {
          await vscode.commands.executeCommand("testora.generateTests");
        } else if (msg.type === "runTests") {
          await vscode.commands.executeCommand("testora.runTests");
        } else if (msg.type === "memory") {
          await vscode.commands.executeCommand("testora.showMemory");
        } else if (msg.type === "report") {
          await vscode.commands.executeCommand("testora.report");
        } else if (msg.type === "auto") {
          await vscode.commands.executeCommand("testora.autonomous");
        } else if (msg.type === "sync") {
          await vscode.commands.executeCommand("testora.sync");
        }
      } catch (e: any) {
        const errText = `Erreur: ${e.message || e}`;
        if (["login", "register", "googleLogin", "logout", "ready"].includes(msg.type)) {
          post({ type: "authError", text: errText });
        } else {
          post({ type: "chatReply", text: errText });
        }
      }
    });
  }

  context.subscriptions.push(vscode.commands.registerCommand("testora.openPanel", openPanel));

  context.subscriptions.push(vscode.commands.registerCommand("testora.analyzeFile", async () => {
    try {
      const editor = vscode.window.activeTextEditor;
      if (!editor) { vscode.window.showWarningMessage("TESTORA: aucun fichier ouvert."); return; }
      const projectId = await resolveProjectId();
      const content = editor.document.getText();
      const filename = editor.document.fileName;
      const res = await api(`/projects/${projectId}/code/diagnostics`, { method: "POST", body: { filename, content } });
      const issues: DiagnosticIssue[] = res.issues || [];
      const diags = issues.map((i) => {
        const line = Math.max(0, (i.line || 1) - 1);
        const range = new vscode.Range(line, 0, line, 200);
        const d = new vscode.Diagnostic(range, `[TESTORA/${i.kind}] ${i.message}${i.suggestion ? ` — Suggestion: ${i.suggestion}` : ""}`, severityToVs(i.severity));
        d.source = "TESTORA";
        return d;
      });
      diagCollection.set(editor.document.uri, diags);
      output.appendLine(`[analyzeFile] ${filename} -> ${issues.length} diagnostic(s)`);
      output.show(true);
      vscode.window.showInformationMessage(`TESTORA: ${issues.length} diagnostic(s) sur le fichier.`);
      post({ type: "info", text: `Analyse fichier: ${issues.length} diagnostic(s).` });
    } catch (e: any) { vscode.window.showErrorMessage(`TESTORA: ${e.message || e}`); }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.analyzeProject", async () => {
    try {
      const projectId = await resolveProjectId();
      const res = await api(`/projects/${projectId}/code/analyze`);
      output.clear();
      output.appendLine("=== TESTORA Code Intelligence ===");
      output.appendLine(JSON.stringify(res.summary || res, null, 2));
      if (res.syntax_errors?.length) {
        output.appendLine("\nErreurs de syntaxe:");
        for (const e of res.syntax_errors) output.appendLine(`- ${e.file}:${e.line} ${e.message}`);
      }
      if (res.risks?.length) {
        output.appendLine(`\nRisques (${res.risks.length}):`);
        for (const r of res.risks.slice(0, 30)) output.appendLine(`- [${r.kind}] ${r.file}${r.line ? ":"+r.line : ""} ${r.message}`);
      }
      output.show(true);
      vscode.window.showInformationMessage(`TESTORA: analyse projet terminée (${res.summary?.python_files_count ?? 0} fichiers Python).`);
      post({ type: "info", text: `Analyse projet terminée: ${JSON.stringify(res.summary || {})}` });
    } catch (e: any) { vscode.window.showErrorMessage(`TESTORA: ${e.message || e}`); }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.generateTests", async () => {
    try {
      const projectId = await resolveProjectId();
      const res = await api(`/projects/${projectId}/tests/generate`, { method: "POST", body: {} });
      output.appendLine(`[generateTests] ${JSON.stringify(res)}`);
      output.show(true);
      const execCount = res.executable_requirements_count ?? 0;
      const summaryMsg = `${res.generated_count} scénario(s) généré(s) (${execCount} exigence(s) avec tests exécutables).`;
      vscode.window.showInformationMessage(`TESTORA: ${summaryMsg}`);
      post({ type: "info", text: summaryMsg + (res.script_path ? ` Script: ${res.script_path}` : "") });
    } catch (e: any) { vscode.window.showErrorMessage(`TESTORA: ${e.message || e}`); }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.runTests", async () => {
    try {
      const projectId = await resolveProjectId();
      output.appendLine("[runTests] Exécution autonome en cours...");
      output.show(true);
      const res = await api(`/projects/${projectId}/tests/run`, { method: "POST", body: {} });
      output.appendLine(JSON.stringify(res.run?.summary || res, null, 2));
      if (res.run?.stdout) output.appendLine("\n--- STDOUT ---\n" + res.run.stdout);
      if (res.run?.stderr) output.appendLine("\n--- STDERR ---\n" + res.run.stderr);
      const status = res.run?.status || "unknown";
      const cov = res.coverage
        ? ` | Couverture vérifiée: ${res.coverage.verified_coverage_percent ?? 0}% (${res.coverage.verified ?? 0} vérifiées, ${res.coverage.failed ?? 0} en échec, ${res.coverage.unverified ?? 0} non vérifiées)`
        : "";
      vscode.window.showInformationMessage(`TESTORA: exécution terminée (${status})${cov}`);
      post({ type: "info", text: `Exécution: ${status}${cov}. ${JSON.stringify(res.run?.summary || {})}` });
    } catch (e: any) { vscode.window.showErrorMessage(`TESTORA: ${e.message || e}`); }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.diagnose", async () => {
    try {
      const projectId = await resolveProjectId();
      const res = await api(`/projects/${projectId}/anomalies`);
      output.clear();
      output.appendLine("=== TESTORA Diagnostics ===");
      for (const a of res) {
        output.appendLine(`- [${a.severity}/${a.confidence}] ${a.test_name}`);
        output.appendLine(`  message: ${a.message}`);
        output.appendLine(`  cause probable: ${a.probable_cause}`);
        output.appendLine(`  suggestion: ${a.suggestion}`);
      }
      if (!res.length) output.appendLine("Aucune anomalie.");
      output.show(true);
      post({ type: "info", text: `Diagnostics: ${res.length} anomalie(s).` });
    } catch (e: any) { vscode.window.showErrorMessage(`TESTORA: ${e.message || e}`); }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.showMemory", async () => {
    try {
      const projectId = await resolveProjectId();
      const res = await api(`/projects/${projectId}/memory`);
      output.clear();
      output.appendLine("=== TESTORA Mémoire ===");
      for (const m of res) {
        output.appendLine(`- (${m.occurrences}x) ${m.description}`);
        output.appendLine(`  cause: ${m.cause}`);
        output.appendLine(`  proposée: ${m.proposed_solution}`);
        output.appendLine(`  validée: ${m.is_validated ? m.validated_solution : "(non validée)"}`);
      }
      if (!res.length) output.appendLine("Mémoire vide pour ce projet.");
      output.show(true);
      post({ type: "info", text: `Mémoire: ${res.length} entrée(s).` });
    } catch (e: any) { vscode.window.showErrorMessage(`TESTORA: ${e.message || e}`); }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.report", async () => {
    try {
      const projectId = await resolveProjectId();
      const res = await api(`/projects/${projectId}/reports`, { method: "POST", body: {} });
      output.clear();
      output.appendLine("=== TESTORA Rapport Qualité ===");
      output.appendLine(JSON.stringify(res.content || res, null, 2));
      output.show(true);
      vscode.window.showInformationMessage("TESTORA: rapport généré.");
      post({ type: "info", text: "Rapport qualité généré." });
    } catch (e: any) { vscode.window.showErrorMessage(`TESTORA: ${e.message || e}`); }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.autonomous", async () => {
    try {
      const projectId = await resolveProjectId();
      output.appendLine("[autonomous] Cycle complet en cours (analyse, génération, exécution, diagnostic, mémoire, rapport)...");
      output.show(true);
      const res = await api("/chat", {
        method: "POST",
        body: { project_id: projectId, message: "Exécute un cycle complet en autonomie : analyse, génération, exécution, diagnostic et rapport.", context: {} },
      });
      output.appendLine(res.answer || JSON.stringify(res));
      vscode.window.showInformationMessage("TESTORA: cycle autonome terminé.");
      post({ type: "info", text: res.answer || "Cycle autonome terminé." });
    } catch (e: any) { vscode.window.showErrorMessage(`TESTORA: ${e.message || e}`); }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.sync", async () => {
    try {
      const projectId = await resolveProjectId();
      const res = await api(`/projects/${projectId}/summary`);
      output.appendLine(`[sync] ${JSON.stringify(res)}`);
      output.show(true);
      vscode.window.showInformationMessage(`TESTORA: synchronisé avec projet #${projectId} (${res.project?.name || ''}).`);
      post({ type: "info", text: `Synchronisé: ${res.project?.name || projectId} - exigences ${res.counts?.requirements||0}, tests ${res.counts?.tests||0}.` });
    } catch (e: any) { vscode.window.showErrorMessage(`TESTORA: ${e.message || e}`); }
  }));
}

export function deactivate() {}

function getWebviewHtml(cfg: { apiUrl: string; projectId: number }) {
  const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  return `<!doctype html>
<html lang="fr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  body { font-family: var(--vscode-font-family); color: var(--vscode-foreground); background: var(--vscode-editor-background); padding: 12px; }
  h2 { margin: 0 0 4px; } .muted { opacity: .8; font-size: 12px; margin-bottom: 12px; }
  .row { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:10px; }
  button { background: var(--vscode-button-background); color: var(--vscode-button-foreground); border:0; padding:6px 10px; cursor:pointer; }
  button:hover { background: var(--vscode-button-hoverBackground); }
  #log { border:1px solid var(--vscode-panel-border); padding:8px; height: 260px; overflow:auto; background: var(--vscode-editor-background); margin-bottom:10px; }
  .msg { margin-bottom:8px; } .meta { font-size:11px; opacity:.75; }
  input { flex:1; padding:8px; background: var(--vscode-input-background); color: var(--vscode-input-foreground); border:1px solid var(--vscode-input-border); }
  .status { font-size: 12px; margin-bottom: 10px; padding: 8px; border: 1px solid var(--vscode-panel-border); }
  .password-wrap { position:relative; display:flex; margin:10px 0; }
  .password-wrap input { width:100%; padding-right:38px; }
  .eye-toggle { position:absolute; right:3px; top:50%; transform:translateY(-50%); display:grid; place-items:center; padding:6px; border:0; background:transparent; color:var(--vscode-input-foreground); cursor:pointer; }
  .eye-toggle svg { width:17px; height:17px; fill:none; stroke:currentColor; stroke-width:1.7; stroke-linecap:round; stroke-linejoin:round; }
  .eye-toggle .slash { display:none; }
  .eye-toggle.shown .slash { display:block; }
</style>
</head>
<body>
  <h2>TESTORA</h2>
  <div class="muted">Codez avec confiance. Testez avec intelligence.</div>
  <div id="auth" class="status" style="display:none">
    <strong>Connectez-vous à TESTORA</strong>
    <p><input id="authEmail" type="email" placeholder="Adresse e-mail" autocomplete="email" /></p>
    <div class="password-wrap">
      <input id="authPassword" type="password" placeholder="Mot de passe" autocomplete="current-password" minlength="12" />
      <button id="toggleAuthPassword" class="eye-toggle" type="button" aria-label="Afficher le mot de passe" title="Afficher le mot de passe">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path class="slash" d="m3 3 18 18"/></svg>
      </button>
    </div>
    <div id="authConfirmRow" class="password-wrap" style="display:none">
      <input id="authPasswordConfirm" type="password" placeholder="Confirmer le mot de passe" autocomplete="new-password" minlength="12" />
      <button id="toggleAuthPasswordConfirm" class="eye-toggle" type="button" aria-label="Afficher la confirmation" title="Afficher la confirmation">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/><path class="slash" d="m3 3 18 18"/></svg>
      </button>
    </div>
    <div class="row">
      <button id="login">Se connecter</button>
      <button id="register">Créer un compte</button>
      <button id="google">Continuer avec Google</button>
      <button id="switchLogin" style="display:none">Retour à la connexion</button>
    </div>
    <div id="authMsg" class="muted"></div>
  </div>
  <div id="main" style="display:none">
  <div class="status">API: ${esc(cfg.apiUrl)} | Projet ID: ${cfg.projectId || "(non configuré)"}<br/><span class="muted">Configurer dans Settings: testora.apiUrl / testora.projectId</span></div>
  <div class="row">
    <button id="auto">Cycle autonome</button>
    <button id="anFile">Analyser fichier</button>
    <button id="anProj">Analyser projet</button>
    <button id="gen">Générer tests</button>
    <button id="run">Exécuter tests</button>
    <button id="mem">Mémoire</button>
    <button id="rep">Rapport</button>
    <button id="sync">Synchroniser</button>
  </div>
  <div id="log"></div>
  <div class="row">
    <input id="inp" placeholder="Demandez à TESTORA (ex: analyse mon module, pourquoi ce test échoue ?)" />
    <button id="send">Envoyer</button>
  </div>
  <button id="logout">Déconnexion</button>
  </div>
  <script>
    const vscode = acquireVsCodeApi();
    const log = document.getElementById('log');
    const inp = document.getElementById('inp');
    const auth = document.getElementById('auth');
    const main = document.getElementById('main');
    const authMsg = document.getElementById('authMsg');
    const authEmail = document.getElementById('authEmail');
    const authPassword = document.getElementById('authPassword');
    const authPasswordConfirm = document.getElementById('authPasswordConfirm');
    const authConfirmRow = document.getElementById('authConfirmRow');
    const loginButton = document.getElementById('login');
    const registerButton = document.getElementById('register');
    const googleButton = document.getElementById('google');
    const switchLoginButton = document.getElementById('switchLogin');
    let registerMode = false;
    function add(role, text) {
      const d = document.createElement('div'); d.className='msg';
      d.innerHTML = '<div class="meta">'+role+'</div><div></div>';
      d.querySelectorAll('div')[1].textContent = text;
      log.appendChild(d); log.scrollTop = log.scrollHeight;
    }
    function setAuth(user) {
      auth.style.display = user ? 'none' : 'block';
      main.style.display = user ? 'block' : 'none';
      if (!user) setRegisterMode(false);
      if (user) add('TESTORA', 'Connecté en tant que ' + user.email);
    }
    function setRegisterMode(value) {
      registerMode = value;
      authConfirmRow.style.display = value ? 'block' : 'none';
      loginButton.style.display = value ? 'none' : '';
      googleButton.style.display = value ? 'none' : '';
      switchLoginButton.style.display = value ? '' : 'none';
      registerButton.textContent = value ? "S'inscrire" : "Créer un compte";
      authPassword.autocomplete = value ? 'new-password' : 'current-password';
      authMsg.textContent = '';
    }
    function attachPasswordToggle(input, button, label) {
      button.onclick = () => {
        const visible = input.type === 'password';
        input.type = visible ? 'text' : 'password';
        button.classList.toggle('shown', visible);
        button.setAttribute('aria-label', (visible ? 'Masquer ' : 'Afficher ') + label);
        button.title = (visible ? 'Masquer ' : 'Afficher ') + label;
      };
    }
    function credentials(type) {
      authMsg.textContent = '';
      vscode.postMessage({
        type,
        email: authEmail.value.trim(),
        password: authPassword.value,
        password_confirmation: authPasswordConfirm.value
      });
    }
    loginButton.onclick = ()=>credentials('login');
    registerButton.onclick = () => {
      if (!registerMode) { setRegisterMode(true); return; }
      if (authPassword.value !== authPasswordConfirm.value) {
        authMsg.textContent = 'Les mots de passe ne correspondent pas.';
        return;
      }
      credentials('register');
    };
    switchLoginButton.onclick = ()=>setRegisterMode(false);
    googleButton.onclick = ()=>vscode.postMessage({type:'googleLogin'});
    attachPasswordToggle(authPassword, document.getElementById('toggleAuthPassword'), 'le mot de passe');
    attachPasswordToggle(authPasswordConfirm, document.getElementById('toggleAuthPasswordConfirm'), 'la confirmation');
    document.getElementById('logout').onclick = ()=>vscode.postMessage({type:'logout'});
    add('TESTORA', 'Prêt en mode autonome : j\'enchaîne analyse, génération/exécution de tests, diagnostic et rapport sans validation intermédiaire.');
    document.getElementById('auto').onclick = ()=>vscode.postMessage({type:'auto'});
    document.getElementById('send').onclick = () => { const t = inp.value.trim(); if(!t) return; add('Vous', t); inp.value=''; vscode.postMessage({type:'chat', text:t}); };
    inp.addEventListener('keydown', e=>{ if(e.key==='Enter') document.getElementById('send').click(); });
    document.getElementById('anFile').onclick = ()=>vscode.postMessage({type:'analyzeFile'});
    document.getElementById('anProj').onclick = ()=>vscode.postMessage({type:'analyzeProject'});
    document.getElementById('gen').onclick = ()=>vscode.postMessage({type:'generateTests'});
    document.getElementById('run').onclick = ()=>vscode.postMessage({type:'runTests'});
    document.getElementById('mem').onclick = ()=>vscode.postMessage({type:'memory'});
    document.getElementById('rep').onclick = ()=>vscode.postMessage({type:'report'});
    document.getElementById('sync').onclick = ()=>vscode.postMessage({type:'sync'});
    window.addEventListener('message', ev => {
      const m = ev.data;
      if (m.type === 'authState') setAuth(m.user);
      if (m.type === 'authMessage' || m.type === 'authError') authMsg.textContent = m.text;
      if (m.type === 'chatReply') add('TESTORA', m.text);
      if (m.type === 'info') add('TESTORA', m.text);
    });
    vscode.postMessage({type:'ready'});
  </script>
</body>
</html>`;
}
