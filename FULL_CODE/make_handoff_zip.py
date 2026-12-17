r"""RT-05 - build the zip you send to Member 2.

Run from the project root:

    python ai_engine\make_handoff_zip.py

It checks the two output files first. If a check fails, it stops and tells
you what is wrong, so you never send broken data. Then it writes:

    handoff_member2.zip

The zip holds the two CSVs, the taxonomy, the store list, the checker,
the table definitions and the README. Member 2 unzips it and follows
START_HERE.md.

Use --force only if you know why a check fails and still want the zip.
"""

import argparse
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "handoff_member2.zip"

DOCS = [
    ("handoff/README_HANDOFF.md", "START_HERE.md"),
    ("handoff/schema.sql", "schema.sql"),
    ("handoff/checks.sql", "checks.sql"),
    ("check_handoff.py", "check_handoff.py"),
]
DATA = [
    ("output/classified_feedback.csv", "data/classified_feedback.csv"),
    ("submission/R5_emerging_flags.csv", "data/emerging_flags.csv"),
    ("data/issue_taxonomy.csv", "data/issue_taxonomy.csv"),
    ("data/store_master.csv", "data/store_master.csv"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="make the zip even if a check fails")
    args = ap.parse_args()

    print("1. checking the two output files")
    run = subprocess.run([sys.executable, str(HERE / "check_handoff.py")])
    if run.returncode != 0 and not args.force:
        print("\nSTOP. A check failed, so no zip was made.")
        print("Fix the cause, run predict.py again, or add --force to send it anyway.")
        return 1
    if run.returncode != 0:
        print("\nWARNING: a check failed. Making the zip because you asked with --force.")

    print("\n2. collecting the files")
    parts = []
    for src, name in DOCS + DATA:
        path = ROOT / src if src.startswith(("submission/", "data/")) else HERE / src
        if not path.exists():
            if src == "data/store_master.csv":
                print(f"   skip  {src}  (optional, not found)")
                continue
            print(f"   MISSING  {src}")
            print("\nSTOP. A needed file is missing. Run predict.py and detect.py first.")
            return 1
        parts.append((path, name))
        print(f"   add   {name}  ({path.stat().st_size / 1_048_576:.1f} MB)")

    print(f"\n3. writing {OUT.name}")
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, name in parts:
            zf.write(path, name)
    print(f"   done: {OUT}  ({OUT.stat().st_size / 1_048_576:.1f} MB)")
    print("\nSend this zip to Member 2. They start with START_HERE.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
