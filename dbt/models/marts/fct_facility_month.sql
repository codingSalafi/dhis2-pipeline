-- One row per clinic per month: was the Child Health form expected, did it arrive,
-- and how many doses did it report?
with monthly as (
    select v.org_unit_id, v.period, v.value_type, e.data_element_name, v.value
    from {{ ref('stg_analytics_values') }} as v
    left join {{ ref('stg_data_elements') }} as e on e.data_element_id = v.source_id
    where not v.is_whole_year
),

-- Turn several rows per clinic-month into one row with a column for each figure.
pivoted as (
    select
        org_unit_id,
        period,
        max(value) filter (where value_type = 'expected_reports')            as expected_reports,
        max(value) filter (where value_type = 'actual_reports')              as actual_reports,
        max(value) filter (where value_type = 'actual_reports_on_time')      as on_time_reports,
        max(value) filter (where data_element_name = 'BCG doses given')      as bcg_doses,
        max(value) filter (where data_element_name = 'Penta1 doses given')   as penta1_doses,
        max(value) filter (where data_element_name = 'Penta3 doses given')   as penta3_doses,
        max(value) filter (where data_element_name = 'Measles doses given')  as measles_doses
    from monthly
    group by org_unit_id, period
)

select
    f.org_unit_id                          as facility_id,
    f.org_unit_name                        as facility_name,
    f.district_id,
    f.district_name,
    to_date(p.period, 'YYYYMM')            as month,
    coalesce(p.expected_reports, 0) > 0    as was_expected,
    coalesce(p.actual_reports, 0) > 0      as was_received,
    coalesce(p.on_time_reports, 0) > 0     as was_on_time,
    p.bcg_doses,
    p.penta1_doses,
    p.penta3_doses,
    p.measles_doses,
    coalesce(p.bcg_doses, p.penta1_doses, p.penta3_doses, p.measles_doses) is not null as has_doses
from pivoted as p
join {{ ref('stg_org_units') }} as f on f.org_unit_id = p.org_unit_id
where f.level_name = 'Facility' and not f.is_practice
