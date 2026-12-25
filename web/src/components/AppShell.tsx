"use client";
import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon, IconName } from "./Icons";
import AuthScreen from "./AuthScreen";
import { api, clearAuthToken, getAuthToken } from "../lib/api";

type Project = { id: number; name: string; description: string; source_path: string; created_at: string };
type AuthUser = { id: number; email: string; email_verified: boolean };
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
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [logoutError, setLogoutError] = useState("");

  const reloadProjects = useCallback(async () => {
    try {
      const data = await api<Project[]>("/projects");
      setProjects(data);
      setOnline(true);
      const saved = typeof window !== "undefined" ? Number(window.localStorage.getItem("testora.projectId")) : 0;
      const nextProjectId = saved && data.some((p) => p.id === saved) ? saved : data[0]?.id ?? "";
      setProjectIdState(nextProjectId);
      if (typeof window !== "undefined") {
        if (nextProjectId) window.localStorage.setItem("testora.projectId", String(nextProjectId));
        else window.localStorage.removeItem("testora.projectId");
      }
    } catch {
      setOnline(false);
    }
  }, []);

  useEffect(() => {
    if (pathname?.startsWith("/auth/")) {
      setAuthLoading(false);
      return;
    }
    if (!getAuthToken()) {
      setAuthUser(null);
      setAuthLoading(false);
      return;
    }
    let active = true;
    api<AuthUser>("/auth/me").then((user) => {
      if (active) setAuthUser(user);
    }).catch(() => {
      clearAuthToken();
      if (active) setAuthUser(null);
    }).finally(() => {
      if (active) setAuthLoading(false);
    });
    return () => { active = false; };
  }, [pathname]);

  useEffect(() => {
    const handleUnauthorized = () => {
      setAuthUser(null);
      setProjects([]);
      setProjectIdState("");
      window.localStorage.removeItem("testora.projectId");
    };
    window.addEventListener("testora:unauthorized", handleUnauthorized);
    return () => window.removeEventListener("testora:unauthorized", handleUnauthorized);
  }, []);

  useEffect(() => {
    if (authUser) void reloadProjects();
  }, [authUser, reloadProjects]);

  const logout = async () => {
    setLogoutError("");
    try {
      await api("/auth/logout", { method: "POST" });
      clearAuthToken();
      setAuthUser(null);
      setProjects([]);
      setProjectId("");
    } catch (error) {
      setLogoutError(error instanceof Error ? error.message : String(error));
    }
  };
  const setProjectId = (id: number | "") => {
    setProjectIdState(id);
    if (typeof window !== "undefined") {
      if (id) window.localStorage.setItem("testora.projectId", String(id));
      else window.localStorage.removeItem("testora.projectId");
    }
  };
  const selectedProject = projects.find((p) => p.id === projectId);

  if (pathname?.startsWith("/auth/")) {
    return <AuthScreen onAuthenticated={setAuthUser} />;
  }
  if (authLoading) {
    return <main className="auth-screen"><p className="auth-message">Vérification de la session…</p></main>;
  }
  if (!authUser) return <AuthScreen onAuthenticated={setAuthUser} />;

  return (
    <AppCtx.Provider value={{ projects, reloadProjects, projectId, setProjectId, selectedProject, online }}>
      <div className="shell">
        <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
          <div className="brand-wrap">
            <div className="brand-mark"><img src="/testora-logo.png" alt="TESTORA" className="brand-logo-img" /></div>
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
              <span className="auth-user">{authUser.email}</span>
              <button className="auth-logout" onClick={logout}>Déconnexion</button>
            </div>
          </header>
          {logoutError && <div className="auth-inline-error" role="alert">{logoutError}</div>}
          <main className="content">{children}</main>
        </div>
      </div>
    </AppCtx.Provider>
  );
}
