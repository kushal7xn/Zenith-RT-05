begin;
-- Staff note metadata stays private on issue_resolutions. Audio is never stored.
alter table public.feedback
    add column input_mode text not null default 'text' check (input_mode in ('text','voice')),
    add column source_language text,
    add column original_transcript text,
    add column translated_text text;
alter table public.classified_feedback
    add column input_mode text not null default 'text' check (input_mode in ('text','voice')),
    add column source_language text,
    add column original_transcript text,
    add column translated_text text;
alter table public.issue_resolutions
    add column input_mode text not null default 'text' check (input_mode in ('text','voice')),
    add column source_language text,
    add column original_transcript text,
    add column translated_text text;
-- One PostgREST call and one transaction. A failed insert rolls back all three.
create or replace function public.submit_storepulse_voice(
    p_submitter uuid, p_feedback_id text, p_store text, p_channel text,
    p_text text, p_clean text, p_prediction jsonb
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare
    ticket public.issue_resolutions%rowtype;
    ts timestamptz := now();
begin
    perform 1 from public.profiles
      where id=p_submitter and account_status='active' and (
        (role in ('user','customer') and p_channel <> 'staff_shift_note')
        or (role='staff' and store_id=p_store)
        or (role='manager' and store_id=p_store)
      );
    if not found then raise exception 'Invalid submitter scope' using errcode='42501'; end if;
    if not exists (select 1 from public.stores where store_id=p_store)
        or p_channel not in ('in_app','online_review','call_centre_ticket','staff_shift_note')
        or coalesce(length(trim(p_prediction->>'original_transcript')),0) not between 1 and 5000
        or coalesce(p_prediction->>'source_language','') !~ '^([a-z]{2,3}|auto)$'
        or length(trim(p_text)) not between 1 and 5000
    then raise exception 'Invalid submission'; end if;

    insert into public.feedback(feedback_id,store_id,created_at,channel,text,input_mode,source_language,original_transcript,translated_text)
    values(p_feedback_id,p_store,ts,p_channel,p_text, 'voice',p_prediction->>'source_language',p_prediction->>'original_transcript',p_text);
    insert into public.classified_feedback(feedback_id,store_id,created_at,channel,text,clean_text,
        issue_type_id,issue_type,department,severity,actionable,confidence,safety_flag,escalate,input_mode,source_language,original_transcript,translated_text)
    values(p_feedback_id,p_store,ts,p_channel,p_text,p_clean,
        p_prediction->>'issue_type_id',p_prediction->>'issue_type',p_prediction->>'department',
        p_prediction->>'severity',(p_prediction->>'actionable')::boolean::integer,
        (p_prediction->>'confidence')::double precision,(p_prediction->>'safety_flag')::boolean,
        (p_prediction->>'escalate')::boolean, 'voice',p_prediction->>'source_language',p_prediction->>'original_transcript',p_text);
    insert into public.issue_resolutions(feedback_id,store_id,submitted_by,status)
    values(p_feedback_id,p_store,p_submitter,'open') returning * into ticket;
    return jsonb_build_object('id',ticket.id,'status',ticket.status,'created_at',ticket.created_at);
end;
$$;
revoke all on function public.submit_storepulse_voice(uuid,text,text,text,text,text,jsonb)
    from public, anon, authenticated;
grant execute on function public.submit_storepulse_voice(uuid,text,text,text,text,text,jsonb)
    to service_role;
notify pgrst, 'reload schema';
commit;

