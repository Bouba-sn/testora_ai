"use client";
import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon, IconName } from "./Icons";
import { API_BASE } from "../lib/api";

type Project = { id: number; name: string; description: string; source_path: string; created_at: string };
type Ctx = {
  projects: Project[];
  reloadProjects: () => Promise<void>;
  projectId: number | "";
  setProjectId: (id: number | "") => void;
  selectedProject: Project | undefined;
  online: boolean;
};
const AppCtx = createContext<Ctx>({
  projects: [], reloadProjects: async () => {}, projectId: "", setProjectId: () => {}, selectedProject: undefined, online: false,
});
export const useApp = () => useContext(AppCtx);

const navGroups: { label: string; items: { href: string; label: string; icon: IconName }[] }[] = [
  {
    label: "Pilotage",
    items: [
      { href: "/", label: "Tableau de bord", icon: "dashboard" },
      { href: "/projects", label: "Mes projets", icon: "folder" },
    ],
  },
  {
    label: "Moteur TESTORA",
    items: [
      { href: "/requirements", label: "Analyse des exigences", icon: "doc" },
      { href: "/code", label: "Code Intelligence", icon: "code" },
      { href: "/tests", label: "Laboratoire de tests", icon: "flask" },
      { href: "/diagnostics", label: "Diagnostics", icon: "alert" },
      { href: "/memory", label: "Mémoire IA", icon: "brain" },
      { href: "/reports", label: "Rapports", icon: "chart" },
    ],
  },
  {
    label: "Assistant",
    items: [
      { href: "/assistant", label: "Assistant TESTORA", icon: "chat" },
      { href: "/settings", label: "Paramètres", icon: "settings" },
    ],
  },
];

const pageTitles: Record<string, string> = {
  "/": "Tableau de bord",
  "/projects": "Mes projets",
  "/requirements": "Analyse des exigences",
  "/code": "Code Intelligence",
  "/tests": "Laboratoire de tests",
  "/diagnostics": "Diagnostics",
  "/memory": "Mémoire IA",
  "/reports": "Rapports",
  "/assistant": "Assistant TESTORA",
  "/settings": "Paramètres",
};

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectIdState] = useState<number | "">("");
  const [online, setOnline] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  const reloadProjects = useCallback(async () => {
    try {
      const r = await fetch(`${API_BASE}/projects`, { cache: "no-store" });
      if (!r.ok) throw new Error();
      const data: Project[] = await r.json();
      setProjects(data);
      setOnline(true);
      setProjectIdState((cur) => {
        if (cur && data.some((p) => p.id === cur)) return cur;
        const saved = typeof window !== "undefined" ? Number(window.localStorage.getItem("testora.projectId")) : 0;
        if (saved && data.some((p) => p.id === saved)) return saved;
        return data[0]?.id ?? "";
      });
    } catch {
      setOnline(false);
    }
  }, []);

  useEffect(() => { reloadProjects(); }, [reloadProjects]);
  useEffect(() => {
    const id = window.localStorage.getItem("testora.projectId");
    if (id && Number(id)) setProjectIdState(Number(id));
  }, []);
  const setProjectId = (id: number | "") => {
    setProjectIdState(id);
    if (typeof window !== "undefined") {
      if (id) window.localStorage.setItem("testora.projectId", String(id));
      else window.localStorage.removeItem("testora.projectId");
    }
  };
  const selectedProject = projects.find((p) => p.id === projectId);

  return (
    <AppCtx.Provider value={{ projects, reloadProjects, projectId, setProjectId, selectedProject, online }}>
      <div className="shell">
        <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
          <div className="brand-wrap">
            <div className="brand-mark"><Icon.logo size={22} /></div>
            <div>
              <div className="brand-title">TEST<span>ORA</span></div>
              <div className="brand-sub">Quality Assurance Agent</div>
            </div>
          </div>

          <div className="sidebar-section">
            <div className="sidebar-label">Projet actif</div>
            <select
              aria-label="Projet actif"
              value={projectId}
              onChange={(e) => setProjectId(e.target.value ? Number(e.target.value) : "")}
              style={{ fontSize: 12.5, padding: "9px 11px" }}
            >
              <option value="">Aucun projet</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>

          {navGroups.map((g) => (
            <div className="sidebar-section" key={g.label}>
              <div className="sidebar-label">{g.label}</div>
              <nav className="nav">
                {g.items.map((it) => {
                  const I = Icon[it.icon];
                  return (
                    <Link key={it.href} href={it.href} className={pathname === it.href ? "active" : ""} onClick={() => setMenuOpen(false)}>
                      <I size={17} /> {it.label}
                    </Link>
                  );
                })}
              </nav>
            </div>
          ))}

          <div className="sidebar-footer">
            <div className="sig">Codez avec confiance.<br />Testez avec intelligence.</div>
          </div>
        </aside>

        <div className="main-wrap">
          <header className="topbar">
            <div className="topbar-left">
              <button className="secondary mobile-menu" onClick={() => setMenuOpen((v) => !v)} aria-label="Menu"><Icon.menu /></button>
              <div className="crumb">TESTORA <span style={{ opacity: .4 }}>/</span> <b>{pageTitles[pathname] || (pathname.startsWith("/reports/") ? "Revue détaillée" : "TESTORA")}</b></div>
            </div>
            <div className="topbar-right">
              {selectedProject && <span className="project-chip"><Icon.folder size={13} /> {selectedProject.name}</span>}
            </div>
          </header>
          <main className="content">{children}</main>
        </div>
      </div>
    </AppCtx.Provider>
  );
}
