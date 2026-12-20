-- Raw layer: data exactly as DHIS2 gave it to us. Never edit it by hand.
-- No foreign keys on purpose: raw tables must accept imperfect data,
-- and we check it in the next layer.
create schema if not exists raw;

-- One row = one place (country, district, chiefdom or facility).
create table if not exists raw.org_units (
    id         text primary key,
    name       text not null,
    level      integer not null,
    parent_id  text,                       -- the place it belongs to; empty for the country
    loaded_at  timestamptz not null default now()
);

-- One row = one reporting form.
create table if not exists raw.data_sets (
    id          text primary key,
    name        text not null,
    period_type text not null,             -- how often it is sent in
    field_count integer not null,
    loaded_at   timestamptz not null default now()
);

-- One row = one coverage indicator.
create table if not exists raw.indicators (
    id         text primary key,
    name       text not null,
    loaded_at  timestamptz not null default now()
);

-- One row = one number: what, where, when, value.
create table if not exists raw.analytics_values (
    dx_id       text not null,             -- what: an indicator, or <form id>.REPORTING_RATE
    org_unit_id text not null,             -- where
    period      text not null,             -- when: 2025, or 202503 for March 2025
    value       numeric not null,
    loaded_at   timestamptz not null default now(),
    primary key (dx_id, org_unit_id, period)
);
