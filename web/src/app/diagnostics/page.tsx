"use client";
import { useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../components/AppShell";
import { Icon } from "../../components/Icons";
import { Alert, Badge, Card, Empty, PageHeader, Spinner, statusTone } from "../../components/UI";

export default function DiagnosticsPage() {
  const { projectId } = useApp();
  const [items, setItems] = useState<any[]>([]);
  const [message, setMessage] = useState("");
  const [source, setSource] = useState("");
  const [err, setErr] = useState("");
  const [ok, setOk] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [fixingId, setFixingId] = useState<number | null>(null);
  const [fixResult, setFixResult] = useState<any>(null);

  const load = (id: number) => api<any[]>(`/projects/${id}/anomalies`).then(setItems);
  useEffect(() => {
    setFixResult(null);
    if (!projectId) {
      setItems([]);
      return;
    }
    load(Number(projectId)).catch((e) => setErr(String(e.message || e)));
  }, [projectId]);

  // Group identical anomalies so the same failure across multiple runs appears only once.
  const groupedItems = useMemo(() => {
    const map = new Map<string, any>();
    for (const a of items) {
      const key = `${(a.test_name || "").trim().toLowerCase()}||${(a.message || "").trim().toLowerCase()}`;
      const existing = map.get(key);
      if (existing) {
        existing.occurrences += 1;
      } else {
        map.set(key, { ...a, occurrences: 1 });
      }
    }
    return Array.from(map.values());
  }, [items]);

  const proposeFix = async (anomalyId: number) => {
    if (!projectId) return;
    setFixingId(anomalyId);
    setErr("");
    setFixResult(null);
    try {
      const res = await api<any>(`/projects/${projectId}/anomalies/${anomalyId}/propose-fix`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setFixResult({ anomalyId, ...res });
      await load(Number(projectId));
    } catch (e: any) {
      setErr(String(e.message || e));
    } finally {
      setFixingId(null);
    }
  };

  const diagnose = async () => {
    if (!projectId) return;
    setBusy(true);
    setErr("");
    setOk(null);
    try {
      const automatic = !message.trim();
      const a = await api<any>(`/projects/${projectId}/diagnose${automatic ? "/automatic" : ""}`, {
        method: "POST",
        body: JSON.stringify(
          automatic ? { source: source.trim() } : { message: message.trim(), source: source.trim() }
        ),
      });
      setOk(a);
      setMessage("");
      setSource("");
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
        title="Diagnostics"
        subtitle="Analysez automatiquement votre projet ou collez une erreur à expliquer."
        actions={<Badge tone="warn">{groupedItems.length} anomalie(s)</Badge>}
      />
      {err && <Alert kind="error">Erreur : {err}</Alert>}
      {ok && (
        <Alert kind="success">
          {Array.isArray(ok.anomalies) ? (
            <>
              Analyse terminée : <b>{ok.scanned_files_count}</b> fichier(s) analysé(s),{" "}
              <b>{ok.anomalies.length}</b> anomalie(s) trouvée(s).
            </>
          ) : (
            <>
              <b>{ok.severity}</b> ({ok.detected_technology || "auto"}) — {ok.probable_cause}
            </>
          )}
        </Alert>
      )}

      <Card title="Nouveau diagnostic" style={{ marginBottom: 18 }}>
        <div className="stack">
          <div className="row">
            <label className="field grow" style={{ minWidth: 220, marginBottom: 0 }}>
              <span>Source (optionnel)</span>
              <input
                placeholder="Ex: build CI, logs API..."
                value={source}
                onChange={(e) => setSource(e.target.value)}
              />
            </label>
            <div style={{ alignSelf: "flex-end" }}>
              <button onClick={diagnose} disabled={!projectId || busy}>
                {busy ? (
                  <Spinner label="Analyse..." />
                ) : (
                  <>
                    <Icon.spark size={15} /> {message.trim() ? "Diagnostiquer" : "Analyser le projet"}
                  </>
                )}
              </button>
            </div>
          </div>
          <label className="field" style={{ marginBottom: 0 }}>
            <span>Message d&apos;erreur ou logs (optionnel)</span>
            <textarea
              placeholder="Laissez vide pour scanner le projet automatiquement, ou collez une erreur."
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              style={{ minHeight: 100 }}
            />
          </label>
        </div>
      </Card>

      {fixResult && (
        <Card
          title={fixResult.proven ? "Correctif prouvé sur copie isolée" : "Proposition de correctif"}
          right={
            <Badge tone={fixResult.proven ? "ok" : "warn"}>
              {fixResult.proven ? "prouvé" : "non prouvé"}
            </Badge>
          }
          style={{ marginBottom: 18 }}
        >
          <div className="stack" style={{ gap: 10 }}>
            {fixResult.error && <div className="small" style={{ color: "var(--orange)" }}>{fixResult.error}</div>}
            {fixResult.explanation && <div className="small">{fixResult.explanation}</div>}
            <div className="row" style={{ gap: 10 }}>
              {fixResult.before && (
                <Badge tone={statusTone(fixResult.before.status)}>
                  Avant : {fixResult.before.summary?.passed ?? 0} pass / {fixResult.before.summary?.failed ?? 0} fail
                </Badge>
              )}
              {fixResult.after && (
                <Badge tone={statusTone(fixResult.after.status)}>
                  Après : {fixResult.after.summary?.passed ?? 0} pass / {fixResult.after.summary?.failed ?? 0} fail
                </Badge>
              )}
              <Badge tone="neutral">Original intact</Badge>
            </div>
            {fixResult.diff && <pre style={{ maxHeight: 280 }}>{fixResult.diff}</pre>}
          </div>
        </Card>
      )}

      <Card
        title="Anomalies"
        right={
          items.length !== groupedItems.length ? (
            <span className="small muted">{groupedItems.length} uniques sur {items.length} détections</span>
          ) : undefined
        }
      >
        {groupedItems.length === 0 ? (
          <Empty
            icon="shield"
            title="Aucune anomalie"
            text="Lancez un test ou un diagnostic ci-dessus."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Gravité</th>
                  <th>Source</th>
                  <th>Problème &amp; solution</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {groupedItems.map((a) => (
                  <tr key={a.id}>
                    <td style={{ whiteSpace: "nowrap" }}>
                      <div className="row" style={{ gap: 6 }}>
                        <Badge tone={statusTone(a.severity)}>{a.severity}</Badge>
                        {a.occurrences > 1 && <Badge tone="neutral">×{a.occurrences}</Badge>}
                      </div>
                    </td>
                    <td className="small" style={{ minWidth: 180 }}>
                      <div style={{ fontWeight: 650, wordBreak: "break-word" }}>{a.test_name}</div>
                      {a.file_path && (
                        <div className="muted" style={{ marginTop: 3, wordBreak: "break-all" }}>
                          {a.file_path}
                          {a.line ? `:${a.line}` : ""}
                        </div>
                      )}
                    </td>
                    <td className="small">
                      <div style={{ fontWeight: 600 }}>{a.message}</div>
                      {a.probable_cause && (
                        <div className="muted" style={{ marginTop: 4 }}>{a.probable_cause}</div>
                      )}
                      {a.suggestion && (
                        <div style={{ color: "var(--mint-bright)", marginTop: 5 }}>→ {a.suggestion}</div>
                      )}
                    </td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      <button
                        className="secondary sm"
                        onClick={() => proposeFix(a.id)}
                        disabled={fixingId === a.id}
                      >
                        {fixingId === a.id ? "Test..." : "Prouver un correctif"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
