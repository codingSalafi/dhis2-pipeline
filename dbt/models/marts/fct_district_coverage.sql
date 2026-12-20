-- One row per district, year and coverage indicator, with warning flags.
-- Answers: which districts are behind, and how far can we trust the number?
with values as (
    select * from {{ ref('stg_analytics_values') }}
    where is_whole_year
),

districts as (
    select * from {{ ref('stg_org_units') }}
    where level_name = 'District' and not is_practice
),

coverage as (
    select org_unit_id, year, source_id as indicator_id, value as coverage_pct
    from values
    where value_type = 'indicator'
),

-- We only have the Child Health form's reporting rate so far. It matches the
-- immunisation indicators; antenatal care uses another form, so it gets none.
child_health_reporting as (
    select v.org_unit_id, v.year, v.value as reporting_pct
    from values as v
    join {{ ref('stg_data_sets') }} as f on f.data_set_id = v.source_id
    where v.value_type = 'reporting_rate' and f.data_set_name = 'Child Health'
)

select
    d.org_unit_id                         as district_id,
    d.org_unit_name                       as district_name,
    c.year,
    i.indicator_id,
    i.indicator_name,
    i.programme,
    c.coverage_pct,
    r.reporting_pct,
    c.coverage_pct > 100                  as is_over_100,
    r.reporting_pct < {{ var('low_reporting_pct') }} as is_low_reporting
from coverage as c
join districts as d on d.org_unit_id = c.org_unit_id
join {{ ref('stg_indicators') }} as i on i.indicator_id = c.indicator_id
left join child_health_reporting as r
    on r.org_unit_id = c.org_unit_id
   and r.year = c.year
   and i.programme = 'Child immunisation'
