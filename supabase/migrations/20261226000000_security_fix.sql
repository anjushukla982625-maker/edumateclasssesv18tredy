begin;

-- 1. Separate role checks
create or replace function public.is_teacher() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from profiles where id = auth.uid() and role = 'teacher')
$$;

create or replace function public.is_driver() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from profiles where id = auth.uid() and role = 'driver')
$$;

-- 2. Profiles
drop policy if exists "read own profile" on profiles;
drop policy if exists "staff read all profiles" on profiles;
create policy "read profiles" on profiles for select to authenticated
  using (id = auth.uid() or role = 'teacher' or public.is_teacher());

-- 3. PDFs and videos: clients may only read. Writes go through the api function.
drop policy if exists "teachers add pdfs" on pdfs;
drop policy if exists "staff delete pdfs" on pdfs;
revoke insert, update, delete on pdfs from authenticated;

drop policy if exists "staff manage videos" on videos;
revoke insert, update, delete on videos from authenticated;

-- 4. Questions and answers
drop policy if exists "teachers add questions" on questions;
revoke insert, update, delete on questions from authenticated;

create table if not exists question_answers (
  question_id bigint primary key references questions(id) on delete cascade,
  answer text,
  answer_text text
);
alter table question_answers enable row level security;
revoke all on question_answers from anon, authenticated;

insert into question_answers (question_id, answer, answer_text)
  select id, answer, answer_text from questions
  on conflict (question_id) do nothing;

alter table questions drop column if exists answer;
alter table questions drop column if exists answer_text;

-- 5. Scores
alter table scores add column if not exists attempt_id uuid unique;
alter table scores drop constraint if exists scores_range;
alter table scores add constraint scores_range
  check (total > 0 and score >= 0 and score <= total) not valid;

drop policy if exists "insert own scores" on scores;
drop policy if exists "staff read all scores" on scores;
revoke insert, update, delete on scores from authenticated;
create policy "teachers read all scores" on scores for select to authenticated
  using (public.is_teacher());

-- 6. Downloads
drop policy if exists "students log own downloads" on downloads;
drop policy if exists "staff read downloads" on downloads;
revoke insert on downloads from authenticated;
create policy "teachers read downloads" on downloads for select to authenticated
  using (public.is_teacher());

-- 7. Notices
alter table notices add column if not exists source_role text not null default 'teacher'
  check (source_role in ('teacher', 'driver'));

create or replace function public.stamp_notice() returns trigger
language plpgsql security definer set search_path = public as $$
declare r text;
begin
  select role into r from profiles where id = auth.uid();
  if r is null or r not in ('teacher', 'driver') then
    raise exception 'Only staff can post notices';
  end if;
  new.source_role := r;
  new.posted_by := auth.uid();
  return new;
end $$;

drop trigger if exists notices_stamp on notices;
create trigger notices_stamp before insert on notices
  for each row execute function public.stamp_notice();

drop policy if exists "everyone reads notices" on notices;
drop policy if exists "staff post notices" on notices;
drop policy if exists "staff delete notices" on notices;
revoke update on notices from authenticated;

create policy "read notices" on notices for select to authenticated using (
  class_name is null or public.is_teacher() or public.is_driver()
  or class_name = (select p.class_name from profiles p where p.id = auth.uid()));
create policy "staff post notices" on notices for insert to authenticated
  with check (public.is_teacher() or public.is_driver());
create policy "delete notices" on notices for delete to authenticated using (
  public.is_teacher()
  or (public.is_driver() and source_role = 'driver' and posted_by = auth.uid()));

-- 8. Fees
alter table fees drop constraint if exists fees_amount_positive;
alter table fees add constraint fees_amount_positive check (amount > 0) not valid;
alter table fees drop constraint if exists fees_month_format;
alter table fees add constraint fees_month_format
  check (month ~ '^[0-9]{4}-(0[1-9]|1[0-2])$') not valid;

drop policy if exists "staff manage fees" on fees;
create policy "teachers manage fees" on fees for all to authenticated
  using (public.is_teacher()) with check (public.is_teacher());

-- 9. Timetable (the app uses table "subjects")
create table if not exists subjects (
  id bigint generated always as identity primary key,
  subject text not null,
  class_name text not null,
  day text,
  start_time text not null,
  teacher_name text,
  teacher_id uuid references auth.users on delete set null
);
alter table subjects add column if not exists teacher_id uuid references auth.users on delete set null;
alter table subjects drop constraint if exists subjects_day_valid;
alter table subjects add constraint subjects_day_valid check (day is null or day in
  ('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday')) not valid;
alter table subjects drop constraint if exists subjects_start_time_format;
alter table subjects add constraint subjects_start_time_format
  check (start_time ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$') not valid;

alter table subjects enable row level security;
grant select, insert, update, delete on subjects to authenticated;
drop policy if exists "everyone reads subjects" on subjects;
drop policy if exists "teachers manage subjects" on subjects;
create policy "everyone reads subjects" on subjects for select to authenticated using (true);
create policy "teachers manage subjects" on subjects for all to authenticated
  using (public.is_teacher()) with check (public.is_teacher());

-- 10. Attendance
drop policy if exists "staff manage attendance" on attendance;
create policy "teachers manage attendance" on attendance for all to authenticated
  using (public.is_teacher()) with check (public.is_teacher());

-- 11. Old timetable table is no longer used
drop policy if exists "staff manage timetable" on timetable;

-- 12. App versions (update prompt)
create table if not exists app_versions (
  platform text primary key default 'android',
  latest_build int not null,
  min_build int not null default 1,
  latest_version text not null,
  download_url text not null,
  message text
);
alter table app_versions enable row level security;
grant select on app_versions to anon, authenticated;
drop policy if exists "anyone reads versions" on app_versions;
create policy "anyone reads versions" on app_versions for select to anon, authenticated using (true);

-- 13. Remove the old catch-all role check
drop function if exists public.is_staff();

commit;
