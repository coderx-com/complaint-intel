{{ config(severity='warn') }}
-- Data-quality finding, not a pipeline failure: complaints forwarded to the company before they were received.
select complaint_id, date_received, date_sent_to_company
from {{ ref('stg_complaints') }}
where date_sent_to_company < date_received
