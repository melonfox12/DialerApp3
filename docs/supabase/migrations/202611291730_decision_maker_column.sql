-- Rename office_manager to decision_maker on prospects (label + CSV: Decision maker).

do $$
begin
    if exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'prospects'
          and column_name = 'office_manager'
    ) and not exists (
        select 1
        from information_schema.columns
        where table_schema = 'public'
          and table_name = 'prospects'
          and column_name = 'decision_maker'
    ) then
        alter table public.prospects rename column office_manager to decision_maker;
    end if;
end $$;