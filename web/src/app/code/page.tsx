"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../components/AppShell";
import { Icon } from "../../components/Icons";
import { Alert, Badge, Card, Empty, PageHeader, Spinner, StatCard } from "../../components/UI";

export default function CodePage() {
  const { projectId, selectedProject } = useApp();
  const [result, setResult] = useState<any>(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => { setResult(null); setErr(""); }, [projectId]);

  const analyze = async () => {
    if (!projectId) return;
    setLoading(true); setErr(""); setResult(null);
    try { setResult(await api(`/projects/${projectId}/code/analyze`)); }
    catch (e: any) { setErr(String(e.message || e)); }
    finally { setLoading(false); }
  };

  const s = result?.summary || {};

  return (
    <div>
      <PageHeader
        title="Code Intelligence"
        subtitle="Analyse syntaxique AST Python : structure, composants, risques et zones insuffisamment testées."
        actions={<button onClick={analyze} disabled={!projectId || loading}>{loading ? <Spinner label="Analyse..." /> : <><Icon.code size={15} /> Analyser le projet</>}</button>}
      />
      {!selectedProject?.source_path && <Alert kind="info">Définissez un <code>source_path</code> sur le projet depuis « Mes projets » pour activer l'analyse du code.</Alert>}
      {err && <Alert kind="error">Erreur : {err}</Alert>}

      {result && (
        <div className="stack">
          <div className="grid cards">
            <StatCard label="Fichiers Python" value={s.python_files_count ?? 0} icon="code" />
            <StatCard label="Fonctions" value={s.functions_count ?? 0} icon="layers" tone="violet" />
            <StatCard label="Erreurs de syntaxe" value={s.syntax_errors_count ?? 0} icon="alert" tone="red" />
            <StatCard label="Risques détectés" value={s.risks_count ?? 0} icon="shield" tone="orange" />
            <StatCard label="Non testées (indice)" value={s.potentially_untested_count ?? 0} icon="target" />
          </div>

          <div className="grid split">
            <Card title="Fonctions & composants" right={<Badge tone="info">{result.functions?.length || 0} fonctions · {result.classes?.length || 0} classes</Badge>}>
              {result.functions?.length ? (
                <div className="table-wrap" style={{ maxHeight: 420, overflowY: "auto" }}>
                  <table>
                    <thead><tr><th>Fichier</th><th>Fonction</th><th>Paramètres</th></tr></thead>
                    <tbody>
                      {result.functions.map((f: any, i: number) => (
                        <tr key={i}>
                          <td className="small muted">{f.file}:{f.lineno}</td>
                          <td style={{ fontWeight: 600, color: "var(--blue-bright)" }}>{f.name}</td>
                          <td className="small muted">{(f.args || []).join(", ") || "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <Empty icon="code" title="Aucune fonction détectée" />}
            </Card>

            <Card title="Erreurs certaines & risques" right={<Badge tone="warn">confiance explicite</Badge>}>
              <div className="stack" style={{ gap: 10 }}>
                {(result.syntax_errors || []).map((e: any, i: number) => (
                  <div key={"s" + i} style={{ padding: 12, borderRadius: 12, background: "rgba(241,113,113,.08)", border: "1px solid rgba(241,113,113,.24)" }}>
                    <div className="row" style={{ gap: 8 }}><Badge tone="bad">confirmé</Badge><span className="small muted">{e.file}:{e.line}</span></div>
                    <div style={{ marginTop: 6, fontSize: 13 }}>{e.message}</div>
                  </div>
                ))}
                {(result.risks || []).slice(0, 40).map((r: any, i: number) => (
                  <div key={i} style={{ padding: 12, borderRadius: 12, background: "rgba(255,255,255,.03)", border: "1px solid var(--border)" }}>
                    <div className="row" style={{ gap: 8 }}>
                      <Badge tone={r.confidence === "probable" ? "warn" : "info"}>{r.confidence}</Badge>
                      <span className="small muted">{r.file}{r.line ? `:${r.line}` : ""}</span>
                    </div>
                    <div style={{ marginTop: 6, fontSize: 13 }}>{r.message}</div>
                  </div>
                ))}
                {!result.risks?.length && !result.syntax_errors?.length && <Empty icon="shield" title="Aucun risque heuristique" text="Les heuristiques MVP n'ont rien signalé sur ce projet." />}
              </div>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
