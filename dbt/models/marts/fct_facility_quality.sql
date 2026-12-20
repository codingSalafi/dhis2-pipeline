-- One row per clinic per year: how far can its reports be trusted?
-- Points and cut-offs are set in dbt_project.yml.
with expected_months as (
    select *, extract(year from month)::integer as year
    from {{ ref('fct_facility_month') }}
    where was_expected
),

-- One row per clinic, month and vaccine, so every vaccine gets the same check.
doses as (
    select m.facility_id, m.year, m.month, d.vaccine, d.doses
    from expected_months as m
    cross join lateral (values
        ('BCG', m.bcg_doses), ('Penta 1', m.penta1_doses),
        ('Penta 3', m.penta3_doses), ('Measles', m.measles_doses)
    ) as d(vaccine, doses)
    where d.doses is not null
),

-- The median is the middle value, so one huge month does not change what counts as usual.
usual as (
    select facility_id, year, vaccine,
           percentile_cont(0.5) within group (order by doses) as usual_doses,
           count(*) >= {{ var('odd_month_min_months') }}       as has_enough_months
    from doses
    group by facility_id, year, vaccine
),

odd_months as (
    select d.facility_id, d.year,
           bool_or(u.has_enough_months) as can_check_odd,
           count(distinct d.month) filter (
               where u.has_enough_months
                 and d.doses > {{ var('odd_month_times') }} * u.usual_doses
                 and d.doses - u.usual_doses >= {{ var('odd_month_min_extra') }}
           ) as odd_months
    from doses as d
    join usual as u using (facility_id, year, vaccine)
    group by d.facility_id, d.year
),

clinic_year as (
    select
        facility_id, year,
        max(facility_name)                   as facility_name,
        max(district_id)                     as district_id,
        max(district_name)                   as district_name,
        count(*)                             as months_expected,
        count(*) filter (where was_received) as months_received,
        count(*) filter (where has_doses)    as months_with_numbers,
        sum(penta1_doses)                    as penta1_doses,
        sum(penta3_doses)                    as penta3_doses
    from expected_months
    group by facility_id, year
),

-- true = passed, false = failed, empty = could not be checked
checks as (
    select c.*,
           coalesce(o.odd_months, 0)                                          as odd_months,
           case when o.can_check_odd then o.odd_months = 0 end                as passed_odd_month,
           c.penta3_doses <= c.penta1_doses                                   as passed_penta
    from clinic_year as c
    left join odd_months as o using (facility_id, year)
),

points as (
    select *,
        {{ var('points_filled') }}::numeric   * months_with_numbers / months_expected
        + {{ var('points_received') }}::numeric * months_received     / months_expected
        + case when passed_odd_month then {{ var('points_no_odd_month') }} else 0 end
        + case when passed_penta     then {{ var('points_penta') }}        else 0 end   as earned,
        -- A check that could not be done is left out of the total.
        {{ var('points_filled') }} + {{ var('points_received') }}
        + case when passed_odd_month is null then 0 else {{ var('points_no_odd_month') }} end
        + case when passed_penta     is null then 0 else {{ var('points_penta') }}        end as possible
    from checks
),

scored as (
    select *,
        -- No numbers means no score: missing data is not the same as bad data.
        case when months_with_numbers > 0 then round(100 * earned / possible) end as trust_score
    from points
)

select
    facility_id, facility_name, district_id, district_name, year,
    months_expected, months_received, months_with_numbers, odd_months,
    penta1_doses, penta3_doses, passed_odd_month, passed_penta,
    trust_score,
    case
        when trust_score is null then 'No numbers'
        when trust_score < {{ var('medium_score') }} then 'Low'
        when trust_score < {{ var('high_score') }} then 'Medium'
        -- A failed check caps the label at Medium until someone looks into it.
        when passed_odd_month is false or passed_penta is false then 'Medium'
        else 'High'
    end as trust_label
from scored
