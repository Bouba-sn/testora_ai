"use client";
import { useEffect, useState } from "react";
import { API_BASE, api } from "../../lib/api";
import { Card, PageHeader } from "../../components/UI";

function formatModel(provider?: string) {
  if (!provider || provider === "local-heuristic") return "Moteur local (intégré)";
  const [kind, ...rest] = provider.split(":");
  const model = rest.join(":");
  if (kind === "gemini" && model) return `Gemini — ${model}`;
  if (kind === "openai-compatible" && model) return model;
  return provider;
}

export default function SettingsPage() {
  const [llm, setLlm] = useState<{ provider?: string; enabled?: boolean } | null>(null);

  useEffect(() => {
    api<{ llm?: { provider?: string; enabled?: boolean } }>("/health")
      .then((h) => setLlm(h.llm || null))
      .catch(() => setLlm(null));
  }, []);

  const modelLabel = formatModel(llm?.provider);

  return (
    <div>
      <PageHeader
        title="Paramètres"
        subtitle="Configuration de la connexion au moteur central et du modèle IA utilisé."
      />
      <div className="grid split-even">
        <Card title="Connexion au moteur central">
          <div className="stack">
            <label className="field" style={{ marginBottom: 0 }}>
              <span>Adresse du moteur central</span>
              <input value={API_BASE} readOnly />
            </label>
            <div className="small muted">
              Toutes vos requêtes projets, tests et rapports passent par ce moteur.
            </div>
          </div>
        </Card>

        <Card title="Modèle utilisé">
          <div className="stack">
            <label className="field" style={{ marginBottom: 0 }}>
              <span>Modèle actif</span>
              <input value={modelLabel} readOnly />
            </label>
            <div className="small muted">
              Utilisé pour l&apos;analyse des exigences, le diagnostic d&apos;erreurs et l&apos;assistant du projet actif.
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
