begin;
-- Students get questions only from the server (match answers were readable directly).
drop policy if exists "students read questions of published tests" on test_questions;
alter table test_attempt_answers add column if not exists needs_review boolean not null default false;
-- One attempt per student per test. Skipped, with a notice, if old duplicates exist.
do $$ begin
  create unique index if not exists scores_one_per_test on scores (user_id, test_id) where test_id is not null;
exception when unique_violation then raise notice 'Old duplicate attempts exist; the server check still applies.';
end $$;
commit;
