-- The health officer's call list: one row per clinic that needs a follow-up, with the reasons.
-- Priority 1 = its numbers look wrong, 2 = it sent very few forms or none, 3 = its forms arrive empty.
with reasons as (
    select facility_id, 1 as priority, 'Unusual month: ' || odd_months || ' month(s) far above its usual' as reason
    from {{ ref('fct_facility_quality') }} where passed_odd_month is false
    union all
    select facility_id, 1, 'More Penta 3 than Penta 1 doses over the year (' || penta3_doses || ' vs ' || penta1_doses || ')'
    from {{ ref('fct_facility_quality') }} where passed_penta is false
    union all
    select facility_id, 2, 'Low trust score: ' || trust_score
    from {{ ref('fct_facility_quality') }} where trust_label = 'Low'
    union all
    select facility_id, 2, 'Sent none of its ' || months_expected || ' expected forms'
    from {{ ref('fct_facility_quality') }} where months_received = 0 and trust_label = 'No numbers'
    union all
    select facility_id, 3, 'Sent ' || months_received || ' of ' || months_expected || ' forms, none with dose numbers'
    from {{ ref('fct_facility_quality') }} where trust_label = 'No numbers' and months_received > 0
)

select
    q.facility_id,
    q.facility_name,
    q.district_name,
    q.year,
    q.trust_label,
    q.trust_score,
    min(r.priority)                                     as priority,
    string_agg(r.reason, '; ' order by r.priority, r.reason) as reasons
from reasons as r
join {{ ref('fct_facility_quality') }} as q using (facility_id)
group by q.facility_id, q.facility_name, q.district_name, q.year, q.trust_label, q.trust_score
