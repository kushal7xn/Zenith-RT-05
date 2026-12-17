"""RT-05 - Step 5: find emerging issues at one store.

Method for one store + one issue type:
  1. rate = issue reports / all feedback in that week * 1000
     (a rate, so a big store is not punished or rewarded for its size)
  2. baseline = mean rate of the previous 4 weeks
  3. alert when the current week is clearly above the baseline,
     and there are enough reports to believe it.

Separation rule: a safety issue is escalated at once, with no volume test.
"""

import os
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
INPUT = str(HERE / "output" / "classified_feedback.csv")
OUT_DIR = str(HERE / "output")

MIN_REPORTS = 3        # ignore weeks with very few reports
MIN_RATE = 2.0         # rate must also be at least 2 per 1000
GROWTH = 2.0           # current week must be 2x the baseline
BASELINE_WEEKS = 4


def load_week(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["created_at"] = pd.to_datetime(out["created_at"], errors="coerce", utc=True)
    # week starting Monday
    out["week"] = out["created_at"].dt.tz_localize(None).dt.to_period("W-SUN").dt.start_time
    return out.dropna(subset=["week"])


def store_issue_rates(df: pd.DataFrame) -> pd.DataFrame:
    """One row per store + issue + week, with the rate per 1000 reports."""
    week_total = (
        df.groupby(["store_id", "week"]).size().rename("week_total").reset_index()
    )
    counts = (
        df.groupby(["store_id", "issue_type_id", "issue_type", "week"])
        .size()
        .rename("reports")
        .reset_index()
    )
    counts = counts.merge(week_total, on=["store_id", "week"], how="left")
    counts["rate"] = (counts["reports"] / counts["week_total"] * 1000).round(2)
    return counts.sort_values(["store_id", "issue_type_id", "week"])


def find_emerging(rates: pd.DataFrame) -> pd.DataFrame:
    alerts = []
    for (store, issue), g in rates.groupby(["store_id", "issue_type_id"]):
        g = g.drop_duplicates(subset=["week"]).sort_values("week").reset_index(drop=True)
        if len(g) < 2:
            continue
        for i in range(len(g)):
            # a brand new issue at this store counts too, so baseline can be 0
            past = g.iloc[max(0, i - BASELINE_WEEKS):i]
            if past.empty:
                continue
            baseline = float(past["rate"].mean())
            row = g.iloc[i]
            if row["reports"] < MIN_REPORTS or row["rate"] < MIN_RATE:
                continue
            if baseline == 0:
                growth = np.inf
            else:
                growth = row["rate"] / baseline
            if growth < GROWTH:
                continue
            alerts.append(
                {
                    "store_id": store,
                    "issue_type_id": issue,
                    "issue_type": row["issue_type"],
                    "week": row["week"].date().isoformat(),
                    "reports": int(row["reports"]),
                    "week_total": int(row["week_total"]),
                    "rate_per_1000": row["rate"],
                    "baseline_rate": round(baseline, 2),
                    "growth_x": "new" if baseline == 0 else round(growth, 2),
                }
            )
    alerts = pd.DataFrame(alerts)
    if not alerts.empty:
        alerts = alerts.sort_values(["week", "growth_x"], ascending=[False, False])
    return alerts


def safety_escalations(df: pd.DataFrame) -> pd.DataFrame:
    """Every safety report is escalated, no volume test."""
    hit = df[df["safety_flag"] & (df["severity"].isin(["high", "critical"]))]
    cols = ["feedback_id", "store_id", "created_at", "issue_type_id", "issue_type",
            "department", "severity", "text"]
    return hit[cols].sort_values(["store_id", "created_at"])


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    df = pd.read_csv(INPUT)
    df = load_week(df)
    # store_id can be empty; those rows cannot be assigned to a store
    unknown = df["store_id"].isna().sum()
    print(f"rows without a store: {unknown} (kept out of the trend table)")
    df = df[df["store_id"].notna()].copy()
    print("latest week in data:", df["week"].max().date())

    rates = store_issue_rates(df)
    rates.to_csv(f"{OUT_DIR}/store_issue_weekly.csv", index=False)
    print("weekly table rows:", len(rates))

    alerts = find_emerging(rates)
    alerts.to_csv(f"{OUT_DIR}/emerging_alerts.csv", index=False)
    print("\nemerging alerts:", len(alerts))
    if not alerts.empty:
        print(alerts.head(15).to_string(index=False))

    safety = safety_escalations(df)
    safety.to_csv(f"{OUT_DIR}/safety_escalations.csv", index=False)
    print("\nsafety escalations:", len(safety))
    print("\nfiles written to", OUT_DIR)


if __name__ == "__main__":
    main()
