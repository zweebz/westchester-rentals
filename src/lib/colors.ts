export interface MunicipalityTheme {
  name: string;
  badge: string;
  border: string;
  borderSubtle: string;
  filterActive: string;
  text: string;
  pillBg: string;
}

export const MUNICIPALITY_COLORS: Record<string, MunicipalityTheme> = {
  "New Rochelle": {
    name: "New Rochelle",
    badge: "border border-emerald-500/30 bg-emerald-500/15 text-emerald-300",
    border: "border-emerald-500/30 hover:border-emerald-500/60",
    borderSubtle: "border-emerald-500/25",
    filterActive: "border-emerald-500/60 bg-emerald-500/20 text-emerald-200 shadow-sm",
    text: "text-emerald-400",
    pillBg: "bg-emerald-500/10",
  },
  "White Plains": {
    name: "White Plains",
    badge: "border border-indigo-500/30 bg-indigo-500/15 text-indigo-300",
    border: "border-indigo-500/30 hover:border-indigo-500/60",
    borderSubtle: "border-indigo-500/25",
    filterActive: "border-indigo-500/60 bg-indigo-500/20 text-indigo-200 shadow-sm",
    text: "text-indigo-400",
    pillBg: "bg-indigo-500/10",
  },
  "Yonkers": {
    name: "Yonkers",
    badge: "border border-amber-500/30 bg-amber-500/15 text-amber-300",
    border: "border-amber-500/30 hover:border-amber-500/60",
    borderSubtle: "border-amber-500/25",
    filterActive: "border-amber-500/60 bg-amber-500/20 text-amber-200 shadow-sm",
    text: "text-amber-400",
    pillBg: "bg-amber-500/10",
  },
  "Port Chester": {
    name: "Port Chester",
    badge: "border border-rose-500/30 bg-rose-500/15 text-rose-300",
    border: "border-rose-500/30 hover:border-rose-500/60",
    borderSubtle: "border-rose-500/25",
    filterActive: "border-rose-500/60 bg-rose-500/20 text-rose-200 shadow-sm",
    text: "text-rose-400",
    pillBg: "bg-rose-500/10",
  },
  "Mount Vernon": {
    name: "Mount Vernon",
    badge: "border border-sky-500/30 bg-sky-500/15 text-sky-300",
    border: "border-sky-500/30 hover:border-sky-500/60",
    borderSubtle: "border-sky-500/25",
    filterActive: "border-sky-500/60 bg-sky-500/20 text-sky-200 shadow-sm",
    text: "text-sky-400",
    pillBg: "bg-sky-500/10",
  },
  "Mamaroneck": {
    name: "Mamaroneck",
    badge: "border border-purple-500/30 bg-purple-500/15 text-purple-300",
    border: "border-purple-500/30 hover:border-purple-500/60",
    borderSubtle: "border-purple-500/25",
    filterActive: "border-purple-500/60 bg-purple-500/20 text-purple-200 shadow-sm",
    text: "text-purple-400",
    pillBg: "bg-purple-500/10",
  },
  "Harrison": {
    name: "Harrison",
    badge: "border border-teal-500/30 bg-teal-500/15 text-teal-300",
    border: "border-teal-500/30 hover:border-teal-500/60",
    borderSubtle: "border-teal-500/25",
    filterActive: "border-teal-500/60 bg-teal-500/20 text-teal-200 shadow-sm",
    text: "text-teal-400",
    pillBg: "bg-teal-500/10",
  },
  "Pelham": {
    name: "Pelham",
    badge: "border border-fuchsia-500/30 bg-fuchsia-500/15 text-fuchsia-300",
    border: "border-fuchsia-500/30 hover:border-fuchsia-500/60",
    borderSubtle: "border-fuchsia-500/25",
    filterActive: "border-fuchsia-500/60 bg-fuchsia-500/20 text-fuchsia-200 shadow-sm",
    text: "text-fuchsia-400",
    pillBg: "bg-fuchsia-500/10",
  },
  "Long Island City": {
    name: "Long Island City",
    badge: "border border-cyan-400/40 bg-cyan-500/20 text-cyan-200",
    border: "border-cyan-400/40 hover:border-cyan-400/70",
    borderSubtle: "border-cyan-500/30",
    filterActive: "border-cyan-500/60 bg-cyan-500/20 text-cyan-200 shadow-sm",
    text: "text-cyan-300",
    pillBg: "bg-cyan-500/15",
  },
};

export const DEFAULT_MUNICIPALITY_THEME: MunicipalityTheme = {
  name: "Westchester",
  badge: "border border-slate-700 bg-slate-800 text-slate-300",
  border: "border-slate-800 hover:border-slate-700",
  borderSubtle: "border-slate-800/80",
  filterActive: "border-slate-600 bg-slate-800 text-slate-200 shadow-sm",
  text: "text-slate-400",
  pillBg: "bg-slate-800/50",
};

/**
 * Get the color scheme for a Westchester municipality.
 * Defaults to slate if unknown or unassigned.
 */
export function getMunicipalityTheme(city?: string | null): MunicipalityTheme {
  if (!city) return DEFAULT_MUNICIPALITY_THEME;
  return MUNICIPALITY_COLORS[city] ?? DEFAULT_MUNICIPALITY_THEME;
}
