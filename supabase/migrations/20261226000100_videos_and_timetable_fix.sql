-- Run AFTER 20261226000000_security_fix.sql.
-- The app stores videos in column b2_key. The original SQL file had "url" instead.
begin;

alter table videos add column if not exists b2_key text;
alter table videos add column if not exists subject text;
do $$
begin
  if exists (select 1 from information_schema.columns
             where table_name = 'videos' and column_name = 'url') then
    alter table videos alter column url drop not null;
  end if;
end $$;

-- Videos that were saved with a key in "url" get it copied to b2_key.
update videos set b2_key = url where b2_key is null and url like 'videos/%';

commit;
