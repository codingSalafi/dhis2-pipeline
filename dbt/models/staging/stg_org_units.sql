-- One row per place, with tidy names and the district it belongs to.
with recursive source as (
    select * from {{ source('dhis2', 'org_units') }}
),

-- Walk down the tree from the country, carrying each district's id to every place below it.
tree as (
    select id, null::text as district_id
    from source
    where level = 1

    union all

    select child.id,
           case when child.level = 2 then child.id else tree.district_id end
    from source as child
    join tree on child.parent_id = tree.id
)

select
    source.id                       as org_unit_id,
    trim(source.name)               as org_unit_name,   -- two names came with extra spaces
    source.level,
    -- Level names as the DHIS2 demo server defines them.
    case source.level
        when 1 then 'National'
        when 2 then 'District'
        when 3 then 'Chiefdom'
        when 4 then 'Facility'
        else 'Level ' || source.level   -- practice areas go deeper than the real country
    end                             as level_name,
    source.parent_id,
    tree.district_id,
    trim(district.name)             as district_name,
    -- Mark, don't delete: practice entries stay here and are left out in the marts.
    coalesce(district.name like '%(Practice)%', false) as is_practice
from source
left join tree on tree.id = source.id
left join source as district on district.id = tree.district_id
