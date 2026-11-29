{{ config(materialized='table') }}

-- Latest Gemini label per complaint for the production prompt + model (set in dbt_project.yml vars).
-- Covers the classification sample only; grows as classify/main.py works through its daily quota.
with latest as (
    select *
    from {{ source('ai', 'ai_labels') }}
    where prompt_version = '{{ var("label_prompt_version") }}'
      and model = '{{ var("label_model") }}'
    qualify row_number() over (partition by complaint_id order by labeled_at desc) = 1
)

select
    s.complaint_id,
    s.date_received,
    s.product,
    s.issue,
    s.company,
    l.root_cause,
    l.severity,
    l.regulatory_flag,
    l.confidence,
    l.prompt_version,
    l.model,
    l.labeled_at
from latest l
join {{ ref('classify_sample') }} s using (complaint_id)
