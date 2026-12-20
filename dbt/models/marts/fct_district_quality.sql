-- One row per district per year: measles coverage next to how many of its clinics we can trust.
with labels as (
    select
        district_id,
        district_name,
        year,
        count(*)                                              as clinics,
        count(*) filter (where trust_label = 'High')          as high_clinics,
        count(*) filter (where trust_label = 'Medium')        as medium_clinics,
        count(*) filter (where trust_label = 'Low')           as low_clinics,
        count(*) filter (where trust_label = 'No numbers')    as no_number_clinics,
        round(100.0 * count(*) filter (where trust_label <> 'No numbers') / count(*), 1) as pct_clinics_with_numbers
    from {{ ref('fct_facility_quality') }}
    group by district_id, district_name, year
)

select
    l.*,
    c.coverage_pct   as measles_coverage_pct,
    c.reporting_pct  as forms_received_pct
from labels as l
left join {{ ref('fct_district_coverage') }} as c
    on c.district_id = l.district_id
   and c.year = l.year
   and c.indicator_name = 'Measles Coverage <1y'
