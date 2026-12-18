-- Apply after team approvals and the duplicate signup trigger correction.
-- If duplicates exist, resolve them manually. Never demote existing accounts here.
begin;
create unique index profiles_single_owner on public.profiles (role)
    where role = 'admin';
create unique index profiles_one_active_manager on public.profiles (store_id)
    where role = 'manager' and account_status = 'active';
alter table public.profiles add constraint profiles_manager_requires_store
    check (role <> 'manager' or nullif(btrim(store_id),'') is not null);

-- Preserve the existing auth.users insert and email-update trigger bindings.
create or replace function public.handle_auth_user_profile()
returns trigger language plpgsql security definer set search_path = '' as $$
declare
    meta jsonb := coalesce(new.raw_user_meta_data, '{}'::jsonb);
    requested text;
    store text;
begin
    if tg_op = 'UPDATE' then
        update public.profiles set email=new.email where id=new.id;
        return new;
    end if;

    if lower(btrim(meta->>'role')) in ('admin','owner')
       or lower(btrim(meta->>'requested_role')) in ('admin','owner') then
        raise exception 'Owner signup is not permitted' using errcode='42501';
    end if;
    -- Older staff clients send only requested_store_id.
    requested := lower(btrim(coalesce(meta->>'requested_role', meta->>'role',
        case when meta->>'requested_store_id' is not null then 'staff' else 'customer' end)));
    if requested in ('staff','manager') then
        store := btrim(coalesce(meta->>'requested_store_id',meta->>'store_id'));
        if not exists (select 1 from public.stores s where s.store_id=store) then
            raise exception 'Unknown store' using errcode='22023';
        end if;
        if requested='manager' and exists (
            select 1 from public.profiles p where p.role='manager'
            and p.account_status='active' and p.store_id=store
        ) then raise exception 'Store already has a manager' using errcode='23505'; end if;
    elsif requested in ('customer','user') then
        requested := 'customer';
    else
        raise exception 'Invalid signup role' using errcode='22023';
    end if;

    insert into public.profiles(id,email,full_name,avatar_url,role,store_id,account_status)
    values(new.id,new.email,
        public.sanitize_profile_full_name(coalesce(meta->>'full_name',meta->>'name')),
        public.sanitize_profile_avatar_url(coalesce(meta->>'avatar_url',meta->>'picture')),
        requested,store,case when requested='customer' then 'active' else 'pending' end);
    return new;
end;
$$;
revoke all on function public.handle_auth_user_profile() from public, anon, authenticated;
notify pgrst, 'reload schema';
commit;
