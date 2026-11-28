{{ config(
    materialized='table',
    partition_by={'field': 'week_start', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['product', 'issue']
) }}

-- Week-over-baseline surge detection per product x issue.
-- z = (this week - mean of previous 8 weeks) / stddev of previous 8 weeks.
-- Flagged only on mature weeks, with enough history and volume to avoid noise on tiny counts.

with bounds as (
    select max(date_received) as max_date from {{ ref('stg_complaints') }}
),

weekly as (
    select
        product,
        issue,
        date_trunc(date_received, isoweek) as week_start,
        count(*)                           as complaints
    from {{ ref('stg_complaints') }}
    group by 1, 2, 3
),

stats as (
    select
        *,
        avg(complaints)    over w8 as baseline_mean,
        stddev(complaints) over w8 as baseline_std,
        count(*)           over w8 as baseline_weeks
    from weekly
    window w8 as (partition by product, issue order by week_start rows between 8 preceding and 1 preceding)
)

select
    concat(product, '|', coalesce(issue, '(none)'), '|', cast(s.week_start as string))  as row_key,
    s.*,
    safe_divide(complaints - baseline_mean, nullif(baseline_std, 0))                     as z_score,
    date_add(s.week_start, interval 6 day) <= date_sub(b.max_date, interval 15 day)      as is_mature,
    (
        date_add(s.week_start, interval 6 day) <= date_sub(b.max_date, interval 15 day)
        and baseline_weeks >= 6
        and complaints >= 25
        and safe_divide(complaints - baseline_mean, nullif(baseline_std, 0)) > 3
    )                                                                                     as is_surge
from stats s
cross join bounds b
