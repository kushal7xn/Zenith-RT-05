r"""RT-05 - the emerging-issue detector.

Two ways to run it.

1. Full submission (no arguments). Writes every week in week_calendar.csv:

       python ai_engine\detect.py

2. One week, as the organiser re-runs it:

       python ai_engine\detect.py --feedback <feedback.csv> --as-of 2026-05-13 --out <flags.csv>

   Any day of the week becomes that week's Monday. Only rows up to that
   Sunday are used, so the detector never looks into the future.

The output columns are exactly those of sample_submission/R5_emerging_flags.csv:

    as_of_week_start,store_id,issue_type_id,confidence,evidence_feedback_ids

Rule, for one store and one issue type:
  A. volume jump:  at least MIN_REPORTS reports this week, the z-score
     against the previous LOOKBACK weeks is at least MIN_Z, and (if
     MIN_RATE > 0) the rate is at least MIN_RATE per 1000 feedback rows
     of that store in that week. OR
  B. word evidence: at least MIN_WORDS reports this week mention a word
     that belongs to this issue (worm, expired, cockroach ...), while the
     store's own word hits for this issue normally average WORD_HISTORY
     a week or less.
At most MAX_FLAGS flags per week, best first. "No issue" types are never flagged.

Change (v2):
  - All thresholds are command line options. No need to edit the file to test.
  - New rate test (--min-rate). The old rule ignored store size, so a big
    store could pass on raw counts alone. Totals were computed but unused.
  - Rule B now compares against the store's own history of word hits
    (not the history of all reports of that issue).
  - detect_all() is reusable, so sweep_detector.py tests the exact same code.
  - Defaults are the old rule, except the word-history basis. Run
    sweep_detector.py to choose the thresholds on your data.
"""

import argparse
from pathlib import Path
from types import SimpleNamespace

import joblib
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
MODEL_DIR = HERE / "models"
ROOT = HERE.parent

NON_ISSUE = {"NI01", "NI02", "NI03"}

DEFAULTS = {
    "lookback": 8,          # weeks of history for the baseline
    "first_index": 4,       # need four weeks of history before any flag
    "max_flags": 3,         # alert rows per week
    "min_reports": 3,       # rule A: reports this week
    "min_z": 3.0,           # rule A: z-score against the lookback weeks
    "min_rate": 0.0,        # rule A: reports per 1000 store rows (0 = off)
    "min_words": 2,         # rule B: word hits this week
    "word_history": 1.0,    # rule B: mean word hits per week in the lookback
}

# Words that point to a physical or safety problem, per issue type.
# If a store that normally never sees these words sees two in one week,
# that is worth an alert even when the count is small.
SAFETY_WORDS = {
    "IT17": ["worm", "insect", "keed", "puzhu", "kide", "stone", "pathar", "dagad",
             "glass", "kaanch", "hair", "mudi", "metal pin", "foreign object"],
    "IT10": ["freezer", "fridge", "not cooling", "melt", "cold chain"],
    "IT16": ["expired", "expiry", "use by", "use-by"],
    "IT18": ["allergen", "allergy", "ingredient", "label"],
    "IT06": ["cockroach", "rat", "pest", "hygiene", "washroom", "filthy"],
    "IT04": ["abuse", "rude", "harass", "shout", "misbehav"],
    "IT08": ["wet floor", "slip", "wire", "shock", "fire"],
    "IT09": ["leak", "seepage", "ceiling"],
}

COLUMNS = ["as_of_week_start", "store_id", "issue_type_id",
           "confidence", "evidence_feedback_ids"]


# ------------------------------------------------------------------ loading
def load_feedback(path: str) -> pd.DataFrame:
    """Read the feedback file and label every row with the saved model."""
    from preprocessing import prepare

    df = pd.read_csv(path, dtype={"store_id": str})
    df["text"] = df["text"].fillna("")
    df["created_at"] = pd.to_datetime(df["created_at"], errors="coerce", utc=True)
    df["created_at"] = df["created_at"].dt.tz_localize(None)
    df = df.dropna(subset=["created_at"]).copy()

    df = prepare(df)
    model = joblib.load(MODEL_DIR / "issue.joblib")
    df["issue_type_id"] = model.predict(df["model_text"])
    df["week"] = df["created_at"].dt.to_period("W-SUN").dt.start_time

    low = df["text"].str.lower()
    df["word_hit"] = False
    for issue, words in SAFETY_WORDS.items():
        hit = low.str.contains("|".join(words), na=False, regex=True)
        df.loc[hit & (df["issue_type_id"] == issue), "word_hit"] = True
    return df


def read_weeks(folder: Path) -> list:
    """The week list from week_calendar.csv, next to the feedback file if possible."""
    for base in (folder, ROOT / "data"):
        path = base / "week_calendar.csv"
        if path.exists():
            cal = pd.read_csv(path)
            return [pd.Timestamp(w) for w in cal["week_start"].astype(str)]
    raise FileNotFoundError("week_calendar.csv not found next to the feedback file")


def read_store_names(folder: Path) -> dict:
    """Store names, only to break ties the same way every run."""
    for base in (folder, ROOT / "data"):
        path = base / "store_master.csv"
        if path.exists():
            sm = pd.read_csv(path, dtype={"store_id": str})
            return dict(zip(sm["store_id"], sm["store_name"]))
    return {}


# ------------------------------------------------------------------ tables
def build_tables(df: pd.DataFrame, weeks: list):
    """Per store+issue: reports per week, word hits per week, and store totals."""
    work = df[df["store_id"].notna() & (df["store_id"] != "")]
    work = work[~work["issue_type_id"].isin(NON_ISSUE)]
    key = ["store_id", "issue_type_id", "week"]

    counts = (
        work.groupby(key).size().unstack(fill_value=0)
        .reindex(columns=weeks, fill_value=0).fillna(0)
    )
    words = (
        work[work["word_hit"]].groupby(key).size().unstack(fill_value=0)
        .reindex(columns=weeks, fill_value=0).reindex_like(counts).fillna(0)
    )
    totals = (
        df[df["store_id"].notna() & (df["store_id"] != "")]
        .groupby(["store_id", "week"]).size().unstack(fill_value=0)
        .reindex(columns=weeks, fill_value=0).fillna(0)
    )
    return counts, words, totals


def candidates(counts, words, totals, i, p=DEFAULTS):
    """All store+issue pairs that pass rule A or rule B in week index i."""
    cur = counts.iloc[:, i].astype(float)
    lo = max(0, i - p.lookback)
    hist = counts.iloc[:, lo:i].astype(float)
    mu = hist.mean(axis=1)
    sd = hist.std(axis=1, ddof=0).clip(lower=1.0)
    z = (cur - mu) / sd
    kw = words.iloc[:, i].astype(float)
    kw_hist = words.iloc[:, lo:i].astype(float).mean(axis=1)

    store_tot = totals.iloc[:, i].reindex(counts.index.get_level_values(0))
    store_tot = pd.Series(store_tot.to_numpy(dtype=float), index=counts.index)
    rate = np.where(store_tot > 0, cur / store_tot.replace(0, np.nan) * 1000, 0.0)

    volume = (cur >= p.min_reports) & (z >= p.min_z)
    if p.min_rate > 0:
        volume = volume & (pd.Series(rate, index=counts.index) >= p.min_rate)

    worded = (kw >= p.min_words) & (kw_hist <= p.word_history)
    keep = (volume | worded).fillna(False).to_numpy(dtype=bool)
    if not keep.any():
        return pd.DataFrame(columns=["store_id", "issue_type_id", "z", "kw", "rate",
                                     "score", "confidence"])

    out = pd.DataFrame({
        "store_id": counts.index.get_level_values(0),
        "issue_type_id": counts.index.get_level_values(1),
        "z": z.to_numpy(), "kw": kw.to_numpy(),
        "rate": np.asarray(rate, dtype=float),
    })[keep]
    out["score"] = out["z"].clip(lower=0) + 2 * out["kw"]   # words count double
    out["confidence"] = (out["score"] / 10).clip(upper=1.0).round(3)
    return out.sort_values(["score"], ascending=False)


def flags_for_week(df, counts, words, totals, weeks, i, names, p=DEFAULTS) -> pd.DataFrame:
    """Build the (at most p.max_flags) alert rows for one week."""
    week = weeks[i]
    cand = candidates(counts, words, totals, i, p)
    if cand.empty:
        return pd.DataFrame(columns=COLUMNS)

    cand["store_name"] = [names.get(s, s) for s in cand["store_id"]]
    cand = cand.sort_values(["score", "store_name", "issue_type_id"],
                            ascending=[False, True, True], kind="mergesort")
    cand = cand.head(p.max_flags)

    rows = []
    for r in cand.itertuples():
        ids = df[(df["store_id"] == r.store_id)
                 & (df["issue_type_id"] == r.issue_type_id)
                 & (df["week"] == week)]["feedback_id"].astype(str)
        rows.append({
            "as_of_week_start": week.date().isoformat(),
            "store_id": r.store_id,
            "issue_type_id": r.issue_type_id,
            "confidence": r.confidence,
            "evidence_feedback_ids": ";".join(sorted(ids)),
        })
    return pd.DataFrame(rows, columns=COLUMNS)


def detect_all(df, counts, words, totals, weeks, names, p=DEFAULTS, start=None) -> pd.DataFrame:
    """Run the detector on every week from start (or p.first_index) to the end."""
    first = p.first_index if start is None else start
    parts = []
    for i in range(first, len(weeks)):
        part = flags_for_week(df, counts, words, totals, weeks, i, names, p)
        if not part.empty:
            parts.append(part)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS)


# ------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser(description="RT-05 emerging-issue detector")
    ap.add_argument("--feedback", default=str(ROOT / "data" / "feedback.csv"))
    ap.add_argument("--as-of", dest="as_of", default=None,
                    help="YYYY-MM-DD; any day of the week. Without it, every week is written.")
    ap.add_argument("--out", default=None,
                    help="output csv. Default: submission/R5_emerging_flags.csv")
    for name, value in DEFAULTS.items():
        ap.add_argument("--" + name.replace("_", "-"), dest=name,
                        type=type(value), default=value)
    args = ap.parse_args()

    p = SimpleNamespace(**{k: getattr(args, k) for k in DEFAULTS})
    out_path = Path(args.out) if args.out else ROOT / "submission" / "R5_emerging_flags.csv"
    folder = Path(args.feedback).resolve().parent
    weeks = read_weeks(folder)
    names = read_store_names(folder)

    df = load_feedback(args.feedback)

    if args.as_of:
        day = pd.Timestamp(args.as_of).normalize()
        monday = day - pd.Timedelta(days=day.weekday())
        cutoff = monday + pd.Timedelta(days=7)      # next Monday 00:00 = Sunday 23:59:59
        df = df[df["created_at"] < cutoff]
        if monday not in weeks:
            weeks = sorted(weeks + [monday])
        target = weeks.index(monday)
        print(f"as-of {day.date()} -> week {monday.date()}, rows used: {len(df)}")
        if target < p.first_index:
            flags = pd.DataFrame(columns=COLUMNS)
        else:
            counts, words, totals = build_tables(df, weeks)
            flags = flags_for_week(df, counts, words, totals, weeks, target, names, p)
    else:
        counts, words, totals = build_tables(df, weeks)
        print(f"feedback rows: {len(df)}   weeks: {len(weeks)}   "
              f"stores: {df['store_id'].nunique()}")
        flags = detect_all(df, counts, words, totals, weeks, names, p)
        for i in range(p.first_index, len(weeks)):
            part = flags[flags["as_of_week_start"] == weeks[i].date().isoformat()]
            print(f"  {weeks[i].date()}  {len(part)} flags")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    flags.to_csv(out_path, index=False)
    print(f"\nflags written: {len(flags)} -> {out_path}")
    if not flags.empty:
        print(flags.head(12).to_string(index=False))


if __name__ == "__main__":
    main()