-- Fails if the district totals do not match the clinic table.
select *
from (select sum(clinics) as n, sum(high_clinics + medium_clinics + low_clinics + no_number_clinics) as by_label
      from {{ ref('fct_district_quality') }}) as d
cross join (select count(*) as n from {{ ref('fct_facility_quality') }}) as f
where d.n <> f.n or d.by_label <> f.n
