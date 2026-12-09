-- pipeline_status: ten-step job lifecycle (replaces disposition placeholder columns on pipeline_step).
-- Backfill maps legacy pipeline_step values:
--   new, no_answer, dialed, step_new → lead
--   follow_up, call_1, email_*, linkedin_*, call_2/3, any_channel, qualified → conversation
--   booked → site_walk
--   unmappable / null → lead

begin;

alter table public.prospects
    add column if not exists pipeline_status text;

alter table public.prospects
    add column if not exists pipeline_status_updated_at timestamptz;

update public.prospects
set pipeline_status = case coalesce(nullif(trim(pipeline_step), ''), '')
    when 'new' then 'lead'
    when 'no_answer' then 'lead'
    when 'dialed' then 'lead'
    when 'step_new' then 'lead'
    when 'follow_up' then 'conversation'
    when 'call_1' then 'conversation'
    when 'email_1' then 'conversation'
    when 'linkedin_add' then 'conversation'
    when 'call_2' then 'conversation'
    when 'email_2' then 'conversation'
    when 'linkedin_message' then 'conversation'
    when 'call_3' then 'conversation'
    when 'email_3' then 'conversation'
    when 'any_channel' then 'conversation'
    when 'qualified' then 'conversation'
    when 'booked' then 'site_walk'
    when 'lead' then 'lead'
    when 'conversation' then 'conversation'
    when 'site_walk' then 'site_walk'
    when 'estimate_quote' then 'estimate_quote'
    when 'contract_deposit' then 'contract_deposit'
    when 'schedule_mobilize' then 'schedule_mobilize'
    when 'clean' then 'clean'
    when 'inspect' then 'inspect'
    when 'invoice_paid' then 'invoice_paid'
    when 'follow_up' then 'follow_up'
    else 'lead'
end
where pipeline_status is null;

update public.prospects
set pipeline_status = 'lead'
where pipeline_status is null;

update public.prospects
set pipeline_status_updated_at = coalesce(pipeline_step_entered_at, updated_at, now())
where pipeline_status_updated_at is null;

alter table public.prospects
    alter column pipeline_status set default 'lead';

alter table public.prospects
    alter column pipeline_status set not null;

alter table public.prospects drop constraint if exists prospects_pipeline_status_check;

alter table public.prospects
    add constraint prospects_pipeline_status_check check (
        pipeline_status in (
            'lead',
            'conversation',
            'site_walk',
            'estimate_quote',
            'contract_deposit',
            'schedule_mobilize',
            'clean',
            'inspect',
            'invoice_paid',
            'follow_up'
        )
    );

create index if not exists prospects_pipeline_status_idx on public.prospects (user_id, pipeline_status);

-- Migrate booked dispositions on call_log / last_call_disposition fields are app-level on import;
-- RLS unchanged: authenticated users still read/write their own prospect rows.

commit;