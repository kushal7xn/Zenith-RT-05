"""RT-05 - Step 4: predict every record and write the outputs.

Writes two files:
  submission/R5_predictions.csv        -> for evaluate.py
  ai_engine/output/classified_feedback.csv -> for Member 2 (Supabase import)

Change (v2): confidence now comes from a helper that works with LinearSVC.
LinearSVC has no predict_proba. For scores, we use softmax on its margins:
p = exp(m) / sum(exp(m)). The best class does not change, because softmax
keeps the order of the scores. Column names and order are unchanged.
"""

import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from department_router import load_router, route
from preprocessing import prepare

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data" / "feedback.csv"
TAXONOMY = ROOT / "data" / "issue_taxonomy.csv"
MODEL_DIR = HERE / "models"
SUBMISSION = ROOT / "submission" / "R5_predictions.csv"
OUTPUT = HERE / "output" / "classified_feedback.csv"
SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}
NON_ISSUE = {"NI01", "NI02", "NI03"}


def confidence(model, texts: pd.Series) -> np.ndarray:
    """Best-class confidence between 0 and 1, for any sklearn classifier."""
    if hasattr(model, "predict_proba"):
        return model.predict_proba(texts).max(axis=1)
    margins = model.decision_function(texts)
    if margins.ndim == 1:                     # binary model
        p = 1.0 / (1.0 + np.exp(-margins))
        return np.maximum(p, 1.0 - p)
    margins = margins - margins.max(axis=1, keepdims=True)
    exp = np.exp(margins)
    return exp.max(axis=1) / exp.sum(axis=1)


def main():
    SUBMISSION.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    feedback = pd.read_csv(DATA)
    feedback = prepare(feedback)

    issue = joblib.load(MODEL_DIR / "issue.joblib")
    severity = joblib.load(MODEL_DIR / "severity.joblib")
    actionable = joblib.load(MODEL_DIR / "actionable.joblib")

    texts = feedback["model_text"]
    feedback["issue_type_id"] = issue.predict(texts)
    feedback["issue_conf"] = np.round(confidence(issue, texts), 3)
    feedback["severity"] = severity.predict(texts)
    taxonomy = pd.read_csv(TAXONOMY)
    taxonomy["policy_severity_floor"] = taxonomy["policy_severity_floor"].fillna("low")
    floors = dict(zip(taxonomy["issue_type_id"], taxonomy["policy_severity_floor"]))
    feedback["severity"] = [
        max(
            predicted.lower(),
            floors.get(issue_id, "low").lower(),
            key=SEVERITY_ORDER.get,
        )
        for issue_id, predicted in zip(feedback["issue_type_id"], feedback["severity"])
    ]
    feedback["sev_conf"] = np.round(confidence(severity, texts), 3)
    feedback["actionable"] = actionable.predict(texts).astype(int)
    feedback.loc[feedback["issue_type_id"].isin(NON_ISSUE), "actionable"] = 0
    feedback["confidence"] = (
        (feedback["issue_conf"] + feedback["sev_conf"]) / 2
    ).round(3)

    # routing: department, safety flag, escalate flag
    feedback = route(feedback, load_router())

    # ---- file 1: the submission. Columns follow the sample submission.
    sub = feedback[["feedback_id", "issue_type_id", "severity", "actionable"]]
    sub.to_csv(SUBMISSION, index=False)
    print("submission rows:", len(sub), "->", SUBMISSION)

    # ---- file 2: the full table for the database and dashboard
    out = feedback[
        [
            "feedback_id", "channel", "created_at", "store_id", "rating",
            "text", "clean_text", "issue_type_id", "issue_type", "department",
            "severity", "actionable", "confidence", "safety_flag", "escalate",
        ]
    ]
    out.to_csv(OUTPUT, index=False)
    print("classified rows:", len(out), "->", OUTPUT)

    print("\nIssue counts:")
    print(out["issue_type_id"].value_counts().head(10))
    print("\nSeverity counts:")
    print(out["severity"].value_counts())
    print("\nEscalations:", int(out["escalate"].sum()))


if __name__ == "__main__":
    main()