-- One row = one thing that is counted, such as "Measles doses given".
create table if not exists raw.data_elements (
    id         text primary key,
    name       text not null,
    loaded_at  timestamptz not null default now()
);
