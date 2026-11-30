export const inr = (value: number | null | undefined) =>
  value === null || value === undefined
    ? "—"
    : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value);

export const pct = (value: number | null | undefined) =>
  value === null || value === undefined ? "—" : `${Math.round(value * 100)}%`;

export const titleCase = (s: string) =>
  s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export const humanise = (s: string) => s.replace(/_/g, " ");

export const shortDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

export const longDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });

export const COMPONENT_LABELS: Record<string, string> = {
  category: "Pieces fit together",
  color: "Colour harmony",
  pattern: "Pattern balance",
  style: "Style consistency",
  occasion: "Occasion fit",
  preference: "Your preferences",
  comfort: "Comfort",
  weather: "Weather",
  visual: "Visual match",
  novelty: "Freshness",
  personal: "Your feedback",
  minimal: "Minimalism",
  learned: "Learned taste",
};
