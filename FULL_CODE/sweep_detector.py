r"""RT-05 - choose the detector thresholds by measurement.

This script changes nothing. It runs the exact code of detect.py on your
data for many threshold sets and prints a table:

    flags   = all alert rows over all weeks
    caught  = first week the incident store + issue is flagged
    lead    = weeks between that week and naive_detect_week_start

Then it prints the sets that catch the incident with the fewest flags.

Warning: the training file has ONE incident (EX-1). A set that catches EX-1
with 10 flags is not proven better than one with 40 flags; a second unseen
incident may look different. Prefer a set with simple limits that still
catches the incident, and do not tune to a single number.

Run from the project root (takes a few minutes):

    python ai_engine\sweep_detector.py
"""

import argparse
import itertools
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from detect import (DEFAULTS, build_tables, detect_all, load_feedback,
                    read_store_names, read_weeks)


def score(df, counts, words, totals, weeks, names, p, incidents):
    """Flags for all weeks, and the first hit for each incident."""
    flags = detect_all(df, counts, words, totals, weeks, names, p)
    total = len(flags)
    hits = []
    for store, issue, onset, naive, last in incidents:
        m = ((flags["store_id"] == store) & (flags["issue_type_id"] == issue)
             & (flags["as_of_week_start"] >= onset) & (flags["as_of_week_start"] <= last))
        if m.any():
            week = pd.Timestamp(flags.loc[m, "as_of_week_start"].min())
            lead = int((pd.Timestamp(naive) - week).days // 7)
            hits.append((week.date().isoformat(), lead))
        else:
            hits.append(("MISSED", None))
    return total, hits


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--feedback", default="data/feedback.csv")
    ap.add_argument("--incidents", default="data/emerging_incidents_train.csv")
    ap.add_argument("--calendar", default="data/week_calendar.csv")
    args = ap.parse_args()

    df = load_feedback(args.feedback)
    folder = Path(args.feedback).resolve().parent
    weeks = read_weeks(folder)
    names = read_store_names(folder)
    counts, words, totals = build_tables(df, weeks)

    inc = pd.read_csv(args.incidents)
    incidents = []
    for row in inc.itertuples():
        store = str(row.store_ids).split(";")[0].strip()
        incidents.append((store, row.issue_type_id, str(row.onset_week_start),
                          str(row.naive_detect_week_start), str(row.last_week_start)))
    print(f"feedback rows: {len(df)}   weeks: {len(weeks)}   "
          f"store-issue pairs: {len(counts)}")
    for s, it, on, nv, la in incidents:
        print(f"incident {s}/{it}: onset {on}, naive {nv}, last {la}")

    grid = {
        "max_flags": [1, 2, 3],
        "min_reports": [2, 3, 4, 5],
        "min_z": [3.0, 4.0, 5.0],
        "min_rate": [0.0, 1.0, 2.0, 3.0],
        "min_words": [2, 3],
        "word_history": [0.5, 1.0],
    }
    keys = list(grid)
    rows = []
    t0 = time.time()
    for values in itertools.product(*[grid[k] for k in keys]):
        conf = dict(DEFAULTS)
        conf.update(dict(zip(keys, values)))
        p = SimpleNamespace(**conf)
        total, hits = score(df, counts, words, totals, weeks, names, p, incidents)
        if total == 0:
            continue
        hit = hits[0]
        rows.append({**dict(zip(keys, values)), "flags": total,
                     "caught": hit[0], "lead": hit[1]})
    print(f"\ntested {len(rows)} sets in {time.time() - t0:.0f}s\n")

    table = pd.DataFrame(rows)
    hit_table = table[table["caught"] != "MISSED"].copy()
    hit_table = hit_table.sort_values(["flags", "lead"], ascending=[True, False])
    print("SETS THAT CATCH THE INCIDENT (fewest flags first)")
    print(hit_table.head(20).to_string(index=False))

    near = table[(table["caught"] != "MISSED") & (table["lead"].fillna(-99) >= -1)]
    near = near.sort_values(["flags", "lead"], ascending=[True, False])
    print("\nSAME, ONLY SETS THAT CATCH IT NO LATER THAN ONE WEEK AFTER NAIVE")
    print(near.head(20).to_string(index=False))

    early = table[(table["caught"] != "MISSED") & (table["lead"].fillna(-99) >= 1)]
    early = early.sort_values(["flags", "lead"], ascending=[True, False])
    print("\nSETS WITH LEAD +1 OR MORE (fewest flags first)")
    print(early.head(20).to_string(index=False))

    print("\nCURRENT DEFAULTS")
    p = SimpleNamespace(**DEFAULTS)
    total, hits = score(df, counts, words, totals, weeks, names, p, incidents)
    print(f"  flags {total}  incident: {hits[0][0]}  lead {hits[0][1]}")


if __name__ == "__main__":
    main()