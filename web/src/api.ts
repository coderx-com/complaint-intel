// Typed wrappers around the FastAPI endpoints.

export type Company = { company: string; complaints: number };
export type WeeklyPoint = {
  week_start: string; complaints: number; pct_untimely: number | null;
  pct_relief: number | null; is_mature: boolean;
};
export type ProductMix = { product: string; complaints: number; pct_untimely: number | null };
export type Surge = {
  week_start: string; product: string; issue: string | null;
  complaints: number; baseline_mean: number; z_score: number;
};
export type ComplaintRow = {
  complaint_id: number; date_received: string; product: string; issue: string | null;
  company: string; state: string | null; company_response: string | null;
  is_timely: boolean | null; got_relief: boolean | null; root_cause: string | null; has_narrative: boolean;
};
export type ComplaintDetail = ComplaintRow & {
  sub_product: string | null; sub_issue: string | null; submitted_via: string | null;
  days_to_company: number | null; narrative: string | null;
  severity: number | null; regulatory_flag: boolean | null;
};
export type RootCauseRow = { root_cause: string; complaints: number; avg_severity: number; pct_flagged: number };
export type CompanyRootCauses = { labeled: number; rows: RootCauseRow[] };
export type Run = {
  snapshot_date: string; status: string; rows_fetched: number; rows_kept: number;
  rows_bad: number; rows_loaded: number; duration_s: number; loaded_at: string;
};
export type PipelineMetrics = {
  runs: Run[]; tables: { table: string; rows: number | null; gib: number | null }[]; total_gib: number;
  classification: { labeled: number; sample: number };
};

async function get<T>(path: string, params: Record<string, string | number | undefined> = {}): Promise<T> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") qs.set(k, String(v));
  const res = await fetch(`/api${path}${qs.size ? `?${qs}` : ""}`);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ? String(body.detail) : `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  companies: (q?: string) => get<Company[]>("/companies", { q, limit: 25 }),
  weekly: (company: string) => get<WeeklyPoint[]>(`/companies/${encodeURIComponent(company)}/weekly`, { weeks: 52 }),
  products: (company: string) => get<ProductMix[]>(`/companies/${encodeURIComponent(company)}/products`),
  rootCauses: (company: string) => get<CompanyRootCauses>(`/companies/${encodeURIComponent(company)}/root-causes`),
  surges: (weeks: number) => get<Surge[]>("/surges", { weeks, limit: 100 }),
  complaints: (p: Record<string, string | number | undefined>) => get<ComplaintRow[]>("/complaints", p),
  complaint: (id: number, date: string) => get<ComplaintDetail>(`/complaints/${id}`, { date }),
  pipeline: () => get<PipelineMetrics>("/metrics/pipeline"),
};
