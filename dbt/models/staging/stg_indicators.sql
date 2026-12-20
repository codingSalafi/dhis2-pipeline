-- One row per coverage indicator, grouped into the programme it belongs to.
select
    id          as indicator_id,
    trim(name)  as indicator_name,
    -- In this demo, antenatal care indicators all start with ANC.
    case when name like 'ANC%' then 'Antenatal care' else 'Child immunisation' end as programme
from {{ source('dhis2', 'indicators') }}
