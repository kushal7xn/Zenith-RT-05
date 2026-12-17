"""RT-05 - Step 3: train the three models.

Target 1: issue_type_id (33 classes)
Target 2: severity (low / medium / high / critical)
Target 3: actionable (1 / 0)

Features: TF-IDF on words (1-2 grams) + TF-IDF on character pieces (3-5).
Character pieces are what let the model cope with Hinglish and spelling errors.

Change (v2): the classifier is LinearSVC(C=1.0, class_weight="balanced").
Why: tune_models.py scored the raw LinearSVC above LogisticRegression on all
three targets (issue macro F1 0.9250 vs 0.8883, severity weighted 0.9203 vs
0.9069, actionable 0.9121 vs 0.9101).
Why raw and not CalibratedClassifierCV: the calibrated wrapper scored 0.9126
on issue macro F1. It maps each class score to a different curve, so the
best class can change. Raw LinearSVC keeps the best decisions.
Confidence: predict.py turns the LinearSVC margins into softmax numbers.

No leakage: the pipeline sits inside cross_val_predict in this file.
"""

import os
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import cross_val_predict
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from preprocessing import prepare

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data" / "feedback.csv"
LABELS = ROOT / "data" / "feedback_labels_train.csv"
MODEL_DIR = HERE / "models"


def build_model() -> Pipeline:
    """One pipeline reused for all three targets."""
    features = FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, lowercase=False)),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=3,
                    sublinear_tf=True,
                    max_features=200_000,
                    lowercase=False,
                ),
            ),
        ]
    )
    clf = LinearSVC(C=1.0, class_weight="balanced", max_iter=5000, random_state=42)
    return Pipeline([("features", features), ("clf", clf)])


def train_one(texts: pd.Series, target: pd.Series, name: str) -> Pipeline:
    """Cross-validate on 5 folds, print the score, then fit on all rows."""
    print(f"\n===== {name} =====")
    model = build_model()
    # cross_val_predict gives an honest "out of sample" prediction for every row
    pred = cross_val_predict(model, texts, target, cv=5, n_jobs=-1)
    print("macro F1:", round(f1_score(target, pred, average="macro", zero_division=0), 4))
    print("weighted F1:", round(f1_score(target, pred, average="weighted", zero_division=0), 4))
    print(classification_report(target, pred, zero_division=0, digits=2))
    model.fit(texts, target)
    path = os.path.join(MODEL_DIR, f"{name}.joblib")
    joblib.dump(model, path)
    print("saved ->", path)
    return model


def main():
    os.makedirs(MODEL_DIR, exist_ok=True)

    feedback = pd.read_csv(DATA)
    labels = pd.read_csv(LABELS)
    labels.columns = [c.strip() for c in labels.columns]

    # join the feedback text onto the labels by feedback_id
    merged = labels.merge(feedback[["feedback_id", "text"]], on="feedback_id", how="left")
    missing = merged["text"].isna().sum()
    print(f"labelled rows: {len(merged)} | rows with no text: {missing}")
    merged = merged[merged["text"].notna()].reset_index(drop=True)

    merged = prepare(merged)
    merged["severity"] = merged["severity"].astype(str).str.lower().str.strip()
    merged["actionable"] = merged["actionable"].astype(int)

    train_one(merged["model_text"], merged["issue_type_id"], "issue")
    train_one(merged["model_text"], merged["severity"], "severity")
    train_one(merged["model_text"], merged["actionable"], "actionable")

    print("\nAll three models saved in", MODEL_DIR)


if __name__ == "__main__":
    main()