"""Score Gemini labels against hand labels.

  python eval/score.py --split dev     # use while iterating on the prompt
  python eval/score.py --split test    # run ONCE, for the reported numbers

Reports root-cause accuracy and macro-F1 on the balanced eval set, accuracy re-weighted by each product's real
share of complaints, per-product accuracy, severity MAE / within-1, and regulatory-flag precision/recall/F1.
"""
import argparse, collections, csv, os
from google.cloud import bigquery

PROJECT = os.getenv("PROJECT", "complaint-intel")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
PROMPT_VERSION = os.getenv("PROMPT_VERSION", "v1")
LABELS = os.path.join(os.path.dirname(__file__), "labels.csv")
ROOT_CAUSES = ["credit_report_error", "fraud_unauthorized", "fees_charges", "debt_collection_conduct",
               "account_access_servicing", "lending_decision", "customer_service", "other"]


def f1(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def score(rows):
    """rows: dicts with product, product_share, h_* (human) and m_* (model) labels."""
    out = {"n": len(rows)}
    correct = [r["h_root"] == r["m_root"] for r in rows]
    out["accuracy"] = sum(correct) / len(rows)

    per_class = {}
    for c in ROOT_CAUSES:
        tp = sum(r["h_root"] == c and r["m_root"] == c for r in rows)
        fp = sum(r["h_root"] != c and r["m_root"] == c for r in rows)
        fn = sum(r["h_root"] == c and r["m_root"] != c for r in rows)
        if tp + fn:                      # only classes present in the human labels
            per_class[c] = (*f1(tp, fp, fn), tp + fn)
    out["per_class"] = per_class
    out["macro_f1"] = sum(v[2] for v in per_class.values()) / len(per_class)

    by_product = collections.defaultdict(list)
    share = {}
    for r, ok in zip(rows, correct):
        by_product[r["product"]].append(ok)
        share[r["product"]] = r["product_share"]
    out["per_product"] = {p: (sum(v) / len(v), len(v)) for p, v in sorted(by_product.items())}
    total_share = sum(share[p] for p in by_product)
    out["weighted_accuracy"] = sum(share[p] / total_share * out["per_product"][p][0] for p in by_product)

    sev = [(r["h_sev"], r["m_sev"]) for r in rows if r["h_sev"] is not None]
    out["severity_mae"] = sum(abs(h - m) for h, m in sev) / len(sev) if sev else None
    out["severity_within_1"] = sum(abs(h - m) <= 1 for h, m in sev) / len(sev) if sev else None

    flags = [(r["h_flag"], r["m_flag"]) for r in rows if r["h_flag"] is not None]
    tp = sum(h and m for h, m in flags)
    fp = sum((not h) and m for h, m in flags)
    fn = sum(h and (not m) for h, m in flags)
    out["flag_prf"] = f1(tp, fp, fn)

    confusion = collections.Counter((r["h_root"], r["m_root"]) for r in rows if r["h_root"] != r["m_root"])
    out["top_confusions"] = confusion.most_common(5)
    return out


def parse_bool(s):
    s = (s or "").strip().lower()
    return True if s in ("true", "t", "yes", "y", "1") else False if s in ("false", "f", "no", "n", "0") else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test", "all"], required=True)
    args = ap.parse_args()

    human = {}
    with open(LABELS, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            root = (r.get("root_cause") or "").strip()
            if root not in ROOT_CAUSES:
                continue
            sev = (r.get("severity") or "").strip()
            human[int(r["complaint_id"])] = {
                "h_root": root, "h_sev": int(sev) if sev.isdigit() else None,
                "h_flag": parse_bool(r.get("regulatory_flag"))}

    bq = bigquery.Client(project=PROJECT)
    model_rows = bq.query(f"""
        SELECT e.complaint_id, e.split, e.product, e.product_share,
               l.root_cause, l.severity, l.regulatory_flag
        FROM `{PROJECT}.silver.eval_set` e
        JOIN `{PROJECT}.silver.ai_labels` l USING (complaint_id)
        WHERE l.prompt_version = @pv AND l.model = @model
        QUALIFY ROW_NUMBER() OVER (PARTITION BY e.complaint_id ORDER BY l.labeled_at DESC) = 1""",
        job_config=bigquery.QueryJobConfig(query_parameters=[
            bigquery.ScalarQueryParameter("pv", "STRING", PROMPT_VERSION),
            bigquery.ScalarQueryParameter("model", "STRING", MODEL)])).result()

    rows = []
    for m in model_rows:
        if (args.split != "all" and m.split != args.split) or m.complaint_id not in human:
            continue
        rows.append({**human[m.complaint_id], "product": m.product, "product_share": m.product_share,
                     "m_root": m.root_cause, "m_sev": m.severity, "m_flag": m.regulatory_flag})
    if not rows:
        raise SystemExit("no overlapping human + model labels for this split yet")

    s = score(rows)
    print(f"\n{MODEL} / prompt {PROMPT_VERSION} / split={args.split} / n={s['n']}\n")
    print(f"root cause accuracy (balanced set)   {s['accuracy']:.1%}")
    print(f"root cause macro-F1                  {s['macro_f1']:.3f}")
    print(f"accuracy re-weighted by product mix  {s['weighted_accuracy']:.1%}")
    if s["severity_mae"] is not None:
        print(f"severity MAE / within +-1            {s['severity_mae']:.2f} / {s['severity_within_1']:.1%}")
    p, r, f = s["flag_prf"]
    print(f"regulatory flag P / R / F1           {p:.2f} / {r:.2f} / {f:.2f}")
    print("\nper class (precision, recall, F1, support):")
    for c, (p, r, f, n) in sorted(s["per_class"].items(), key=lambda kv: -kv[1][3]):
        print(f"  {c:26s} {p:.2f}  {r:.2f}  {f:.2f}  {n}")
    print("\nper product (accuracy, n):")
    for prod, (acc, n) in s["per_product"].items():
        print(f"  {prod[:55]:55s} {acc:.0%}  {n}")
    print("\nmost common confusions (human -> model):")
    for (h, m), n in s["top_confusions"]:
        print(f"  {h} -> {m}: {n}")


if __name__ == "__main__":
    main()
