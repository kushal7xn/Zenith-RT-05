# RT-05 handoff to the backend

From Member 1 (AI and data). This pack holds the model output, ready for the database and the dashboard.

You do not need to re-run training to load the database: only CSV files and the SQL in this pack are needed for batch import. (Live single-feedback prediction is also available via `pipeline.py` — see `INTEGRATION_CONTRACT.md`.)

---

## 1. What is in this pack

| File | Rows | What it is |
|---|---|---|
| `data/classified_feedback.csv` | 39,769 | One row per complaint, with its category, severity, priority and department. The main table. |
| `data/emerging_flags.csv` | 40 | The weekly alerts. One row per week, store and issue (max 2 per week). |
| `data/issue_taxonomy.csv` | 33 | The official list of categories. Use it for names. Copy only, do not edit. |
| `data/store_master.csv` | 60 | Store ids, names, regions (`North`, `South`, `East`, `West`, `Central`), and footfall. Copy only. |
| `check_handoff.py` | - | A checker (18 checks). Run it before you load. It prints PASS or FAIL. |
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
| `channel` | text | Where it came from: `in_app`, `online_review`, `call_centre_ticket`, `staff_shift_note`. |
| `created_at` | timestamp | When the customer wrote it. |
| `store_id` | text (nullable) | Which store. Join to `store_master`. Blank/NULL (10,999 rows) means no store metadata was provided; show as `"Unknown store"` in store-filter views. |
| `rating` | int (nullable) | Star rating from the customer (`in_app` / `online_review`). Can be empty. |
| `text` | text | The original words. |
| `clean_text` | text | The words after cleaning. Use this to search or display. |
| `issue_type_id` | text | Model answer: `IT01`–`IT30` or `NI01`–`NI03`. |
| `issue_type` | text | The name of that code, from the taxonomy. |
| `department` | text | Who owns it, from `owner_function` in the taxonomy. |
| `severity` | text | `low`, `medium`, `high` or `critical`. Model answer (taxonomy floors enforced). |
| `actionable` | int | 1 if actionable (`NI01`–`NI03` forced to 0). |
| `confidence` | float 0 to 1 | Calibrated average of issue and severity confidence. Low values (`< 0.55`, ~3.9% of rows; `< 0.75`, ~15.9% of rows) indicate records for human review. |
| `safety_flag` | boolean | True for the 7 safety categories (`IT04`, `IT06`, `IT08`, `IT10`, `IT16`, `IT17`, `IT18`). |
| `escalate` | boolean | True when the row is a safety issue, or severity is high or critical. Use this for the red cards and the top of the list. |

**NI01–NI03 mean "no issue".** They are normal praise or neutral talk. Show them in sentiment/overview panels, never in the action list.

---

## 4. Columns of `emerging_flags`

| Column | Type | Meaning |
|---|---|---|
| `as_of_week_start` | date | Monday of the week the alert is about. |
| `store_id` | text | Which store. |
| `issue_type_id` | text | Which issue. Join to the taxonomy for the name. |
| `confidence` | float 0 to 1 | Strength of the alert. Sort the alert list by this. |
| `evidence_feedback_ids` | text | The ids that caused the alert, separated by `;`. Split on `;` and show 2 or 3 of the texts as proof. |

An alert means: this store and this issue jumped above its own historical baseline (or safety words spiked where they normally do not).

---

## 5. Do this before the load

```powershell
python check_handoff.py --classified data/classified_feedback.csv --flags data/emerging_flags.csv --taxonomy data/issue_taxonomy.csv --stores data/store_master.csv
```

It runs all 18 validation checks. The last line must say `ALL CHECKS PASSED (18/18)`. If not, stop and tell Member 1. Do not load broken data.

---

## 6. Do this after the load

Run `checks.sql`. Every query has the expected answer in its comment (including the expected `10999` `"Unknown store"` null `store_id` count).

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

## 8. Live single-feedback inference

For Manual Feedback Submission, Member 2 can import `pipeline.predict_feedback(text, metadata)` directly (pure `numpy` + `scipy` + `pandas` + `joblib`, zero `scikit-learn` dependency). See `INTEGRATION_CONTRACT.md`.

---

## 9. Numbers you can quote

- 39,769 complaints classified across 33 categories.
- Issue macro-F1 (5-fold Stratified CV): **0.927** (Temporal holdout weeks 11–13: **0.916**).
- Severity weighted-F1 (5-fold CV): **0.923**.
- Actionable=1 F1 (5-fold CV): **0.933**.
- Public emerging incident (`EX-1`) caught **2 weeks** before the naive detector (`2026-05-04` vs `2026-05-18`).
- `evaluate.py` primary score on canonical submission: **0.8665** (`lead_score = 0.6667`, `16/16` valid train-half flags, `flood_factor = 1.000`).
