alter table attempt_answers add column if not exists question_id bigint;
create unique index if not exists attempt_answers_once on attempt_answers (user_id, question_id);
grant select, insert, update, delete on attempt_answers, question_answers, questions to service_role;
