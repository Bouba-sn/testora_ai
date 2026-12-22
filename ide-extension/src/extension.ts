import * as vscode from "vscode";

type DiagnosticIssue = { severity: string; kind: string; message: string; line: number; column?: number; suggestion?: string };

function getConfig() {
  const cfg = vscode.workspace.getConfiguration("testora");
  return {
    apiUrl: (cfg.get<string>("apiUrl") || "http://127.0.0.1:8000").replace(/\/$/, ""),
    projectId: cfg.get<number>("projectId") || 0,
  };
}

async function api(path: string, init?: { method?: string; body?: any }) {
  const { apiUrl } = getConfig();
  const res = await fetch(`${apiUrl}${path}`, {
    method: init?.method || "GET",
    headers: { "Content-Type": "application/json" },
    body: init?.body ? JSON.stringify(init.body) : undefined,
  });
  const text = await res.text();
  let data: any = text;
  try { data = JSON.parse(text); } catch { /* keep text */ }
  if (!res.ok) throw new Error(typeof data === "string" ? data : JSON.stringify(data));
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
  const diagCollection = vscode.languages.createDiagnosticCollection("testora");
  context.subscriptions.push(diagCollection);

  const output = vscode.window.createOutputChannel("TESTORA");
  context.subscriptions.push(output);

  let panel: vscode.WebviewPanel | undefined;

  function post(msg: any) { panel?.webview.postMessage(msg); }

  async function openPanel() {
    if (panel) { panel.reveal(); return; }
    panel = vscode.window.createWebviewPanel("testora", "TESTORA Assistant", vscode.ViewColumn.Beside, { enableScripts: true, retainContextWhenHidden: true });
    panel.onDidDispose(() => { panel = undefined; });
    panel.webview.html = getWebviewHtml(getConfig());
    panel.webview.onDidReceiveMessage(async (msg) => {
      try {
        if (msg.type === "chat") {
          const { projectId } = getConfig();
          const r = await api("/chat", { method: "POST", body: { project_id: projectId || null, message: msg.text, context: {} } });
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
        post({ type: "chatReply", text: `Erreur: ${e.message || e}` });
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
      vscode.window.showInformationMessage(`TESTORA: ${res.generated_count} scénario(s) générés. Script: ${res.script_path}`);
      post({ type: "info", text: `Tests générés: ${res.generated_count}. Script: ${res.script_path}` });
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
      vscode.window.showInformationMessage(`TESTORA: exécution terminée (${status}).`);
      post({ type: "info", text: `Exécution: ${status}. ${JSON.stringify(res.run?.summary || {})}` });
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
</style>
</head>
<body>
  <h2>TESTORA</h2>
  <div class="muted">Codez avec confiance. Testez avec intelligence.</div>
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
  <script>
    const vscode = acquireVsCodeApi();
    const log = document.getElementById('log');
    const inp = document.getElementById('inp');
    function add(role, text) {
      const d = document.createElement('div'); d.className='msg';
      d.innerHTML = '<div class="meta">'+role+'</div><div></div>';
      d.querySelectorAll('div')[1].textContent = text;
      log.appendChild(d); log.scrollTop = log.scrollHeight;
    }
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
      if (m.type === 'chatReply') add('TESTORA', m.text);
      if (m.type === 'info') add('TESTORA', m.text);
    });
  </script>
</body>
</html>`;
}
