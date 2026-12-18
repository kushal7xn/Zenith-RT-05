r"""RT-05 - check the two handoff files before they go into the database.

Run from the project root:

    python ai_engine\check_handoff.py

It reads the two files, runs the checks a database load depends on, and
prints PASS or FAIL for each one. Exit code 0 means all checks passed.

No models are needed. Anyone on the team can run it.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA_ROOT = HERE if (HERE / "data").is_dir() else ROOT
CLASSIFIED = str(HERE / "output" / "classified_feedback.csv")
FLAGS = str(HERE / "submission" / "R5_emerging_flags.csv")
TAXONOMY = str(DATA_ROOT / "data" / "issue_taxonomy.csv")
STORES = str(DATA_ROOT / "data" / "store_master.csv")

CLS_COLS = ["feedback_id", "channel", "created_at", "store_id", "rating", "text",
            "clean_text", "issue_type_id", "issue_type", "department", "severity",
            "actionable", "confidence", "safety_flag", "escalate"]
FLAG_COLS = ["as_of_week_start", "store_id", "issue_type_id", "confidence",
             "evidence_feedback_ids"]
SEVERITIES = {"low", "medium", "high", "critical"}

results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append(ok)
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def evidence_belongs_to_store(evidence: pd.Series, flagged_store: str, localities: dict) -> bool:
    store_id = "" if pd.isna(evidence["store_id"]) else str(evidence["store_id"]).strip().upper()
    flagged_store = str(flagged_store).strip().upper()
    if store_id:
        return store_id == flagged_store
    locality = localities.get(flagged_store, "")
    text = "" if pd.isna(evidence["text"]) else str(evidence["text"]).lower()
    return bool(locality) and locality in text


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--classified", default=CLASSIFIED)
    ap.add_argument("--flags", default=FLAGS)
    ap.add_argument("--taxonomy", default=TAXONOMY)
    ap.add_argument("--stores", default=STORES)
    args = ap.parse_args()

    cls = pd.read_csv(args.classified, dtype={"store_id": str, "feedback_id": str})
    flg = pd.read_csv(args.flags, dtype={"store_id": str})
    tax = pd.read_csv(args.taxonomy)
    stores = pd.read_csv(args.stores, dtype=str, keep_default_na=False)
    localities = {
        row.store_id.strip().upper(): row.store_name.split(" ", 2)[2].lower()
        for row in stores.itertuples()
        if len(row.store_name.split(" ", 2)) == 3
    }

    print(f"\n1. shape of the two files")
    print(f"     classified rows: {len(cls)}   flags rows: {len(flg)}")
    check("classified columns are the agreed 15", list(cls.columns) == CLS_COLS,
          ", ".join(c for c in cls.columns if c not in CLS_COLS) or "exact")
    check("flags columns are the agreed 5", list(flg.columns) == FLAG_COLS)

    print("\n2. keys and gaps")
    check("feedback_id is unique", cls["feedback_id"].is_unique)
    check("no empty feedback_id", cls["feedback_id"].notna().all())
    empty = [c for c in ["issue_type_id", "severity", "actionable"]
             if cls[c].isna().any()]
    check("no empty issue, severity or actionable", not empty, ", ".join(empty))
    # A blank store_id is allowed: some channels send feedback with no store.
    # The dashboard shows those rows as "Unknown store".
    blanks = int(cls["store_id"].isna().sum())
    check("store_id gaps reported (allowed)", True,
          f"{blanks} of {len(cls)} rows have no store")

    print("\n3. values are inside the allowed lists")
    codes = set(tax["issue_type_id"].astype(str))
    unknown = sorted(set(cls["issue_type_id"].astype(str)) - codes)
    check("every issue code exists in the taxonomy", not unknown, ", ".join(unknown[:5]))
    bad_sev = sorted(set(cls["severity"].astype(str)) - SEVERITIES)
    check("severity is low, medium, high or critical", not bad_sev, ", ".join(bad_sev))
    act = set(cls["actionable"].dropna().astype(int).unique())
    check("actionable is only 0 or 1", act <= {0, 1}, str(sorted(act)))
    conf = cls["confidence"].astype(float)
    check("confidence is between 0 and 1", bool(conf.between(0, 1).all()),
          f"{conf.min():.3f} to {conf.max():.3f}")

    print("\n4. the escalate flag tells the same story as severity")
    should = cls["escalate"].astype(bool)
    want = cls["severity"].astype(str).isin({"high", "critical"}) | cls["safety_flag"].astype(bool)
    check("escalate agrees with high, critical or safety", bool((should == want).all()),
          f"{int((should != want).sum())} rows differ")

    print("\n5. the alert file points at real rows")
    unknown_str = sorted(set(flg["store_id"].astype(str)) - set(cls["store_id"].astype(str)))
    check("every alert store exists", not unknown_str, ", ".join(unknown_str[:5]))
    bad_code = sorted(set(flg["issue_type_id"].astype(str)) - codes)
    check("every alert issue code is known", not bad_code, ", ".join(bad_code[:5]))
    ni = sorted(set(flg["issue_type_id"].astype(str)) & {"NI01", "NI02", "NI03"})
    check("no 'no issue' type is flagged", not ni)

    evidence_by_id = cls.set_index("feedback_id")
    evidence_bad = 0
    evidence_too_few = 0
    for row in flg.itertuples(index=False):
        ids = list(dict.fromkeys(
            fid.strip()
            for fid in str(row.evidence_feedback_ids).replace(",", ";").split(";")
            if fid.strip()
        ))
        if len(ids) < 2:
            evidence_too_few += 1
        good = 0
        for fid in ids:
            if fid not in evidence_by_id.index:
                evidence_bad += 1
                continue
            evidence = evidence_by_id.loc[fid]
            week = pd.Timestamp(row.as_of_week_start)
            created = pd.Timestamp(evidence["created_at"])
            same_store = evidence_belongs_to_store(evidence, row.store_id, localities)
            same_week = created.normalize() >= week and created.normalize() <= week + pd.Timedelta(days=6)
            same_issue = str(evidence["issue_type_id"]) == str(row.issue_type_id)
            if same_store and same_week and same_issue:
                good += 1
            else:
                evidence_bad += 1
        if good < 2:
            evidence_too_few += 1
    check("each alert has at least 2 valid evidence ids",
          evidence_too_few == 0,
          f"{evidence_too_few} alerts have fewer than 2 valid ids")
    check("evidence ids match store, week, and issue",
          evidence_bad == 0,
          f"{evidence_bad} invalid evidence id occurrences")

    print("\n6. the week column can be used as a date")
    weeks = pd.to_datetime(flg["as_of_week_start"], errors="coerce")
    check("every week start is a real date", weeks.notna().all())
    check("every week start is a Monday", bool((weeks.dt.day_of_week == 0).all()))

    ok = all(results)
    print(f"\n{'ALL CHECKS PASSED' if ok else 'SOME CHECKS FAILED'} "
          f"({sum(results)}/{len(results)})\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())