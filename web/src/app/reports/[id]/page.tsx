"use client";
import { useEffect, useMemo, useState } from "react";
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
  const anoms = content.anomalies || {};
  const requirementDetails = content.requirement_details || [];
  const testCases = content.test_cases || [];
  const executionHistory = content.execution_history || [];
  const anomalyDetails = content.anomaly_details || [];

  // Deduplicate repeated anomalies across runs inside the report
  const groupedAnomalies = useMemo(() => {
    const map = new Map<string, any>();
    for (const a of anomalyDetails) {
      const key = `${(a.test_name || "").trim().toLowerCase()}||${(a.message || "").trim().toLowerCase()}`;
      const existing = map.get(key);
      if (existing) existing.occurrences += 1;
      else map.set(key, { ...a, occurrences: 1 });
    }
    return Array.from(map.values());
  }, [anomalyDetails]);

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
            ? `${selectedProject?.name || content.project?.name || ""} • ${new Date(report.created_at).toLocaleString("fr-FR")}`
            : "Rapport détaillé"
        }
        actions={
          <>
            <Link href="/reports">
              <button className="secondary">
                <Icon.layers size={15} /> Retour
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
          {/* 1. Single clear KPI strip */}
          <div className="grid cards">
            <Card style={{ padding: 18 }}>
              <div className="small muted">Couverture vérifiée</div>
              <div style={{ fontSize: 28, fontWeight: 800, marginTop: 4, color: "var(--green)" }}>
                {reqs.coverage_percent ?? 0}%
              </div>
              <div style={{ marginTop: 10 }}>
                <Progress value={reqs.coverage_percent ?? 0} />
              </div>
              <div className="small muted" style={{ marginTop: 6 }}>
                {reqs.verified ?? 0} vérifiées · {reqs.failed ?? 0} échec · {reqs.unverified ?? 0} att.
              </div>
            </Card>
            <Card style={{ padding: 18 }}>
              <div className="small muted">Tests</div>
              <div style={{ fontSize: 28, fontWeight: 800, marginTop: 4 }}>{tests.total ?? 0}</div>
              <div className="small muted" style={{ marginTop: 8 }}>
                {tests.passed ?? 0} réussis · {tests.failed ?? 0} échoués · {tests.not_run ?? 0} en attente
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
                {groupedAnomalies.length} unique(s)
              </div>
            </Card>
            <Card style={{ padding: 18 }}>
              <div className="small muted">Exécutions</div>
              <div style={{ fontSize: 28, fontWeight: 800, marginTop: 4 }}>{execs.total_runs ?? 0}</div>
            </Card>
          </div>

          {/* 2. Requirements & linked tests (single unified table) */}
          <Card title="Exigences & tests liés" right={<Badge tone="neutral">{requirementDetails.length}</Badge>}>
            {requirementDetails.length === 0 ? (
              <div className="small muted">Aucune exigence enregistrée.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Exigence</th>
                      <th>Priorité</th>
                      <th>Tests liés</th>
                    </tr>
                  </thead>
                  <tbody>
                    {requirementDetails.map((req: any) => (
                      <tr key={req.req_id}>
                        <td style={{ whiteSpace: "nowrap" }}>
                          <b style={{ color: "var(--mint-bright)" }}>{req.req_id}</b>
                        </td>
                        <td>
                          <div style={{ fontWeight: 600 }}>{req.title}</div>
                          {req.description && req.description.trim() !== req.title.trim() && (
                            <div className="small muted" style={{ marginTop: 3 }}>{req.description}</div>
                          )}
                          {req.ambiguities && (
                            <div className="small" style={{ color: "var(--orange)", marginTop: 4 }}>
                              ⚠ {req.ambiguities}
                            </div>
                          )}
                        </td>
                        <td>
                          <Badge tone={statusTone(req.priority)}>{req.priority}</Badge>
                        </td>
                        <td className="small muted">{req.tests?.join(", ") || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          {/* 3. Anomalies (grouped once per unique error) */}
          <Card
            title="Anomalies"
            right={
              <Badge tone={groupedAnomalies.length ? "warn" : "ok"}>{groupedAnomalies.length}</Badge>
            }
          >
            {groupedAnomalies.length === 0 ? (
              <div className="small muted">Aucune anomalie enregistrée à la date de cette revue.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Gravité</th>
                      <th>Source</th>
                      <th>Problème &amp; suggestion</th>
                    </tr>
                  </thead>
                  <tbody>
                    {groupedAnomalies.map((a: any) => (
                      <tr key={a.id}>
                        <td style={{ whiteSpace: "nowrap" }}>
                          <div className="row" style={{ gap: 6 }}>
                            <Badge tone={statusTone(a.severity)}>{a.severity}</Badge>
                            {a.occurrences > 1 && <Badge tone="neutral">×{a.occurrences}</Badge>}
                          </div>
                        </td>
                        <td className="small" style={{ minWidth: 180 }}>
                          <div style={{ fontWeight: 600, wordBreak: "break-word" }}>{a.test_name}</div>
                          {a.file_path && (
                            <div className="muted" style={{ marginTop: 3, wordBreak: "break-all" }}>
                              {a.file_path}{a.line ? `:${a.line}` : ""}
                            </div>
                          )}
                        </td>
                        <td className="small">
                          <div style={{ fontWeight: 600 }}>{a.message}</div>
                          {a.probable_cause && <div className="muted" style={{ marginTop: 4 }}>{a.probable_cause}</div>}
                          {a.suggestion && <div style={{ color: "var(--mint-bright)", marginTop: 5 }}>→ {a.suggestion}</div>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          {/* 4. Test cases & Execution history */}
          <Card title="Scénarios de test" right={<Badge tone="neutral">{testCases.length}</Badge>}>
            {testCases.length === 0 ? (
              <div className="small muted">Aucun scénario associé.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Scénario</th>
                      <th>Exigence</th>
                      <th>Statut</th>
                    </tr>
                  </thead>
                  <tbody>
                    {testCases.map((test: any) => (
                      <tr key={test.test_id}>
                        <td style={{ whiteSpace: "nowrap" }}>
                          <b style={{ color: "var(--mint-bright)" }}>{test.test_id}</b>
                        </td>
                        <td>
                          <div style={{ fontWeight: 600 }}>{test.name}</div>
                          {test.expected_result && (
                            <div className="small muted" style={{ marginTop: 3 }}>{test.expected_result}</div>
                          )}
                        </td>
                        <td className="small">{test.requirement_req_id || "—"}</td>
                        <td>
                          <Badge tone={statusTone(test.status)}>{test.status}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card title="Exécutions" right={<Badge tone="neutral">{executionHistory.length}</Badge>}>
            {executionHistory.length === 0 ? (
              <div className="small muted">Aucune exécution à la date de cette revue.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Run</th>
                      <th>Date</th>
                      <th>Statut</th>
                      <th>Résultats</th>
                    </tr>
                  </thead>
                  <tbody>
                    {executionHistory.map((run: any) => (
                      <tr key={run.id}>
                        <td><b>#{run.id}</b></td>
                        <td className="small muted">{new Date(run.created_at).toLocaleString("fr-FR")}</td>
                        <td><Badge tone={statusTone(run.status)}>{run.status}</Badge></td>
                        <td className="small muted">
                          {Object.entries(run.summary || {})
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

          <details className="json-details">
            <summary>Afficher les données brutes (JSON)</summary>
            <pre style={{ marginTop: 10 }}>{JSON.stringify(content, null, 2)}</pre>
          </details>
        </div>
      )}
    </div>
  );
}
