import React from "react";

type P = { size?: number; className?: string };
const base = (size: number) => ({
  width: size,
  height: size,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
});

export const Icon = {
  logo: ({ size = 22 }: P) => (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <path d="M12 2.5 20 6v6.2c0 4.7-3.2 8.4-8 9.8-4.8-1.4-8-5.1-8-9.8V6l8-3.5Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      <path d="M8.5 9.5h7M12 9.5v6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      <circle cx="12" cy="9.5" r="1.4" fill="currentColor" />
    </svg>
  ),
  dashboard: ({ size = 17 }: P) => (
    <svg {...base(size)}><rect x="3" y="3" width="7" height="7" rx="2" /><rect x="14" y="3" width="7" height="7" rx="2" /><rect x="3" y="14" width="7" height="7" rx="2" /><rect x="14" y="14" width="7" height="7" rx="2" /></svg>
  ),
  folder: ({ size = 17 }: P) => (
    <svg {...base(size)}><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" /></svg>
  ),
  doc: ({ size = 17 }: P) => (
    <svg {...base(size)}><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z" /><path d="M14 3v5h5M9 13h6M9 17h4" /></svg>
  ),
  code: ({ size = 17 }: P) => (
    <svg {...base(size)}><path d="m8 8-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14" /></svg>
  ),
  flask: ({ size = 17 }: P) => (
    <svg {...base(size)}><path d="M9 3h6M10 3v6L5 18a2 2 0 0 0 1.7 3h10.6A2 2 0 0 0 19 18l-5-9V3" /><path d="M7.5 15h9" /></svg>
  ),
  alert: ({ size = 17 }: P) => (
    <svg {...base(size)}><path d="M12 3 2.5 19.5h19L12 3Z" /><path d="M12 9v4.5M12 17h.01" /></svg>
  ),
  brain: ({ size = 17 }: P) => (
    <svg {...base(size)}><path d="M12 5a3 3 0 0 0-5.7-1.3A3 3 0 0 0 4 7a3 3 0 0 0-1 5.7A3 3 0 0 0 5 18.6 3 3 0 0 0 10.5 20V5.5A3 3 0 0 0 12 5Z" /><path d="M12 5a3 3 0 0 1 5.7-1.3A3 3 0 0 1 20 7a3 3 0 0 1 1 5.7 3 3 0 0 1-2 5.9 3 3 0 0 1-5.5 1.4V5.5" /></svg>
  ),
  chart: ({ size = 17 }: P) => (
    <svg {...base(size)}><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></svg>
  ),
  chat: ({ size = 17 }: P) => (
    <svg {...base(size)}><path d="M21 11.5a8.4 8.4 0 0 1-8.5 8.5 8.7 8.7 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.4 8.4 0 0 1 8.5-8.5h.5a8.4 8.4 0 0 1 8 8v.5Z" /></svg>
  ),
  settings: ({ size = 17 }: P) => (
    <svg {...base(size)}><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2 2-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21h-2.8v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1-2-2 .1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3v-2.8h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1 2-2 .1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.5V3h2.8v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1 2 2-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.5 1H21v2.8h-.1a1.7 1.7 0 0 0-1.5 1Z" /></svg>
  ),
  menu: ({ size = 18 }: P) => (
    <svg {...base(size)}><path d="M4 7h16M4 12h16M4 17h16" /></svg>
  ),
  check: ({ size = 16 }: P) => <svg {...base(size)}><path d="m5 12 5 5L19 7" /></svg>,
  play: ({ size = 16 }: P) => <svg {...base(size)}><path d="m7 5 12 7-12 7V5Z" /></svg>,
  spark: ({ size = 16 }: P) => <svg {...base(size)}><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3ZM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z" /></svg>,
  upload: ({ size = 16 }: P) => <svg {...base(size)}><path d="M12 16V4m0 0L8 8m4-4 4 4M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" /></svg>,
  download: ({ size = 16 }: P) => <svg {...base(size)}><path d="M12 4v12m0 0-4-4m4 4 4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" /></svg>,
  shield: ({ size = 16 }: P) => <svg {...base(size)}><path d="M12 3 20 6v6c0 4.5-3.2 8.2-8 9.5-4.8-1.3-8-5-8-9.5V6l8-3Z" /><path d="m9 12 2 2 4-4" /></svg>,
  refresh: ({ size = 16 }: P) => <svg {...base(size)}><path d="M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6" /></svg>,
  plus: ({ size = 16 }: P) => <svg {...base(size)}><path d="M12 5v14M5 12h14" /></svg>,
  layers: ({ size = 16 }: P) => <svg {...base(size)}><path d="m12 3 9 5-9 5-9-5 9-5ZM3 13l9 5 9-5M3 17l9 5 9-5" /></svg>,
  target: ({ size = 16 }: P) => <svg {...base(size)}><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1" /></svg>,
  bug: ({ size = 16 }: P) => <svg {...base(size)}><rect x="8" y="6" width="8" height="12" rx="4" /><path d="M12 6V3M4 11h4M16 11h4M5 7l3 2M19 7l-3 2M5 17l3-2M19 17l-3-2" /></svg>,
};

export type IconName = keyof typeof Icon;
