-- Test builder + cheating section. Run AFTER the 20261228 retakes migration.
begin;

-- 1. Test sets: one row per test the teacher creates
create table if not exists test_sets (
  id bigint generated always as identity primary key,
  title text not null check (char_length(title) between 1 and 150),
  subject text,
  class_name text,
  total_marks int not null check (total_marks > 0),
  time_limit_minutes int not null check (time_limit_minutes between 1 and 300),
  published boolean not null default false,
  created_by uuid references auth.users on delete set null,
  created_at timestamptz not null default now(),
  -- Cheating section (set by the teacher for each test)
  cheating_check_enabled boolean not null default true,
  flag_after_exits int not null default 1 check (flag_after_exits >= 1),
  auto_submit_after_exits int not null default 2 check (auto_submit_after_exits >= 1),
  check (auto_submit_after_exits >= flag_after_exits)
);

-- 2. Questions shown to students (no answers in this table)
create table if not exists test_questions (
  id bigint generated always as identity primary key,
  test_id bigint not null references test_sets(id) on delete cascade,
  position int not null default 0,
  question_type text not null
    check (question_type in ('mcq', 'fill_blank', 'short', 'match', 'true_false')),
  prompt text not null check (char_length(prompt) between 1 and 1000),
  options jsonb,
  marks int not null check (marks > 0),
  shuffle_options boolean not null default true
);

-- 3. Answer key: only the server can read this
create table if not exists test_question_keys (
  question_id bigint primary key references test_questions(id) on delete cascade,
  answer jsonb,
  accepted_answers text[],
  marking_points text
);

-- 4. Every time a student leaves the test screen
create table if not exists test_exits (
  id bigint generated always as identity primary key,
  attempt_id uuid not null,
  user_id uuid not null references auth.users on delete cascade,
  test_id bigint references test_sets(id) on delete cascade,
  exit_number int not null,
  exited_at timestamptz not null default now()
);

-- 5. Scores get the test and the cheating result
alter table scores add column if not exists test_id bigint references test_sets(id) on delete set null;
alter table scores add column if not exists exit_count int not null default 0;
alter table scores add column if not exists flagged boolean not null default false;
alter table scores add column if not exists auto_submitted boolean not null default false;

-- 6. Security: who can touch what
alter table test_sets enable row level security;
alter table test_questions enable row level security;
alter table test_question_keys enable row level security;
alter table test_exits enable row level security;

revoke all on test_question_keys, test_exits from anon, authenticated;
grant select, insert, update, delete on test_sets, test_questions to authenticated;
grant select on test_exits to authenticated;
grant select, insert, update, delete on test_sets, test_questions, test_question_keys, test_exits to service_role;

drop policy if exists "teachers manage test sets" on test_sets;
drop policy if exists "students read published tests" on test_sets;
create policy "teachers manage test sets" on test_sets for all to authenticated
  using (public.is_teacher()) with check (public.is_teacher());
create policy "students read published tests" on test_sets for select to authenticated
  using (published = true);

drop policy if exists "teachers manage test questions" on test_questions;
drop policy if exists "students read questions of published tests" on test_questions;
create policy "teachers manage test questions" on test_questions for all to authenticated
  using (public.is_teacher()) with check (public.is_teacher());
create policy "students read questions of published tests" on test_questions for select to authenticated
  using (exists (select 1 from test_sets t where t.id = test_id and t.published = true));

drop policy if exists "teachers read exits" on test_exits;
create policy "teachers read exits" on test_exits for select to authenticated
  using (public.is_teacher());

commit;
