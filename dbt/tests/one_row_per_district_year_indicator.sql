-- Fails if any district, year and indicator appears more than once.
select district_id, year, indicator_id, count(*) as copies
from {{ ref('fct_district_coverage') }}
group by district_id, year, indicator_id
having count(*) > 1
