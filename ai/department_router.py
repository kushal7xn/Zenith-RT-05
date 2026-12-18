"""RT-05 - Step 2: map a predicted issue type to a department.

We do not invent departments. We read the organiser's issue_taxonomy.csv,
so routing always matches the official list.
"""

from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE / "data").is_dir() else HERE.parent

# Safety issues that must be escalated at once, even for one report.
SAFETY_ISSUES = {
    "IT04",  # staff misconduct
    "IT06",  # hygiene lapse
    "IT08",  # physical safety hazard
    "IT10",  # refrigeration / cold chain
    "IT16",  # expired product on shelf
    "IT17",  # foreign object / contamination
    "IT18",  # allergen / labelling error
}

# Regulatory / compliance issues (e.g. RBI failed-digital-payment turnaround time)
COMPLIANCE_ISSUES = {"IT27"}

SEVERITY_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def load_router(taxonomy_path: str | Path | None = None) -> dict:
    """Return {issue_type_id: {'issue_type': ..., 'department': ...}}."""
    path = Path(taxonomy_path) if taxonomy_path is not None else ROOT / "data" / "issue_taxonomy.csv"
    tax = pd.read_csv(path)
    tax.columns = [c.strip() for c in tax.columns]
    return {
        row["issue_type_id"]: {
            "issue_type": row["issue_type"],
            "department": row["owner_function"],
        }
        for _, row in tax.iterrows()
    }


def route(df: pd.DataFrame, router: dict, issue_col: str = "issue_type_id") -> pd.DataFrame:
    """Add issue_type, department and escalation columns."""
    out = df.copy()
    out["issue_type"] = out[issue_col].map(lambda i: router.get(i, {}).get("issue_type", "Unknown"))
    out["department"] = out[issue_col].map(lambda i: router.get(i, {}).get("department", "Store Ops"))
    out["safety_flag"] = out[issue_col].isin(SAFETY_ISSUES)
    sev = out["severity"].astype(str).str.lower().map(SEVERITY_ORDER).fillna(0)
    # escalate when the issue is a safety issue, or the severity is high/critical
    out["escalate"] = out["safety_flag"] | (sev >= 2)
    return out


if __name__ == "__main__":
    r = load_router()
    print("Loaded", len(r), "categories from the taxonomy.")
    for k in list(r)[:5]:
        print(k, r[k])
