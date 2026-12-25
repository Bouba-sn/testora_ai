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
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = (id: number) =>
    Promise.all([
      api<any[]>(`/projects/${id}/tests`),
      api<any[]>(`/projects/${id}/runs`),
    ]).then(([t, r]) => {
      setTests(t);
      setRuns(r);
    });

  useEffect(() => {
    if (projectId) load(Number(projectId)).catch((e) => setErr(String(e.message || e)));
    else {
      setTests([]);
      setRuns([]);
    }
  }, [projectId]);

  const runAutonomous = async () => {
    if (!projectId) return;
    setBusy(true);
    setErr("");
    setMsg("");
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
    } catch (e: any) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Laboratoire de tests"
        subtitle="Générez, exécutez et suivez les scénarios de votre projet."
        actions={
          <>
            <Link href="/reports">
              <button className="secondary">
                <Icon.chart size={15} /> Revues
              </button>
            </Link>
            <button onClick={runAutonomous} disabled={!projectId || busy}>
              {busy ? (
                <Spinner label="Exécution..." />
              ) : (
                <>
                  <Icon.play size={15} /> Lancer les tests
                </>
              )}
            </button>
          </>
        }
      />
      {err && <Alert kind="error">Erreur : {err}</Alert>}
      {msg && (
        <Alert kind="success">
          <div style={{ whiteSpace: "pre-wrap" }}>{msg}</div>
        </Alert>
      )}

      {selectedProject && !selectedProject.source_path && (
        <Alert kind="info">
          Importez le code source du projet dans{" "}
          <Link href="/projects" style={{ color: "var(--mint)", textDecoration: "underline" }}>
            Mes projets
          </Link>{" "}
          pour générer et exécuter des tests réels.
        </Alert>
      )}

      <div className="grid split">
        <Card title="Scénarios de test" right={<Badge tone="neutral">{tests.length}</Badge>}>
          {tests.length === 0 ? (
            <Empty
              icon="flask"
              title="Aucun scénario"
              text="Cliquez sur « Lancer les tests » pour générer les scénarios depuis vos exigences."
            />
          ) : (
            <div className="table-wrap scenario-table-wrap" style={{ maxHeight: 540, overflowY: "auto" }}>
              <table className="scenario-table">
                <colgroup>
                  <col style={{ width: "12%" }} />
                  <col style={{ width: "44%" }} />
                  <col style={{ width: "14%" }} />
                  <col style={{ width: "14%" }} />
                  <col style={{ width: "16%" }} />
                </colgroup>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Scénario</th>
                    <th>Type</th>
                    <th>Exigence</th>
                    <th>Statut</th>
                  </tr>
                </thead>
                <tbody>
                  {tests.map((t) => (
                    <tr key={t.id}>
                      <td>
                        <b style={{ color: "var(--mint-bright)" }}>{t.test_id}</b>
                      </td>
                      <td>
                        <div style={{ fontWeight: 600 }}>{t.name}</div>
                        {t.expected_result && (
                          <div className="small muted" style={{ marginTop: 3 }}>
                            {t.expected_result}
                          </div>
                        )}
                      </td>
                      <td>
                        <Badge tone="neutral">{t.type}</Badge>
                      </td>
                      <td className="small">{t.requirement_req_id || "—"}</td>
                      <td>
                        <Badge tone={statusTone(t.status)}>{t.status}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <div id="executions" style={{ scrollMarginTop: 88 }}>
          <Card title="Historique des exécutions" right={<Badge tone="neutral">{runs.length}</Badge>}>
            {runs.length === 0 ? (
              <Empty icon="play" title="Aucune exécution" />
            ) : (
              <div className="table-wrap" style={{ maxHeight: 540, overflowY: "auto" }}>
                <table>
                  <thead>
                    <tr>
                      <th>Run</th>
                      <th>Statut</th>
                      <th>Résultats</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runs.map((r) => (
                      <tr key={r.id}>
                        <td>
                          <b>#{r.id}</b>
                          <div className="small muted">{new Date(r.created_at).toLocaleString("fr-FR")}</div>
                        </td>
                        <td>
                          <Badge tone={statusTone(r.status)}>{r.status}</Badge>
                        </td>
                        <td className="small muted">
                          {Object.entries(r.summary || {})
                            .filter(([, v]) => Number(v) > 0)
                            .map(([k, v]) => `${k}: ${v}`)
                            .join(" · ") || "—"}
                        </td>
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
  );
}
