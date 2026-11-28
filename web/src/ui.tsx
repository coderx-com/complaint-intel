import type { ReactNode } from "react";

export const fmtInt = (n: number | null | undefined) => (n == null ? "—" : n.toLocaleString("en-US"));
export const fmtPct = (n: number | null | undefined) => (n == null ? "—" : `${(n * 100).toFixed(1)}%`);

export function Status({ loading, error }: { loading: boolean; error: string | null }) {
  if (error) return <p className="error">Couldn't load: {error}</p>;
  if (loading) return <p className="muted">Loading…</p>;
  return null;
}

export function Stat({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {note && <div className="stat-note">{note}</div>}
    </div>
  );
}
