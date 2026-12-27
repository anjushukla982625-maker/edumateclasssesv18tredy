-- Per-question results for test sets. Run AFTER 20261229000000_test_builder_and_cheating.sql
begin;

create table if not exists test_attempt_answers (
  attempt_id uuid not null,
  user_id uuid not null references auth.users on delete cascade,
  question_id bigint not null references test_questions(id) on delete cascade,
  question_prompt text not null,
  marks int not null,
  earned numeric not null default 0,
  correct boolean not null default false,
  your_answer text,
  correct_answer text,
  feedback text,
  primary key (attempt_id, question_id)
);

alter table test_attempt_answers enable row level security;
revoke all on test_attempt_answers from anon, authenticated;
grant select on test_attempt_answers to authenticated;
grant select, insert, update, delete on test_attempt_answers to service_role;

drop policy if exists "read own test answers" on test_attempt_answers;
drop policy if exists "teachers read test answers" on test_attempt_answers;
create policy "read own test answers" on test_attempt_answers for select to authenticated
  using (user_id = auth.uid());
create policy "teachers read test answers" on test_attempt_answers for select to authenticated
  using (public.is_teacher());

commit;
