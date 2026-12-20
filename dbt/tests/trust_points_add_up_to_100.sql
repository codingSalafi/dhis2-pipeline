-- Fails if someone changes the points and they no longer add up to 100.
select 1 as problem
where {{ var('points_filled') }} + {{ var('points_received') }}
    + {{ var('points_no_odd_month') }} + {{ var('points_penta') }} <> 100
