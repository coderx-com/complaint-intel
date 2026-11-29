import { useState } from "react";
import { api, type ComplaintRow } from "../api";
import { useAsync } from "../useAsync";
import { ROOT_CAUSES, Status, rcLabel } from "../ui";

const PRODUCTS = [
  "Credit reporting or other personal consumer reports", "Debt collection", "Checking or savings account",
  "Credit card", "Money transfer, virtual currency, or money service", "Mortgage", "Vehicle loan or lease",
  "Student loan", "Prepaid card", "Payday loan, title loan, personal loan, or advance loan", "Debt or credit management",
];
const PAGE = 25;
// AI labels exist only for archived narratives from complaints received in 2025 (plus late Nov 2024),
// so a root-cause search looks there instead of the default last-90-days window.
const LABELED_WINDOW = { date_from: "2025-01-01", date_to: "2025-12-31" };

export default function Explorer() {
  const [company, setCompany] = useState("");
  const [product, setProduct] = useState("");
  const [state, setState] = useState("");
  const [rootCause, setRootCause] = useState("");
  const [applied, setApplied] = useState({ company: "", product: "", state: "", root_cause: "" });
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<ComplaintRow | null>(null);

  const rows = useAsync(
    () => api.complaints({ ...applied, ...(applied.root_cause ? LABELED_WINDOW : {}), limit: PAGE, offset }),
    [applied.company, applied.product, applied.state, applied.root_cause, offset],
  );
  const detail = useAsync(
    () => (open ? api.complaint(open.complaint_id, open.date_received) : Promise.resolve(null)),
    [open?.complaint_id],
  );

  return (
    <section>
      <form className="toolbar" onSubmit={(e) => { e.preventDefault(); setOffset(0); setApplied({ company, product, state, root_cause: rootCause }); }}>
        <input placeholder="Exact company name" value={company} onChange={(e) => setCompany(e.target.value)} />
        <select value={product} onChange={(e) => setProduct(e.target.value)}>
          <option value="">All products</option>
          {PRODUCTS.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
        <select value={rootCause} onChange={(e) => setRootCause(e.target.value)}>
          <option value="">Any root cause (AI)</option>
          {Object.entries(ROOT_CAUSES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <input placeholder="State (NY)" maxLength={2} value={state} onChange={(e) => setState(e.target.value)} style={{ width: 90 }} />
        <button type="submit">Search</button>
      </form>
      <p className="muted small">{applied.root_cause ? "Showing AI-labeled complaints received in 2025 (the archived narratives that were classified)." : "Last 90 days. Pick an AI root cause to search the classified 2025 narrative sample instead."}</p>
      <Status loading={rows.loading} error={rows.error} />
      <div className="split">
        <table className="clickable">
          <thead><tr><th>Received</th><th>Company</th><th>Product</th><th>Issue</th><th>AI root cause</th><th>Response</th></tr></thead>
          <tbody>
            {(rows.data ?? []).map((r) => (
              <tr key={r.complaint_id} onClick={() => setOpen(r)} className={open?.complaint_id === r.complaint_id ? "selected" : ""}>
                <td>{r.date_received}</td><td>{r.company}</td><td>{r.product}</td><td>{r.issue ?? "—"}</td><td>{rcLabel(r.root_cause)}</td>
                <td>{r.company_response ?? "—"}{r.is_timely === false && <span className="tag">untimely</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {open && (
          <aside className="card">
            <button className="close" onClick={() => setOpen(null)} aria-label="Close">×</button>
            <Status loading={detail.loading} error={detail.error} />
            {detail.data && (
              <>
                <h3>Complaint {detail.data.complaint_id}</h3>
                <dl>
                  <dt>Company</dt><dd>{detail.data.company}</dd>
                  <dt>Product</dt><dd>{detail.data.product}{detail.data.sub_product ? ` · ${detail.data.sub_product}` : ""}</dd>
                  <dt>Issue</dt><dd>{detail.data.issue}{detail.data.sub_issue ? ` · ${detail.data.sub_issue}` : ""}</dd>
                  <dt>Received</dt><dd>{detail.data.date_received} via {detail.data.submitted_via ?? "—"}</dd>
                  <dt>Response</dt><dd>{detail.data.company_response ?? "—"} ({detail.data.is_timely ? "timely" : "untimely"})</dd>
                </dl>
                {detail.data.root_cause && (
                  <>
                    <h4>AI classification (Gemini, prompt v2)</h4>
                    <dl>
                      <dt>Root cause</dt><dd>{rcLabel(detail.data.root_cause)}</dd>
                      <dt>Severity</dt><dd>{detail.data.severity} / 5</dd>
                      <dt>Reg. flag</dt><dd>{detail.data.regulatory_flag ? "Yes: describes a possible failed legal duty" : "No"}</dd>
                    </dl>
                  </>
                )}
                <h4>Narrative</h4>
                <p className="narrative">{detail.data.narrative ?? "Not available. CFPB stopped publishing narratives on Aug 14, 2026; only archived complaints in the sample have one."}</p>
              </>
            )}
          </aside>
        )}
      </div>
      <div className="pager">
        <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</button>
        <span className="muted">Rows {offset + 1}–{offset + (rows.data?.length ?? 0)}</span>
        <button disabled={(rows.data?.length ?? 0) < PAGE} onClick={() => setOffset(offset + PAGE)}>Next</button>
      </div>
    </section>
  );
}
