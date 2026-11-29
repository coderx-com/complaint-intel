{{ config(materialized='table', cluster_by=['company']) }}

-- Root-cause mix per company over AI-labeled narratives.
select
    concat(company, '|', root_cause)                                as row_key,
    company,
    root_cause,
    count(*)                                                        as complaints,
    avg(severity)                                                   as avg_severity,
    avg(if(regulatory_flag, 1, 0))                                  as pct_flagged,
    sum(count(*)) over (partition by company)                       as company_labeled
from {{ ref('complaint_labels') }}
group by company, root_cause
