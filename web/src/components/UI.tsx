"use client";
import React from "react";
import { Icon, IconName } from "./Icons";

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: React.ReactNode }) {
  return (
    <div className="row" style={{ justifyContent: "space-between", marginBottom: 22, gap: 16 }}>
      <div>
        <h1>{title}</h1>
        {subtitle && <div className="subtitle">{subtitle}</div>}
      </div>
      {actions && <div className="row">{actions}</div>}
    </div>
  );
}

export function Card({ children, className = "", style, title, right }: {
  children: React.ReactNode; className?: string; style?: React.CSSProperties; title?: string; right?: React.ReactNode;
}) {
  return (
    <div className={`card ${className}`} style={style}>
      {title && <div className="card-head"><div className="card-title">{title}</div>{right}</div>}
      {children}
    </div>
  );
}

export function StatCard({ label, value, icon, tone = "blue" }: { label: string; value: number | string; icon: IconName; tone?: "blue" | "green" | "red" | "orange" | "violet" }) {
  const I = Icon[icon];
  return (
    <div className="stat">
      <div className="stat-top">
        <div className={`stat-icon ${tone === "blue" ? "" : tone}`}><I size={18} /></div>
      </div>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

export function Badge({ children, tone = "info" }: { children: React.ReactNode; tone?: "ok" | "bad" | "warn" | "info" | "violet" | "neutral" }) {
  return <span className={`pill ${tone}`}>{children}</span>;
}

export function statusTone(status: string): "ok" | "bad" | "warn" | "info" | "neutral" {
  const s = (status || "").toLowerCase();
  if (["passed", "ok", "validated", "confirmed", "open", "identified"].includes(s)) return "ok";
  if (["failed", "error", "critical", "high"].includes(s)) return "bad";
  if (["medium", "probable", "running", "pending", "not_verified"].includes(s)) return "warn";
  if (["not_run", "functional", "unit", "negative", "boundary"].includes(s)) return "info";
  return "neutral";
}

export function Alert({ kind, children }: { kind: "error" | "success" | "info"; children: React.ReactNode }) {
  return <div className={`alert ${kind}`}>{children}</div>;
}

export function Empty({ icon = "flask", title, text }: { icon?: IconName; title: string; text?: string }) {
  const I = Icon[icon];
  return (
    <div className="empty">
      <I size={30} />
      <b>{title}</b>
      {text && <div className="small">{text}</div>}
    </div>
  );
}

export function Progress({ value }: { value: number }) {
  const v = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0));
  return <div className="progress-track"><div className="progress-fill" style={{ width: `${v}%` }} /></div>;
}

export function Spinner({ label = "Traitement..." }: { label?: string }) {
  return (
    <span className="row" style={{ gap: 8 }}>
      <span className="spin" style={{ display: "inline-flex" }}><Icon.refresh size={15} /></span>
      <span className="small muted">{label}</span>
    </span>
  );
}
