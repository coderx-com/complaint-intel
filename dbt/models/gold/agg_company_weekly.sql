{{ config(
    materialized='table',
    partition_by={'field': 'week_start', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['company', 'product']
) }}

-- Weekly complaint volume and response quality per company x product.
-- is_mature: CFPB publishes a complaint after the company responds (or after 15 days), so the newest
-- weeks are undercounted. Weeks ending within 15 days of the latest data are flagged as not mature.

with bounds as (
    select max(date_received) as max_date from {{ ref('stg_complaints') }}
),

weekly as (
    select
        company,
        product,
        date_trunc(date_received, isoweek)                                       as week_start,
        count(*)                                                                  as complaints,
        countif(is_timely = false)                                                as untimely,
        countif(company_response in ('Closed with monetary relief',
                                     'Closed with non-monetary relief',
                                     'Closed with relief'))                       as with_relief,
        countif(company_response = 'In progress')                                 as in_progress
    from {{ ref('stg_complaints') }}
    group by 1, 2, 3
)

select
    concat(company, '|', product, '|', cast(w.week_start as string))              as row_key,
    w.*,
    safe_divide(untimely, complaints)                                             as pct_untimely,
    safe_divide(with_relief, complaints)                                          as pct_relief,
    lag(complaints) over (partition by company, product order by w.week_start)    as prev_week_complaints,
    safe_divide(
        complaints - lag(complaints) over (partition by company, product order by w.week_start),
        lag(complaints) over (partition by company, product order by w.week_start)) as wow_change,
    date_add(w.week_start, interval 6 day) <= date_sub(b.max_date, interval 15 day) as is_mature
from weekly w
cross join bounds b
