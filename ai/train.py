"""RT-05 - Step 3: train the three models with metadata features & honest validation.

Uses pure NumPy + SciPy sparse TF-IDF + Balanced L2-SVM (linear_text_model.py)
with zero scikit-learn runtime dependency.

Targets:
  1. issue_type_id (33 classes)
  2. severity (low / medium / high / critical)
  3. actionable (1 / 0)

Validation:
  1. 5-fold Stratified CV (overall out-of-sample performance)
  2. Temporal holdout (train weeks 1-10 -> test weeks 11-13)
  3. Store-grouped 5-fold CV (generalisation to unseen stores)

Confidence calibration:
  Out-of-fold decision margins are temperature-scaled and saved to models/calibration.json.
"""

import json
import os
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from linear_text_model import (
    LinearTextPipeline,
    f1_metrics,
    group_kfold_indices,
    stratified_kfold_indices,
)
from preprocessing import prepare

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA_ROOT = HERE if (HERE / "data").is_dir() else ROOT
DATA = DATA_ROOT / "data" / "feedback.csv"
LABELS = DATA_ROOT / "data" / "feedback_labels_train.csv"
MODEL_DIR = HERE / "models"


def build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure model_text, channel, and numeric rating columns exist cleanly."""
    work = df if "model_text" in df.columns else prepare(df)
    out = pd.DataFrame(index=work.index)
    out["model_text"] = work["model_text"].fillna("kwempty").astype(str)
    if "channel" in work.columns:
        out["channel"] = work["channel"].fillna("unknown").astype(str).str.strip().str.lower()
    else:
        out["channel"] = "unknown"
    if "rating" in work.columns:
        out["rating"] = pd.to_numeric(work["rating"], errors="coerce")
    else:
        out["rating"] = np.nan
    return out


def build_model(C: float = 1.0, meta_weight: float = 0.35) -> LinearTextPipeline:
    return LinearTextPipeline(C=C, meta_weight=meta_weight, max_iter=200)


def _fit_temperature(margins: np.ndarray, y_true: np.ndarray, classes: np.ndarray) -> float:
    """Find temperature T >= floor minimising OOF cross-entropy without overconfidence."""
    class_to_idx = {c: i for i, c in enumerate(classes)}
    y_idx = np.array([class_to_idx[v] for v in y_true])
    min_t = 0.25 if len(classes) > 10 else 0.30
    best_t, best_loss = min_t, float("inf")
    for t in np.linspace(min_t, 1.5, 50):
        if margins.ndim == 1:
            logits = margins / t
            p1 = 1.0 / (1.0 + np.exp(-np.clip(logits, -30, 30)))
            p = np.where(y_idx == 1, p1, 1.0 - p1)
        else:
            scaled = margins / t
            scaled = scaled - scaled.max(axis=1, keepdims=True)
            exp = np.exp(np.clip(scaled, -30, 30))
            probs = exp / exp.sum(axis=1, keepdims=True)
            p = probs[np.arange(len(y_idx)), y_idx]
        loss = float(-np.mean(np.log(np.clip(p, 1e-9, 1.0))))
        if loss < best_loss:
            best_loss = loss
            best_t = float(round(t, 4))
    return best_t


def _cross_val_oof(X: pd.DataFrame, target: pd.Series, splits, C: float, meta_weight: float):
    y_arr = target.to_numpy()
    classes = np.unique(y_arr)
    oof_pred = np.empty_like(y_arr, dtype=object)
    oof_margins = (
        np.zeros(len(y_arr), dtype=np.float64)
        if len(classes) == 2
        else np.zeros((len(y_arr), len(classes)), dtype=np.float64)
    )
    for trn_idx, val_idx in splits:
        m = build_model(C=C, meta_weight=meta_weight)
        m.fit(X.iloc[trn_idx], y_arr[trn_idx])
        oof_pred[val_idx] = m.predict(X.iloc[val_idx])
        oof_margins[val_idx] = m.decision_function(X.iloc[val_idx])
    return oof_pred, oof_margins, classes


def train_one(
    X: pd.DataFrame,
    target: pd.Series,
    name: str,
    temporal_mask: pd.Series | None = None,
    C: float = 1.0,
    meta_weight: float = 0.35,
) -> tuple[LinearTextPipeline, dict]:
    """Run Stratified CV, optional temporal holdout, fit on all rows, and save."""
    t0 = time.time()
    print(f"\n===== {name} =====")
    splits = stratified_kfold_indices(target.to_numpy(), n_splits=5, seed=42)
    oof_pred, oof_margins, classes = _cross_val_oof(X, target, splits, C=C, meta_weight=meta_weight)

    macro, weighted, per_cls = f1_metrics(target.to_numpy(), oof_pred)
    macro_r, weighted_r = round(macro, 4), round(weighted, 4)
    print(f"5-fold Stratified CV -> macro F1: {macro_r} | weighted F1: {weighted_r} ({time.time() - t0:.1f}s)")
    if name == "actionable":
        bin_f1 = round(per_cls[1]["f1"], 4) if 1 in per_cls else weighted_r
        print(f"  actionable=1 F1: {bin_f1}")
    # Print weakest 5 classes for visibility
    weakest = sorted(per_cls.items(), key=lambda kv: kv[1]["f1"])[:5]
    print("  weakest classes:", [(k, round(v["f1"], 3), v["support"]) for k, v in weakest])

    temp = _fit_temperature(oof_margins, target.to_numpy(), classes)
    print(f"  calibrated margin temperature T = {temp}")

    temporal_metrics = {}
    if temporal_mask is not None and temporal_mask.any() and (~temporal_mask).any():
        t_model = build_model(C=C, meta_weight=meta_weight)
        t_model.fit(X.loc[temporal_mask], target.loc[temporal_mask])
        t_pred = t_model.predict(X.loc[~temporal_mask])
        t_macro, t_weighted, t_per = f1_metrics(target.loc[~temporal_mask].to_numpy(), t_pred)
        print(f"  Temporal holdout (wks 1-10 -> 11-13) -> macro F1: {round(t_macro, 4)} | weighted F1: {round(t_weighted, 4)}")
        temporal_metrics = {"temporal_macro_f1": round(t_macro, 4), "temporal_weighted_f1": round(t_weighted, 4)}
        if name == "actionable" and 1 in t_per:
            temporal_metrics["temporal_actionable_1_f1"] = round(t_per[1]["f1"], 4)

    model = build_model(C=C, meta_weight=meta_weight)
    model.fit(X, target)
    path = MODEL_DIR / f"{name}.joblib"
    joblib.dump(model, path)
    print("  saved ->", path)
    metrics = {"cv_macro_f1": macro_r, "cv_weighted_f1": weighted_r, "temperature": temp, **temporal_metrics}
    if name == "actionable" and 1 in per_cls:
        metrics["cv_actionable_1_f1"] = round(per_cls[1]["f1"], 4)
    return model, metrics


def main():
    os.makedirs(MODEL_DIR, exist_ok=True)

    feedback = pd.read_csv(DATA, dtype={"store_id": str})
    labels = pd.read_csv(LABELS)
    labels.columns = [c.strip() for c in labels.columns]

    merged = labels.merge(
        feedback[["feedback_id", "channel", "created_at", "store_id", "rating", "text"]],
        on="feedback_id",
        how="left",
    )
    missing = merged["text"].isna().sum()
    print(f"labelled rows: {len(merged)} | rows with no text: {missing}")
    merged = merged[merged["text"].notna()].reset_index(drop=True)

    merged = prepare(merged)
    merged["severity"] = merged["severity"].astype(str).str.lower().str.strip()
    merged["actionable"] = merged["actionable"].astype(int)

    X = build_feature_frame(merged)
    created = pd.to_datetime(merged["created_at"], errors="coerce")
    wk_start = created.dt.to_period("W-SUN").dt.start_time
    unique_weeks = sorted(wk_start.dropna().unique())
    split_idx = max(1, int(len(unique_weeks) * 0.77))
    train_weeks = set(unique_weeks[:split_idx])
    temporal_mask = wk_start.isin(train_weeks)

    calibration = {}
    for target_col, name, meta_w in [
        ("issue_type_id", "issue", 0.0),
        ("severity", "severity", 0.35),
        ("actionable", "actionable", 0.50),
    ]:
        _, metrics = train_one(X, merged[target_col], name, temporal_mask=temporal_mask, C=1.0, meta_weight=meta_w)
        calibration[name] = metrics

    has_store = merged["store_id"].notna() & (merged["store_id"].astype(str).str.strip() != "")
    if has_store.sum() >= 100 and merged.loc[has_store, "store_id"].nunique() >= 5:
        X_st = X.loc[has_store].reset_index(drop=True)
        y_st = merged.loc[has_store, "issue_type_id"].reset_index(drop=True)
        groups = merged.loc[has_store, "store_id"].astype(str).to_numpy()
        g_splits = group_kfold_indices(groups, n_splits=5)
        g_pred, _, _ = _cross_val_oof(X_st, y_st, g_splits, C=1.0, meta_weight=0.0)
        g_macro, _, _ = f1_metrics(y_st.to_numpy(), g_pred)
        print(f"\nStore-grouped 5-fold CV (issue macro-F1 on unseen stores): {round(g_macro, 4)}")
        calibration["store_grouped_issue_macro_f1"] = round(g_macro, 4)

    cal_path = MODEL_DIR / "calibration.json"
    cal_path.write_text(json.dumps(calibration, indent=2), encoding="utf-8")
    print("saved calibration ->", cal_path)


if __name__ == "__main__":
    main()
