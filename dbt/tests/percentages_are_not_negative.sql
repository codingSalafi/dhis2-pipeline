-- Fails if any percentage is below zero, which is impossible.
select *
from {{ ref('fct_district_coverage') }}
where coverage_pct < 0 or reporting_pct < 0
