"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { api } from "../../lib/api";
import { useApp } from "../../components/AppShell";
import { Icon } from "../../components/Icons";
import { Alert, Badge, PageHeader, Spinner } from "../../components/UI";

type AgentStep = { step: number; thought?: string; tool: string; observation?: string };
type Msg = { role: "user" | "agent"; text: string; trace?: AgentStep[]; llmStatus?: string };

const suggestions = [
  "Exécute un cycle complet sur ce projet.",
  "Analyse ce projet et identifie les risques.",
  "Génère et exécute les tests de ce projet.",
  "Pourquoi ce test a-t-il échoué ?",
  "Consulte les erreurs déjà rencontrées sur ce projet.",
  "Prépare la revue qualité de ce projet.",
];

export default function AssistantPage() {
  const { projectId, selectedProject } = useApp();
  const [input, setInput] = useState("");
  const [historyByProject, setHistoryByProject] = useState<Record<string, Msg[]>>({});
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const boxRef = useRef<HTMLDivElement>(null);

  const key = projectId ? String(projectId) : "";
  const messages = key ? historyByProject[key] || [] : [];

  useEffect(() => {
    setErr("");
    setInput("");
  }, [projectId]);

  useEffect(() => {
    boxRef.current?.scrollTo({ top: boxRef.current.scrollHeight, behavior: "smooth" });
  }, [messages.length, loading, projectId]);

  const send = async (text?: string) => {
    const m = (text ?? input).trim();
    if (!m || loading || !projectId || !selectedProject) return;
    const targetProjectId = Number(projectId);
    const targetKey = String(targetProjectId);
    const targetProjectName = selectedProject.name;
    setErr("");
    setHistoryByProject((prev) => ({
      ...prev,
      [targetKey]: [...(prev[targetKey] || []), { role: "user", text: m }],
    }));
    setInput("");
    setLoading(true);
    try {
      const r: any = await api("/chat", {
        method: "POST",
        body: JSON.stringify({
          project_id: targetProjectId,
          message: m,
          context: { project_name: targetProjectName },
          auto_execute: true,
        }),
      });
      setHistoryByProject((prev) => ({
        ...prev,
        [targetKey]: [
          ...(prev[targetKey] || []),
          {
            role: "agent",
            text: r.answer,
            trace: Array.isArray(r.agent_trace) ? r.agent_trace : [],
            llmStatus: r.llm?.provider_status,
          },
        ],
      }));
    } catch (e: any) {
      setErr(String(e.message || e));
      setHistoryByProject((prev) => ({
        ...prev,
        [targetKey]: [
          ...(prev[targetKey] || []),
          { role: "agent", text: `Erreur de communication : ${e.message || e}` },
        ],
      }));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Assistant TESTORA"
        subtitle="Toutes les réponses et actions sont strictement limitées au projet sélectionné."
        actions={
          selectedProject ? (
            <Badge tone="ok">
              <Icon.folder size={12} /> {selectedProject.name}
            </Badge>
          ) : (
            <Badge tone="neutral">Aucun projet sélectionné</Badge>
          )
        }
      />

      {err && <Alert kind="error">{err}</Alert>}
      {!selectedProject && (
        <Alert kind="info">
          <Link href="/projects" style={{ color: "var(--mint)", textDecoration: "underline" }}>
            Sélectionnez ou importez un projet
          </Link>{" "}
          pour démarrer avec l&apos;assistant.
        </Alert>
      )}

      <div className="chat-shell">
        <div className="chat-main-card">
          <div className="chat-box" ref={boxRef}>
            {messages.length === 0 ? (
              <div className="chat-welcome">
                <div className="chat-orb-wrap" aria-hidden="true">
                  <div className="chat-orb-glow" />
                  <div className="chat-orb" />
                </div>
                <h2>
                  {selectedProject
                    ? `Discuter sur « ${selectedProject.name} »`
                    : "Sélectionnez un projet"}
                </h2>
                <p>
                  {selectedProject
                    ? "Tout ce que j'analyse, génère ou exécute concerne exclusivement ce projet."
                    : "Choisissez un projet dans la barre latérale ou importez une archive .zip."}
                </p>
              </div>
            ) : (
              messages.map((m, i) => (
                <div key={i} className={`msg ${m.role}`}>
                  <div className="msg-meta">
                    {m.role === "user" ? "Vous" : m.llmStatus === "degraded" ? "TESTORA · mode local" : "TESTORA"}
                  </div>
                  <div style={{ whiteSpace: "pre-wrap" }}>{m.text}</div>
                  {m.trace && m.trace.length > 0 && (
                    <details className="json-details" style={{ marginTop: 10 }}>
                      <summary>Journal de l&apos;agent ({m.trace.length} étape{m.trace.length > 1 ? "s" : ""})</summary>
                      <div className="stack" style={{ gap: 6, marginTop: 8 }}>
                        {m.trace.map((st, idx) => (
                          <div key={idx} className="small" style={{ padding: "7px 10px", borderRadius: 8, background: "rgba(0,0,0,0.28)", border: "1px solid var(--border)" }}>
                            <b>{st.step}. {st.tool}</b>
                            {st.thought && <div className="muted">{st.thought}</div>}
                            {st.observation && <div style={{ color: "var(--mint-bright)", marginTop: 2 }}>{st.observation}</div>}
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
              ))
            )}
            {loading && (
              <div className="msg agent">
                <div className="msg-meta">TESTORA</div>
                <Spinner label="Analyse en cours..." />
              </div>
            )}
          </div>

          <div className="chat-composer">
            <input
              className="grow"
              placeholder={
                selectedProject
                  ? `Posez une question sur ${selectedProject.name}...`
                  : "Sélectionnez d'abord un projet..."
              }
              value={input}
              disabled={!selectedProject}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") send();
              }}
            />
            <button onClick={() => send()} disabled={loading || !selectedProject || !input.trim()}>
              <Icon.chat size={15} /> Envoyer
            </button>
          </div>
        </div>

        <aside className="chat-side">
          <div className="chat-try-card">
            <div className="chat-try-title">
              <Icon.spark size={15} /> Essayez de demander
            </div>
            <div className="chat-try-list">
              {suggestions.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  disabled={loading || !selectedProject}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          <div className="chat-mint-card">
            <div className="chat-mint-head">
              <Icon.folder size={15} /> Périmètre actif
            </div>
            <div className="chat-mint-body">
              <div className="chat-mint-ring">{messages.length}</div>
              <div className="chat-mint-meta">
                <b>{selectedProject ? selectedProject.name : "Aucun projet"}</b>
                <span>
                  {selectedProject
                    ? "Échange isolé sur ce projet uniquement."
                    : "Sélectionnez un projet pour activer le contexte."}
                </span>
              </div>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
