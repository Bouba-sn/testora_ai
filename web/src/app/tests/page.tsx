"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "../../lib/api";
import { useApp } from "../../components/AppShell";
import { Icon } from "../../components/Icons";
import { Alert, Badge, Card, Empty, PageHeader, Spinner, statusTone } from "../../components/UI";

export default function TestsPage() {
  const { projectId, selectedProject } = useApp();
  const [tests, setTests] = useState<any[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [report, setReport] = useState<any>(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = (id: number) => Promise.all([
    api<any[]>(`/projects/${id}/tests`),
    api<any[]>(`/projects/${id}/runs`),
    api<any>(`/projects/${id}/reports/latest`),
  ]).then(([t, r, rep]) => { setTests(t); setRuns(r); setReport(rep); });

  useEffect(() => {
    if (projectId) load(Number(projectId)).catch((e) => setErr(String(e.message || e)));
    else { setTests([]); setRuns([]); setReport(null); }
  }, [projectId]);

  const runAutonomous = async () => {
    if (!projectId) return;
    setBusy(true); setErr(""); setMsg("");
    try {
      const r: any = await api("/chat", {
        method: "POST",
        body: JSON.stringify({
          project_id: Number(projectId),
          message: "Génère et exécute les tests automatiquement, diagnostique les échecs et génère le rapport qualité.",
          context: {},
        }),
      });
      setMsg(r.answer || "Cycle de tests terminé.");
      await load(Number(projectId));
    } catch (e: any) { setErr(String(e.message || e)); }
    finally { setBusy(false); }
  };

  const lastRun = runs[0] || null;

  return (
    <div>
      <PageHeader
        title="Laboratoire de tests"
        subtitle="L'agent choisit les cibles, génère, exécute, diagnostique et produit son rapport automatiquement."
        actions={<Badge tone="violet"><Icon.flask size={12} /> {tests.length} scénario(s)</Badge>}
      />
      {err && <Alert kind="error">Erreur : {err}</Alert>}
      {msg && <Alert kind="success"><div style={{ whiteSpace: "pre-wrap" }}>{msg}</div></Alert>}

      <Card title="Cycle de tests autonome" right={<Badge tone="violet"><Icon.spark size={12} /> sans ciblage</Badge>} style={{ marginBottom: 18 }}>
        <div className="row" style={{ alignItems: "center" }}>
          <button onClick={runAutonomous} disabled={!projectId || busy}>
            {busy ? <Spinner label="Cycle en cours..." /> : <><Icon.play size={15} /> Lancer les tests &amp; générer le rapport</>}
          </button>
          <span className="small muted">
            Exécution automatique dans le workspace TESTORA ou le <code>source_path</code> du projet, jamais en production.
            {selectedProject?.source_path ? ` Projet : ${selectedProject.source_path}` : ""}
          </span>
        </div>
      </Card>

      <div className="grid split">
        <Card title="Bibliothèque de scénarios" right={<Badge tone="info">exigence ↔ test</Badge>}>
          {tests.length === 0 ? (
            <Empty icon="flask" title="Aucun scénario" text="Lancez le cycle autonome : l'agent génère les scénarios depuis le cahier des charges." />
          ) : (
            <div className="table-wrap scenario-table-wrap" style={{ maxHeight: 520, overflowY: "auto" }}>
              <table className="scenario-table">
                <colgroup>
                  <col style={{ width: "12%" }} />
                  <col style={{ width: "40%" }} />
                  <col style={{ width: "15%" }} />
                  <col style={{ width: "15%" }} />
                  <col style={{ width: "18%" }} />
                </colgroup>
                <thead><tr><th>ID</th><th>Scénario</th><th>Type</th><th>Exigence</th><th>Statut</th></tr></thead>
                <tbody>
                  {tests.map((t) => (
                    <tr key={t.id}>
                      <td><b style={{ color: "var(--blue-bright)" }}>{t.test_id}</b></td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{t.name}</div>
                        <div className="small muted" style={{ marginTop: 3 }}>{t.expected_result}</div>
                      </td>
                      <td><Badge tone="neutral">{t.type}</Badge></td>
                      <td className="small">{t.requirement_req_id || "—"}</td>
                      <td><Badge tone={statusTone(t.status)}>{t.status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <div className="stack">
          {report && (
            <Card title="Rapport qualité" right={<Badge tone="ok"><Icon.doc size={12} /> auto-généré</Badge>}>
              <div className="stack" style={{ gap: 10 }}>
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <span className="small muted">Couverture des exigences</span>
                  <b style={{ color: "var(--blue-bright)" }}>{report.requirements?.coverage_percent ?? 0}%</b>
                </div>
                <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                  <Badge tone="neutral">{report.requirements?.total ?? 0} exigences</Badge>
                  <Badge tone="info">{report.tests?.total ?? 0} scénarios</Badge>
                  <Badge tone="warn">{report.anomalies?.total ?? 0} anomalies</Badge>
                </div>
                <Link href="/reports" className="small" style={{ color: "var(--blue-bright)" }}>Voir le rapport complet →</Link>
              </div>
            </Card>
          )}
          {lastRun && (
            <Card title="Dernier résultat" right={<Badge tone={statusTone(lastRun.status)}>{lastRun.status}</Badge>}>
              <pre>{JSON.stringify(lastRun.summary, null, 2)}</pre>
            </Card>
          )}
          <div id="executions" style={{ scrollMarginTop: 88 }}>
          <Card title="Historique des exécutions" right={<Badge tone="neutral">{runs.length} run(s)</Badge>}>
            {runs.length === 0 ? (
              <Empty icon="play" title="Aucune exécution" />
            ) : (
              <div className="table-wrap" style={{ maxHeight: 360, overflowY: "auto" }}>
                <table>
                  <thead><tr><th>Run</th><th>Statut</th><th>Résumé</th></tr></thead>
                  <tbody>
                    {runs.map((r) => (
                      <tr key={r.id}>
                        <td><b>#{r.id}</b><div className="small muted">{new Date(r.created_at).toLocaleString()}</div></td>
                        <td><Badge tone={statusTone(r.status)}>{r.status}</Badge></td>
                        <td className="small muted">{Object.entries(r.summary || {}).map(([k, v]) => `${k}:${v}`).join(" · ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
          </div>
        </div>
      </div>
    </div>
  );
}
