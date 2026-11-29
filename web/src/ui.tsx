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

export const ROOT_CAUSES: Record<string, string> = {
  account_access_servicing: "Account access / servicing",
  fraud_unauthorized: "Fraud / unauthorized",
  fees_charges: "Fees & charges",
  credit_report_error: "Credit report error",
  debt_collection_conduct: "Debt collection conduct",
  lending_decision: "Lending decision",
  customer_service: "Customer service",
  other: "Other",
};
export const rcLabel = (rc: string | null | undefined) => (rc ? ROOT_CAUSES[rc] ?? rc : "—");
