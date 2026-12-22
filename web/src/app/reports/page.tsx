"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "../../lib/api";
import { useApp } from "../../components/AppShell";
import { Icon } from "../../components/Icons";
import { Alert, Badge, Card, Empty, PageHeader, Progress, Spinner } from "../../components/UI";

export default function ReportsPage() {
  const { projectId, selectedProject } = useApp();
  const router = useRouter();
  const [report, setReport] = useState<any>(null);
  const [reports, setReports] = useState<any[]>([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = (id: number) =>
    Promise.all([
      api<any>(`/projects/${id}/reports/latest`),
      api<any[]>(`/projects/${id}/reports`),
    ]).then(([r, list]) => {
      setReport(r);
      setReports(list);
    });

  useEffect(() => {
    if (projectId) load(Number(projectId)).catch((e) => setErr(String(e.message || e)));
    else {
      setReport(null);
      setReports([]);
    }
  }, [projectId]);

  const generate = async () => {
    if (!projectId) return;
    setBusy(true);
    setErr("");
    try {
      await api(`/projects/${projectId}/reports`, { method: "POST" });
      await load(Number(projectId));
    } catch (e: any) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  const exportJson = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `revue-${selectedProject?.name || "projet"}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const revueTitle = (r: any, i: number) => {
    const m = String(r.title || "").match(/Revue\s*#\d+/i);
    return m ? m[0] : `Revue #${reports.length - i}`;
  };

  return (
    <div>
      <PageHeader
        title="Revues & rapports"
        subtitle="Ouvrez une revue pour consulter ses exigences, scénarios, exécutions, anomalies et recommandations."
        actions={
          <>
            <button className="secondary" onClick={exportJson} disabled={!report}>
              <Icon.download size={15} /> Exporter JSON
            </button>
            <button onClick={generate} disabled={!projectId || busy}>
              {busy ? (
                <Spinner label="Génération..." />
              ) : (
                <>
                  <Icon.chart size={15} /> Nouvelle revue
                </>
              )}
            </button>
          </>
        }
      />
      {err && <Alert kind="error">Erreur : {err}</Alert>}

      {report && (
        <div className="grid cards" style={{ marginBottom: 18 }}>
          <Card style={{ padding: 16 }}>
            <div className="small muted">Exigences couvertes</div>
            <div style={{ fontSize: 26, fontWeight: 800, marginTop: 4, color: "var(--green)" }}>
              {report.requirements?.coverage_percent ?? 0}%
            </div>
            <div style={{ marginTop: 8 }}>
              <Progress value={report.requirements?.coverage_percent ?? 0} />
            </div>
          </Card>
          <Card style={{ padding: 16 }}>
            <div className="small muted">Tests générés</div>
            <div style={{ fontSize: 26, fontWeight: 800, marginTop: 4 }}>{report.tests?.total ?? 0}</div>
          </Card>
          <Card style={{ padding: 16 }}>
            <div className="small muted">Anomalies ouvertes</div>
            <div style={{ fontSize: 26, fontWeight: 800, marginTop: 4, color: "var(--orange)" }}>
              {report.anomalies?.open ?? 0}
            </div>
          </Card>
          <Card style={{ padding: 16 }}>
            <div className="small muted">Exécutions</div>
            <div style={{ fontSize: 26, fontWeight: 800, marginTop: 4 }}>{report.executions?.total_runs ?? 0}</div>
          </Card>
        </div>
      )}

      <Card title="Historique des revues" right={<Badge tone="neutral">{reports.length} revue(s)</Badge>}>
        {reports.length === 0 ? (
          <Empty
            icon="chart"
            title="Aucune revue enregistrée"
            text="Cliquez sur « Nouvelle revue » pour produire votre premier rapport détaillé."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Titre</th>
                  <th>Date</th>
                  <th>Couverture</th>
                  <th>Tests</th>
                  <th>Anomalies</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {reports.map((r, i) => {
                  const title = revueTitle(r, i);
                  const openAnoms = r.content?.anomalies?.open ?? 0;
                  return (
                    <tr
                      key={r.id}
                      className="report-row"
                      onClick={() => router.push(`/reports/${r.id}`)}
                    >
                      <td>
                        <Link
                          href={`/reports/${r.id}`}
                          className="report-title-link"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <Icon.doc size={15} />
                          <span>{title}</span>
                        </Link>
                      </td>
                      <td className="small muted">{new Date(r.created_at).toLocaleString("fr-FR")}</td>
                      <td className="small">
                        <b>{r.content?.requirements?.coverage_percent ?? 0}%</b>
                      </td>
                      <td className="small">{r.content?.tests?.total ?? 0}</td>
                      <td>
                        <Badge tone={openAnoms > 0 ? "warn" : "ok"}>{openAnoms}</Badge>
                      </td>
                      <td style={{ textAlign: "right" }}>
                        <Link
                          href={`/reports/${r.id}`}
                          className="revue-link"
                          onClick={(e) => e.stopPropagation()}
                        >
                          Ouvrir le rapport →
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
