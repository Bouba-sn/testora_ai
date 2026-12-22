"use client";
import { useEffect, useState } from "react";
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

  const load = (id: number) => api<any[]>(`/projects/${id}/anomalies`).then(setItems);
  useEffect(() => {
    if (!projectId) { setItems([]); return; }
    load(Number(projectId)).catch((e) => setErr(String(e.message || e)));
  }, [projectId]);

  const diagnose = async () => {
    if (!projectId) return;
    setBusy(true); setErr(""); setOk(null);
    try {
      const automatic = !message.trim();
      const a = await api<any>(`/projects/${projectId}/diagnose${automatic ? "/automatic" : ""}`, {
        method: "POST",
        body: JSON.stringify(automatic ? { source: source.trim() } : { message: message.trim(), source: source.trim() }),
      });
      setOk(a);
      setMessage(""); setSource("");
      await load(Number(projectId));
    } catch (e: any) { setErr(String(e.message || e)); }
    finally { setBusy(false); }
  };

  return (
    <div>
      <PageHeader
        title="Diagnostics"
        subtitle="Lancez une analyse automatique du code du projet, ou fournissez une erreur et sa source pour un diagnostic ciblé."
        actions={<Badge tone="warn"><Icon.alert size={12} /> {items.length} anomalie(s)</Badge>}
      />
      {err && <Alert kind="error">Erreur : {err}</Alert>}
      {ok && (
        <Alert kind="success">
          {Array.isArray(ok.anomalies) ? (
            <>
              Analyse automatique terminée : <b>{ok.scanned_files_count}</b> fichier(s) Python analysé(s), <b>{ok.anomalies.length}</b> anomalie(s) détectée(s).
              {ok.anomalies.length > 0 && <div style={{ marginTop: 6 }}>{ok.anomalies.map((a: any) => a.probable_cause).join(" • ")}</div>}
            </>
          ) : (
            <>Diagnostic enregistré • technologie détectée : <b>{ok.detected_technology || "multi-technologie"}</b> • <b>{ok.severity}</b> (confiance : {ok.confidence}) — {ok.probable_cause}</>
          )}
        </Alert>
      )}

      <Card title="Diagnostic automatique du projet ou d'une erreur" right={<Badge tone="violet"><Icon.spark size={12} /> auto-détection</Badge>} style={{ marginBottom: 18 }}>
        <div className="stack">
          <div className="row">
            <label className="field grow" style={{ minWidth: 220, marginBottom: 0 }}>
              <span>Source du message (optionnel)</span>
              <input placeholder="Ex: build CI, logs API, test JS..." value={source} onChange={(e) => setSource(e.target.value)} />
            </label>
            <div style={{ alignSelf: "flex-end" }}>
              <button onClick={diagnose} disabled={!projectId || busy}>
                {busy ? <Spinner label="Diagnostic..." /> : <><Icon.spark size={15} /> {message.trim() ? "Diagnostiquer le message" : "Diagnostiquer le projet"}</>}
              </button>
            </div>
          </div>
          <label className="field" style={{ marginBottom: 0 }}>
            <span>Message d'erreur, stack trace ou extrait de logs (optionnel)</span>
            <textarea
              placeholder="Laissez vide pour analyser automatiquement le code Python du projet sélectionné, ou collez une erreur à diagnostiquer."
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              style={{ minHeight: 120 }}
            />
          </label>
          <span className="small muted">Sans message, TESTORA analyse les fichiers Python du chemin source configuré sur le projet.</span>
        </div>
      </Card>

      <Card title="Anomalies enregistrées" right={<Badge tone="neutral">tests + diagnostics libres</Badge>}>
        {items.length === 0 ? (
          <Empty icon="shield" title="Aucune anomalie" text="Exécutez des tests ou diagnostiquez une erreur ci-dessus." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Gravité / Confiance</th><th>Source & emplacement</th><th>Message</th><th>Cause probable</th><th>Suggestion</th></tr></thead>
              <tbody>
                {items.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <div className="row" style={{ gap: 6 }}>
                        <Badge tone={statusTone(a.severity)}>{a.severity}</Badge>
                        <Badge tone={a.confidence === "confirmed" ? "ok" : "warn"}>{a.confidence}</Badge>
                      </div>
                    </td>
                    <td className="small">
                      <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                        <b>{a.test_name}</b>
                        {a.detected_technology && <Badge tone="info">{a.detected_technology}</Badge>}
                      </div>
                      <div className="muted" style={{ marginTop: 4, wordBreak: "break-all" }}>{a.file_path}{a.line ? `:${a.line}` : ""}</div>
                    </td>
                    <td className="small">{a.message}</td>
                    <td className="small">{a.probable_cause}</td>
                    <td className="small" style={{ color: "var(--mint-bright)" }}>{a.suggestion}</td>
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
