-- Fails if any clinic breaks a rule we approved.
select *
from {{ ref('fct_facility_quality') }}
where trust_score not between 0 and 100
   or (months_with_numbers = 0) <> (trust_score is null)
   or (trust_label = 'High' and (passed_odd_month is false or passed_penta is false))
   or (trust_label = 'High' and trust_score < {{ var('high_score') }})
