{{ config(materialized='view') }}

-- Archived complaint narratives, one row per complaint. A view, so it adds no BigQuery storage.
select
    safe_cast(complaint_id as int64)                                   as complaint_id,
    safe.parse_date('%Y-%m-%d', date_received)                         as date_received,
    nullif(trim(product), '')                                          as product,
    nullif(trim(issue), '')                                            as issue,
    nullif(trim(company), '')                                          as company,
    narrative,
    array_length(split(regexp_replace(trim(narrative), r'\s+', ' '), ' ')) as word_count,
    div(length(narrative) - length(replace(narrative, 'XXXX', '')), 4)  as redaction_count,
    source_file
from {{ source('bronze', 'raw_narratives') }}
qualify row_number() over (partition by complaint_id order by source_file desc) = 1
