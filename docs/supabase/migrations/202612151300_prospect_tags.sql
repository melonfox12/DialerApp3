alter table public.prospects
  add column if not exists town text not null default '',
  add column if not exists buyer_type text not null default '';