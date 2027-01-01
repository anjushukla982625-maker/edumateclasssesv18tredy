-- =====================================================================
-- D2 Learning Hub: RUN THIS ONE FILE in Supabase (SQL Editor -> New query -> Run).
-- It replaces all older migration files. Safe to run more than once.
-- Assumes the earlier setup (tables, is_teacher(), is_driver()) already exists.
-- =====================================================================
begin;

-- ---------- 1. Columns ----------
alter table profiles add column if not exists institution text
  check (institution in ('tuition', 'college'));
alter table profiles add column if not exists disabled boolean not null default false;

alter table notices add column if not exists audience text not null default 'all'
  check (audience in ('all', 'tuition', 'college'));

-- ---------- 2. Student self sign-up ----------
-- Stores institution and class from the sign-up form. Only accepted values are saved.
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  inst text := lower(coalesce(new.raw_user_meta_data->>'institution', ''));
begin
  if coalesce(new.raw_user_meta_data->>'self_signup', '') <> 'true' then
    return new;
  end if;
  insert into public.profiles (id, role, full_name, institution, class_name)
  values (
    new.id,
    'student',
    coalesce(nullif(trim(new.raw_user_meta_data->>'full_name'), ''), 'Student'),
    case when inst in ('tuition', 'college') then inst else null end,
    nullif(trim(new.raw_user_meta_data->>'class_name'), '')
  )
  on conflict (id) do nothing;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------- 3. Teachers can remove / restore student access ----------
drop policy if exists "teachers update students" on profiles;
create policy "teachers update students" on profiles for update to authenticated
  using (public.is_teacher() and role = 'student')
  with check (role = 'student');

-- ---------- 4. Notices: shown by audience and class ----------
drop policy if exists "read notices" on notices;
create policy "read notices" on notices for select to authenticated using (
  public.is_teacher() or public.is_driver()
  or (
    (class_name is null or class_name = (select p.class_name from profiles p where p.id = auth.uid()))
    and (audience = 'all' or audience = (select p.institution from profiles p where p.id = auth.uid()))
  )
);

-- ---------- 5. FEES: teachers and TUITION students only ----------
-- Remove every existing policy on fees first, so no old policy can still let college students in.
do $$
declare p record;
begin
  for p in select policyname from pg_policies where schemaname = 'public' and tablename = 'fees' loop
    execute format('drop policy %I on public.fees', p.policyname);
  end loop;
end $$;

alter table fees enable row level security;

create policy "teachers manage fees" on fees for all to authenticated
  using (public.is_teacher())
  with check (public.is_teacher());

-- Only TUITION students can read their own fees. College students and students with no type cannot.
create policy "tuition students read own fees" on fees for select to authenticated
  using (
    student_id = auth.uid()
    and exists (
      select 1 from profiles p
      where p.id = auth.uid() and p.institution = 'tuition' and not p.disabled
    )
  );

-- ---------- 6. Students cannot change their own role, institution, class or access ----------
-- Without this, a college student could edit their own profile to become "tuition" and see Fees.
create or replace function public.protect_profile_fields() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  -- No logged-in user (SQL Editor / server) or a teacher may change these fields.
  if auth.uid() is null or auth.role() = 'service_role' or public.is_teacher() then
    return new;
  end if;
  if new.role is distinct from old.role
     or new.institution is distinct from old.institution
     or new.disabled is distinct from old.disabled
     or new.class_name is distinct from old.class_name then
    raise exception 'You are not allowed to change this field';
  end if;
  return new;
end $$;

drop trigger if exists protect_profile_fields on profiles;
create trigger protect_profile_fields before update on profiles
  for each row execute function public.protect_profile_fields();

commit;
