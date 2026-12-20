-- Fails if a clinic with no numbers, a Low label or a failed check is missing from the call list.
select q.facility_id, q.facility_name, q.trust_label
from {{ ref('fct_facility_quality') }} as q
left join {{ ref('fct_clinic_followup') }} as f using (facility_id)
where f.facility_id is null
  and (q.trust_label in ('No numbers', 'Low') or q.passed_odd_month is false or q.passed_penta is false)
