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
  failures?: { provider: string; error: string }[];
};

export default function SettingsPage() {
  const [llm, setLlm] = useState<LlmHealth | null>(null);
  const [probing, setProbing] = useState(false);

  useEffect(() => {
    api<{ llm?: LlmHealth }>("/health")
      .then((h) => setLlm(h.llm || null))
      .catch(() => setLlm(null));
  }, []);

  const probe = async () => {
    setProbing(true);
    try {
      const h = await api<{ llm?: LlmHealth }>("/health?probe=true");
      setLlm(h.llm || null);
    } catch {
      setLlm(null);
    } finally {
      setProbing(false);
    }
  };

  const isLocalFallback = llm?.active_provider === "local-heuristic";
  const modelLabel = llm?.active_provider
    ? isLocalFallback
      ? "Mode local (secours)"
      : formatModel(llm.active_provider)
    : `${formatModel(llm?.configured_provider || llm?.provider)} (non vérifié)`;
  const providerMessage = llm?.provider_status === "not_checked"
    ? "Disponibilité non vérifiée : cliquez sur « Tester la disponibilité » pour vérifier le modèle réel."
    : llm?.provider_status === "degraded"
      ? "Mode local actif : fournisseur distant indisponible."
      : llm?.provider_status === "available"
        ? "Fournisseur vérifié avec succès."
        : llm?.provider_status === "local"
          ? "Mode local : aucun fournisseur externe configuré."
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
            <div className="small muted">
              Pour ajouter Groq/OpenRouter comme repli, configurez TESTORA_LLM_BASE_URL, TESTORA_LLM_API_KEY
              et TESTORA_LLM_MODEL dans backend/.env en conservant GEMINI_API_KEY. Pour l’utiliser seul,
              laissez la clé Gemini vide, puis redémarrez le backend.
              Les modèles gratuits et leurs quotas dépendent du fournisseur.
            </div>
            <div className="small muted">
              Si Gemini et un fournisseur compatible sont configurés, TESTORA essaie Gemini, puis le fournisseur
              compatible, puis Ollama avant le moteur local en cas d’indisponibilité ou de limite.
            </div>
            {llm?.failures && llm.failures.length > 0 && (
              <div className="alert error" style={{ marginBottom: 0 }}>
                {llm.failures.map((f, i) => (
                  <div key={i} className="small"><b>{f.provider}</b> : {f.error}</div>
                ))}
              </div>
            )}
            <div>
              <button className="secondary sm" onClick={probe} disabled={probing}>
                {probing ? "Vérification..." : "Tester la disponibilité"}
              </button>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
