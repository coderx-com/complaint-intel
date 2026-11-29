import { api } from "../api";
import { useAsync } from "../useAsync";
import { Stat, Status, fmtInt } from "../ui";

const FREE_TIER_GIB = 10;

export default function PipelineHealth() {
  const { data, loading, error } = useAsync(() => api.pipeline(), []);
  const last = data?.runs[0];
  return (
    <section>
      <Status loading={loading} error={error} />
      {data && (
        <>
          <div className="stats">
            <Stat label="Last load" value={last ? last.snapshot_date : "—"} note={last ? `${last.status} · ${Math.round(last.duration_s)} s` : undefined} />
            <Stat label="Rows loaded" value={fmtInt(last?.rows_loaded)} note={last ? `${fmtInt(last.rows_bad)} malformed rows skipped` : undefined} />
            <Stat label="BigQuery storage" value={`${data.total_gib.toFixed(2)} GiB`} note={`free tier: ${FREE_TIER_GIB} GiB`} />
            <Stat label="AI labels (prompt v2)" value={`${fmtInt(data.classification.labeled)} / ${fmtInt(data.classification.sample)}`}
              note={data.classification.sample ? `${((data.classification.labeled / data.classification.sample) * 100).toFixed(0)}% of the classification sample` : undefined} />
          </div>
          <div className="card">
            <h3>Recent ingest runs</h3>
            <table>
              <thead><tr><th>Snapshot</th><th>Status</th><th className="num">Fetched</th><th className="num">Kept (24 mo)</th><th className="num">Loaded</th><th className="num">Bad</th><th className="num">Seconds</th></tr></thead>
              <tbody>
                {data.runs.map((r) => (
                  <tr key={r.loaded_at}>
                    <td>{r.snapshot_date}</td><td className={r.status === "ok" ? "ok" : "error"}>{r.status}</td>
                    <td className="num">{fmtInt(r.rows_fetched)}</td><td className="num">{fmtInt(r.rows_kept)}</td>
                    <td className="num">{fmtInt(r.rows_loaded)}</td><td className="num">{fmtInt(r.rows_bad)}</td>
                    <td className="num">{Math.round(r.duration_s)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="card">
            <h3>Tables</h3>
            <table>
              <thead><tr><th>Table</th><th className="num">Rows</th><th className="num">GiB</th></tr></thead>
              <tbody>
                {data.tables.map((t) => (
                  <tr key={t.table}><td><code>{t.table}</code></td><td className="num">{fmtInt(t.rows)}</td><td className="num">{t.gib == null ? "—" : t.gib.toFixed(2)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
