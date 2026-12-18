"""RT-05 - Step 4: predict every record and write the outputs.

Supports both:
  - Upgraded metadata-aware ColumnTransformer models (model_text + channel + rating)
  - Legacy text-only FeatureUnion models (model_text Series)

Uses temperature-scaled confidence so scores are calibrated in [0, 1].
"""

import argparse
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from department_router import load_router, route
from linear_text_model import pretokenize_texts
from preprocessing import prepare

ROOT = HERE.parent
DATA_ROOT = HERE if (HERE / "data").is_dir() else ROOT
DATA = DATA_ROOT / "data" / "feedback.csv"
TAXONOMY = DATA_ROOT / "data" / "issue_taxonomy.csv"
MODEL_DIR = HERE / "models"
SUBMISSION = HERE / "submission" / "R5_predictions.csv"
OUTPUT = HERE / "output" / "classified_feedback.csv"
SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}
NON_ISSUE = {"NI01", "NI02", "NI03"}


def _build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["model_text"] = df["model_text"].fillna("kwempty").astype(str)
    if "channel" in df.columns:
        out["channel"] = df["channel"].fillna("unknown").astype(str).str.strip().str.lower()
    else:
        out["channel"] = "unknown"
    if "rating" in df.columns:
        out["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    else:
        out["rating"] = np.nan
    return out


def _model_input(model, df: pd.DataFrame):
    """Return DataFrame for metadata-aware pipelines, or Series for legacy FeatureUnion."""
    if hasattr(model, "vectorizer"):
        return _build_feature_frame(df)
    steps = getattr(model, "named_steps", {})
    feat = steps.get("features")
    if feat is not None and hasattr(feat, "transformers"):
        return _build_feature_frame(df)
    return df["model_text"]


def load_calibration(model_dir: Path = MODEL_DIR) -> dict:
    """Load calibrated margin temperatures if present."""
    path = model_dir / "calibration.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
    return {}


def _margins_to_confidence(margins: np.ndarray, temperature: float | None = None) -> np.ndarray:
    if margins.ndim == 1:
        t = temperature if temperature is not None else 0.5
        p = 1.0 / (1.0 + np.exp(-np.clip(margins / t, -30, 30)))
        return np.maximum(p, 1.0 - p)
    n_classes = margins.shape[1]
    t = temperature if temperature is not None else (0.25 if n_classes > 10 else 0.45)
    scaled = margins / t
    scaled = scaled - scaled.max(axis=1, keepdims=True)
    exp = np.exp(np.clip(scaled, -30, 30))
    return exp.max(axis=1) / exp.sum(axis=1)


def confidence(model, X, temperature: float | None = None, pretokenized=None) -> np.ndarray:
    """Calibrated best-class confidence between 0 and 1, for any classifier."""
    if hasattr(model, "predict_proba"):
        return model.predict_proba(X).max(axis=1)
    margins = model.decision_function(X, pretokenized=pretokenized) if hasattr(model, "vectorizer") else model.decision_function(X)
    return _margins_to_confidence(margins, temperature=temperature)


def _predict_with_conf(model, x_in, temperature: float | None = None, pretokenized=None) -> tuple[np.ndarray, np.ndarray]:
    """Compute predictions and calibrated confidence in a single transform pass."""
    if hasattr(model, "vectorizer"):
        margins = model.decision_function(x_in, pretokenized=pretokenized)
        if margins.ndim == 1:
            preds = model.classes_[(margins > 0.0).astype(int)]
        else:
            preds = model.classes_[np.argmax(margins, axis=1)]
        confs = _margins_to_confidence(margins, temperature=temperature)
        return preds, confs
    return model.predict(x_in), confidence(model, x_in, temperature=temperature)


def classify_dataframe(
    df: pd.DataFrame,
    issue_model,
    severity_model,
    actionable_model,
    taxonomy: pd.DataFrame,
    router: dict,
    calibration: dict | None = None,
) -> pd.DataFrame:
    """Run Engine 1 classification + policy floors + routing on a feedback DataFrame."""
    cal = calibration or {}
    work = df.copy()
    work["text"] = work["text"].fillna("").astype(str)
    work = prepare(work)

    pretok = pretokenize_texts(work["model_text"]) if len(work) > 1 else None

    x_issue = _model_input(issue_model, work)
    x_sev = _model_input(severity_model, work)
    x_act = _model_input(actionable_model, work)

    t_issue = cal.get("issue", {}).get("temperature")
    issue_pred, issue_conf = _predict_with_conf(issue_model, x_issue, temperature=t_issue, pretokenized=pretok)
    work["issue_type_id"] = issue_pred
    work["issue_conf"] = np.round(issue_conf, 3)

    t_sev = cal.get("severity", {}).get("temperature")
    sev_pred, sev_conf = _predict_with_conf(severity_model, x_sev, temperature=t_sev, pretokenized=pretok)
    work["severity"] = sev_pred
    tax = taxonomy.copy()
    tax["policy_severity_floor"] = tax["policy_severity_floor"].fillna("low")
    floors = dict(zip(tax["issue_type_id"], tax["policy_severity_floor"]))
    work["severity"] = [
        max(
            str(predicted).lower(),
            str(floors.get(issue_id, "low")).lower(),
            key=SEVERITY_ORDER.get,
        )
        for issue_id, predicted in zip(work["issue_type_id"], work["severity"])
    ]
    work["sev_conf"] = np.round(sev_conf, 3)

    act_pred, _ = _predict_with_conf(actionable_model, x_act, temperature=None, pretokenized=pretok)
    work["actionable"] = act_pred.astype(int)
    work.loc[work["issue_type_id"].isin(NON_ISSUE), "actionable"] = 0
    work["confidence"] = ((work["issue_conf"] + work["sev_conf"]) / 2).round(3)

    return route(work, router)


def main():
    ap = argparse.ArgumentParser(description="RT-05 batch feedback prediction")
    ap.add_argument("--feedback", default=str(DATA))
    ap.add_argument("--submission-out", default=str(SUBMISSION))
    ap.add_argument("--classified-out", default=str(OUTPUT))
    args = ap.parse_args()

    sub_path = Path(args.submission_out)
    out_path = Path(args.classified_out)
    sub_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    feedback = pd.read_csv(args.feedback, dtype={"store_id": str})
    taxonomy = pd.read_csv(TAXONOMY)
    router = load_router(TAXONOMY)
    cal = load_calibration(MODEL_DIR)

    issue = joblib.load(MODEL_DIR / "issue.joblib")
    severity = joblib.load(MODEL_DIR / "severity.joblib")
    actionable = joblib.load(MODEL_DIR / "actionable.joblib")

    feedback = classify_dataframe(feedback, issue, severity, actionable, taxonomy, router, cal)

    sub = feedback[["feedback_id", "issue_type_id", "severity", "actionable"]]
    sub.to_csv(sub_path, index=False)
    print("submission rows:", len(sub), "->", sub_path)

    out = feedback[
        [
            "feedback_id", "channel", "created_at", "store_id", "rating",
            "text", "clean_text", "issue_type_id", "issue_type", "department",
            "severity", "actionable", "confidence", "safety_flag", "escalate",
        ]
    ]
    out.to_csv(out_path, index=False)
    print("classified rows:", len(out), "->", out_path)

    print("\nIssue counts:")
    print(out["issue_type_id"].value_counts().head(10))
    print("\nSeverity counts:")
    print(out["severity"].value_counts())
    print("\nEscalations:", int(out["escalate"].sum()))


if __name__ == "__main__":
    main()
