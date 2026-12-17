r"""RT-05 - compare model settings honestly, and show where the model is wrong.

This script trains nothing that you keep. It only scores settings with
5-fold cross-validation on the 3,000 labelled rows. That number is honest:
every row is predicted by a model that did not see it.

Two sections:

  A. Five configurations, scored on issue type and on severity.
  B. Where the current model loses points: the most common confusions,
     the weakest categories, and real example texts it gets wrong.

Run from the project root (takes a few minutes):

    python ai_engine\tune_models.py
"""

import argparse
import time

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

from preprocessing import prepare

DATA = "data/feedback.csv"
LABELS = "data/feedback_labels_train.csv"


def make_pipeline(word_ng=(1, 2), char_ng=(3, 5), min_df_char=3,
                  clf=None) -> Pipeline:
    features = FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=word_ng, min_df=2,
                                 sublinear_tf=True, lowercase=False)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=char_ng,
                                 min_df=min_df_char, sublinear_tf=True,
                                 max_features=200_000, lowercase=False)),
    ])
    if clf is None:
        clf = LogisticRegression(C=5.0, class_weight="balanced", max_iter=2000)
    return Pipeline([("features", features), ("clf", clf)])


CONFIGS = {
    "current: word 1-2, char 3-5, C=5":
        lambda: make_pipeline(clf=LogisticRegression(C=5.0, class_weight="balanced", max_iter=2000)),
    "C=1 (less overfit)":
        lambda: make_pipeline(clf=LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000)),
    "C=10 (more detail)":
        lambda: make_pipeline(clf=LogisticRegression(C=10.0, class_weight="balanced", max_iter=2000)),
    "char 2-6 (longer word pieces)":
        lambda: make_pipeline(char_ng=(2, 6), clf=LogisticRegression(C=5.0, class_weight="balanced", max_iter=2000)),
        "LinearSVC C=1 (different algorithm)":
        lambda: make_pipeline(clf=LinearSVC(C=1.0, class_weight="balanced", max_iter=5000, random_state=42)),
    "LinearSVC C=1 calibrated (new train.py)":
        lambda: make_pipeline(clf=CalibratedClassifierCV(
            LinearSVC(C=1.0, class_weight="balanced", max_iter=5000, random_state=42),
            cv=3, method="sigmoid")),
}


def score_config(name, build, texts, target, folds):
    model = build()
    start = time.time()
    pred = cross_val_predict(model, texts, target, cv=folds, n_jobs=-1)
    macro = f1_score(target, pred, average="macro", zero_division=0)
    weighted = f1_score(target, pred, average="weighted", zero_division=0)
    print(f"  {name:<38} macro {macro:.4f}   weighted {weighted:.4f}   ({time.time() - start:.0f}s)")
    return pred, macro


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--feature-csv", default=DATA)
    ap.add_argument("--label-csv", default=LABELS)
    args = ap.parse_args()

    fb = pd.read_csv(args.feature_csv)
    labels = pd.read_csv(args.label_csv)
    labels.columns = [c.strip() for c in labels.columns]
    merged = labels.merge(fb[["feedback_id", "text"]], on="feedback_id", how="left")
    merged = merged[merged["text"].notna()].reset_index(drop=True)
    merged = prepare(merged)
    merged["severity"] = merged["severity"].astype(str).str.lower().str.strip()
    texts = merged["model_text"]
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    print(f"labelled rows: {len(merged)}")

    print("\nA. configurations (5-fold cross-validation, macro F1)")
    print("\n  issue type (33 categories)")
    issue_preds = {}
    for name, build in CONFIGS.items():
        pred, _ = score_config(name, build, texts, merged["issue_type_id"], folds)
        issue_preds[name] = pred

    print("\n  severity (4 classes)")
    for name, build in CONFIGS.items():
        score_config(name, build, texts, merged["severity"], folds)

    print("\n  actionable (2 classes)")
    for name, build in CONFIGS.items():
        score_config(name, build, texts, merged["actionable"].astype(int), folds)

    # ---- B. where the current model loses points
    first = list(CONFIGS)[0]
    pred = issue_preds[first]
    truth = merged["issue_type_id"]
    print(f"\nB. where '{first}' is wrong (issue type)")
    print("  weakest categories (support >= 10):")
    report = pd.DataFrame({"truth": truth, "pred": pred})
    f1_per = {}
    for cls in truth.unique():
        mask = truth == cls
        if mask.sum() >= 10:
            f1_per[cls] = f1_score(truth[mask], pred[mask], average="micro", zero_division=0)
    for cls, val in sorted(f1_per.items(), key=lambda x: x[1])[:8]:
        print(f"    {cls}  recall {val:.3f}  ({int((truth == cls).sum())} rows)")

    pairs = report[report["truth"] != report["pred"]]
    top = pairs.value_counts().head(10)
    print("\n  most common confusions (true -> predicted):")
    for (t, p), n in top.items():
        print(f"    {t} -> {p}   {n} times")

    print("\n  five real examples it gets wrong:")
    shown = 0
    for i, row in merged.iterrows():
        if truth[i] != pred[i] and shown < 5:
            print(f"    true {truth[i]}, predicted {pred[i]}: {str(row['text'])[:90]!r}")
            shown += 1


if __name__ == "__main__":
    main()