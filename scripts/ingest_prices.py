"""
Usage:
    python scripts/ingest_prices.py data/prices_2026_02.csv "Ministry of Agriculture Lesotho"

CSV format:
    crop_name,crop_name_st,price_per_unit,unit,location,recorded_date
    Maize,Poone,8.50,kg,Maseru,2026-02-10
"""
import sys, csv
from datetime import datetime
from app import create_app
from app.extensions import db
from app.models import MarketPrice


def main(csv_path, source):
    app = create_app()
    with app.app_context():
        added, skipped = 0, 0
        with open(csv_path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                date = datetime.strptime(row["recorded_date"], "%Y-%m-%d").date()
                exists = MarketPrice.query.filter_by(
                    crop_name=row["crop_name"], location=row["location"],
                    recorded_date=date, source=source,
                ).first()
                if exists:
                    skipped += 1
                    continue
                db.session.add(MarketPrice(
                    crop_name=row["crop_name"],
                    crop_name_st=row.get("crop_name_st") or None,
                    price_per_unit=float(row["price_per_unit"]),
                    unit=row["unit"],
                    location=row["location"],
                    source=source,
                    recorded_date=date,
                ))
                added += 1
        db.session.commit()
        print(f"Added {added}, skipped {skipped} (already present).")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1], sys.argv[2])