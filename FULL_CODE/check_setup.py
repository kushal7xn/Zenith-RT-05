"""RT-05 - Step 0: check the project before you train.

Run this first. It prints what is missing or odd, then says GO or STOP.
It never changes your files.
"""

import glob
import os

import pandas as pd

DATA = "data"
FILES = {
    "feedback.csv": DATA + "/feedback.csv",
    "feedback_labels_train.csv": DATA + "/feedback_labels_train.csv",
    "issue_taxonomy.csv": DATA + "/issue_taxonomy.csv",
    "store_master.csv": DATA + "/store_master.csv",
    "week_calendar.csv": DATA + "/week_calendar.csv",
    "emerging_incidents_train.csv": DATA + "/emerging_incidents_train.csv",
}

problems = []


def line(title):
    print("\n" + "=" * 62)
    print(title)
    print("=" * 62)


def need_columns(df, name, cols):
    missing = [c for c in cols if c not in df.columns]
    if missing:
        problems.append(f"{name} is missing columns: {missing}")
        print(f"  MISSING columns in {name}: {missing}")
        print("  columns found:", df.columns.tolist())
    else:
        print(f"  columns OK in {name}")


line("1. FILES")
found = {}
for label, path in FILES.items():
    if os.path.exists(path):
        found[label] = path
        size = os.path.getsize(path) / 1024
        print(f"  OK      {label:32s} {size:10.1f} KB")
    else:
        print(f"  MISSING {label:32s} {path}")
for path in glob.glob("sample_submission/*"):
    print("  sample submission:", path, "<- copy its header for predict.py")

if "feedback.csv" not in found or "issue_taxonomy.csv" not in found:
    problems.append("feedback.csv or issue_taxonomy.csv not found. Fix the path first.")
    print("\nSTOP: cannot continue without the two main files.")
    raise SystemExit(1)

line("2. MAIN FEEDBACK FILE")
fb = pd.read_csv(found["feedback.csv"])
print("  rows:", len(fb))
need_columns(fb, "feedback.csv", ["feedback_id", "channel", "created_at", "store_id", "rating", "text"])
print("  duplicate feedback_id:", int(fb["feedback_id"].duplicated().sum()))
print("  empty text rows:", int(fb["text"].isna().sum()))
print("  store_id missing: %d (%.1f%%)" % (fb["store_id"].isna().sum(), fb["store_id"].isna().mean() * 100))
print("  rating missing:   %d (%.1f%%)" % (fb["rating"].isna().sum(), fb["rating"].isna().mean() * 100))
print("  date range:", fb["created_at"].min(), "->", fb["created_at"].max())
print("  channels:", fb["channel"].value_counts().to_dict())

line("3. TRAINING LABELS")
lab = pd.read_csv(found["feedback_labels_train.csv"])
print("  rows:", len(lab))
need_columns(lab, "labels", ["feedback_id", "issue_type_id", "severity", "actionable"])

if "feedback_id" in lab.columns and "feedback_id" in fb.columns:
    ids = set(fb["feedback_id"])
    joined = lab["feedback_id"].isin(ids).sum()
    print(f"  labels found in feedback.csv: {joined} of {len(lab)}")
    if joined < len(lab):
        problems.append(f"{len(lab) - joined} label rows have no matching feedback_id")

if "issue_type_id" in lab.columns:
    counts = lab["issue_type_id"].value_counts()
    print(f"\n  classes used: {counts.size}")
    print("  smallest 6 classes (these are the hard ones):")
    for k, v in counts.tail(6).items():
        print(f"    {k}: {v}")
    print("  largest 3 classes (a lazy model wins points here):")
    for k, v in counts.head(3).items():
        print(f"    {k}: {v}")

if "severity" in lab.columns:
    print("\n  severity:", lab["severity"].value_counts().to_dict())
    crit = int((lab["severity"].astype(str).str.lower() == "critical").sum())
    if crit < 100:
        print(f"  NOTE: only {crit} critical rows. Expect weak critical recall.")
        print("        The keyword flags in preprocessing.py help here.")
if "actionable" in lab.columns:
    print("  actionable:", lab["actionable"].value_counts().to_dict())

line("4. TAXONOMY")
tax = pd.read_csv(found["issue_taxonomy.csv"])
need_columns(tax, "issue_taxonomy.csv", ["issue_type_id", "issue_type", "owner_function"])
print("  categories:", len(tax))
print("  departments:", tax["owner_function"].value_counts().to_dict())
if "issue_type_id" in lab.columns:
    unseen = set(lab["issue_type_id"]) - set(tax["issue_type_id"])
    if unseen:
        problems.append(f"labels use ids not in taxonomy: {unseen}")
        print("  labels use unknown ids:", unseen)
    else:
        print("  every label id exists in the taxonomy: OK")

line("5. OPTIONAL FILES")
if "week_calendar.csv" in found:
    wc = pd.read_csv(found["week_calendar.csv"])
    print("  week_calendar columns:", wc.columns.tolist(), "| rows:", len(wc))
else:
    print("  week_calendar.csv not found. trend_detection.py will use dates.")
if "store_master.csv" in found:
    sm = pd.read_csv(found["store_master.csv"])
    print("  store_master columns:", sm.columns.tolist(), "| rows:", len(sm))

line("RESULT")
if problems:
    print("STOP. Fix these first:")
    for p in problems:
        print("  -", p)
else:
    print("GO. Setup looks correct. Next: python ai_engine/train.py")
