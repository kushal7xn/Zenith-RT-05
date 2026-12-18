begin;

create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  full_name text check (full_name is null or char_length(full_name) <= 120),
  email text,
  avatar_url text check (
    avatar_url is null or (
      char_length(avatar_url) <= 2048
      and avatar_url ~* '^https://[^[:space:]]+$'
    )
  ),
  role text not null default 'user' check (role in ('user', 'admin')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.profiles enable row level security;

revoke all on table public.profiles from anon, authenticated;
grant select on table public.profiles to authenticated;
grant update (full_name, avatar_url) on table public.profiles to authenticated;

create or replace function public.is_profile_admin()
returns boolean
language sql
stable
set search_path = ''
as $$
  select coalesce((auth.jwt() -> 'app_metadata' ->> 'role') = 'admin', false);
$$;

revoke all on function public.is_profile_admin() from public, anon;
grant execute on function public.is_profile_admin() to authenticated;

drop policy if exists "Profiles readable by owner or admin" on public.profiles;
create policy "Profiles readable by owner or admin"
  on public.profiles
  for select
  to authenticated
  using (id = (select auth.uid()) or (select public.is_profile_admin()));

drop policy if exists "Profiles updateable by owner or admin" on public.profiles;
create policy "Profiles updateable by owner or admin"
  on public.profiles
  for update
  to authenticated
  using (id = (select auth.uid()) or (select public.is_profile_admin()))
  with check (id = (select auth.uid()) or (select public.is_profile_admin()));

create or replace function public.set_profile_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at
  before update on public.profiles
  for each row
  execute function public.set_profile_updated_at();

create or replace function public.prevent_unauthorized_profile_role_change()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if new.role is distinct from old.role
    and current_user not in ('postgres', 'service_role')
    and current_setting('request.jwt.claim.role', true) is distinct from 'service_role'
    and not coalesce((auth.jwt() -> 'app_metadata' ->> 'role') = 'admin', false)
  then
    raise exception using
      errcode = '42501',
      message = 'Only authorized administrators may change a profile role.';
  end if;

  return new;
end;
$$;

drop trigger if exists profiles_prevent_role_escalation on public.profiles;
create trigger profiles_prevent_role_escalation
  before update of role on public.profiles
  for each row
  execute function public.prevent_unauthorized_profile_role_change();

create or replace function public.sanitize_profile_full_name(candidate text)
returns text
language sql
immutable
set search_path = ''
as $$
  select nullif(left(btrim(coalesce(candidate, '')), 120), '');
$$;

create or replace function public.sanitize_profile_avatar_url(candidate text)
returns text
language sql
immutable
set search_path = ''
as $$
  select case
    when candidate is not null
      and char_length(candidate) <= 2048
      and candidate ~* '^https://[^[:space:]]+$'
    then candidate
    else null
  end;
$$;

create or replace function public.handle_auth_user_profile()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if tg_op = 'INSERT' then
    insert into public.profiles (id, email, full_name, avatar_url)
    values (
      new.id,
      new.email,
      public.sanitize_profile_full_name(
        coalesce(
          new.raw_user_meta_data ->> 'full_name',
          new.raw_user_meta_data ->> 'name'
        )
      ),
      public.sanitize_profile_avatar_url(
        coalesce(
          new.raw_user_meta_data ->> 'avatar_url',
          new.raw_user_meta_data ->> 'picture'
        )
      )
    )
    on conflict (id) do nothing;
    return new;
  end if;

  insert into public.profiles (id, email)
  values (new.id, new.email)
  on conflict (id) do update
    set email = excluded.email;

  return new;
end;
$$;

revoke all on function public.handle_auth_user_profile() from public, anon, authenticated;

drop trigger if exists on_auth_user_created_profile on auth.users;
create trigger on_auth_user_created_profile
  after insert on auth.users
  for each row
  execute function public.handle_auth_user_profile();

drop trigger if exists on_auth_user_email_updated_profile on auth.users;
create trigger on_auth_user_email_updated_profile
  after update of email on auth.users
  for each row
  when (old.email is distinct from new.email)
  execute function public.handle_auth_user_profile();

revoke all on function public.sanitize_profile_full_name(text) from public, anon, authenticated;
revoke all on function public.sanitize_profile_avatar_url(text) from public, anon, authenticated;

insert into public.profiles (id, email, full_name, avatar_url)
select
  users.id,
  users.email,
  public.sanitize_profile_full_name(
    coalesce(
      users.raw_user_meta_data ->> 'full_name',
      users.raw_user_meta_data ->> 'name'
    )
  ),
  public.sanitize_profile_avatar_url(
    coalesce(
      users.raw_user_meta_data ->> 'avatar_url',
      users.raw_user_meta_data ->> 'picture'
    )
  )
from auth.users as users
on conflict (id) do nothing;

commit;
