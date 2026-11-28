-- Fails if the latest ingest run's loaded row count differs from what is actually in bronze.
with m as (
    select rows_loaded
    from {{ source('bronze', 'load_manifest') }}
    where status = 'ok'
    qualify row_number() over (order by loaded_at desc) = 1
),
b as (
    select count(*) as n from {{ source('bronze', 'raw_complaints') }}
)
select m.rows_loaded, b.n
from m cross join b
where m.rows_loaded != b.n
