"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { api } from "../../../lib/api";
import { useApp } from "../../../components/AppShell";
import { Icon } from "../../../components/Icons";
import { Alert, Badge, Card, Empty, PageHeader, Progress, Spinner, statusTone } from "../../../components/UI";

export default function ReportDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id;
  const { projectId, selectedProject } = useApp();
  const [report, setReport] = useState<any>(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!projectId || !id) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setErr("");
    api<any>(`/projects/${projectId}/reports/${id}`)
      .then(setReport)
      .catch((e) => setErr(String(e.message || e)))
      .finally(() => setLoading(false));
  }, [projectId, id]);

  const content = report?.content || {};
  const title = String(report?.title || "").match(/Revue\s*#\d+/i)?.[0] || `Revue #${id}`;
  const reqs = content.requirements || {};
  const tests = content.tests || {};
  const execs = content.executions || {};
  const lastRun = execs.last_run;
  const anoms = content.anomalies || {};
  const bySeverity = anoms.by_severity || {};
  const severityEntries = Object.entries(bySeverity) as [string, number][];

  const exportJson = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `revue-${id}-${selectedProject?.name || "projet"}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <div>
      <PageHeader
        title={title}
        subtitle={
          report
            ? `${selectedProject?.name || content.project?.name || ""} • Générée le ${new Date(report.created_at).toLocaleString("fr-FR")}`
            : "Rapport détaillé"
        }
        actions={
          <>
            <Link href="/reports">
              <button className="secondary">
                <Icon.layers size={15} /> Historique des revues
              </button>
            </Link>
            <button onClick={exportJson} disabled={!report}>
              <Icon.download size={15} /> Exporter JSON
            </button>
          </>
        }
      />

      {loading && (
        <Card>
          <Spinner label="Chargement de la revue..." />
        </Card>
      )}
      {err && <Alert kind="error">Erreur : {err}</Alert>}
      {!loading && !report && !err && (
        <Card>
          <Empty icon="chart" title="Revue introuvable" text="Sélectionnez une revue dans l'historique." />
        </Card>
      )}

      {report && (
        <div className="stack">
          {/* Top KPI strip */}
          <div className="grid cards">
            <Card style={{ padding: 18 }}>
              <div className="small muted">Couverture des exigences</div>
              <div style={{ fontSize: 28, fontWeight: 800, marginTop: 4, color: "var(--green)" }}>
                {reqs.coverage_percent ?? 0}%
              </div>
              <div style={{ marginTop: 10 }}>
                <Progress value={reqs.coverage_percent ?? 0} />
              </div>
              <div className="small muted" style={{ marginTop: 6 }}>
                {reqs.covered_by_tests ?? 0} / {reqs.total ?? 0} couvertes
              </div>
            </Card>
            <Card style={{ padding: 18 }}>
              <div className="small muted">Scénarios de tests</div>
              <div style={{ fontSize: 28, fontWeight: 800, marginTop: 4 }}>{tests.total ?? 0}</div>
              <div className="small muted" style={{ marginTop: 8 }}>
                {tests.passed ?? 0} réussis · {tests.failed ?? 0} échoués · {tests.not_run ?? 0} non exécutés
              </div>
            </Card>
            <Card style={{ padding: 18 }}>
              <div className="small muted">Anomalies ouvertes</div>
              <div
                style={{
                  fontSize: 28,
                  fontWeight: 800,
                  marginTop: 4,
                  color: (anoms.open ?? 0) > 0 ? "var(--orange)" : "var(--green)",
                }}
              >
                {anoms.open ?? 0}
              </div>
              <div className="small muted" style={{ marginTop: 8 }}>
                {anoms.total ?? 0} anomalie(s) recensée(s) au total
              </div>
            </Card>
            <Card style={{ padding: 18 }}>
              <div className="small muted">Campagnes exécutées</div>
              <div style={{ fontSize: 28, fontWeight: 800, marginTop: 4 }}>{execs.total_runs ?? 0}</div>
              <div className="small muted" style={{ marginTop: 8 }}>
                {lastRun ? `Dernier run #${lastRun.id} (${lastRun.status})` : "Aucune exécution"}
              </div>
            </Card>
          </div>

          {/* Structured Detailed Content */}
          <div className="grid split">
            <Card title="Contenu détaillé de la revue" right={<Badge tone="info">{title}</Badge>}>
              <div className="stack" style={{ gap: 16 }}>
                <div className="report-summary-grid">
                  <div className="report-kv">
                    <span>Projet</span>
                    <b>{content.project?.name || selectedProject?.name || "—"}</b>
                  </div>
                  <div className="report-kv">
                    <span>Date du rapport</span>
                    <b>{new Date(content.generated_at || report.created_at).toLocaleDateString("fr-FR")}</b>
                  </div>
                  <div className="report-kv">
                    <span>Exigences identifiées</span>
                    <b>{reqs.total ?? 0}</b>
                  </div>
                  <div className="report-kv">
                    <span>Tests réussis</span>
                    <b style={{ color: "var(--green)" }}>{tests.passed ?? 0} / {tests.total ?? 0}</b>
                  </div>
                </div>

                {reqs.note && <div className="small muted">{reqs.note}</div>}

                <div>
                  <div className="small" style={{ fontWeight: 700, color: "var(--text-soft)", marginBottom: 8 }}>
                    Dernière exécution enregistrée
                  </div>
                  {lastRun ? (
                    <div
                      style={{
                        padding: 14,
                        borderRadius: 13,
                        background: "rgba(255,255,255,0.03)",
                        border: "1px solid var(--border)",
                      }}
                    >
                      <div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
                        <b className="small">Run #{lastRun.id}</b>
                        <Badge tone={statusTone(lastRun.status)}>{lastRun.status}</Badge>
                      </div>
                      <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                        {Object.entries(lastRun.summary || {}).map(([k, v]) => (
                          <Badge key={k} tone="neutral">
                            {k} : {String(v)}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="small muted">Aucune exécution associée à cette revue.</div>
                  )}
                </div>

                <div>
                  <div className="small" style={{ fontWeight: 700, color: "var(--text-soft)", marginBottom: 8 }}>
                    Répartition des anomalies par gravité
                  </div>
                  {severityEntries.length > 0 ? (
                    <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                      {severityEntries.map(([sev, count]) => (
                        <Badge key={sev} tone={statusTone(sev)}>
                          {sev} : {count}
                        </Badge>
                      ))}
                    </div>
                  ) : (
                    <div className="small muted">Aucune anomalie enregistrée.</div>
                  )}
                </div>

                <details className="json-details">
                  <summary>Afficher les données brutes (JSON)</summary>
                  <pre style={{ marginTop: 10 }}>{JSON.stringify(content, null, 2)}</pre>
                </details>
              </div>
            </Card>

            <div className="stack">
              <Card
                title="Risques restants"
                right={
                  <Badge tone={content.risks_remaining?.length ? "warn" : "ok"}>
                    {content.risks_remaining?.length ?? 0}
                  </Badge>
                }
              >
                {content.risks_remaining?.length ? (
                  <div className="stack" style={{ gap: 8 }}>
                    {content.risks_remaining.map((r: string, i: number) => (
                      <div
                        key={i}
                        className="small"
                        style={{
                          lineHeight: 1.5,
                          padding: "10px 12px",
                          borderRadius: 10,
                          background: "rgba(251,191,36,0.08)",
                          border: "1px solid rgba(251,191,36,0.22)",
                        }}
                      >
                        {r}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="small muted">Aucun risque critique ou élevé ouvert.</div>
                )}
              </Card>

              <Card title="Traçabilité exigences ↔ tests">
                {(content.traceability || []).length === 0 ? (
                  <div className="small muted">Aucune exigence liée à ce rapport.</div>
                ) : (
                  <div className="table-wrap" style={{ maxHeight: 380, overflowY: "auto" }}>
                    <table>
                      <thead>
                        <tr>
                          <th>Exigence</th>
                          <th>Intitulé</th>
                          <th>Tests liés</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(content.traceability || []).map((t: any) => (
                          <tr key={t.req_id}>
                            <td>
                              <b style={{ color: "var(--blue-bright)" }}>{t.req_id}</b>
                            </td>
                            <td className="small">{t.title}</td>
                            <td className="small muted">{t.tests?.join(", ") || "—"}</td>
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
      )}
    </div>
  );
}
