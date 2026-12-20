-- One row per reporting form.
select
    id           as data_set_id,
    trim(name)   as data_set_name,
    period_type,
    field_count
from {{ source('dhis2', 'data_sets') }}
