-- Pipeline card fields (decision maker title, direct line, project, turnover, scope notes).
alter table public.prospects
  add column if not exists decision_maker_title text not null default '',
  add column if not exists direct_line text not null default '',
  add column if not exists project_name text not null default '',
  add column if not exists expected_turnover_date date,
  add column if not exists scope_notes text not null default '';