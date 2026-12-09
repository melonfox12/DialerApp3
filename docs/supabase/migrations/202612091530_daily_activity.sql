-- Daily activity log: append-only events from disposition/booking writes.
-- Counting rules live only in shared/activity_rules.py (app computes all stats).

create table if not exists public.activity_events (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    prospect_id uuid not null,
    kind text not null check (
        kind in (
            'callback_scheduled',
            'walk_booked',
            'walk_rescheduled',
            'walk_cancelled',
            'walk_completed'
        )
    ),
    occurred_at timestamptz not null,
    counts_for_stats boolean not null default true,
    disposition text not null default '',
    scheduled_until timestamptz,
    call_log_id text not null default '',
    source text not null default 'app'
);

create index if not exists activity_events_user_day_idx
    on public.activity_events (user_id, occurred_at desc);
create index if not exists activity_events_prospect_idx
    on public.activity_events (user_id, prospect_id, occurred_at);

alter table public.activity_events enable row level security;
drop policy if exists activity_events_own on public.activity_events;
create policy activity_events_own on public.activity_events
    for all to authenticated
    using (user_id = auth.uid())
    with check (user_id = auth.uid());
grant select, insert on public.activity_events to authenticated;
grant all on public.activity_events to service_role;