"use client";
import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "../lib/api";
import { useApp } from "../components/AppShell";
import { Icon } from "../components/Icons";
import { Alert, Badge, statusTone } from "../components/UI";

type Summary = {
  counts: {
    requirements: number;
    requirements_covered: number;
    tests: number;
    runs: number;
    anomalies_open: number;
    memory_entries: number;
  };
  last_run?: {
    id: number;
    status: string;
    summary: Record<string, number>;
    created_at: string;
  } | null;
};

type RunItem = { id: number; status: string; summary: Record<string, number>; created_at: string };
type TestItem = { id: number; status: string; type: string };
type AnomalyItem = { id: number; severity: string; status: string };
type MemoryItem = { id: number; is_validated: boolean };
type ReportItem = {
  id: number;
  title: string;
  created_at: string;
  content?: {
    requirements?: { coverage_percent?: number };
    anomalies?: { open?: number };
    tests?: { total?: number };
  };
};

function shortDate(iso?: string) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("fr-FR", { day: "2-digit", month: "short" });
  } catch {
    return "—";
  }
}

function revueLabel(r: ReportItem, total: number, idx: number) {
  const m = String(r.title || "").match(/Revue\s*#\d+/i);
  return m ? m[0] : `Revue #${total - idx}`;
}

export default function Dashboard() {
  const { projectId, selectedProject } = useApp();
  const [summary, setSummary] = useState<Summary | null>(null);
  const [runs, setRuns] = useState<RunItem[]>([]);
  const [tests, setTests] = useState<TestItem[]>([]);
  const [anomalies, setAnomalies] = useState<AnomalyItem[]>([]);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!projectId) {
      setSummary(null);
      setRuns([]);
      setTests([]);
      setAnomalies([]);
      setMemories([]);
      setReports([]);
      setErr("");
      return;
    }
    let cancelled = false;
    setErr("");
    Promise.all([
      api<Summary>(`/projects/${projectId}/summary`),
      api<RunItem[]>(`/projects/${projectId}/runs`).catch(() => []),
      api<TestItem[]>(`/projects/${projectId}/tests`).catch(() => []),
      api<AnomalyItem[]>(`/projects/${projectId}/anomalies`).catch(() => []),
      api<MemoryItem[]>(`/projects/${projectId}/memory`).catch(() => []),
      api<ReportItem[]>(`/projects/${projectId}/reports`).catch(() => []),
    ])
      .then(([sum, runList, testList, anomList, memList, repList]) => {
        if (cancelled) return;
        setSummary(sum);
        setRuns(Array.isArray(runList) ? runList : []);
        setTests(Array.isArray(testList) ? testList : []);
        setAnomalies(Array.isArray(anomList) ? anomList : []);
        setMemories(Array.isArray(memList) ? memList : []);
        setReports(Array.isArray(repList) ? repList : []);
      })
      .catch((e) => {
        if (!cancelled) setErr(String(e.message || e));
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  const c = summary?.counts;
  const reqTotal = c?.requirements ?? 0;
  const reqCovered = c?.requirements_covered ?? 0;
  const coverage = reqTotal ? Math.round((reqCovered / reqTotal) * 100) : 0;

  const testStats = useMemo(() => {
    const passed = tests.filter((t) => t.status === "passed").length;
    const failed = tests.filter((t) => t.status === "failed" || t.status === "error").length;
    const notRun = Math.max(0, tests.length - passed - failed);
    const total = tests.length || c?.tests || 0;
    return { total, passed, failed, notRun };
  }, [tests, c?.tests]);

  const openAnomalies = useMemo(() => anomalies.filter((a) => a.status === "open"), [anomalies]);
  const severity = useMemo(() => {
    const counts = { critical: 0, high: 0, medium: 0, low: 0 };
    for (const a of openAnomalies) {
      const s = (a.severity || "medium").toLowerCase();
      if (s === "critical") counts.critical += 1;
      else if (s === "high") counts.high += 1;
      else if (s === "low" || s === "info") counts.low += 1;
      else counts.medium += 1;
    }
    return counts;
  }, [openAnomalies]);

  const validatedMemories = useMemo(() => memories.filter((m) => m.is_validated).length, [memories]);
  const lastRun = summary?.last_run || runs[0] || null;
  const recentRuns = useMemo(() => [...runs].slice(0, 10).reverse(), [runs]);

  // Dual-layer SVG trend chart geometry
  const trendData = useMemo(() => {
    const W = 520;
    const H = 186;
    const padL = 28;
    const padR = 14;
    const padT = 16;
    const padB = 26;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const items = recentRuns.map((r) => {
      const s = r.summary || {};
      const passed = s.passed ?? 0;
      const failed = (s.failed ?? 0) + (s.errors ?? 0);
      const total = passed + failed + (s.skipped ?? 0);
      return { id: r.id, passed, failed, total, date: shortDate(r.created_at) };
    });
    const maxVal = Math.max(1, ...items.map((d) => Math.max(d.total, d.passed)));
    const step = items.length > 0 ? plotW / items.length : plotW;
    const barW = Math.min(26, Math.max(10, step * 0.44));
    const points = items.map((d, i) => {
      const cx = padL + step * i + step / 2;
      const barH = d.passed > 0 ? Math.max(6, (d.passed / maxVal) * plotH) : 3;
      const lineY = padT + plotH - (d.total / maxVal) * plotH;
      return { ...d, cx, barH, barY: padT + plotH - barH, lineY };
    });
    const linePath = points
      .map((p, i) => {
        if (i === 0) return `M ${p.cx} ${p.lineY}`;
        const prev = points[i - 1];
        const mx = (prev.cx + p.cx) / 2;
        return `C ${mx} ${prev.lineY}, ${mx} ${p.lineY}, ${p.cx} ${p.lineY}`;
      })
      .join(" ");
    return { W, H, padL, padR, padT, padB, plotH, maxVal, barW, points, linePath };
  }, [recentRuns]);

  // Donut ring geometry
  const donutR = 54;
  const donutC = 2 * Math.PI * donutR;
  const donutTotal = Math.max(1, testStats.passed + testStats.failed + testStats.notRun);
  const segPassed = (testStats.passed / donutTotal) * donutC;
  const segFailed = (testStats.failed / donutTotal) * donutC;
  const segIdle = Math.max(0, donutC - segPassed - segFailed);

  // Dot matrix fill count for the mint coverage card (20 cells: 4x5)
  const dotsOn = Math.round((coverage / 100) * 20);
  const recentReports = reports.slice(0, 4);
  const maxSev = Math.max(1, openAnomalies.length);

  return (
    <div className="ax-dash">
      {/* CLEAN OPEN HEADER (Agentix Review Desk style) */}
      <header className="ax-header">
        <div>
          <h1 className="ax-title">{selectedProject ? selectedProject.name : "Tableau de bord"}</h1>
          <p className="ax-subtitle">
            {selectedProject
              ? selectedProject.description?.trim() ||
                "Pilotez vos exigences, vos tests, vos diagnostics et vos revues depuis un seul espace."
              : "Importez un projet et lancez vos tests qualité en toute autonomie."}
          </p>
        </div>
        <div className="ax-header-actions">
          <Link href="/projects" className="ax-btn-ghost">
            <Icon.upload size={14} />
            Importer un projet
          </Link>
          <Link href="/tests" className="ax-btn-mint">
            <Icon.play size={14} />
            Lancer les tests
          </Link>
        </div>
      </header>

      {err && <Alert kind="error">Impossible de charger les données : {err}</Alert>}

      {/* ONBOARDING (no project yet) */}
      {!selectedProject && !err && (
        <section className="ax-onboard">
          <Link href="/projects" className="ax-onboard-card">
            <span className="ax-onboard-num">01</span>
            <div>
              <b>Importer un projet</b>
              <span>Déposez votre archive .zip en quelques secondes.</span>
            </div>
            <span className="ax-onboard-arr">→</span>
          </Link>
          <Link href="/requirements" className="ax-onboard-card">
            <span className="ax-onboard-num">02</span>
            <div>
              <b>Analyser &amp; tester</b>
              <span>Exigences structurées et exécution des scénarios.</span>
            </div>
            <span className="ax-onboard-arr">→</span>
          </Link>
          <Link href="/reports" className="ax-onboard-card">
            <span className="ax-onboard-num">03</span>
            <div>
              <b>Consulter les revues</b>
              <span>Chaque revue ouvre son rapport détaillé complet.</span>
            </div>
            <span className="ax-onboard-arr">→</span>
          </Link>
        </section>
      )}

      {/* 6 CLICKABLE KPI STRIP — White / Mint / Charcoal rhythm */}
      <section className="ax-kpi-strip">
        {/* 1. Exigences identifiées (Paper White Card) */}
        <Link href="/requirements" className="ax-kpi is-paper">
          <div className="ax-kpi-top">
            <span className="ax-kpi-label">Exigences identifiées</span>
            <span className="ax-kpi-go">→</span>
          </div>
          <div className="ax-kpi-mid">
            <div className="ax-kpi-value">{reqTotal}</div>
            <div className="ax-mini-bars" aria-hidden="true">
              {[42, 68, 52, 86, 62, 100].map((h, i) => (
                <i key={i} style={{ height: `${reqTotal > 0 ? h : 28}%` }} />
              ))}
            </div>
          </div>
          <div className="ax-kpi-sub">
            {reqTotal > 0 ? `${Math.max(0, reqTotal - reqCovered)} à couvrir` : "Ouvrir l'analyse"}
          </div>
        </Link>

        {/* 2. Exigences couvertes (Signature Solid Mint Card) */}
        <Link href="/requirements" className="ax-kpi is-mint">
          <div className="ax-kpi-top">
            <span className="ax-kpi-label">Exigences couvertes</span>
            <span className="ax-kpi-go">→</span>
          </div>
          <div className="ax-kpi-mid">
            <div className="ax-kpi-value">
              {reqCovered}
              <small>/{reqTotal}</small>
            </div>
            <div className="ax-dot-matrix" aria-hidden="true">
              {Array.from({ length: 20 }).map((_, i) => (
                <i key={i} className={i < dotsOn ? "on" : ""} />
              ))}
            </div>
          </div>
          <div className="ax-kpi-sub">{coverage}% liées à des tests</div>
        </Link>

        {/* 3. Scénarios générés */}
        <Link href="/tests" className="ax-kpi">
          <div className="ax-kpi-top">
            <span className="ax-kpi-label">Scénarios générés</span>
            <span className="ax-kpi-go">→</span>
          </div>
          <div className="ax-kpi-mid">
            <div className="ax-kpi-value">{testStats.total}</div>
            <svg width="54" height="26" viewBox="0 0 54 26" aria-hidden="true">
              <path
                d="M2 20 C 12 20, 14 10, 24 12 S 38 4, 52 7"
                fill="none"
                stroke="#68ebb0"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </svg>
          </div>
          <div className="ax-kpi-sub">{testStats.passed} réussis · {testStats.notRun} en attente</div>
        </Link>

        {/* 4. Exécutions */}
        <Link href="/tests#executions" className="ax-kpi">
          <div className="ax-kpi-top">
            <span className="ax-kpi-label">Exécutions</span>
            <span className="ax-kpi-go">→</span>
          </div>
          <div className="ax-kpi-mid">
            <div className="ax-kpi-value">{c?.runs ?? runs.length}</div>
            <div className="ax-mini-bars" aria-hidden="true">
              {[35, 58, 45, 76, 92, 68].map((h, i) => (
                <i key={i} style={{ height: `${(c?.runs ?? runs.length) > 0 ? h : 22}%`, opacity: 0.45 + i * 0.09 }} />
              ))}
            </div>
          </div>
          <div className="ax-kpi-sub">
            {lastRun ? `Dernier run #${lastRun.id} • ${shortDate(lastRun.created_at)}` : "Aucun run"}
          </div>
        </Link>

        {/* 5. Anomalies ouvertes */}
        <Link href="/diagnostics" className="ax-kpi">
          <div className="ax-kpi-top">
            <span className="ax-kpi-label">Anomalies ouvertes</span>
            <span className="ax-kpi-go">→</span>
          </div>
          <div className="ax-kpi-mid">
            <div
              className="ax-kpi-value"
              style={{ color: (c?.anomalies_open ?? openAnomalies.length) > 0 ? "var(--orange)" : "var(--mint)" }}
            >
              {c?.anomalies_open ?? openAnomalies.length}
            </div>
            <Badge tone={(c?.anomalies_open ?? openAnomalies.length) > 0 ? "warn" : "ok"}>
              {(c?.anomalies_open ?? openAnomalies.length) > 0 ? "à traiter" : "RAS"}
            </Badge>
          </div>
          <div className="ax-kpi-sub">Voir diagnostics &amp; causes</div>
        </Link>

        {/* 6. Entrées mémoire */}
        <Link href="/memory" className="ax-kpi">
          <div className="ax-kpi-top">
            <span className="ax-kpi-label">Entrées mémoire</span>
            <span className="ax-kpi-go">→</span>
          </div>
          <div className="ax-kpi-mid">
            <div className="ax-kpi-value">{c?.memory_entries ?? memories.length}</div>
            <svg width="50" height="24" viewBox="0 0 50 24" aria-hidden="true">
              <path
                d="M2 18 H12 V12 H22 V15 H32 V7 H48"
                fill="none"
                stroke="#808d86"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>
          <div className="ax-kpi-sub">
            {validatedMemories} solution{validatedMemories > 1 ? "s" : ""} validée{validatedMemories > 1 ? "s" : ""}
          </div>
        </Link>
      </section>

      {/* 3-COLUMN ANALYTICS ROW (Review trend | Review results | Severity breakdown) */}
      <section className="ax-analytics">
        {/* Panel 1: Trend Bars + Spline */}
        <div className="ax-panel">
          <div className="ax-panel-head">
            <div>
              <div className="ax-panel-title">Tendance des exécutions</div>
              <div className="ax-panel-sub">Volume de tests exécutés et réussis par run</div>
            </div>
            <div className="ax-legend-inline">
              <span><i className="ax-dot mint" /> Réussis</span>
              <span><i className="ax-dot white" /> Total</span>
            </div>
          </div>

          {trendData.points.length > 0 ? (
            <div className="ax-trend-box">
              <svg
                viewBox={`0 0 ${trendData.W} ${trendData.H}`}
                className="ax-trend-svg"
                role="img"
                aria-label="Tendance des exécutions récentes"
              >
                <defs>
                  <linearGradient id="axBarGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#43e096" />
                    <stop offset="100%" stopColor="rgba(67, 224, 150, 0.25)" />
                  </linearGradient>
                </defs>
                {/* Dotted gridlines */}
                {[0, 0.5, 1].map((frac) => {
                  const y = trendData.padT + trendData.plotH * (1 - frac);
                  const val = Math.round(trendData.maxVal * frac);
                  return (
                    <g key={frac}>
                      <line
                        x1={trendData.padL}
                        x2={trendData.W - trendData.padR}
                        y1={y}
                        y2={y}
                        stroke="rgba(255,255,255,0.08)"
                        strokeDasharray="3 4"
                      />
                      <text x={trendData.padL - 8} y={y + 4} textAnchor="end" fill="#6f7c75" fontSize="10">
                        {val}
                      </text>
                    </g>
                  );
                })}
                {/* Rounded mint bars for passed */}
                {trendData.points.map((p) => (
                  <g key={p.id}>
                    <title>{`Run #${p.id} (${p.date}) : ${p.passed} réussis / ${p.total} total`}</title>
                    <rect
                      x={p.cx - trendData.barW / 2}
                      y={p.barY}
                      width={trendData.barW}
                      height={p.barH}
                      rx="5"
                      fill="url(#axBarGrad)"
                    />
                    <text x={p.cx} y={trendData.H - 6} textAnchor="middle" fill="#7c8a83" fontSize="10">
                      #{p.id}
                    </text>
                  </g>
                ))}
                {/* Smooth white spline for total */}
                {trendData.points.length > 1 && (
                  <path
                    d={trendData.linePath}
                    fill="none"
                    stroke="#eef2ef"
                    strokeWidth="2"
                    strokeLinecap="round"
                  />
                )}
                {trendData.points.map((p) => (
                  <circle key={`c-${p.id}`} cx={p.cx} cy={p.lineY} r="3.2" fill="#0c0f0e" stroke="#eef2ef" strokeWidth="1.8" />
                ))}
              </svg>
            </div>
          ) : (
            <div className="ax-trend-empty">
              <b style={{ color: "var(--text-soft)", fontSize: 13.5 }}>Aucune exécution enregistrée</b>
              <span className="small muted">Lancez le laboratoire de tests pour tracer votre courbe de tendance.</span>
              <Link href="/tests" className="ax-link" style={{ marginTop: 6 }}>Lancer un run →</Link>
            </div>
          )}
        </div>

        {/* Panel 2: Donut Results */}
        <div className="ax-panel ax-results-panel">
          <div className="ax-panel-head">
            <div>
              <div className="ax-panel-title">Résultats des tests</div>
              <div className="ax-panel-sub">Répartition par statut</div>
            </div>
            <Link href="/tests" className="ax-link">Ouvrir →</Link>
          </div>
          <div className="ax-donut-layout">
            <div className="ax-donut-wrap">
              <svg width="146" height="146" viewBox="0 0 146 146" role="img" aria-label="Résultats des tests">
                <circle cx="73" cy="73" r={donutR} fill="none" stroke="#222925" strokeWidth="14" />
                {testStats.total > 0 && (
                  <>
                    {testStats.passed > 0 && (
                      <circle
                        cx="73"
                        cy="73"
                        r={donutR}
                        fill="none"
                        stroke="#43e096"
                        strokeWidth="14"
                        strokeDasharray={`${Math.max(0, segPassed - 2)} ${donutC}`}
                        strokeDashoffset={0}
                        transform="rotate(-90 73 73)"
                      />
                    )}
                    {testStats.failed > 0 && (
                      <circle
                        cx="73"
                        cy="73"
                        r={donutR}
                        fill="none"
                        stroke="#f17171"
                        strokeWidth="14"
                        strokeDasharray={`${Math.max(0, segFailed - 2)} ${donutC}`}
                        strokeDashoffset={-segPassed}
                        transform="rotate(-90 73 73)"
                      />
                    )}
                    {testStats.notRun > 0 && (
                      <circle
                        cx="73"
                        cy="73"
                        r={donutR}
                        fill="none"
                        stroke="#3c4641"
                        strokeWidth="14"
                        strokeDasharray={`${Math.max(0, segIdle - 2)} ${donutC}`}
                        strokeDashoffset={-(segPassed + segFailed)}
                        transform="rotate(-90 73 73)"
                      />
                    )}
                  </>
                )}
              </svg>
              <div className="ax-donut-center">
                <b>{testStats.total}</b>
                <span>Scénarios</span>
              </div>
            </div>
            <div className="ax-donut-legend">
              <div className="ax-dl-row">
                <span><i className="ax-dot mint" /> Réussis</span>
                <b>{testStats.passed}</b>
              </div>
              <div className="ax-dl-row">
                <span><i className="ax-dot bad" /> Échoués</span>
                <b>{testStats.failed}</b>
              </div>
              <div className="ax-dl-row">
                <span><i className="ax-dot slate" /> En attente</span>
                <b>{testStats.notRun}</b>
              </div>
            </div>
          </div>
        </div>

        {/* Panel 3: Horizontal Bars (Coverage & Severity) */}
        <div className="ax-panel">
          <div className="ax-panel-head">
            <div>
              <div className="ax-panel-title">Anomalies &amp; couverture</div>
              <div className="ax-panel-sub">Priorités qualité du projet</div>
            </div>
            <Link href="/diagnostics" className="ax-link">Voir →</Link>
          </div>
          <div className="ax-hbars">
            <div className="ax-hbar-row">
              <div className="ax-hbar-top">
                <span>Couverture des exigences</span>
                <b>{coverage}%</b>
              </div>
              <div className="ax-hbar-track">
                <span className="ax-hbar-fill mint" style={{ width: `${coverage}%` }} />
              </div>
            </div>
            {[
              { label: "Critiques", count: severity.critical, cls: "bad" },
              { label: "Élevées", count: severity.high, cls: "warn" },
              { label: "Moyennes", count: severity.medium, cls: "warn" },
              { label: "Faibles", count: severity.low, cls: "soft" },
            ].map((row) => (
              <div key={row.label} className="ax-hbar-row">
                <div className="ax-hbar-top">
                  <span>{row.label}</span>
                  <b>{row.count}</b>
                </div>
                <div className="ax-hbar-track">
                  <span
                    className={`ax-hbar-fill ${row.cls}`}
                    style={{ width: `${openAnomalies.length > 0 && row.count > 0 ? Math.max(8, (row.count / maxSev) * 100) : 0}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* BOTTOM WORKSPACE ROW: Dernières revues (queue style) + Accès rapide */}
      <section className="ax-workspace">
        <div className="ax-panel">
          <div className="ax-panel-head">
            <div>
              <div className="ax-panel-title">Dernières revues</div>
              <div className="ax-panel-sub">Cliquez sur une revue pour ouvrir son rapport détaillé</div>
            </div>
            <Link href="/reports" className="ax-link">Historique complet →</Link>
          </div>

          {recentReports.length > 0 ? (
            <div className="ax-queue-list">
              {recentReports.map((r, i) => (
                <Link
                  key={r.id}
                  href={`/reports/${r.id}`}
                  className={`ax-queue-item${i === 0 ? " featured" : ""}`}
                >
                  <div className="ax-qi-left">
                    <span className="ax-qi-icon"><Icon.doc size={16} /></span>
                    <div>
                      <div className="ax-qi-title">{revueLabel(r, reports.length, i)}</div>
                      <div className="ax-qi-meta">{shortDate(r.created_at)} • {r.content?.tests?.total ?? 0} test(s)</div>
                    </div>
                  </div>
                  <div className="ax-qi-right">
                    <span className="ax-qi-cov">{r.content?.requirements?.coverage_percent ?? 0}% couv.</span>
                    {i > 0 && (
                      <Badge tone={statusTone((r.content?.anomalies?.open ?? 0) > 0 ? "medium" : "passed")}>
                        {r.content?.anomalies?.open ?? 0} anom.
                      </Badge>
                    )}
                    <span className="ax-qi-arr">→</span>
                  </div>
                </Link>
              ))}
            </div>
          ) : (
            <div className="ax-trend-empty" style={{ minHeight: 150 }}>
              <b style={{ color: "var(--text-soft)", fontSize: 13.5 }}>Aucune revue enregistrée</b>
              <span className="small muted">Générez votre première revue depuis la page Rapports.</span>
              <Link href="/reports" className="ax-link" style={{ marginTop: 6 }}>Créer une revue →</Link>
            </div>
          )}
        </div>

        <div className="ax-panel">
          <div className="ax-panel-head">
            <div>
              <div className="ax-panel-title">Accès rapide</div>
              <div className="ax-panel-sub">Toutes les actions clés de votre projet actif</div>
            </div>
          </div>
          <div className="ax-quick-grid">
            <Link href="/requirements" className="ax-quick-tile">
              <div className="ax-qt-top"><Icon.doc size={18} /><span>→</span></div>
              <div>
                <b>Exigences</b>
                <small>Analyser le cahier des charges et suivre la couverture</small>
              </div>
            </Link>
            <Link href="/tests" className="ax-quick-tile">
              <div className="ax-qt-top"><Icon.flask size={18} /><span>→</span></div>
              <div>
                <b>Laboratoire de tests</b>
                <small>Générer, exécuter et suivre vos scénarios</small>
              </div>
            </Link>
            <Link href="/diagnostics" className="ax-quick-tile">
              <div className="ax-qt-top"><Icon.alert size={18} /><span>→</span></div>
              <div>
                <b>Diagnostics</b>
                <small>Analyser une stack trace ou un extrait de logs</small>
              </div>
            </Link>
            <Link href="/assistant" className="ax-quick-tile">
              <div className="ax-qt-top"><Icon.chat size={18} /><span>→</span></div>
              <div>
                <b>Assistant TESTORA</b>
                <small>Discuter et agir sur le projet sélectionné</small>
              </div>
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
