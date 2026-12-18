-- RT-05: run these after the import. The expected answer is in the comment.

-- 1. row counts: 39769 classified feedback rows and 40 emerging flags
select (select count(*) from feedback)       as feedback_rows,
       (select count(*) from emerging_flags) as flag_rows;
-- expected: 39769 | 40

-- 2. no gaps in required model output columns
select count(*) as rows_with_gaps
from feedback
where issue_type_id is null or severity is null or actionable is null;
-- expected: 0

-- 2b. blank store_id count (allowed on channels without store metadata; shown as "Unknown store")
select count(*) as unknown_store_rows
from feedback
where store_id is null or store_id = '';
-- expected: 10999

-- 3. every issue code exists in the taxonomy
select f.issue_type_id, count(*) as reports
from feedback f
left join issue_taxonomy t on t.issue_type_id = f.issue_type_id
where t.issue_type_id is null
group by f.issue_type_id;
-- expected: no rows

-- 4. every alert points at a real store
select e.store_id
from emerging_flags e
left join store_master s on s.store_id = e.store_id
where s.store_id is null;
-- expected: no rows

-- 5. no "no issue" type is ever flagged
select count(*) as bad_flags
from emerging_flags
where issue_type_id in ('NI01', 'NI02', 'NI03');
-- expected: 0

-- 6. at most 2 flags per week under the tuned detector limits
select as_of_week_start, count(*) as flags
from emerging_flags
group by as_of_week_start
having count(*) > 2;
-- expected: no rows

-- 7. the priority view works: what to fix first in one store
--    replace ST-XXXX with a real store id
select issue_type, department, count(*) as reports,
       sum(case when severity = 'critical' then 1 else 0 end) as critical_rows
from feedback
where store_id = 'ST-XXXX'
  and issue_type_id not in ('NI01', 'NI02', 'NI03')
group by issue_type, department
order by critical_rows desc, reports desc;
