{{ config(
    materialized='incremental',
    unique_key='complaint_id',
    incremental_strategy='merge',
    partition_by={'field': 'date_received', 'data_type': 'date', 'granularity': 'month'},
    cluster_by=['product', 'company'],
    on_schema_change='fail',
    post_hook="delete from {{ this }} where date_received < date_sub(current_date(), interval 24 month)"
) }}

-- Typed, deduplicated complaints. Each run writes only rows that are new or whose content changed
-- (change data capture from a full daily snapshot), keyed on complaint_id.

with src as (
    select
        safe_cast(complaint_id as int64)                            as complaint_id,
        safe.parse_date('%Y-%m-%d', date_received)                  as date_received,
        nullif(trim(product), '')                                   as product,
        nullif(trim(sub_product), '')                               as sub_product,
        nullif(trim(issue), '')                                     as issue,
        nullif(trim(sub_issue), '')                                 as sub_issue,
        nullif(trim(company_public_response), '')                   as company_public_response,
        nullif(trim(company), '')                                   as company,
        nullif(trim(state), '')                                     as state,
        nullif(trim(zip_code), '')                                  as zip_code,
        nullif(trim(tags), '')                                      as tags,
        nullif(trim(submitted_via), '')                             as submitted_via,
        safe.parse_date('%Y-%m-%d', date_sent_to_company)           as date_sent_to_company,
        nullif(trim(company_response), '')                          as company_response,
        case trim(timely_response) when 'Yes' then true when 'No' then false end as is_timely,
        safe.parse_date('%Y-%m-%d', snapshot_date)                  as snapshot_date
    from {{ source('bronze', 'raw_complaints') }}
),

hashed as (
    select
        *,
        to_hex(md5(to_json_string(struct(
            product, sub_product, issue, sub_issue, company_public_response, company, state,
            zip_code, tags, submitted_via, date_sent_to_company, company_response, is_timely
        )))) as row_hash
    from src
)

{% if is_incremental() %}

select
    h.*,
    coalesce(t.first_seen_date, h.snapshot_date) as first_seen_date,
    h.snapshot_date                              as last_changed_date
from hashed h
left join {{ this }} t using (complaint_id)
where t.complaint_id is null          -- new complaint
   or t.row_hash != h.row_hash        -- existing complaint whose content changed

{% else %}

select
    h.*,
    h.snapshot_date as first_seen_date,
    h.snapshot_date as last_changed_date
from hashed h

{% endif %}
