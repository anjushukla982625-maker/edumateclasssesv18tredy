-- NOTE: supabase/migrations/ is the source of truth. Do not re-run this on the live project.
-- Run this once in Supabase > SQL Editor.

create table profiles (
  id uuid primary key references auth.users on delete cascade,
  full_name text,
  role text not null check (role in ('student', 'teacher', 'driver'))
);

create table pdfs (
  id bigint generated always as identity primary key,
  title text not null,
  b2_key text not null,
  uploaded_by uuid references auth.users,
  created_at timestamptz default now()
);

create table questions (
  id bigint generated always as identity primary key,
  question text not null,
  option_a text, option_b text, option_c text, option_d text,
  answer text not null check (answer in ('a', 'b', 'c', 'd'))
);

create table scores (
  id bigint generated always as identity primary key,
  user_id uuid references auth.users,
  score int not null,
  total int not null,
  taken_at timestamptz default now()
);

alter table profiles enable row level security;
alter table pdfs enable row level security;
alter table questions enable row level security;
alter table scores enable row level security;

-- Users can read only their own profile. Nobody can change roles from the app.
create policy "read own profile" on profiles
  for select to authenticated using (auth.uid() = id);

-- Logged-in users can read PDFs and questions.
create policy "read pdfs" on pdfs
  for select to authenticated using (true);
create policy "read questions" on questions
  for select to authenticated using (true);

-- Only teachers can add PDFs and questions.
create policy "teachers add pdfs" on pdfs
  for insert to authenticated with check (
    exists (select 1 from profiles where id = auth.uid() and role = 'teacher'));
create policy "teachers add questions" on questions
  for insert to authenticated with check (
    exists (select 1 from profiles where id = auth.uid() and role = 'teacher'));

-- Students see and add only their own scores.
create policy "read own scores" on scores
  for select to authenticated using (auth.uid() = user_id);
create policy "insert own scores" on scores
  for insert to authenticated with check (auth.uid() = user_id);

-- ============================================================
-- App name and logo (run this block once, after the tables above)
-- ============================================================
create table app_settings (
  id int primary key,
  app_name text not null default 'Tuition App',
  logo_key text
);
insert into app_settings (id, app_name) values (1, 'Tuition App');

alter table app_settings enable row level security;
grant select on public.app_settings to anon, authenticated;
grant update on public.app_settings to authenticated;

-- Everyone can read the name and logo (the login screen needs them before login).
create policy "anyone reads settings" on app_settings
  for select to anon, authenticated using (true);

-- Only drivers can change them.
create policy "drivers change settings" on app_settings
  for update to authenticated
  using (exists (select 1 from profiles where id = auth.uid() and role = 'driver'))
  with check (exists (select 1 from profiles where id = auth.uid() and role = 'driver'));

-- ============================================================
-- Download tracking and staff reports (run this block once)
-- ============================================================
create table downloads (
  id bigint generated always as identity primary key,
  pdf_id bigint references pdfs on delete cascade,
  user_id uuid references auth.users on delete cascade,
  downloaded_at timestamptz default now()
);

alter table downloads enable row level security;
grant select, insert on public.downloads to authenticated;

-- Checks whether the logged-in user is a teacher or driver.
-- security definer lets it look at profiles without causing a policy loop.
create or replace function public.is_staff()
returns boolean
language sql
security definer
stable
set search_path = public
as $$
  select exists (
    select 1 from profiles where id = auth.uid() and role in ('teacher', 'driver')
  );
$$;

-- Students record and read only their own downloads.
create policy "students log own downloads" on downloads
  for insert to authenticated with check (auth.uid() = user_id);
create policy "students read own downloads" on downloads
  for select to authenticated using (auth.uid() = user_id);

-- Staff can read downloads, all profiles (for names), and all scores.
create policy "staff read downloads" on downloads
  for select to authenticated using (public.is_staff());
create policy "staff read all profiles" on profiles
  for select to authenticated using (public.is_staff());
create policy "staff read all scores" on scores
  for select to authenticated using (public.is_staff());

-- ============================================================
-- Profile editing (name and picture). Run this block once.
-- ============================================================
alter table profiles add column if not exists avatar_key text;

-- Users can change only their own row, and only the name and picture.
-- The role column is not granted, so nobody can change their own role.
create policy "update own profile" on profiles
  for update to authenticated using (auth.uid() = id) with check (auth.uid() = id);
grant update (full_name, avatar_key) on public.profiles to authenticated;

-- ============================================================
-- Class name and notices (run this block once)
-- ============================================================
alter table profiles add column if not exists class_name text;

create table notices (
  id bigint generated always as identity primary key,
  title text not null,
  body text,
  posted_by uuid references auth.users on delete set null,
  created_at timestamptz default now()
);
alter table notices enable row level security;
grant select, insert on public.notices to authenticated;

create policy "everyone reads notices" on notices
  for select to authenticated using (true);
create policy "staff post notices" on notices
  for insert to authenticated with check (public.is_staff());
-- ============================================================
-- Batch 1 additions (run this block once)
-- ============================================================
alter table profiles add column if not exists last_login timestamptz;
grant update (last_login) on public.profiles to authenticated;

alter table notices add column if not exists class_name text;

grant delete on public.notices to authenticated;
create policy "staff delete notices" on notices
  for delete to authenticated using (public.is_staff());

grant delete on public.pdfs to authenticated;
create policy "staff delete pdfs" on pdfs
  for delete to authenticated using (public.is_staff());
-- ============================================================
-- Batch 2: fees, timetable, attendance, videos, short answers
-- ============================================================

-- Short-answer questions
alter table questions drop constraint if exists questions_answer_check;
alter table questions alter column answer drop not null;
alter table questions add column if not exists question_type text default 'mcq';
alter table questions add column if not exists answer_text text;

-- Fees
create table if not exists fees (
  id bigint generated always as identity primary key,
  student_id uuid references auth.users on delete cascade,
  month text not null,
  amount numeric not null,
  paid boolean default false,
  paid_on date
);
alter table fees enable row level security;
grant select, insert, update on public.fees to authenticated;
create policy "students read own fees" on fees
  for select to authenticated using (auth.uid() = student_id);
create policy "staff manage fees" on fees
  for all to authenticated using (public.is_staff()) with check (public.is_staff());

-- Timetable
create table if not exists timetable (
  id bigint generated always as identity primary key,
  day text not null,
  start_time text not null,
  subject text not null,
  class_name text not null,
  teacher_name text
);
alter table timetable enable row level security;
grant select, insert, delete on public.timetable to authenticated;
create policy "everyone reads timetable" on timetable
  for select to authenticated using (true);
create policy "staff manage timetable" on timetable
  for all to authenticated using (public.is_staff()) with check (public.is_staff());

-- Attendance
create table if not exists attendance (
  id bigint generated always as identity primary key,
  student_id uuid references auth.users on delete cascade,
  class_date date not null,
  class_name text,
  status text not null check (status in ('present', 'absent'))
);
alter table attendance enable row level security;
grant select, insert, delete on public.attendance to authenticated;
create policy "students read own attendance" on attendance
  for select to authenticated using (auth.uid() = student_id);
create policy "staff manage attendance" on attendance
  for all to authenticated using (public.is_staff()) with check (public.is_staff());

-- Video lessons
create table if not exists videos (
  id bigint generated always as identity primary key,
  title text not null,
  subject text,
  url text not null,
  created_at timestamptz default now()
);
alter table videos enable row level security;
grant select, insert, delete on public.videos to authenticated;
create policy "everyone reads videos" on videos
  for select to authenticated using (true);
create policy "staff manage videos" on videos
  for all to authenticated using (public.is_staff()) with check (public.is_staff());