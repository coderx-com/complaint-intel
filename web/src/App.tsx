import { useState } from "react";
import CompanyRisk from "./pages/CompanyRisk";
import Surges from "./pages/Surges";
import Explorer from "./pages/Explorer";
import PipelineHealth from "./pages/PipelineHealth";

const PAGES = [
  { id: "company", label: "Company risk", el: <CompanyRisk /> },
  { id: "surges", label: "Emerging issues", el: <Surges /> },
  { id: "explorer", label: "Complaint explorer", el: <Explorer /> },
  { id: "pipeline", label: "Pipeline health", el: <PipelineHealth /> },
] as const;

export default function App() {
  const [page, setPage] = useState<(typeof PAGES)[number]["id"]>("company");
  return (
    <div className="app">
      <header>
        <div>
          <h1>Complaint Intelligence</h1>
          <p className="muted">CFPB consumer complaints, last 24 months · refreshed daily</p>
        </div>
        <nav>
          {PAGES.map((p) => (
            <button key={p.id} className={p.id === page ? "tab active" : "tab"} onClick={() => setPage(p.id)}>
              {p.label}
            </button>
          ))}
        </nav>
      </header>
      <main>{PAGES.find((p) => p.id === page)!.el}</main>
      <footer className="muted">
        Source: CFPB Consumer Complaint Database (structured snapshot) and narratives archive (through Aug 14, 2026).
        Complaint counts are allegations, not verified findings, and scale with company size.
      </footer>
    </div>
  );
}
