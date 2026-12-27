-- One-time wipe of test data at 00:00 IST on 28 Dec 2026. Run in the Supabase SQL Editor.
-- EDIT the email list below: these accounts are KEPT. Every other account is deleted.
create extension if not exists pg_cron;

create or replace function public.wipe_test_data() returns void
language plpgsql security definer set search_path = public as $$
declare
  keep text[] := array['your-teacher-email@example.com'];   -- lowercase, comma separated
begin
  perform cron.unschedule('wipe-test-data');              -- never runs a second time
  if current_date > date '2026-12-28' then return; end if;
  if not exists (select 1 from auth.users u join profiles p on p.id = u.id
                 where p.role = 'teacher' and lower(u.email) = any(keep)) then
    raise exception 'No teacher account is in the keep list. Nothing was deleted.';
  end if;

  delete from test_sets where true;
  delete from attempt_answers where true;
  delete from scores where true;
  delete from questions where true;
  delete from downloads where true;
  delete from pdfs where true;
  delete from videos where true;
  delete from notices where true;
  delete from fees where true;
  delete from attendance where true;
  delete from subjects where true;
  delete from auth.users where email is null or not (lower(email) = any(keep));
end $$;

revoke all on function public.wipe_test_data() from public, anon, authenticated, service_role;

-- 18:30 UTC on 27 Dec = 00:00 IST on 28 Dec
select cron.schedule('wipe-test-data', '30 18 27 12 *', 'select public.wipe_test_data()');
