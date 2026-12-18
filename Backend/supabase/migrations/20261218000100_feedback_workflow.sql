-- Apply once in the project that already has profiles.store_id and issue_resolutions.
begin;

alter table public.issue_resolutions
    add column if not exists submitted_by uuid references public.profiles(id) on delete set null;
create index if not exists issue_resolutions_owner_time
    on public.issue_resolutions(submitted_by, updated_at desc);
create index if not exists issue_resolutions_store_status_time
    on public.issue_resolutions(store_id, status, updated_at desc);

-- Workflow writes and private resolution notes go through FastAPI.
alter table public.issue_resolutions enable row level security;
revoke all on public.issue_resolutions from public, anon, authenticated;
revoke insert, update, delete on public.feedback, public.classified_feedback from public, anon, authenticated;
grant select, insert, update on public.issue_resolutions to service_role;
grant select, insert on public.feedback, public.classified_feedback to service_role;

-- Keep ordinary profile edits working without allowing clients to change their scope.
create or replace function public.storepulse_guard_scope()
returns trigger language plpgsql set search_path = '' as $$
begin
    if current_user in ('anon', 'authenticated') and
       (new.role is distinct from old.role or new.store_id is distinct from old.store_id)
    then
        raise exception 'Profile scope is managed by administrators' using errcode='42501';
    end if;
    return new;
end;
$$;
create or replace trigger storepulse_guard_profile_scope
before update of role,store_id on public.profiles for each row
execute function public.storepulse_guard_scope();
revoke insert, delete on public.profiles from public, anon, authenticated;

-- One PostgREST call and one transaction. A failed insert rolls back all three.
create or replace function public.submit_storepulse_feedback(
    p_submitter uuid, p_feedback_id text, p_store text, p_channel text,
    p_text text, p_clean text, p_prediction jsonb
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare
    ticket public.issue_resolutions%rowtype;
    ts timestamptz := now();
begin
    perform 1 from public.profiles
      where id=p_submitter and (
        (role in ('user','customer') and p_channel <> 'staff_shift_note')
        or (role='staff' and store_id=p_store)
        or (role='manager' and (store_id is null or store_id=p_store))
      ) for share;
    if not found then raise exception 'Invalid submitter scope' using errcode='42501'; end if;
    if not exists (select 1 from public.stores where store_id=p_store)
        or p_channel not in ('in_app','online_review','call_centre_ticket','staff_shift_note')
        or length(trim(p_text)) not between 1 and 5000
    then raise exception 'Invalid submission'; end if;

    insert into public.feedback(feedback_id,store_id,created_at,channel,text)
    values(p_feedback_id,p_store,ts,p_channel,p_text);
    insert into public.classified_feedback(feedback_id,store_id,created_at,channel,text,clean_text,
        issue_type_id,issue_type,department,severity,actionable,confidence,safety_flag,escalate)
    values(p_feedback_id,p_store,ts,p_channel,p_text,p_clean,
        p_prediction->>'issue_type_id',p_prediction->>'issue_type',p_prediction->>'department',
        p_prediction->>'severity',(p_prediction->>'actionable')::boolean::integer,
        (p_prediction->>'confidence')::double precision,(p_prediction->>'safety_flag')::boolean,
        (p_prediction->>'escalate')::boolean);
    insert into public.issue_resolutions(feedback_id,store_id,submitted_by,status)
    values(p_feedback_id,p_store,p_submitter,'open') returning * into ticket;
    return jsonb_build_object('id',ticket.id,'status',ticket.status,'created_at',ticket.created_at);
end;
$$;
revoke all on function public.submit_storepulse_feedback(uuid,text,text,text,text,text,jsonb)
    from public, anon, authenticated;
grant execute on function public.submit_storepulse_feedback(uuid,text,text,text,text,text,jsonb)
    to service_role;
notify pgrst, 'reload schema';
commit;
