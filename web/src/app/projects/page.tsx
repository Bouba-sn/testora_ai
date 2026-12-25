"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { api, apiFetch } from "../../lib/api";
import { useApp } from "../../components/AppShell";
import { Icon } from "../../components/Icons";
import { Alert, Badge, Card, Empty, PageHeader } from "../../components/UI";

export default function ProjectsPage() {
  const { projects, reloadProjects, projectId, setProjectId } = useApp();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [sourcePath, setSourcePath] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editingName, setEditingName] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const renameProject = async (id: number) => {
    const trimmed = editingName.trim();
    if (!trimmed) return;
    setErr(""); setMsg(""); setBusy(true);
    try {
      await api(`/projects/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: trimmed }),
      });
      setEditingId(null);
      setEditingName("");
      setMsg(`Projet renommé en « ${trimmed} ».`);
      await reloadProjects();
    } catch (e: any) { setErr(String(e.message || e)); }
    finally { setBusy(false); }
  };

  const removeProject = async (id: number, label: string) => {
    if (typeof window !== "undefined" && !window.confirm(`Supprimer définitivement le projet « ${label} » ?`)) return;
    setErr(""); setMsg(""); setBusy(true);
    try {
      await api(`/projects/${id}`, { method: "DELETE" });
      if (projectId === id) setProjectId("");
      setMsg(`Projet « ${label} » supprimé.`);
      await reloadProjects();
    } catch (e: any) { setErr(String(e.message || e)); }
    finally { setBusy(false); }
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files?.[0];
    if (!dropped) return;
    if (!dropped.name.toLowerCase().endsWith(".zip")) {
      setErr("Veuillez déposer une archive .zip");
      return;
    }
    setErr("");
    setFile(dropped);
  };

  const upload = async () => {
    if (!file) { setErr("Choisissez une archive .zip"); return; }
    setErr(""); setMsg(""); setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("name", name);
      fd.append("description", description);
      const res = await apiFetch("/projects/upload", { method: "POST", body: fd });
      if (!res.ok) throw new Error((await res.text()) || `HTTP ${res.status}`);
      const p: { id: number; name: string } = await res.json();
      setMsg(`Projet « ${p.name} » importé. Vous pouvez maintenant lancer ses tests.`);
      setName(""); setDescription(""); setFile(null);
      if (fileRef.current) fileRef.current.value = "";
      await reloadProjects();
      setProjectId(p.id);
    } catch (e: any) { setErr(String(e.message || e)); }
    finally { setBusy(false); }
  };

  const create = async () => {
    setErr(""); setMsg(""); setBusy(true);
    try {
      const p = await api<{ id: number; name: string }>("/projects", {
        method: "POST",
        body: JSON.stringify({ name, description, source_path: sourcePath }),
      });
      setMsg(`Projet « ${p.name} » créé.`);
      setName(""); setDescription(""); setSourcePath("");
      await reloadProjects();
      setProjectId(p.id);
    } catch (e: any) { setErr(String(e.message || e)); }
    finally { setBusy(false); }
  };

  return (
    <div>
      <PageHeader
        title="Mes projets"
        subtitle="Importez un projet ou sélectionnez-en un pour lancer ses tests en autonomie."
        actions={<Badge tone="info"><Icon.layers size={12} /> {projects.length} projet(s)</Badge>}
      />
      {msg && <Alert kind="success">{msg} <Link href="/tests" style={{ color: "#a7f3d0", textDecoration: "underline", fontWeight: 700 }}>Ouvrir le laboratoire →</Link></Alert>}
      {err && <Alert kind="error">Erreur : {err}</Alert>}

      <div className="grid split">
        <Card title="Importer un projet">
          <div className="stack">
            <input
              ref={fileRef}
              type="file"
              accept=".zip,application/zip"
              style={{ display: "none" }}
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
            <div
              className={`upload-zone${dragging ? " drag-over" : ""}`}
              onClick={() => fileRef.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") fileRef.current?.click(); }}
            >
              <Icon.upload size={26} />
              <b>{file ? file.name : "Glissez-déposez ou choisissez une archive .zip"}</b>
              <span>{file ? `${(file.size / 1024 / 1024).toFixed(2)} Mo` : "Votre code source compressé (max 25 Mo)"}</span>
            </div>
            <label className="field" style={{ marginBottom: 0 }}><span>Nom du projet (optionnel)</span>
              <input placeholder="Ex: Module d'inscription" value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label className="field" style={{ marginBottom: 0 }}><span>Description</span>
              <textarea placeholder="Contexte, objectifs qualité..." value={description} onChange={(e) => setDescription(e.target.value)} style={{ minHeight: 84 }} />
            </label>
            <div className="row" style={{ justifyContent: "space-between" }}>
              <span className="small muted">Votre code est extrait dans l'espace dédié TESTORA, sans modification de l'original.</span>
              <button onClick={upload} disabled={!file || busy}><Icon.upload size={15} /> {busy ? "Import..." : "Importer et sélectionner"}</button>
            </div>
            <details className="local-path">
              <summary>Ou lier un dossier local</summary>
              <div className="stack" style={{ marginTop: 10 }}>
                <label className="field" style={{ marginBottom: 0 }}><span>Chemin du code source</span>
                  <input placeholder="C:\...\mon-projet" value={sourcePath} onChange={(e) => setSourcePath(e.target.value)} />
                </label>
                <button className="secondary" onClick={create} disabled={!name.trim() || busy}>Créer le projet lié</button>
              </div>
            </details>
          </div>
        </Card>

        <Card title="Projets existants" right={<Badge tone="neutral">accessibles</Badge>}>
          {projects.length === 0 ? (
            <Empty icon="folder" title="Aucun projet" text="Importez votre premier projet pour démarrer." />
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Projet</th><th>Créé le</th><th></th></tr></thead>
                <tbody>
                  {projects.map((p) => (
                    <tr key={p.id} style={p.id === projectId ? { background: "rgba(67,224,150,.07)" } : undefined}>
                      <td>
                        {editingId === p.id ? (
                          <div className="row" style={{ gap: 6 }}>
                            <input
                              value={editingName}
                              onChange={(e) => setEditingName(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") renameProject(p.id);
                                if (e.key === "Escape") setEditingId(null);
                              }}
                              style={{ padding: "6px 10px", fontSize: 13 }}
                            />
                            <button className="sm" onClick={() => renameProject(p.id)} disabled={busy || !editingName.trim()}>OK</button>
                            <button className="secondary sm" onClick={() => setEditingId(null)}>Annuler</button>
                          </div>
                        ) : (
                          <>
                            <div style={{ fontWeight: 650 }}>{p.name}</div>
                            {p.description && <div className="small muted" style={{ marginTop: 3 }}>{p.description}</div>}
                          </>
                        )}
                      </td>
                      <td className="small muted">{new Date(p.created_at).toLocaleDateString("fr-FR")}</td>
                      <td style={{ textAlign: "right" }}>
                        <div className="row" style={{ justifyContent: "flex-end", gap: 6 }}>
                          {p.id === projectId
                            ? <Badge tone="ok"><Icon.check size={12} /> actif</Badge>
                            : <button className="secondary sm" onClick={() => setProjectId(p.id)}>Sélectionner</button>}
                          <button
                            className="secondary sm"
                            onClick={() => { setEditingId(p.id); setEditingName(p.name); }}
                            disabled={busy}
                          >
                            Renommer
                          </button>
                          <button
                            className="danger sm"
                            onClick={() => removeProject(p.id, p.name)}
                            disabled={busy}
                          >
                            Supprimer
                          </button>
                        </div>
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
  );
}
