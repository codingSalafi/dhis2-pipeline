-- The assistant's own login. It may read the clean tables in "marts" and nothing else,
-- every transaction is read-only, and no query may run longer than 5 seconds.
do $$ begin
    if not exists (select from pg_roles where rolname = 'assistant_reader') then
        create role assistant_reader login;
    end if;
end $$;
alter role assistant_reader set default_transaction_read_only = on;
alter role assistant_reader set statement_timeout = '5s';
alter role assistant_reader set search_path = marts;
revoke all on schema public from assistant_reader;
grant connect on database dhis2 to assistant_reader;
grant usage on schema marts to assistant_reader;
grant select on all tables in schema marts to assistant_reader;
