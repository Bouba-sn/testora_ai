"use client";
import { useEffect, useState } from "react";
import { api, apiFetch } from "../../lib/api";
import { useApp } from "../../components/AppShell";
import { Icon } from "../../components/Icons";
import { Alert, Badge, Card, Empty, PageHeader, Progress, Spinner, statusTone } from "../../components/UI";

type Req = { id: number; req_id: string; type: string; title: string; description: string; priority: string; ambiguities: string };

export default function RequirementsPage() {
  const { projectId } = useApp();
  const [text, setText] = useState("");
  const [reqs, setReqs] = useState<Req[]>([]);
  const [result, setResult] = useState<any>(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  const load = (id: number) => api<Req[]>(`/projects/${id}/requirements`).then(setReqs);
  useEffect(() => { if (projectId) load(Number(projectId)).catch((e) => setErr(String(e.message || e))); else setReqs([]); }, [projectId]);

  const analyze = async () => {
    if (!projectId) return;
    setLoading(true); setErr(""); setResult(null);
    try {
      const r = await api(`/projects/${projectId}/analyze-spec`, { method: "POST", body: JSON.stringify({ text }) });
      setResult(r);
      await load(Number(projectId));
    } catch (e: any) { setErr(String(e.message || e)); }
    finally { setLoading(false); }
  };

  const functional = reqs.filter((r) => r.type === "functional").length;
  const nonFunctional = reqs.filter((r) => r.type === "non-functional").length;

  return (
    <div>
      <PageHeader
        title="Analyse des exigences"
        subtitle="Collez ou importez votre cahier des charges pour extraire des exigences claires."
      />
      {err && <Alert kind="error">Erreur : {err}</Alert>}
      {result && (
        <Alert kind="success">
          Analyse terminée via <b>{result.source === "gemini" ? "Gemini" : "moteur heuristique local"}</b> • {result.count} exigence(s) créée(s)
          {result.missing_info?.length > 0 && <div style={{ marginTop: 8 }}><b>À clarifier :</b> {result.missing_info.join(" • ")}</div>}
        </Alert>
      )}

      <div className="grid split">
        <Card title="Cahier des charges" right={<Badge tone="info">TXT / MD / PDF / DOCX</Badge>}>
          <div className="stack">
            <label className="field"><span>Collez le texte du document (ou importez un fichier ci-dessous)</span>
              <textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="1. Le système doit permettre à un utilisateur de..." style={{ minHeight: 250 }} />
            </label>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <div className="row">
                <label className="btn-file">
                  <Icon.upload size={14} /> Importer un fichier
                  <input type="file" accept=".txt,.md,.pdf,.docx" hidden onChange={async (e) => {
                    const f = e.target.files?.[0]; if (!f) return;
                    const fd = new FormData(); fd.append("file", f);
                    try {
                      const r = await apiFetch(`/projects/${projectId}/analyze-spec/upload`, { method: "POST", body: fd });
                      const data = await r.json();
                      if (!r.ok) throw new Error(data.detail || String(r.status));
                      setResult(data); await load(Number(projectId));
                    } catch (e: any) { setErr(String(e.message || e)); }
                  }} />
                </label>
              </div>
              <button onClick={analyze} disabled={!projectId || !text.trim() || loading}>
                {loading ? <Spinner label="Analyse..." /> : <><Icon.spark size={15} /> Analyser avec TESTORA</>}
              </button>
            </div>
          </div>
        </Card>

        <div className="stack">
          <div className="grid split-even" style={{ gap: 14 }}>
            <Card style={{ padding: 16 }}><div className="small muted">Fonctionnelles</div><div style={{ fontSize: 26, fontWeight: 800, marginTop: 4, color: "var(--blue-bright)" }}>{functional}</div></Card>
            <Card style={{ padding: 16 }}><div className="small muted">Non fonctionnelles</div><div style={{ fontSize: 26, fontWeight: 800, marginTop: 4, color: "var(--text-soft)" }}>{nonFunctional}</div></Card>
          </div>
          <Card title="Liste structurée des exigences" right={<Badge tone="neutral">IDs uniques</Badge>}>
            {reqs.length === 0 ? (
              <Empty icon="doc" title="Aucune exigence" text="Analysez un cahier des charges pour alimenter la traçabilité." />
            ) : (
              <div className="table-wrap" style={{ maxHeight: 480, overflowY: "auto" }}>
                <table>
                  <thead><tr><th>ID</th><th>Type / Priorité</th><th>Exigence</th></tr></thead>
                  <tbody>
                    {reqs.map((r) => (
                      <tr key={r.id}>
                        <td><b style={{ color: "var(--blue-bright)" }}>{r.req_id}</b></td>
                        <td>
                          <div className="row" style={{ gap: 6 }}>
                            <Badge tone={r.type === "functional" ? "info" : "violet"}>{r.type}</Badge>
                            <Badge tone={statusTone(r.priority)}>{r.priority}</Badge>
                          </div>
                        </td>
                        <td>
                          <div style={{ fontWeight: 600 }}>{r.title}</div>
                          {r.description && r.description.trim() !== r.title.trim() && (
                            <div className="small muted" style={{ marginTop: 3 }}>{r.description}</div>
                          )}
                          {r.ambiguities && <div className="small" style={{ marginTop: 5, color: "var(--orange)" }}>⚠ {r.ambiguities}</div>}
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
