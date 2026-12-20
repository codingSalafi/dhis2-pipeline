-- Superset's own login: it may read the clean tables in "marts" and nothing else.
do $$ begin
    if not exists (select from pg_roles where rolname = 'superset_reader') then
        create role superset_reader login;
    end if;
end $$;
grant connect on database dhis2 to superset_reader;
grant usage on schema marts to superset_reader;
grant select on all tables in schema marts to superset_reader;
