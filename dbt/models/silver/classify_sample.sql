{{ config(materialized='table') }}

-- ~20K narratives for Gemini classification, stratified by product (proportional, min 200 per product).
-- Deterministic: rows are picked by a hash of complaint_id, so rebuilding gives the same sample.

with base as (
    select
        n.complaint_id,
        c.date_received,
        c.product,
        c.sub_product,
        c.issue,
        c.sub_issue,
        c.company,
        c.state,
        c.company_response,
        c.is_timely,
        n.narrative,
        n.word_count,
        n.redaction_count
    from {{ ref('stg_narratives') }} n
    join {{ ref('stg_complaints') }} c using (complaint_id)
    where n.word_count between 20 and 1500          -- drop near-empty and extreme-length narratives
),

shares as (
    select product, count(*) / sum(count(*)) over () as product_share
    from base
    group by product
),

ranked as (
    select
        b.*,
        row_number() over (partition by b.product order by farm_fingerprint(cast(b.complaint_id as string))) as rn
    from base b
)

select r.* except (rn), s.product_share
from ranked r
join shares s using (product)
where r.rn <= greatest(200, cast(round(20000 * s.product_share) as int64))
