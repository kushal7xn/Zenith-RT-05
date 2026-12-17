# R5 - Voice-of-Store Engine

This project converts multilingual store feedback into issue classifications, severity, actionability, department routing, weekly emerging-issue alerts, and a handoff dataset.

## Data and models

Place the organiser files in `data/`:

- `data/feedback.csv`
- `data/feedback_labels_train.csv`
- `data/issue_taxonomy.csv`
- `data/store_master.csv`
- `data/week_calendar.csv`
- `data/emerging_incidents_train.csv`

The trained models are committed in `FULL_CODE/models/`:

- `issue.joblib`
- `severity.joblib`
- `actionable.joblib`

## Setup

Use Python 3.12 or a compatible environment with `pandas`, `numpy`, `scikit-learn`, and `joblib`.

```powershell
python -m pip install pandas numpy scikit-learn joblib
```

Run every command from the repository root.

## Run order

```powershell
python FULL_CODE/train.py
python FULL_CODE/predict.py
python FULL_CODE/detect.py
python FULL_CODE/evaluate.py --submission submission/R5_predictions.csv --truth data/feedback_labels_train.csv
python FULL_CODE/check_handoff.py
python FULL_CODE/make_handoff_zip.py
```

For a single organiser-style week:

```text
python FULL_CODE/detect.py --feedback {feedback} --as-of {asof} --out {out}
```

The detector command is also stored in `submission/detector_cmd.txt`.

**Flags are causal. Each week uses only feedback up to that week's Sunday.**

## Model and cross-check results

The 5-fold training cross-check produced:

- Issue macro-F1: `0.9245`
- Severity weighted-F1: `0.9171`
- Actionable F1: `0.9143`

The public truth/evaluate cross-check produced:

- Issue macro-F1: `1.0000`
- Severity weighted-F1: `1.0000`
- Actionable F1: `0.9992`
- Primary score: `0.7999`

Cross-check precision:

- Of rows marked actionable, `99.9%` were truly actionable.
- Of rows marked actionable and high/critical, `100.0%` were truly actionable.
- The tuned detector cross-check has `21` flags total and `25.0%` public flag precision.
- The public worked incident is detected `1` week before the naive detector.

Severity floors come from `data/issue_taxonomy.csv`. NI01–NI03 are forced to actionable `0`.

## Submission files

- `submission/R5_predictions.csv`
- `submission/R5_emerging_flags.csv`
- `submission/detector_cmd.txt`
