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
    webUrl: (cfg.get<string>("webUrl") || "http://127.0.0.1:3000").replace(/\/$/, ""),
    projectId: cfg.get<number>("projectId") || 0,
    backendPath: cfg.get<string>("backendPath") || "",
    pythonPath: cfg.get<string>("pythonPath") || (process.platform === "win32" ? "py" : "python3"),
    autoStartBackend: cfg.get<boolean>("autoStartBackend") || false,
  };
}

async function openWebLogin(): Promise<void> {
  const { webUrl } = getConfig();
  const scheme = encodeURIComponent(vscode.env.uriScheme || "vscode");
  const target = vscode.Uri.parse(`${webUrl}/auth/login?client=extension&scheme=${scheme}`);
  await vscode.env.openExternal(target);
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
    const detail = typeof data === "string" ? data : (typeof data?.detail === "string" ? data.detail : JSON.stringify(data));
    const error = new Error(detail) as Error & { status: number };
    error.status = res.status;
    throw error;
  }
  return data;
}

async function handleCommandError(e: any): Promise<void> {
  if (e?.status === 401) {
    await extensionContext?.secrets.delete("testora.authToken");
    await openWebLogin();
    const choice = await vscode.window.showInformationMessage(
      "TESTORA : connexion requise. Ouverture de la page web de connexion…",
      "Se connecter via le Web"
    );
    if (choice === "Se connecter via le Web") {
      await openWebLogin();
    }
    return;
  }
  vscode.window.showErrorMessage(`TESTORA : ${e?.message || e}`);
}

type ActiveProject = { id: number; name: string; source_path?: string };

function normalizeProjectPath(p: string): string {
  if (!p) return "";
  try {
    const resolved = path.resolve(p).replace(/[\\/]+$/, "");
    return process.platform === "win32" ? resolved.toLowerCase() : resolved;
  } catch {
    return p.trim().replace(/[\\/]+$/, "").toLowerCase();
  }
}

async function resolveActiveProject(): Promise<ActiveProject> {
  const token = await extensionContext?.secrets.get("testora.authToken");
  if (!token) {
    const error = new Error("Authentification requise.") as Error & { status: number };
    error.status = 401;
    throw error;
  }

  const projects = await api("/projects");
  const list: ActiveProject[] = Array.isArray(projects) ? projects : [];

  const cfg = vscode.workspace.getConfiguration("testora");
  const inspected = cfg.inspect<number>("projectId");
  const explicitWorkspaceProjectId = inspected?.workspaceFolderValue ?? inspected?.workspaceValue;
  if (explicitWorkspaceProjectId) {
    const found = list.find((p) => Number(p.id) === Number(explicitWorkspaceProjectId));
    if (found) return found;
  }

  const folder = vscode.workspace.workspaceFolders?.[0];
  if (folder) {
    const folderPath = folder.uri.fsPath;
    const normFolder = normalizeProjectPath(folderPath);
    const existing = list.find((p) => p.source_path && normalizeProjectPath(p.source_path) === normFolder);
    if (existing) return existing;

    // Auto-create and link the currently open VS Code folder without requiring a web upload.
    const created = await api("/projects", {
      method: "POST",
      body: {
        name: (folder.name || path.basename(folderPath) || "Projet VS Code").slice(0, 80),
        description: "Projet lié automatiquement depuis VS Code",
        source_path: folderPath,
      },
    });
    return {
      id: Number(created.id),
      name: String(created.name || folder.name),
      source_path: String(created.source_path || folderPath),
    };
  }

  if (list.length) return list[0];
  throw new Error("Ouvrez un dossier de projet dans VS Code pour lancer les tests directement.");
}

async function resolveProjectId(): Promise<number> {
  const project = await resolveActiveProject();
  return Number(project.id);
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

  async function syncActiveProjectBanner(): Promise<void> {
    if (!panel) return;
    const token = await context.secrets.get("testora.authToken");
    if (!token) {
      post({ type: "projectState", name: "" });
      return;
    }
    try {
      const project = await resolveActiveProject();
      post({ type: "projectState", name: project.name });
    } catch {
      const folder = vscode.workspace.workspaceFolders?.[0];
      post({ type: "projectState", name: folder?.name || "" });
    }
  }

  context.subscriptions.push(vscode.workspace.onDidChangeWorkspaceFolders(() => {
    void syncActiveProjectBanner();
  }));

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
        await openPanel(false);
        post({ type: "authState", user: result.user });
        await syncActiveProjectBanner();
        vscode.window.showInformationMessage(`TESTORA: connecté en tant que ${result.user.email}.`);
      } catch (error: any) {
        vscode.window.showErrorMessage(`TESTORA: connexion impossible. ${error.message || error}`);
      }
    },
  }));

  async function openPanel(autoRedirect = true) {
    if (panel) {
      panel.reveal();
      const token = await context.secrets.get("testora.authToken");
      if (!token && autoRedirect) {
        await openWebLogin();
      }
      return;
    }
    panel = vscode.window.createWebviewPanel("testora", "TESTORA", vscode.ViewColumn.Beside, { enableScripts: true, retainContextWhenHidden: true });
    panel.onDidDispose(() => { panel = undefined; });
    panel.webview.html = getWebviewHtml();
    async function syncAuthState(shouldRedirect: boolean) {
      const token = await context.secrets.get("testora.authToken");
      if (!token) {
        post({ type: "authState", user: null });
        if (shouldRedirect) {
          post({ type: "authMessage", text: "Ouverture de la page web de connexion…" });
          await openWebLogin();
        }
        return;
      }
      try {
        const user = await api("/auth/me");
        post({ type: "authState", user });
        await syncActiveProjectBanner();
      } catch (error: any) {
        if (error.status === 401) {
          await context.secrets.delete("testora.authToken");
          post({ type: "authState", user: null });
          if (shouldRedirect) {
            post({ type: "authMessage", text: "Session expirée. Ouverture de la page web de connexion…" });
            await openWebLogin();
          }
        } else {
          post({ type: "authState", user: null });
          post({ type: "authError", text: `Impossible de vérifier la session : ${error.message || error}` });
        }
      }
    }
    panel.webview.onDidReceiveMessage(async (msg) => {
      try {
        if (msg.type === "ready") {
          await syncAuthState(autoRedirect);
        } else if (msg.type === "webLogin") {
          post({ type: "authMessage", text: "Ouverture de la page web de connexion…" });
          await openWebLogin();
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
          post({ type: "busy", value: true });
          try {
            const project = await resolveActiveProject();
            post({ type: "projectState", name: project.name });
            const r = await api("/chat", { method: "POST", body: { project_id: project.id, message: msg.text, context: {} } });
            if (Array.isArray(r.agent_trace) && r.agent_trace.length) {
              output.appendLine("=== Journal de l'agent ===");
              for (const step of r.agent_trace) {
                output.appendLine(`${step.step}. [${step.tool}] ${step.observation || step.thought || ""}`);
              }
            }
            post({ type: "chatReply", text: r.answer });
          } finally {
            post({ type: "busy", value: false });
          }
        }
      } catch (e: any) {
        if (e?.status === 401 && msg.type !== "logout") {
          await context.secrets.delete("testora.authToken");
          post({ type: "authState", user: null });
          post({ type: "authMessage", text: "Session expirée. Ouverture de la page web de connexion…" });
          await openWebLogin();
          return;
        }
        const errText = `Erreur : ${e.message || e}`;
        if (["webLogin", "logout", "ready"].includes(msg.type)) {
          post({ type: "authError", text: errText });
        } else {
          post({ type: "chatReply", text: errText });
        }
      }
    });
  }

  context.subscriptions.push(vscode.commands.registerCommand("testora.openPanel", () => openPanel(true)));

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
    } catch (e: any) { await handleCommandError(e); }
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
    } catch (e: any) { await handleCommandError(e); }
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
    } catch (e: any) { await handleCommandError(e); }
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
    } catch (e: any) { await handleCommandError(e); }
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
    } catch (e: any) { await handleCommandError(e); }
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
    } catch (e: any) { await handleCommandError(e); }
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
    } catch (e: any) { await handleCommandError(e); }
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
    } catch (e: any) { await handleCommandError(e); }
  }));

  context.subscriptions.push(vscode.commands.registerCommand("testora.sync", async () => {
    try {
      const projectId = await resolveProjectId();
      const res = await api(`/projects/${projectId}/summary`);
      output.appendLine(`[sync] ${JSON.stringify(res)}`);
      output.show(true);
      vscode.window.showInformationMessage(`TESTORA: synchronisé avec projet #${projectId} (${res.project?.name || ''}).`);
      post({ type: "info", text: `Synchronisé: ${res.project?.name || projectId} - exigences ${res.counts?.requirements||0}, tests ${res.counts?.tests||0}.` });
    } catch (e: any) { await handleCommandError(e); }
  }));
}

export function deactivate() {}

function getWebviewHtml() {
  return `<!doctype html>
<html lang="fr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  * { box-sizing: border-box; }
  html, body { height: 100%; margin: 0; padding: 0; }
  body {
    font-family: var(--vscode-font-family, "Segoe UI", sans-serif);
    color: #F3F6F4;
    background: #0C0F0E;
    display: flex;
    flex-direction: column;
    padding: 16px;
  }
  .header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-bottom: 12px;
    border-bottom: 1px solid #222B26;
    margin-bottom: 14px;
  }
  .brand { font-size: 16px; font-weight: 800; letter-spacing: 0.04em; color: #FFFFFF; }
  .brand span { color: #43E096; }
  .user-row { display: flex; align-items: center; gap: 10px; font-size: 11.5px; color: #8D9B93; }
  .link-btn {
    background: transparent;
    border: 1px solid #2A352F;
    color: #C5CEC9;
    border-radius: 6px;
    padding: 4px 9px;
    font-size: 11px;
    cursor: pointer;
  }
  .link-btn:hover { border-color: #43E096; color: #FFFFFF; }
  .auth-box {
    margin: auto;
    max-width: 360px;
    width: 100%;
    background: #151A17;
    border: 1px solid #27312C;
    border-radius: 14px;
    padding: 26px 22px;
    text-align: center;
  }
  .auth-box h2 { margin: 0 0 8px; font-size: 18px; color: #FFFFFF; }
  .auth-box p { margin: 0 0 18px; font-size: 13px; line-height: 1.5; color: #9BA8A1; }
  .primary-btn {
    background: #43E096;
    color: #0A1B13;
    border: 0;
    border-radius: 8px;
    padding: 10px 18px;
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
  }
  .primary-btn:hover { background: #68EBB0; }
  .primary-btn:disabled { opacity: 0.55; cursor: wait; }
  .auth-status { margin-top: 12px; font-size: 12px; color: #68EBB0; }
  .auth-err { margin-top: 12px; font-size: 12px; color: #F17171; }
  #main {
    display: none;
    flex: 1;
    flex-direction: column;
    min-height: 0;
  }
  #log {
    flex: 1;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding: 4px 2px 12px;
  }
  .empty {
    margin: auto;
    text-align: center;
    color: #808D86;
    font-size: 13px;
    line-height: 1.5;
    max-width: 320px;
  }
  .msg {
    max-width: 90%;
    padding: 10px 13px;
    border-radius: 10px;
    font-size: 13px;
    line-height: 1.5;
    white-space: pre-wrap;
    word-break: break-word;
  }
  .msg.user {
    align-self: flex-end;
    background: #142C21;
    border: 1px solid #295942;
    color: #F3F6F4;
  }
  .msg.agent {
    align-self: flex-start;
    background: #151A17;
    border: 1px solid #27312C;
    color: #E2E8E5;
  }
  .msg.meta-line {
    align-self: flex-start;
    background: transparent;
    border: 0;
    padding: 2px 4px;
    font-size: 12px;
    color: #68EBB0;
  }
  .composer {
    display: flex;
    gap: 8px;
    padding-top: 12px;
    border-top: 1px solid #222B26;
  }
  #inp {
    flex: 1;
    background: #151A17;
    color: #F3F6F4;
    border: 1px solid #2A352F;
    border-radius: 8px;
    padding: 10px 12px;
    font-size: 13px;
    outline: none;
  }
  #inp:focus { border-color: #43E096; }
</style>
</head>
<body>
  <div class="header">
    <div class="brand">TEST<span>ORA</span><span id="projName" style="font-size:12px;font-weight:500;color:#8D9B93;margin-left:8px"></span></div>
    <div id="userRow" class="user-row" style="display:none">
      <span id="userEmail"></span>
      <button id="logout" class="link-btn" type="button">Déconnexion</button>
    </div>
  </div>

  <div id="auth" class="auth-box">
    <h2>Connexion requise</h2>
    <p>Authentifiez-vous sur la page web TESTORA. Une fois connecté, vous serez redirigé automatiquement ici.</p>
    <button id="webLogin" class="primary-btn" type="button">Se connecter via le Web</button>
    <div id="authMsg" class="auth-status"></div>
    <div id="authErr" class="auth-err"></div>
  </div>

  <div id="main">
    <div id="log">
      <div id="empty" class="empty">Décrivez directement ce que vous souhaitez faire.</div>
    </div>
    <div class="composer">
      <input id="inp" placeholder="Demandez à TESTORA…" />
      <button id="send" class="primary-btn" type="button">Envoyer</button>
    </div>
  </div>

  <script>
    const vscode = acquireVsCodeApi();
    const auth = document.getElementById("auth");
    const main = document.getElementById("main");
    const userRow = document.getElementById("userRow");
    const userEmail = document.getElementById("userEmail");
    const projName = document.getElementById("projName");
    const authMsg = document.getElementById("authMsg");
    const authErr = document.getElementById("authErr");
    const log = document.getElementById("log");
    const empty = document.getElementById("empty");
    const inp = document.getElementById("inp");
    const sendBtn = document.getElementById("send");
    let typingEl = null;

    function addMsg(kind, text) {
      if (empty) empty.style.display = "none";
      const d = document.createElement("div");
      d.className = "msg " + kind;
      d.textContent = text;
      log.appendChild(d);
      log.scrollTop = log.scrollHeight;
      return d;
    }

    function setBusy(isBusy) {
      sendBtn.disabled = isBusy;
      inp.disabled = isBusy;
      if (isBusy) {
        if (!typingEl) typingEl = addMsg("meta-line", "Exécution en cours…");
      } else if (typingEl) {
        typingEl.remove();
        typingEl = null;
      }
    }

    function setAuth(user) {
      auth.style.display = user ? "none" : "block";
      main.style.display = user ? "flex" : "none";
      userRow.style.display = user ? "flex" : "none";
      userEmail.textContent = user ? user.email : "";
      authErr.textContent = "";
      if (user) {
        authMsg.textContent = "";
        inp.focus();
      }
    }

    document.getElementById("webLogin").onclick = () => {
      authErr.textContent = "";
      vscode.postMessage({ type: "webLogin" });
    };
    document.getElementById("logout").onclick = () => vscode.postMessage({ type: "logout" });

    function sendMessage() {
      const text = inp.value.trim();
      if (!text || sendBtn.disabled) return;
      addMsg("user", text);
      inp.value = "";
      vscode.postMessage({ type: "chat", text });
    }
    sendBtn.onclick = sendMessage;
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") sendMessage(); });

    window.addEventListener("message", (ev) => {
      const m = ev.data;
      if (m.type === "authState") setAuth(m.user);
      if (m.type === "projectState") {
        projName.textContent = m.name ? "· " + m.name : "";
      }
      if (m.type === "authMessage") { authMsg.textContent = m.text || ""; authErr.textContent = ""; }
      if (m.type === "authError") { authErr.textContent = m.text || ""; authMsg.textContent = ""; }
      if (m.type === "busy") setBusy(Boolean(m.value));
      if (m.type === "chatReply") addMsg("agent", m.text || "");
      if (m.type === "info") addMsg("agent", m.text || "");
    });
    vscode.postMessage({ type: "ready" });
  </script>
</body>
</html>`;
}
