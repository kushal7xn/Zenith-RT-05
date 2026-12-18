-- Run once after 20261218000500. Fail closed if the match is missing or ambiguous.
do $repair$
declare
    applicant uuid;
begin
    select p.id into strict applicant
    from public.profiles p
    join auth.users u on u.id=p.id
    where p.role='staff' and p.account_status='pending'
      and u.email_confirmed_at is not null
      and u.raw_user_meta_data->>'requested_role'='manager'
      and u.raw_user_meta_data->>'requested_store_id'=p.store_id
      and exists (select 1 from public.stores s where s.store_id=p.store_id)
    for update of p;

    update public.profiles set role='manager'
    where id=applicant and role='staff' and account_status='pending';
    if not found then raise exception 'Pending request changed'; end if;
end;
$repair$;
