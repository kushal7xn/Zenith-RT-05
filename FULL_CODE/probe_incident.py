r"""RT-05 - diagnostic: how did the planted incident look, week by week?

This script changes nothing. It prints:

  A. The real weekly signal for the incident's store and issue type
     (total feedback, predicted count, rate per 1000, keyword hits).
  B. Six candidate rules. For each one: how many flags it spends, how many
     are wrong, and which week it catches the incident.

Run from the project root:

    python ai_engine\probe_incident.py
"""

import argparse
import os

import joblib
import numpy as np
import pandas as pd

MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
NON_ISSUE = {"NI01", "NI02", "NI03"}

# Words that mean "a physical or safety problem", per issue type.
# A complaint with these words is credible even at low volume,
# because a store that never sees them suddenly sees one.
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


def load(feedback_path: str) -> pd.DataFrame:
    from preprocessing import prepare

    fb = pd.read_csv(feedback_path, dtype={"store_id": str})
    fb["text"] = fb["text"].fillna("")
    fb["created_at"] = pd.to_datetime(fb["created_at"], errors="coerce", utc=True)
    fb["created_at"] = fb["created_at"].dt.tz_localize(None)
    fb = fb.dropna(subset=["created_at"])
    fb = prepare(fb)
    model = joblib.load(os.path.join(MODEL_DIR, "issue.joblib"))
    fb["issue_type_id"] = model.predict(fb["model_text"])
    fb["week"] = fb["created_at"].dt.to_period("W-SUN").dt.start_time
    low = fb["text"].str.lower()
    fb["word_hit"] = False
    for issue, words in SAFETY_WORDS.items():
        hit = low.str.contains("|".join(words), na=False, regex=True)
        fb.loc[hit & (fb["issue_type_id"] == issue), "word_hit"] = True
    return fb


def matrices(fb: pd.DataFrame, weeks: list):
    """counts and word hits per (store, issue) x week, plus totals per store x week."""
    work = fb[fb["store_id"].notna() & (fb["store_id"] != "")]
    issues = work[~work["issue_type_id"].isin(NON_ISSUE)]
    key = ["store_id", "issue_type_id", "week"]
    counts = issues.groupby(key).size().unstack(fill_value=0).reindex(columns=weeks, fill_value=0)
    words = (
        issues[issues["word_hit"]].groupby(key).size()
        .unstack(fill_value=0).reindex(columns=weeks, fill_value=0)
        .reindex_like(counts).fillna(0)
    )
    totals = (
        work.groupby(["store_id", "week"]).size()
        .unstack(fill_value=0).reindex(columns=weeks, fill_value=0)
    )
    return counts, words, totals


def store_totals(counts, totals, i):
    """Align the per-store totals with the (store, issue) index."""
    per_store = totals.iloc[:, i]
    cur = pd.Series(counts.index.get_level_values(0).map(per_store).values, index=counts.index)
    return cur.astype(float)


def run_rule(counts, words, totals, weeks, rule, lookback, first_week_index=4):
    """Return {week: [(store, issue), ...]} for one rule."""
    flags = {}
    for i, w in enumerate(weeks):
        if i < first_week_index:
            continue
        cur = counts.iloc[:, i].astype(float)
        hist = counts.iloc[:, max(0, i - lookback):i].astype(float)
        mu = hist.mean(axis=1)
        sd = hist.std(axis=1, ddof=0).clip(lower=1.0)
        z = (cur - mu) / sd
        kw = words.iloc[:, i].astype(float)
        tot_cur = store_totals(counts, totals, i).replace(0, np.nan)
        tot_hist_s = totals.iloc[:, max(0, i - lookback):i].mean(axis=1)
        tot_hist = pd.Series(
            counts.index.get_level_values(0).map(tot_hist_s).values, index=counts.index
        ).astype(float)
        rate_cur = cur / tot_cur * 1000
        rate_hist = hist.mean(axis=1) / tot_hist.replace(0, np.nan) * 1000
        hit = rule(cur, mu, z, rate_cur, rate_hist, kw)
        pairs = list(hit[hit.fillna(False)].index)
        if pairs:
            flags[w] = pairs
    return flags


RULES = {
    "organic z>=3, n>=3": lambda c, mu, z, r, rh, kw: (c >= 3) & (z >= 3),
    "growth 2x, n>=3": lambda c, mu, z, r, rh, kw: (c >= 3) & (r >= 2) & (r >= 2 * rh),
    "growth 2x, n>=2": lambda c, mu, z, r, rh, kw: (c >= 2) & (r >= 1) & (r >= 2 * rh),
    "rare jump mu<1, n>=3": lambda c, mu, z, r, rh, kw: (c >= 3) & (mu <= 1.0) & (c >= mu + 2),
    "word>=1, mu<1": lambda c, mu, z, r, rh, kw: (kw >= 1) & (mu <= 0.5) & (c >= 1),
    "word>=2, mu<1": lambda c, mu, z, r, rh, kw: (kw >= 2) & (mu <= 1.0),
}
LOOKBACK = {"organic z>=3, n>=3": 8, "growth 2x, n>=3": 4, "growth 2x, n>=2": 4,
            "rare jump mu<1, n>=3": 8, "word>=1, mu<1": 8, "word>=2, mu<1": 8}


def summarise(name, flags, weeks, pair, naive):
    hit_week, total, wrong = None, 0, []
    for w in weeks:
        for p in flags.get(w, []):
            total += 1
            if p == pair:
                if hit_week is None:
                    hit_week = w
            else:
                wrong.append((w, p))
    lead = ""
    if hit_week is not None:
        lead = f"{hit_week.date()}  lead {int((pd.Timestamp(naive) - hit_week).days // 7):+d} wk"
    print(f"  {name:<22} flags {total:>4}  wrong {len(wrong):>4}  incident: {lead or 'MISSED'}")
    if wrong:
        sample = ", ".join(f"{w.date()}:{p[0]}/{p[1]}" for w, p in wrong[:6])
        print(f"  {'':<22} wrong examples: {sample}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--feedback", default="data/feedback.csv")
    ap.add_argument("--incidents", default="data/emerging_incidents_train.csv")
    ap.add_argument("--calendar", default="data/week_calendar.csv")
    args = ap.parse_args()

    fb = load(args.feedback)
    cal = pd.read_csv(args.calendar)
    weeks = [pd.Timestamp(w) for w in cal["week_start"].astype(str)]
    train_weeks = [pd.Timestamp(w) for w in
                   cal.loc[cal["labelled_period"] == "train", "week_start"].astype(str)]
    inc = pd.read_csv(args.incidents)
    counts, words, totals = matrices(fb, weeks)

    print(f"feedback rows: {len(fb)}   weeks: {len(weeks)}   train weeks: {len(train_weeks)}")
    print(f"stores: {len(totals)}   store-issue series: {len(counts)}")

    for row in inc.itertuples():
        store = str(row.store_ids).split(";")[0].strip()
        issue = row.issue_type_id
        onset, naive = pd.Timestamp(row.onset_week_start), pd.Timestamp(row.naive_detect_week_start)
        last = pd.Timestamp(row.last_week_start)
        pair = (store, issue)
        print("\n" + "=" * 80)
        print(f"{row.incident_id}: store {store}, issue {issue}")
        print(f"onset {onset.date()}  naive {naive.date()}  last {last.date()}")
        if pair not in counts.index:
            print("  this store+issue never appears in the data")
            continue

        print("\nA. weekly signal   week | store total | count | rate/1000 | word hits")
        for w in weeks:
            c = int(counts.loc[pair, w])
            k = int(words.loc[pair, w])
            t = int(totals.loc[store, w]) if store in totals.index else 0
            rate = round(c / t * 1000, 1) if t else 0.0
            mark = "  <-- incident window" if onset <= w <= last else ""
            print(f"   {w.date()}  total {t:>4}  n {c:>3}  rate {rate:>6}  kw {k:>2}{mark}")

        print("\nB. rules, train weeks only")
        for name, rule in RULES.items():
            flags = run_rule(counts, words, totals, train_weeks, rule, LOOKBACK[name])
            summarise(name, flags, train_weeks, pair, naive)


if __name__ == "__main__":
    main()