-- One row per number, labelled with what kind of number it is.
select
    v.dx_id,
    case
        when v.dx_id like '%.%' then lower(split_part(v.dx_id, '.', 2))   -- e.g. reporting_rate, actual_reports
        when e.id is not null then 'data_element'
        else 'indicator'
    end                              as value_type,
    split_part(v.dx_id, '.', 1)      as source_id,     -- the indicator, data element or form id
    v.org_unit_id,
    v.period,
    left(v.period, 4)::integer       as year,
    length(v.period) = 4             as is_whole_year,
    v.value
from {{ source('dhis2', 'analytics_values') }} as v
left join {{ source('dhis2', 'data_elements') }} as e on e.id = v.dx_id
