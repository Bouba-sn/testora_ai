"use client";
import { useEffect, useState } from "react";
import { API_BASE, api } from "../../lib/api";
import { Card, PageHeader } from "../../components/UI";

function formatModel(provider?: string) {
  if (!provider || provider === "local-heuristic") return "Moteur local (intégré)";
  const [kind, ...rest] = provider.split(":");
  const model = rest.join(":");
  if (kind === "gemini" && model) return `Gemini — ${model}`;
  if (kind === "ollama" && model) return `Ollama — ${model}`;
  if (kind === "openai-compatible" && model) return model;
  return provider;
}

type LlmHealth = {
  provider?: string;
  configured_provider?: string;
  active_provider?: string | null;
  provider_status?: string;
  enabled?: boolean;
  fallback_enabled?: boolean;
  gemini_key_status?: string;
  ollama?: { enabled?: boolean; model?: string; status?: string };
};

export default function SettingsPage() {
  const [llm, setLlm] = useState<LlmHealth | null>(null);

  useEffect(() => {
    api<{ llm?: LlmHealth }>("/health")
      .then((h) => setLlm(h.llm || null))
      .catch(() => setLlm(null));
  }, []);

  const modelLabel = llm?.active_provider
    ? formatModel(llm.active_provider)
    : `${formatModel(llm?.configured_provider || llm?.provider)} (non vérifié)`;
  const providerMessage = llm?.provider_status === "not_checked"
    ? "Disponibilité non vérifiée : la santé ne lance pas de requête facturable. Le fournisseur actif sera indiqué après une demande."
    : llm?.provider_status === "degraded"
      ? "Fournisseur distant indisponible ; TESTORA a utilisé le moteur heuristique local."
      : llm?.provider_status === "available"
        ? "Fournisseur utilisé avec succès lors de la dernière requête."
        : llm?.provider_status === "local"
          ? "Aucun fournisseur externe n'a été utilisé; réponse heuristique locale."
        : "État du fournisseur indisponible.";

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
              {providerMessage}
              {llm?.fallback_enabled && ` Repli Ollama activé (${llm.ollama?.model || "modèle configuré"}).`}
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
