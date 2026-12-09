-- Prospects: see docs/supabase/migrations/202611231700_prospect_restructure.sql
create table if not exists public.prospects (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    archived_at timestamptz,
    company text not null default '',
    contact_name text not null default '',
    decision_maker text not null default '',
    phone text not null default '',
    alt_phone text,
    email text not null default '',
    street text not null default '',
    city text not null default '',
    state text not null default '',
    zip text not null default '',
    lead_tier text not null default 'C' check (lead_tier in ('A', 'B', 'C', 'D')),
    lead_score numeric,
    score_reasons text not null default '',
    signal text not null default '',
    signal_date date,
    now_open_or_moved text not null default '',
    category text not null default '',
    property_type text not null default '',
    hygiene_focus text not null default '',
    website text not null default '',
    county text not null default '',
    providers_listed text not null default '',
    source text not null default '',
    source_file text not null default '',
    property_verdict text not null default '',
    residential_check text not null default '',
    remote_or_mobile text not null default '',
    shared_address boolean,
    suite_in_address boolean,
    status text not null default 'new',
    scheduled_until timestamptz,
    timezone text not null default 'Unknown',
    transcript jsonb not null default '[]'::jsonb,
    call_log jsonb not null default '[]'::jsonb,
    pipeline_step text,
    pipeline_step_entered_at timestamptz,
    pipeline_status text not null default 'lead' check (
        pipeline_status in (
            'lead', 'conversation', 'site_walk', 'estimate_quote', 'contract_deposit',
            'schedule_mobilize', 'clean', 'inspect', 'invoice_paid', 'follow_up'
        )
    ),
    pipeline_status_updated_at timestamptz,
    pipeline_history jsonb not null default '[]'::jsonb,
    status_history jsonb not null default '[]'::jsonb,
    booked_at timestamptz,
    passed_at timestamptz,
    agent_reserved_name text not null default '',
    agent_reserved_id text not null default ''
);

create table if not exists public.dial_archive (
    id text primary key,
    user_id uuid,
    data jsonb not null check (jsonb_typeof(data) = 'object')
);

create table if not exists public.dialer_metric_daily (
    user_id uuid not null default '00000000-0000-0000-0000-000000000000',
    day date not null,
    metric_key text not null check (
        metric_key in (
            'booked', 'call_later', 'connected', 'disqualified', 'interested',
            'dials', 'failed', 'talk_seconds', 'voicemail'
        )
    ),
    value bigint not null default 0 check (value >= 0),
    primary key (user_id, day, metric_key)
);

create table if not exists public.dialer_metric_totals (
    user_id uuid not null default '00000000-0000-0000-0000-000000000000',
    metric_key text not null check (
        metric_key in (
            'booked', 'call_later', 'connected', 'disqualified', 'interested',
            'dials', 'failed', 'talk_seconds', 'voicemail'
        )
    ),
    value bigint not null default 0 check (value >= 0),
    primary key (user_id, metric_key)
);

create table if not exists public.dialer_sessions (
    id text primary key,
    user_id uuid,
    started_at timestamptz not null,
    ended_at timestamptz,
    data jsonb not null check (jsonb_typeof(data) = 'object')
);

alter table public.dialer_metric_daily
    drop constraint if exists dialer_metric_daily_metric_key_check;
alter table public.dialer_metric_daily
    add constraint dialer_metric_daily_metric_key_check check (
        metric_key in (
            'booked', 'call_later', 'connected', 'disqualified', 'interested',
            'dials', 'failed', 'talk_seconds', 'voicemail'
        )
    );
alter table public.dialer_metric_totals
    drop constraint if exists dialer_metric_totals_metric_key_check;
alter table public.dialer_metric_totals
    add constraint dialer_metric_totals_metric_key_check check (
        metric_key in (
            'booked', 'call_later', 'connected', 'disqualified', 'interested',
            'dials', 'failed', 'talk_seconds', 'voicemail'
        )
    );

alter table public.prospects enable row level security;
alter table public.dial_archive enable row level security;
alter table public.dialer_metric_daily enable row level security;
alter table public.dialer_metric_totals enable row level security;
alter table public.dialer_sessions enable row level security;

create table if not exists public.dialer_settings (
    id text primary key,
    data jsonb not null check (jsonb_typeof(data) = 'object')
);

alter table public.dialer_settings enable row level security;

revoke all on public.prospects from public, anon, authenticated;
revoke all on public.dial_archive from public, anon, authenticated;
revoke all on public.dialer_metric_daily from public, anon, authenticated;
revoke all on public.dialer_metric_totals from public, anon, authenticated;
revoke all on public.dialer_sessions from public, anon, authenticated;
revoke all on public.dialer_settings from public, anon, authenticated;
grant all on public.prospects to service_role;
grant all on public.dial_archive to service_role;
grant all on public.dialer_metric_daily to service_role;
grant all on public.dialer_metric_totals to service_role;
grant all on public.dialer_sessions to service_role;
grant all on public.dialer_settings to service_role;

alter table public.prospects add column if not exists user_id uuid;
alter table public.dial_archive add column if not exists user_id uuid;
alter table public.dialer_sessions add column if not exists user_id uuid;
alter table public.dialer_metric_daily add column if not exists user_id uuid;
alter table public.dialer_metric_totals add column if not exists user_id uuid;
update public.dialer_metric_daily set user_id = '00000000-0000-0000-0000-000000000000' where user_id is null;
update public.dialer_metric_totals set user_id = '00000000-0000-0000-0000-000000000000' where user_id is null;
alter table public.dialer_metric_daily alter column user_id set default '00000000-0000-0000-0000-000000000000';
alter table public.dialer_metric_totals alter column user_id set default '00000000-0000-0000-0000-000000000000';
alter table public.dialer_metric_daily drop constraint if exists dialer_metric_daily_pkey;
alter table public.dialer_metric_totals drop constraint if exists dialer_metric_totals_pkey;
alter table public.dialer_metric_daily add primary key (user_id, day, metric_key);
alter table public.dialer_metric_totals add primary key (user_id, metric_key);

create index if not exists prospects_user_id_idx on public.prospects (user_id);
create index if not exists dial_archive_user_id_idx on public.dial_archive (user_id);
create index if not exists dialer_sessions_user_id_idx on public.dialer_sessions (user_id);

drop policy if exists prospects_own on public.prospects;
drop policy if exists dial_archive_own on public.dial_archive;
drop policy if exists dialer_metric_daily_own on public.dialer_metric_daily;
drop policy if exists dialer_metric_totals_own on public.dialer_metric_totals;
drop policy if exists dialer_sessions_own on public.dialer_sessions;
drop policy if exists dialer_settings_own on public.dialer_settings;
create policy prospects_own on public.prospects for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy dial_archive_own on public.dial_archive for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy dialer_metric_daily_own on public.dialer_metric_daily for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy dialer_metric_totals_own on public.dialer_metric_totals for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy dialer_sessions_own on public.dialer_sessions for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy dialer_settings_own on public.dialer_settings for all to authenticated using (id = auth.uid()::text) with check (id = auth.uid()::text);

grant select, insert, update, delete on public.prospects to authenticated;
grant select, insert, update, delete on public.dial_archive to authenticated;
grant select, insert, update, delete on public.dialer_metric_daily to authenticated;
grant select, insert, update, delete on public.dialer_metric_totals to authenticated;
grant select, insert, update, delete on public.dialer_sessions to authenticated;
grant select, insert, update, delete on public.dialer_settings to authenticated;

drop function if exists public.increment_dialer_metric(text, integer);
drop function if exists public.increment_dialer_metric(text, integer, uuid);
create or replace function public.increment_metric(p_user_id uuid, p_day date, p_metric_key text, p_amount bigint)
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
    if p_user_id is null or p_day is null then
        raise exception 'A user and day are required to increment dialer metrics';
    end if;
    if p_metric_key not in (
        'booked', 'call_later', 'connected', 'disqualified', 'interested',
        'dials', 'failed', 'talk_seconds', 'voicemail'
    ) then
        raise exception 'Unknown dialer metric';
    end if;
    if p_amount is null or p_amount <= 0 then
        raise exception 'Metric increment must be positive';
    end if;

    insert into public.dialer_metric_daily as daily (user_id, day, metric_key, value)
    values (p_user_id, p_day, p_metric_key, p_amount)
    on conflict (user_id, day, metric_key)
    do update set value = daily.value + excluded.value;

    insert into public.dialer_metric_totals as totals (user_id, metric_key, value)
    values (p_user_id, p_metric_key, p_amount)
    on conflict (user_id, metric_key)
    do update set value = totals.value + excluded.value;
end;
$$;

revoke all on function public.increment_metric(uuid, date, text, bigint) from public, anon, authenticated;
grant execute on function public.increment_metric(uuid, date, text, bigint) to service_role;

create or replace view public.prospects_view as
select
    p.*,
    case when p.signal_date is null then null::integer else (current_date - p.signal_date)::integer end as days_since_signal
from public.prospects p;

-- Organizations and team membership (full copy in migrations/202611232200_org_structure.sql).

create table if not exists public.organizations (
    id uuid primary key default gen_random_uuid(),
    name text not null default '',
    created_at timestamptz not null default now()
);

create table if not exists public.profiles (
    user_id uuid primary key,
    email text not null default '',
    display_name text not null default '',
    updated_at timestamptz not null default now()
);

create table if not exists public.org_members (
    id uuid primary key default gen_random_uuid(),
    org_id uuid not null references public.organizations (id) on delete cascade,
    user_id uuid,
    role text not null check (role in ('owner', 'manager', 'rep')),
    status text not null default 'active' check (status in ('active', 'invited', 'disabled')),
    invited_email text not null default '',
    created_at timestamptz not null default now(),
    joined_at timestamptz
);

create unique index if not exists org_members_active_user_idx
    on public.org_members (user_id)
    where status = 'active' and user_id is not null;

create unique index if not exists org_members_org_invited_email_idx
    on public.org_members (org_id, lower(invited_email))
    where status = 'invited' and invited_email <> '';

create table if not exists public.dialer_presence (
    user_id uuid primary key,
    org_id uuid not null,
    last_seen_at timestamptz not null default now(),
    running boolean not null default false,
    paused boolean not null default false,
    stage text not null default 'idle',
    active_lead_id text not null default '',
    in_flight_count integer not null default 0 check (in_flight_count >= 0),
    app_today_date date not null default (timezone('utc', now()))::date,
    app_today_seconds integer not null default 0 check (app_today_seconds >= 0),
    app_week_key text not null default '',
    app_week_seconds integer not null default 0 check (app_week_seconds >= 0),
    app_month_key text not null default '',
    app_month_seconds integer not null default 0 check (app_month_seconds >= 0),
    app_session_seconds integer not null default 0 check (app_session_seconds >= 0),
    app_session_started_at timestamptz
);

create index if not exists org_members_org_id_idx on public.org_members (org_id);
create index if not exists dialer_presence_org_id_idx on public.dialer_presence (org_id);

alter table public.organizations enable row level security;
alter table public.profiles enable row level security;
alter table public.org_members enable row level security;
alter table public.dialer_presence enable row level security;

revoke all on public.organizations from public, anon, authenticated;
revoke all on public.profiles from public, anon, authenticated;
revoke all on public.org_members from public, anon, authenticated;
revoke all on public.dialer_presence from public, anon, authenticated;

grant all on public.organizations to service_role;
grant all on public.profiles to service_role;
grant all on public.org_members to service_role;
grant all on public.dialer_presence to service_role;

create table if not exists public.dial_records_snapshots (
    user_id uuid primary key,
    saved jsonb not null default '[]'::jsonb check (jsonb_typeof(saved) = 'array')
);

alter table public.dial_records_snapshots enable row level security;
revoke all on public.dial_records_snapshots from public, anon, authenticated;
grant all on public.dial_records_snapshots to service_role;
