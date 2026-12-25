"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "../../lib/api";
import { useApp } from "../../components/AppShell";
import { Icon } from "../../components/Icons";
import { Alert, Badge, Card, Empty, PageHeader, Spinner } from "../../components/UI";

export default function ReportsPage() {
  const { projectId, selectedProject } = useApp();
  const router = useRouter();
  const [reports, setReports] = useState<any[]>([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const load = (id: number) => api<any[]>(`/projects/${id}/reports`).then(setReports);

  useEffect(() => {
    if (projectId) load(Number(projectId)).catch((e) => setErr(String(e.message || e)));
    else setReports([]);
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

  const exportLatest = () => {
    const latest = reports[0];
    if (!latest) return;
    const blob = new Blob([JSON.stringify(latest.content || latest, null, 2)], { type: "application/json" });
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
        title="Revues"
        subtitle="Cliquez sur une revue pour consulter son rapport détaillé."
        actions={
          <>
            <button className="secondary" onClick={exportLatest} disabled={reports.length === 0}>
              <Icon.download size={15} /> Exporter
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

      <Card title="Historique des revues" right={<Badge tone="neutral">{reports.length}</Badge>}>
        {reports.length === 0 ? (
          <Empty
            icon="chart"
            title="Aucune revue enregistrée"
            text="Cliquez sur « Nouvelle revue » pour créer votre premier rapport."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Revue</th>
                  <th>Date</th>
                  <th>Couverture vérifiée</th>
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
                          Ouvrir →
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
