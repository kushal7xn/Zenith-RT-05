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
import sys
from pathlib import Path
from types import SimpleNamespace

import joblib
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

MODEL_DIR = HERE / "models"
ROOT = HERE if (HERE / "data").is_dir() else HERE.parent

NON_ISSUE = {"NI01", "NI02", "NI03"}

DEFAULTS = {
    "lookback": 8,          # weeks of history for the baseline
    "first_index": 4,       # need four weeks of history before any flag
    "max_flags": 2,         # alert rows per week (leaves headroom under 3/week budget & raises precision)
    "min_reports": 3,       # rule A: reports this week
    "min_z": 4.0,           # rule A: z-score against the lookback weeks
    "min_rate": 90.0,       # rule A/B: reports per 1000 store rows
    "min_words": 2,         # rule B: word hits this week
    "word_history": 0.5,    # rule B: mean word hits per week in the lookback
    "word_min_z": 2.5,      # rule B: minimum z-score so isolated noise doesn't flood
    "word_min_reports": 3,  # rule B: minimum reports this week
}

# Words that point to a physical or safety problem, per issue type (multilingual cues
# aligned with issue_taxonomy.csv and baseline.py, without hardcoding incidents).
SAFETY_WORDS = {
    "IT17": ["worm", "insect", "keed", "puzhu", "kide", "stone", "pathar", "dagad",
             "glass", "kaanch", "hair", "mudi", "metal pin", "foreign object"],
    "IT10": ["freez", "frzr", "chiller", "cold storage", "cold chain", "not cooling",
             "not cold", "melt", "pighal", "urug", "vitalun", "thaw"],
    "IT16": ["expir", "use-by", "use by", "fefo"],
    "IT18": ["allerg", "ingredient", "label", "veg dot"],
    "IT06": ["cockroach", "karappan", "jhur", r"rats?\b", "chuh", "undir", r"eli\b",
             "flies", "makkhi", "mashya", "pest", "hygiene", "washroom", "filthy",
             "badbu", "naatram", "ghaan"],
    "IT04": ["abus", "gaali", "shivya", "thitt", "harass", "shout", "chilla",
             "kathi", "orad", "misbehav", "badtameez", "uddhat", "thief", "thirudan"],
    "IT08": ["wet floor", "slip", "fisal", "vazhuk", "ghasar", "wire", "shock",
             "fire exit", "fire"],
    "IT09": ["leak", "tapak", "ozhug", "galt", "seepage", "seelan", "ceiling", "roof"],
}

COLUMNS = ["as_of_week_start", "store_id", "issue_type_id",
           "confidence", "evidence_feedback_ids"]


# ------------------------------------------------------------------ loading
def _load_store_master(folder: Path | None) -> pd.DataFrame:
    """Load store_master.csv from the feedback folder or fallback data/."""
    candidates_list = [folder / "store_master.csv"] if folder is not None else []
    candidates_list.append(ROOT / "data" / "store_master.csv")
    for path in candidates_list:
        if path.exists():
            return pd.read_csv(path, dtype=str, keep_default_na=False)
    return pd.DataFrame(columns=["store_id", "store_name"])


def add_word_hits(df: pd.DataFrame) -> pd.DataFrame:
    """Mark rows matching issue-specific safety/physical keywords (left word-boundary)."""
    out = df.copy()
    low = out["text"].fillna("").astype(str).str.lower()
    out["word_hit"] = False
    for issue, words in SAFETY_WORDS.items():
        pattern = r"(?<!\w)(?:" + "|".join(words) + r")"
        hit = low.str.contains(pattern, na=False, regex=True)
        out.loc[hit & (out["issue_type_id"] == issue), "word_hit"] = True
    return out


def prepare_detection_frame(
    df: pd.DataFrame,
    store_master: pd.DataFrame | None = None,
    issue_model=None,
    cutoff: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Prepare a feedback DataFrame (classified or raw) for emerging-issue detection."""
    from preprocessing import prepare
    from store_resolver import resolve_store_ids

    work = df.copy()
    work["text"] = work["text"].fillna("").astype(str)
    work["created_at"] = pd.to_datetime(work["created_at"], errors="coerce", utc=True).dt.tz_localize(None)
    work = work.dropna(subset=["created_at"]).copy()

    if cutoff is not None:
        work = work[work["created_at"] < cutoff].copy()

    if "issue_type_id" not in work.columns and not work.empty:
        work = prepare(work)
        model = issue_model if issue_model is not None else joblib.load(MODEL_DIR / "issue.joblib")
        x_in = work if hasattr(model, "vectorizer") else work["model_text"]
        work["issue_type_id"] = model.predict(x_in)
    elif "issue_type_id" not in work.columns:
        work["issue_type_id"] = pd.Series(dtype="object")

    if "resolved_store_id" not in work.columns:
        if store_master is not None and not store_master.empty:
            work = resolve_store_ids(work, store_master)
        else:
            work["resolved_store_id"] = work["store_id"].replace("", pd.NA)

    work["week"] = work["created_at"].dt.to_period("W-SUN").dt.start_time
    return add_word_hits(work)


def load_feedback(path: str, store_master: pd.DataFrame | None = None, cutoff: pd.Timestamp | None = None) -> pd.DataFrame:
    """Read the feedback file, resolve store localities, and label rows up to cutoff."""
    df = pd.read_csv(path, dtype={"store_id": str})
    if store_master is None:
        store_master = _load_store_master(Path(path).resolve().parent)
    return prepare_detection_frame(df, store_master=store_master, cutoff=cutoff)


def read_weeks(folder: Path, df: pd.DataFrame | None = None) -> list:
    """The week list from week_calendar.csv next to feedback, or derived from data."""
    for cal_path in (folder / "week_calendar.csv", ROOT / "data" / "week_calendar.csv"):
        if cal_path.exists():
            cal = pd.read_csv(cal_path)
            weeks = [pd.Timestamp(w) for w in cal["week_start"].astype(str)]
            if df is None or df.empty or df["week"].isin(weeks).any():
                return weeks
    if df is not None and not df.empty:
        start = df["week"].min()
        end = df["week"].max()
        return list(pd.date_range(start, end, freq="7D"))
    raise FileNotFoundError("week_calendar.csv not found and no feedback rows to derive weeks")


def read_store_names(folder: Path) -> dict:
    """Store names, only to break ties the same way every run."""
    sm = _load_store_master(folder)
    if sm.empty:
        return {}
    return dict(zip(sm["store_id"], sm["store_name"]))


# ------------------------------------------------------------------ tables
def build_tables(df: pd.DataFrame, weeks: list):
    """Per store+issue: reports per week, word hits per week, and store totals."""
    store_col = "resolved_store_id" if "resolved_store_id" in df.columns else "store_id"
    has_store = df[store_col].notna() & (df[store_col] != "")
    work = df[has_store & (~df["issue_type_id"].isin(NON_ISSUE))].copy()
    work["_store"] = work[store_col].astype(str).str.upper()
    key = ["_store", "issue_type_id", "week"]

    counts = (
        work.groupby(key).size().unstack(fill_value=0)
        .reindex(columns=weeks, fill_value=0).fillna(0)
    )
    words = (
        work[work["word_hit"]].groupby(key).size().unstack(fill_value=0)
        .reindex(columns=weeks, fill_value=0).reindex_like(counts).fillna(0)
    )
    all_with_store = df[has_store].copy()
    all_with_store["_store"] = all_with_store[store_col].astype(str).str.upper()
    totals = (
        all_with_store.groupby(["_store", "week"]).size().unstack(fill_value=0)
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

    word_min_z = getattr(p, "word_min_z", 2.5)
    word_min_rep = getattr(p, "word_min_reports", 3)
    worded = (kw >= p.min_words) & (kw_hist <= p.word_history) & (cur >= word_min_rep) & (z >= word_min_z)
    if p.min_rate > 0:
        worded = worded & (pd.Series(rate, index=counts.index) >= p.min_rate)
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

    store_col = "resolved_store_id" if "resolved_store_id" in df.columns else "store_id"
    rows = []
    for r in cand.itertuples():
        ids = df[(df[store_col].fillna("").astype(str).str.upper() == r.store_id)
                 & (df["issue_type_id"] == r.issue_type_id)
                 & (df["week"] == week)]["feedback_id"].astype(str)
        if len(ids) < 2:
            continue
        rows.append({
            "as_of_week_start": week.date().isoformat(),
            "store_id": r.store_id,
            "issue_type_id": r.issue_type_id,
            "confidence": r.confidence,
            "evidence_feedback_ids": ";".join(sorted(ids)),
        })
        if len(rows) >= p.max_flags:
            break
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


def detect_emerging_issues(
    df: pd.DataFrame,
    as_of_date: str | None = None,
    store_master: pd.DataFrame | None = None,
    weeks: list | None = None,
    params: SimpleNamespace | None = None,
    issue_model=None,
) -> pd.DataFrame:
    """Reusable programmatic entry point for emerging-issue detection."""
    p = params if params is not None else SimpleNamespace(**DEFAULTS)
    if store_master is None:
        store_master = _load_store_master(None)
    names = dict(zip(store_master["store_id"], store_master["store_name"])) if not store_master.empty else {}
    cutoff = None
    if as_of_date is not None:
        day = pd.Timestamp(as_of_date).normalize()
        monday = day - pd.Timedelta(days=day.weekday())
        cutoff = monday + pd.Timedelta(days=7)

    work = prepare_detection_frame(df, store_master=store_master, issue_model=issue_model, cutoff=cutoff)

    if as_of_date is not None:
        if weeks is None:
            weeks = read_weeks(ROOT / "data", work)
        if monday not in weeks:
            weeks = sorted(weeks + [monday])
        target = weeks.index(monday)
        if target < p.first_index:
            return pd.DataFrame(columns=COLUMNS)
        counts, words, totals = build_tables(work, weeks)
        return flags_for_week(work, counts, words, totals, weeks, target, names, p)

    if weeks is None:
        weeks = read_weeks(ROOT / "data", work)
    counts, words, totals = build_tables(work, weeks)
    return detect_all(work, counts, words, totals, weeks, names, p)


# ------------------------------------------------------------------ main
def main() -> None:
    ap = argparse.ArgumentParser(description="RT-05 emerging-issue detector")
    ap.add_argument("--feedback", default=str(ROOT / "data" / "feedback.csv"))
    ap.add_argument("--as-of", dest="as_of", default=None,
                    help="YYYY-MM-DD; any day of the week. Without it, every week is written.")
    ap.add_argument("--out", default=None,
                    help="output csv. Default: FULL_CODE_work/submission/R5_emerging_flags.csv")
    for name, value in DEFAULTS.items():
        ap.add_argument("--" + name.replace("_", "-"), dest=name,
                        type=type(value), default=value)
    args = ap.parse_args()

    p = SimpleNamespace(**{k: getattr(args, k) for k in DEFAULTS})
    out_path = Path(args.out) if args.out else HERE / "submission" / "R5_emerging_flags.csv"
    folder = Path(args.feedback).resolve().parent
    store_master = _load_store_master(folder)
    names = dict(zip(store_master["store_id"], store_master["store_name"])) if not store_master.empty else {}

    cutoff = None
    monday = None
    day = None
    if args.as_of:
        day = pd.Timestamp(args.as_of).normalize()
        monday = day - pd.Timedelta(days=day.weekday())
        cutoff = monday + pd.Timedelta(days=7)      # next Monday 00:00 = Sunday 23:59:59

    df = load_feedback(args.feedback, store_master=store_master, cutoff=cutoff)
    weeks = read_weeks(folder, df)

    if args.as_of:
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