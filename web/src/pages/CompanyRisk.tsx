import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { useAsync } from "../useAsync";
import { Stat, Status, fmtInt, fmtPct, rcLabel } from "../ui";

export default function CompanyRisk() {
  const [query, setQuery] = useState("");
  const [company, setCompany] = useState<string | null>(null);
  const list = useAsync(() => api.companies(query || undefined), [query]);
  const selected = company ?? list.data?.[0]?.company ?? null;
  const weekly = useAsync(() => (selected ? api.weekly(selected) : Promise.resolve([])), [selected]);
  const products = useAsync(() => (selected ? api.products(selected) : Promise.resolve([])), [selected]);
  const causes = useAsync(() => (selected ? api.rootCauses(selected) : Promise.resolve({ labeled: 0, rows: [] })), [selected]);
  const MIN_LABELED = 20;

  const points = weekly.data ?? [];
  const mature = points.filter((p) => p.is_mature);
  const last4 = mature.slice(-4);
  const prev4 = mature.slice(-8, -4);
  const sum = (xs: typeof points) => xs.reduce((a, p) => a + p.complaints, 0);
  const change = prev4.length === 4 && sum(prev4) > 0 ? sum(last4) / sum(prev4) - 1 : null;
  const firstImmature = points.find((p) => !p.is_mature)?.week_start;
  // Mature weeks draw solid; immature weeks draw dashed (starting from the last mature point so the line connects).
  const lastMatureIdx = points.map((p) => p.is_mature).lastIndexOf(true);
  const chartData = points.map((p, i) => ({
    week_start: p.week_start,
    settled: p.is_mature ? p.complaints : null,
    filling: i >= lastMatureIdx && lastMatureIdx >= 0 && (i === lastMatureIdx || !p.is_mature) ? p.complaints : null,
  }));

  return (
    <section>
      <div className="toolbar">
        <input placeholder="Search companies…" value={query} onChange={(e) => { setQuery(e.target.value); setCompany(null); }} />
        <select value={selected ?? ""} onChange={(e) => setCompany(e.target.value)}>
          {(list.data ?? []).map((c) => (
            <option key={c.company} value={c.company}>{c.company} ({fmtInt(c.complaints)})</option>
          ))}
        </select>
      </div>
      <Status loading={list.loading} error={list.error} />
      {selected && (
        <>
          <h2>{selected}</h2>
          <div className="stats">
            <Stat label="Complaints, last 4 mature weeks" value={fmtInt(sum(last4))}
              note={change == null ? undefined : `${change >= 0 ? "+" : ""}${(change * 100).toFixed(0)}% vs prior 4 weeks`} />
            <Stat label="Untimely responses" value={fmtPct(last4.length ? last4.reduce((a, p) => a + (p.pct_untimely ?? 0) * p.complaints, 0) / Math.max(sum(last4), 1) : null)} />
            <Stat label="Closed with relief" value={fmtPct(last4.length ? last4.reduce((a, p) => a + (p.pct_relief ?? 0) * p.complaints, 0) / Math.max(sum(last4), 1) : null)} />
          </div>
          <Status loading={weekly.loading} error={weekly.error} />
          <div className="card">
            <h3>Weekly complaints</h3>
            <p className="muted small">Dashed, shaded weeks are still filling in: CFPB publishes a complaint only after the company responds (up to ~15 days).</p>
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={chartData} margin={{ top: 8, right: 16, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="week_start" tickFormatter={(d: string) => d.slice(5)} minTickGap={24} />
                <YAxis tickFormatter={(v: number) => v.toLocaleString("en-US")} width={64} />
                <Tooltip formatter={(v) => Number(v).toLocaleString("en-US")} />
                {firstImmature && (
                  <ReferenceArea x1={firstImmature} x2={points[points.length - 1].week_start} fill="#d9d9d4" fillOpacity={0.5}
                    label={{ value: "filling in", position: "insideTop", fontSize: 11, fill: "#6b6b70" }} />
                )}
                <Line type="monotone" dataKey="settled" name="Complaints" stroke="#2f5fd0" strokeWidth={2} dot={false} isAnimationActive={false} connectNulls={false} />
                <Line type="monotone" dataKey="filling" name="Complaints (incomplete)" stroke="#2f5fd0" strokeWidth={2} strokeDasharray="4 4" strokeOpacity={0.6} dot={false} isAnimationActive={false} connectNulls={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="card">
            <h3>Root causes (AI-labeled narratives)</h3>
            <p className="muted small">
              Gemini classified a sample of archived narratives (complaints received Nov 2024 – Dec 2025) by the harm described.
              {causes.data ? ` ${fmtInt(causes.data.labeled)} of this company's complaints are labeled.` : ""}
            </p>
            <Status loading={causes.loading} error={causes.error} />
            {causes.data && causes.data.labeled < MIN_LABELED && (
              <p className="muted">Too few labeled complaints for this company to show a reliable mix (need {MIN_LABELED}).</p>
            )}
            {causes.data && causes.data.labeled >= MIN_LABELED && (
              <>
                <ResponsiveContainer width="100%" height={Math.max(140, causes.data.rows.length * 34)}>
                  <BarChart data={causes.data.rows.map((r) => ({ ...r, name: rcLabel(r.root_cause) }))} layout="vertical"
                    margin={{ top: 4, right: 24, bottom: 4, left: 8 }}>
                    <XAxis type="number" hide />
                    <YAxis type="category" dataKey="name" width={190} tick={{ fontSize: 12.5 }} />
                    <Tooltip formatter={(v) => Number(v).toLocaleString("en-US")} />
                    <Bar dataKey="complaints" name="Complaints" fill="#2f5fd0" isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
                <table>
                  <thead><tr><th>Root cause</th><th className="num">Complaints</th><th className="num">Avg severity (1–5)</th><th className="num">Regulatory flag</th></tr></thead>
                  <tbody>
                    {causes.data.rows.map((r) => (
                      <tr key={r.root_cause}><td>{rcLabel(r.root_cause)}</td><td className="num">{fmtInt(r.complaints)}</td>
                        <td className="num">{r.avg_severity.toFixed(1)}</td><td className="num">{fmtPct(r.pct_flagged)}</td></tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </div>
          <div className="card">
            <h3>Product mix, last 26 weeks</h3>
            <Status loading={products.loading} error={products.error} />
            <table>
              <thead><tr><th>Product</th><th className="num">Complaints</th><th className="num">Untimely</th></tr></thead>
              <tbody>
                {(products.data ?? []).map((p) => (
                  <tr key={p.product}><td>{p.product}</td><td className="num">{fmtInt(p.complaints)}</td><td className="num">{fmtPct(p.pct_untimely)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
