{{ config(materialized='view') }}

-- Analysis-ready complaint facts for the API. A view over silver, so it adds no storage.
-- AI labels (root cause, severity, regulatory flag) exist only for the classified narrative sample.
select
    complaint_id,
    c.date_received,
    date_trunc(c.date_received, isoweek)                              as week_start,
    c.product,
    c.sub_product,
    c.issue,
    c.sub_issue,
    c.company,
    c.state,
    c.submitted_via,
    c.company_response,
    c.is_timely,
    c.company_response in ('Closed with monetary relief',
                         'Closed with non-monetary relief',
                         'Closed with relief')                      as got_relief,
    date_diff(c.date_sent_to_company, c.date_received, day)             as days_to_company,
    c.first_seen_date,
    c.last_changed_date,
    l.root_cause,
    l.severity,
    l.regulatory_flag
from {{ ref('stg_complaints') }} c
left join {{ ref('complaint_labels') }} l using (complaint_id)
