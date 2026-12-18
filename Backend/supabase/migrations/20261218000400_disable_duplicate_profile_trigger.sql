-- Only the known Zenith legacy trigger. Managed auth.users remains unchanged.
do $fix$
declare legacy oid := to_regprocedure('public.handle_new_user()');
begin
  if not exists (
    select 1 from pg_trigger where tgrelid='auth.users'::regclass
      and tgname='on_auth_user_created' and tgfoid=legacy
  ) then return; end if;
  if not exists (
    select 1 from pg_trigger where tgrelid='auth.users'::regclass
      and tgname='on_auth_user_created_profile' and tgenabled in ('O','A')
      and tgfoid='public.handle_auth_user_profile()'::regprocedure
  ) then raise exception 'Approval trigger missing or disabled'; end if;
  if (select count(*) from pg_trigger where tgfoid=legacy) <> 1
    or (select md5(prosrc) from pg_proc where oid=legacy) <> 'eb0ba1d2ee64ed3b37b3d2706eeacf92'
  then raise exception 'Legacy function changed or shared'; end if;
  execute $sql$
    create or replace function public.handle_new_user() returns trigger
    language plpgsql security invoker set search_path='' as $body$
    begin return new; end;
    $body$
  $sql$;
end;
$fix$;
