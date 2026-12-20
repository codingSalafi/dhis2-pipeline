-- Fails if any clinic is scored twice for the same year.
select facility_id, year, count(*) as copies
from {{ ref('fct_facility_quality') }}
group by facility_id, year
having count(*) > 1
