-- Apply after 20261218000200. Existing profiles receive active via the column default.
begin;
alter table public.profiles add column account_status text not null default 'active'
    constraint profiles_account_status_check check (account_status in ('active','pending','rejected'));
create index profiles_pending_staff on public.profiles(store_id, created_at)
    where role='staff' and account_status='pending';

alter table public.profiles enable row level security;
revoke insert, update, delete on public.profiles from public, anon, authenticated;
revoke update(id, role, store_id, account_status, email) on public.profiles from public, anon, authenticated;
grant update(full_name, avatar_url) on public.profiles to authenticated;
grant select, update(account_status) on public.profiles to service_role;

create or replace function public.storepulse_guard_scope()
returns trigger language plpgsql set search_path = '' as $$
begin
    if current_user in ('anon','authenticated') and
       (new.role, new.store_id, new.account_status, new.id) is distinct from
       (old.role, old.store_id, old.account_status, old.id) then
        raise exception 'Profile scope is managed by administrators' using errcode='42501';
    end if;
    return new;
end;
$$;
create or replace trigger storepulse_guard_profile_scope before update on public.profiles
for each row execute function public.storepulse_guard_scope();

-- Only interpret a store request on account creation. Neither role nor status
-- comes from user metadata. HQ provisions managers separately in profiles.
create or replace function public.handle_auth_user_profile()
returns trigger language plpgsql security definer set search_path = '' as $$
declare requested text;
begin
    if tg_op = 'UPDATE' then
        update public.profiles set email=new.email where id=new.id;
        return new;
    end if;
    requested := new.raw_user_meta_data ->> 'requested_store_id';
    if requested is not null and not exists (
        select 1 from public.stores where store_id=requested
    ) then raise exception 'Unknown store' using errcode='22023'; end if;
    insert into public.profiles(id,email,full_name,avatar_url,role,store_id,account_status)
    values(new.id,new.email,
        public.sanitize_profile_full_name(coalesce(new.raw_user_meta_data->>'full_name',new.raw_user_meta_data->>'name')),
        public.sanitize_profile_avatar_url(coalesce(new.raw_user_meta_data->>'avatar_url',new.raw_user_meta_data->>'picture')),
        case when requested is null then 'customer' else 'staff' end, requested,
        case when requested is null then 'active' else 'pending' end);
    return new;
end;
$$;
revoke all on function public.handle_auth_user_profile() from public, anon, authenticated;
create or replace trigger on_auth_user_created_profile after insert on auth.users
    for each row execute function public.handle_auth_user_profile();
create or replace trigger on_auth_user_email_updated_profile after update of email on auth.users
    for each row execute function public.handle_auth_user_profile();
notify pgrst, 'reload schema';
commit;
