import { useState } from "react";
import { api } from "../api";
import { useAsync } from "../useAsync";
import { Status, fmtInt } from "../ui";

export default function Surges() {
  const [weeks, setWeeks] = useState(12);
  const { data, loading, error } = useAsync(() => api.surges(weeks), [weeks]);
  return (
    <section>
      <div className="toolbar">
        <label>Window&nbsp;
          <select value={weeks} onChange={(e) => setWeeks(Number(e.target.value))}>
            {[4, 8, 12, 26, 52].map((w) => <option key={w} value={w}>last {w} weeks</option>)}
          </select>
        </label>
      </div>
      <p className="muted small">
        An issue is flagged when its weekly volume is more than 3 standard deviations above its previous 8 weeks
        (at least 25 complaints, 6 weeks of history). The newest ~2 weeks are excluded until their counts settle.
      </p>
      <Status loading={loading} error={error} />
      {data && data.length === 0 && <p className="muted">No surges flagged in this window.</p>}
      {data && data.length > 0 && (
        <table>
          <thead>
            <tr><th>Week of</th><th>Product</th><th>Issue</th><th className="num">Complaints</th><th className="num">8-wk baseline</th><th className="num">z</th></tr>
          </thead>
          <tbody>
            {data.map((s) => (
              <tr key={`${s.week_start}|${s.product}|${s.issue}`}>
                <td>{s.week_start}</td><td>{s.product}</td><td>{s.issue ?? "—"}</td>
                <td className="num">{fmtInt(s.complaints)}</td><td className="num">{fmtInt(Math.round(s.baseline_mean))}</td>
                <td className={`num ${s.z_score >= 5 ? "hot" : ""}`}>{s.z_score.toFixed(1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
