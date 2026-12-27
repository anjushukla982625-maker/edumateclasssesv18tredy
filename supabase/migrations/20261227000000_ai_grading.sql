create table if not exists attempt_answers (
  id bigint generated always as identity primary key,
  attempt_id uuid not null,
  user_id uuid not null references auth.users(id) on delete cascade,
  question_type text not null,
  question text not null,
  given text not null,
  expected text not null,
  ai_ok boolean,
  ai_reason text,
  teacher_ok boolean,
  created_at timestamptz not null default now()
);
alter table attempt_answers enable row level security;
revoke all on attempt_answers from anon, authenticated;
grant select on attempt_answers to authenticated;
create policy "read attempt answers" on attempt_answers for select to authenticated
  using (user_id = auth.uid() or public.is_teacher());
grant select, insert, update, delete on attempt_answers to service_role;
