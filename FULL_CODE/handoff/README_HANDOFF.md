# RT-05 handoff to the backend

From Member 1 (AI and data). This pack holds the model output, ready for the database and the dashboard.

You do not need Python, the models, or any script from Member 1. Only CSV files and the SQL in this pack.

---

## 1. What is in this pack

| File | Rows | What it is |
|---|---|---|
| `data/classified_feedback.csv` | 39,769 | One row per complaint, with its category, severity, priority and department. The main table. |
| `data/emerging_flags.csv` | 21 | The weekly alerts. One row per week, store and issue. |
| `data/issue_taxonomy.csv` | 33 | The official list of categories. Use it for names. Copy only, do not edit. |
| `data/store_master.csv` | all stores | Store ids and names. Copy only. |
| `check_handoff.py` | - | A checker. Run it before you load. It prints PASS or FAIL. |
| `schema.sql` | - | Table definitions for `feedback` and `emerging_flags`. |
| `checks.sql` | - | Queries to run after the load, to prove it worked. |

---

## 2. Load order

Load in this order. Later tables point at earlier ones.

1. `issue_taxonomy` (from `data/issue_taxonomy.csv`)
2. `store_master` (from `data/store_master.csv`)
3. `feedback` (from `data/classified_feedback.csv`)
4. `emerging_flags` (from `data/emerging_flags.csv`)

For tables 1 and 2, use the Supabase import as the file is. Do not rename columns.
For tables 3 and 4, run `schema.sql` first, then import the CSV into the table.

---

## 3. Columns of `feedback`

| Column | Type | Meaning |
|---|---|---|
| `feedback_id` | text, primary key | Unique id of the complaint. |
| `channel` | text | Where it came from: app, web, kiosk and so on. |
| `created_at` | timestamp | When the customer wrote it. |
| `store_id` | text | Which store. Join to `store_master`. |
| `rating` | int | Star rating from the customer. Can be empty. |
| `text` | text | The original words. |
| `clean_text` | text | The words after cleaning. Use this to search or display. |
| `issue_type_id` | text | Model answer: IT01–IT30 or NI01–NI03. |
| `issue_type` | text | The name of that code, from the taxonomy. |
| `department` | text | Who owns it, from `owner_function` in the taxonomy. |
| `severity` | text | `low`, `medium`, `high` or `critical`. Model answer. |
| `actionable` | int | 1 if the store can act on it. Model answer. |
| `confidence` | float 0 to 1 | Average of the two model scores. Low value means "check this one". |
| `safety_flag` | boolean | True for the 7 safety categories. |
| `escalate` | boolean | True when the row is a safety issue, or severity is high or critical. Use this for the red cards and the top of the list. |

**NI01–NI03 mean "no issue".** They are normal praise or neutral talk. Show them in the word cloud, but never in the action list.

---

## 4. Columns of `emerging_flags`

| Column | Type | Meaning |
|---|---|---|
| `as_of_week_start` | date | Monday of the week the alert is about. |
| `store_id` | text | Which store. |
| `issue_type_id` | text | Which issue. Join to the taxonomy for the name. |
| `confidence` | float 0 to 1 | Strength of the alert. Sort the alert list by this. |
| `evidence_feedback_ids` | text | The ids that caused the alert, separated by `;`. Split on `;` and show 2 or 3 of the texts as proof. |

An alert means: this store and this issue moved above its own normal level, or safety words appeared where they normally do not.

---

## 5. Do this before the load

```
python check_handoff.py --classified data/classified_feedback.csv --flags data/emerging_flags.csv --taxonomy data/issue_taxonomy.csv
```

It prints validation checks for the output and alert evidence. The last line must say `ALL CHECKS PASSED`. If not, stop and tell Member 1. Do not load broken data.

---

## 6. Do this after the load

Run `checks.sql`. Every query has the answer written next to it. The counts must match.

---

## 7. Useful queries for the dashboard

**Top alerts, newest week first**

```sql
select e.as_of_week_start, s.store_name, t.issue_type, e.confidence,
       e.evidence_feedback_ids
from emerging_flags e
join store_master s on s.store_id = e.store_id
join issue_taxonomy t on t.issue_type_id = e.issue_type_id
order by e.as_of_week_start desc, e.confidence desc
limit 10;
```

**What to fix first in one store**

```sql
select issue_type, department, count(*) as reports,
       sum(case when severity = 'critical' then 1 else 0 end) as critical_rows
from feedback
where store_id = 'ST-XXXX'
  and issue_type_id not in ('NI01', 'NI02', 'NI03')
group by issue_type, department
order by critical_rows desc, reports desc;
```

**Rows a human should check**

```sql
select feedback_id, text, issue_type_id, severity, confidence
from feedback
where confidence < 0.55
order by confidence
limit 50;
```

---

## 8. What this pack cannot do

It cannot label a **new** complaint typed into a box. The CSV holds finished answers only. If you want a live "type a sentence, see the category" demo, ask Member 1 for the small web route. That needs the model files.

---

## 9. Numbers you can quote

- 39,769 complaints sorted into 33 categories.
- Category accuracy (macro-F1, cross-validated): 0.888.
- Severity (weighted-F1): 0.907.
- Actionable (F1): 0.91.
- The planted incident was caught **1 week** before the plain baseline.
- Overall competition score: 0.7989.
