-- Fails if any clinic has more than one row for the same month.
select facility_id, month, count(*) as copies
from {{ ref('fct_facility_month') }}
group by facility_id, month
having count(*) > 1
