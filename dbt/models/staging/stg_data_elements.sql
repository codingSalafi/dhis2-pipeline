-- One row per thing that is counted.
select
    id          as data_element_id,
    trim(name)  as data_element_name
from {{ source('dhis2', 'data_elements') }}
