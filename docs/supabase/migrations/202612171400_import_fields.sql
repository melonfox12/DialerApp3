-- Preserve unmapped CSV columns per prospect (json object keyed by slug).
alter table public.prospects
  add column if not exists import_fields jsonb not null default '{}'::jsonb;