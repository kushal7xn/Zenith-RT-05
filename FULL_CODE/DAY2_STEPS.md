# Day 2 — Build the AI engine (step by step)

## What your explore output tells us

| What you saw | What it means for the model |
|---|---|
| 33 categories, 3,000 labels | About 90 labels per category on average. Enough to start. |
| IT04 = 37, IT10 = 45, IT18 = 45, IT09 = 46, IT17 = 50 | These are the weak classes. A normal model forgets them. |
| NI01 = 214, NI02 = 211 | A lazy model can guess these two often and look good. Watch macro F1, not accuracy. |
| critical = 41 | Only 41 rows. Do not trust critical recall at first. The keyword flags help. |
| actionable 1776 / 1224 | Not badly unbalanced. Plain accuracy is still a poor guide. |
| IT10 = refrigeration, IT04 = misconduct | These look like the kind of incidents the organisers plant. They matter more than their 45 labels suggest. |

So the plan: train a model that is fair across all 33 classes, then fix the weak ones by hand.

## Files you copy in

Copy the `ai_engine` folder from this chat into your project root. The project
root is the folder that holds `data/`, `baseline/` and `evaluate.py`.

```
R5_Voice_of_Store_Engine/
├── data/                     organiser files - read only
├── baseline/baseline.py
├── evaluate.py
├── submission/
└── ai_engine/
    ├── check_setup.py
    ├── preprocessing.py
    ├── department_router.py
    ├── train.py
    ├── predict.py
    └── trend_detection.py
```

| File | Job |
|---|---|
| `check_setup.py` | Checks paths, columns, the label join and class counts. |
| `preprocessing.py` | Cleans text and adds safety keyword flags. |
| `department_router.py` | Maps issue to department from the taxonomy. |
| `train.py` | Trains issue type, severity and actionable. Saves 3 models. |
| `predict.py` | Predicts all 39,769 rows. Writes the submission and the database table. |
| `trend_detection.py` | Finds emerging issues and safety escalations. |

## Step 0 — check the setup

```bash
python ai_engine/check_setup.py
```

Read the last line. It says `GO` or `STOP`.

Look for these numbers:

- `labels found in feedback.csv: 3000 of 3000`. Fewer means the join will lose rows.
- `every label id exists in the taxonomy: OK`.
- `duplicate feedback_id: 0`.
- The columns of `week_calendar.csv` and the header of the sample submission. Send both to me.

If it prints `STOP`, fix those lines first. Do not train yet.

## Step 1 — check the cleaning by eye

```bash
python ai_engine/preprocessing.py
```

It prints four sentences and what the model will see. Check that Hinglish words stay, and that `kw...` flags appear on the freezer and billing lines.

The model never edits your CSV. It reads `text` and makes a new column.

## Step 2 — check the routing

```bash
python ai_engine/department_router.py
```

It must print `Loaded 33 categories`. It reads the departments from the taxonomy, so IT14 goes to Supply Chain and IT04 goes to HR without you typing them.

## Step 3 — train

On Windows PowerShell:

```powershell
$env:PYTHONPATH="ai_engine"
python ai_engine\train.py
```

On Mac/Linux:

```bash
PYTHONPATH=ai_engine python ai_engine/train.py
```

This takes a few minutes. It runs 5-fold cross-validation, so every score is
from rows the model did not train on. It prints three blocks: `issue`,
`severity`, `actionable`.

How to read each block:

- `macro F1` — the honest score. Every class counts the same, so a forgotten small class pulls it down.
- `weighted F1` — high even when small classes fail. Do not be fooled by it.
- The per-class table — find IT04, IT10, IT17, IT18 and critical. If recall there is 0.00, we fix it next.

Copy the whole output back to me.

## Step 4 — predict all 39,769 rows

```bash
PYTHONPATH=ai_engine python ai_engine/predict.py
```

It prints row counts and the top issues. Then check the submission file:

```bash
head -3 submission/R5_predictions.csv
```

Open `sample_submission/*.csv` too. The column names and the order must match.
If they differ, send me both headers and we change one line in `predict.py`.

## Step 5 — run the official scorer

```bash
python evaluate.py --submission submission/R5_predictions.csv --truth data/feedback_labels_train.csv
```

Run the organiser's `baseline.py` the same way if you have not yet. Your score
must beat the baseline. Save both numbers.

## Step 6 — find emerging issues

```bash
PYTHONPATH=ai_engine python ai_engine/trend_detection.py
```

It writes four files in `ai_engine/output/`:

| File | Use |
|---|---|
| `classified_feedback.csv` | Member 2 imports this to Supabase. |
| `store_issue_weekly.csv` | Weekly chart data for Member 3. |
| `emerging_alerts.csv` | The emerging issue page. |
| `safety_escalations.csv` | High priority incident list. |

Read `emerging_alerts.csv` with your eyes. If it is empty, the thresholds are too
high. If it has hundreds of rows, they are too low. We tune `MIN_REPORTS`,
`MIN_RATE` and `GROWTH` at the top of the file.

## Step 7 — only then improve

Do this in order, one change at a time, and write down the score after each try:

1. Raise or lower `C` in `train.py` (5.0 is the first guess).
2. Add more words to `KEYWORDS` in `preprocessing.py`, using real lines from your data.
3. Add a rule override for a weak class after the model predicts. Example: the word `freezer` plus `not cooling` means IT10.
4. Check the three planted incidents by hand. If the model misses them, fix those cases.

## What to send back

1. Full output of `check_setup.py`.
2. Full output of `train.py`.
3. The score line from `evaluate.py`, and the baseline score.
4. The sample submission header.
5. The column names of `week_calendar.csv`.

## Two rules

- Never edit a file in `data/`.
- If a script prints an error, send the whole text. Do not change code at random.
