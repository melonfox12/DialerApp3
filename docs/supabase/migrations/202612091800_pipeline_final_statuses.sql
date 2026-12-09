-- Final ten pipeline statuses, next-action columns, walk/quote timestamps, lost_reason.
-- Safe to re-run: IF NOT EXISTS / DROP CONSTRAINT IF EXISTS only.

begin;

-- Remap legacy pipeline_status keys before constraint swap.
update public.prospects
set pipeline_status = case pipeline_status
    when 'conversation' then 'lead'
    when 'site_walk' then 'site_walk_booked'
    when 'estimate_quote' then 'estimating'
    else pipeline_status
end
where pipeline_status in ('conversation', 'site_walk', 'estimate_quote');

alter table public.prospects drop constraint if exists prospects_pipeline_status_check;

alter table public.prospects
    add constraint prospects_pipeline_status_check check (
        pipeline_status in (
            'lead',
            'site_walk_booked',
            'estimating',
            'quote_sent',
            'contract_deposit',
            'schedule_mobilize',
            'clean',
            'inspect',
            'invoice_paid',
            'follow_up'
        )
    );

alter table public.prospects
    add column if not exists next_action text;

update public.prospects
set next_action = 'Book the site walk'
where next_action is null;

alter table public.prospects
    alter column next_action set default 'Book the site walk';

alter table public.prospects
    alter column next_action set not null;

alter table public.prospects
    add column if not exists next_action_date date;

alter table public.prospects
    add column if not exists next_action_time time;

alter table public.prospects
    add column if not exists next_action_set_manually boolean not null default false;

alter table public.prospects
    add column if not exists site_walk_at timestamptz;

alter table public.prospects
    add column if not exists site_walk_completed_at timestamptz;

alter table public.prospects
    add column if not exists quote_sent_at timestamptz;

alter table public.prospects
    add column if not exists lost_reason text;

alter table public.prospects
    add column if not exists job_start_date date;

alter table public.prospects
    add column if not exists clean_last_day date;

alter table public.prospects
    add column if not exists payment_terms_days integer;

commit;