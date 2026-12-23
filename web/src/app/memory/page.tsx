"use client";
import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useApp } from "../../components/AppShell";
import { Icon } from "../../components/Icons";
import { Alert, Badge, Card, Empty, PageHeader, statusTone } from "../../components/UI";

export default function MemoryPage() {
  const { projectId } = useApp();
  const [items, setItems] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const [err, setErr] = useState("");

  const load = (query = "") => {
    if (!projectId) { setItems([]); return; }
    api<any[]>(`/projects/${projectId}/memory${query ? `?q=${encodeURIComponent(query)}` : ""}`)
      .then(setItems).catch((e) => setErr(String(e.message || e)));
  };
  useEffect(() => { setQ(""); load(); }, [projectId]);

  return (
    <div>
      <PageHeader
        title="Mémoire IA"
        subtitle="Base de connaissances technique : erreurs récurrentes, causes et solutions proposées, validées uniquement après vérification."
        actions={<Badge tone="ok"><Icon.brain size={12} /> {items.length} entrée(s)</Badge>}
      />
      {err && <Alert kind="error">Erreur : {err}</Alert>}
      <div className="row" style={{ marginBottom: 16 }}>
        <input placeholder="Rechercher dans l'historique technique..." value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 420 }} />
        <button className="secondary" onClick={() => load(q)}>Rechercher</button>
      </div>
      <Card>
        {items.length === 0 ? (
          <Empty icon="brain" title="Mémoire vide" text="Les échecs de tests analysés alimentent automatiquement cette base." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Erreur</th><th>Occurrences</th><th>Contexte & solutions</th><th>Statut</th></tr></thead>
              <tbody>
                {items.map((m) => (
                  <tr key={m.id}>
                    <td style={{ minWidth: 220 }}>
                      <div className="row" style={{ gap: 6 }}><Badge tone="info">{m.error_type || "erreur"}</Badge><Badge tone="neutral">{m.language}</Badge></div>
                      <div style={{ fontWeight: 600, marginTop: 8 }}>{m.description}</div>
                      {m.file_path && <div className="small muted" style={{ marginTop: 4, wordBreak: "break-all" }}>{m.file_path}</div>}
                    </td>
                    <td><div style={{ fontSize: 22, fontWeight: 800, color: "var(--blue-bright)" }}>{m.occurrences}</div><div className="small muted">détection(s)</div></td>
                    <td className="small" style={{ minWidth: 280 }}>
                      {m.cause && <div><b>Cause :</b> {m.cause}</div>}
                      {m.proposed_solution && <div style={{ marginTop: 6 }}><b>Proposée :</b> {m.proposed_solution}</div>}
                      {m.validated_solution && <div style={{ marginTop: 6, color: "#6ee7b7" }}><b>Validée :</b> {m.validated_solution}</div>}
                    </td>
                    <td>
                      {m.is_validated ? <Badge tone="ok"><Icon.check size={12} /> validée</Badge> : <Badge tone="warn">non vérifiée</Badge>}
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
