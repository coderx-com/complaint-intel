import { useState } from "react";
import { api, type ComplaintRow } from "../api";
import { useAsync } from "../useAsync";
import { Status } from "../ui";

const PRODUCTS = [
  "Credit reporting or other personal consumer reports", "Debt collection", "Checking or savings account",
  "Credit card", "Money transfer, virtual currency, or money service", "Mortgage", "Vehicle loan or lease",
  "Student loan", "Prepaid card", "Payday loan, title loan, personal loan, or advance loan", "Debt or credit management",
];
const PAGE = 25;

export default function Explorer() {
  const [company, setCompany] = useState("");
  const [product, setProduct] = useState("");
  const [state, setState] = useState("");
  const [applied, setApplied] = useState({ company: "", product: "", state: "" });
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<ComplaintRow | null>(null);

  const rows = useAsync(
    () => api.complaints({ ...applied, limit: PAGE, offset }),
    [applied.company, applied.product, applied.state, offset],
  );
  const detail = useAsync(
    () => (open ? api.complaint(open.complaint_id, open.date_received) : Promise.resolve(null)),
    [open?.complaint_id],
  );

  return (
    <section>
      <form className="toolbar" onSubmit={(e) => { e.preventDefault(); setOffset(0); setApplied({ company, product, state }); }}>
        <input placeholder="Exact company name" value={company} onChange={(e) => setCompany(e.target.value)} />
        <select value={product} onChange={(e) => setProduct(e.target.value)}>
          <option value="">All products</option>
          {PRODUCTS.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
        <input placeholder="State (NY)" maxLength={2} value={state} onChange={(e) => setState(e.target.value)} style={{ width: 90 }} />
        <button type="submit">Search</button>
      </form>
      <p className="muted small">Last 90 days. Narratives are shown for complaints in the archived, classified sample.</p>
      <Status loading={rows.loading} error={rows.error} />
      <div className="split">
        <table className="clickable">
          <thead><tr><th>Received</th><th>Company</th><th>Product</th><th>Issue</th><th>Response</th></tr></thead>
          <tbody>
            {(rows.data ?? []).map((r) => (
              <tr key={r.complaint_id} onClick={() => setOpen(r)} className={open?.complaint_id === r.complaint_id ? "selected" : ""}>
                <td>{r.date_received}</td><td>{r.company}</td><td>{r.product}</td><td>{r.issue ?? "—"}</td>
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
