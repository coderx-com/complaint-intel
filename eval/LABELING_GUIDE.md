# Labeling guide (v2)

v2 clarifies four rules after the first dev-set review; the classifier prompt v2 uses the same rules.

Label every row in `to_label.csv`. Read the narrative; use product/issue only as context.
Decide labels yourself; do not look at model output first. Fill three columns:

## root_cause — pick the ONE primary harm the consumer wants fixed

| Label | Use when the core problem is... | Not this when... |
| --- | --- | --- |
| `credit_report_error` | Wrong or outdated info about the consumer's own accounts (late payments, balances, dates, status); dispute not investigated | Accounts never opened or attributed to identity theft (use `fraud_unauthorized`); debt disputed with a collector (use `debt_collection_conduct`) |
| `fraud_unauthorized` | Charges, transfers, accounts or loans the consumer did not authorize; identity theft; scams; credit-report accounts or inquiries the consumer never opened | The consumer authorized it but disputes the amount (use `fees_charges`) |
| `fees_charges` | Unexpected or wrong fees, interest, charges, billing amounts, refunds owed | The charge was never authorized (use `fraud_unauthorized`) |
| `debt_collection_conduct` | Collector harassment, repeated calls, threats, collecting a debt not owed, no validation | — |
| `account_access_servicing` | Account frozen/closed, funds held, payments misapplied, loan/mortgage servicing errors, escrow | The main issue is a fee amount (use `fees_charges`) |
| `lending_decision` | Credit or loan denied, terms changed, modification/forbearance refused | — |
| `customer_service` | ONLY unreachable support, no response, rude or contradictory info, with no money, credit, account or loan harm | Any concrete harm above is described (use that label) |
| `other` | Not the financial company's own product or conduct: dealer/merchant/contractor goods disputes, data breaches, marketing, tax paperwork, unclear text, pseudo-legal demands | — |

Tie-break rule: if two fit, choose the one that caused money or credit damage.

## severity — 1 to 5

| Score | Meaning |
| --- | --- |
| 1 | Inconvenience; no money or credit harm described |
| 2 | Service failure or delay; small amount (under ~$100) or already resolved |
| 3 | $100-$1,000 at stake, or credit report harmed |
| 4 | Over $1,000 at stake, ongoing harm, or legal action threatened |
| 5 | Home, vehicle or livelihood at risk; major identity-theft loss; vulnerable consumer (elderly, servicemember) seriously harmed |

## regulatory_flag — TRUE or FALSE

TRUE only if the narrative describes a specific failure of a legal duty: a submitted dispute denied without
investigation or ignored, an unauthorized charge reported and not refunded, collector harassment, threats or
lawsuits without proper notice, discrimination, or a required notice not sent. Citing laws alone, general
unfairness, high fees or bad service are FALSE. When unsure, FALSE.

## Process

1. Label the `dev` rows first (~50). Note confusing cases in `notes`.
2. Then label the `test` rows. Do not change the guide after you start `test`.
3. Save as `eval/labels.csv` (same columns) and commit it.
