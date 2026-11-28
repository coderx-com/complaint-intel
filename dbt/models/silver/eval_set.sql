{{ config(materialized='table') }}

-- ~200 complaints for hand labeling, balanced: 20 per product, drawn from classify_sample.
-- split: 'dev' (~25%) may be used while iterating on the prompt; 'test' is only scored once, at the end.

with ranked as (
    select
        *,
        row_number() over (
            partition by product
            order by farm_fingerprint(concat('eval-', cast(complaint_id as string)))
        ) as rn
    from {{ ref('classify_sample') }}
)

select
    * except (rn),
    if(mod(abs(farm_fingerprint(concat('split-', cast(complaint_id as string)))), 4) = 0, 'dev', 'test') as split
from ranked
where rn <= 20
