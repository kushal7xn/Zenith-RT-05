do $cleanup$
declare
    label constant text := '[STOREPULSE-AUDIT-m0lpj4ouvpr] Expired milk on shelf';
    fid text;
    n int;
begin
    select feedback_id into strict fid from public.feedback
        where text=label and store_id='ST-01XF3';
    delete from public.issue_resolutions where feedback_id=fid and store_id='ST-01XF3';
    get diagnostics n = row_count;
    if n <> 1 then raise exception 'Resolution mismatch'; end if;
    delete from public.classified_feedback where feedback_id=fid and store_id='ST-01XF3' and text=label;
    get diagnostics n = row_count;
    if n <> 1 then raise exception 'Classification mismatch'; end if;
    delete from public.feedback where feedback_id=fid and store_id='ST-01XF3' and text=label;
    get diagnostics n = row_count;
    if n <> 1 then raise exception 'Feedback mismatch'; end if;
end;
$cleanup$;
