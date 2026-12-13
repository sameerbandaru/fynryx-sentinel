"""Record an independent adjudication outcome for a finding.

Usage:
    python benchmarks/adjudicate.py --finding ID --outcome PTP|NVF|FP|PA --reviewer NAME
"""

import argparse

from sqlalchemy import text

from db.session import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--finding", required=True)
    parser.add_argument("--outcome", required=True, choices=["PTP", "NVF", "FP", "PA"])
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--notes", default="")
    args = parser.parse_args()

    with SessionLocal() as db:
        db.execute(
            text(
                """insert into adjudications
                   (id, finding_id, outcome, reviewer, notes)
                   values (gen_random_uuid(), cast(:f as uuid), :o, :r, :n)"""
            ),
            {"f": args.finding, "o": args.outcome, "r": args.reviewer, "n": args.notes},
        )
        db.commit()


if __name__ == "__main__":
    main()
