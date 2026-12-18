-- RT-05: tables for the model output.
-- Run this in the Supabase SQL editor before you import the two CSV files.
-- issue_taxonomy and store_master are not created here: import those two
-- files as they are, so their columns stay exactly as the organiser made them.

drop table if exists emerging_flags;
drop table if exists feedback;

create table feedback (
    feedback_id     text primary key,
    channel         text,
    created_at      timestamp,
    store_id        text,             -- nullable: blank store_id is allowed and displayed as "Unknown store"
    rating          int,
    text            text,
    clean_text      text,
    issue_type_id   text not null,
    issue_type      text,
    department      text,
    severity        text not null,
    actionable      int  not null,
    confidence      float,
    safety_flag     boolean,
    escalate        boolean,
    constraint severity_allowed check (severity in ('low', 'medium', 'high', 'critical')),
    constraint actionable_is_0_or_1 check (actionable in (0, 1))
);

create index feedback_store_idx    on feedback (store_id);
create index feedback_issue_idx    on feedback (issue_type_id);
create index feedback_created_idx  on feedback (created_at);
create index feedback_escalate_idx on feedback (escalate) where escalate is true;
create index feedback_confidence_idx on feedback (confidence);

create table emerging_flags (
    as_of_week_start     date not null,
    store_id             text not null,
    issue_type_id        text not null,
    confidence           float,
    evidence_feedback_ids text,
    constraint one_flag_per_store_issue_week
        unique (as_of_week_start, store_id, issue_type_id)
);

create index flags_week_idx on emerging_flags (as_of_week_start desc);
create index flags_conf_idx on emerging_flags (confidence desc);

-- The dashboard only reads. Say so, if you use the public key.
-- alter table feedback       enable row level security;
-- alter table emerging_flags enable row level security;
-- create policy "read only" on feedback       for select using (true);
-- create policy "read only" on emerging_flags for select using (true);
