{{ config(materialized='view') }}

-- Analysis-ready complaint facts for the API. A view over silver, so it adds no storage.
-- AI labels are joined in once the classifier writes silver.ai_labels.
select
    complaint_id,
    date_received,
    date_trunc(date_received, isoweek)                              as week_start,
    product,
    sub_product,
    issue,
    sub_issue,
    company,
    state,
    submitted_via,
    company_response,
    is_timely,
    company_response in ('Closed with monetary relief',
                         'Closed with non-monetary relief',
                         'Closed with relief')                      as got_relief,
    date_diff(date_sent_to_company, date_received, day)             as days_to_company,
    first_seen_date,
    last_changed_date
from {{ ref('stg_complaints') }}
