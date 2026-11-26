#!/usr/bin/env python3
"""
Seed historical sample prices for testing/demo. For REAL prices use:
    python scripts/ingest_prices.py prices.csv "Real Source Name"
"""
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.extensions import db
from app.models import MarketPrice

CROPS = [
    ("Maize",    "Poone",    8.50,  "kg"),
    ("Wheat",    "Korong",   9.20,  "kg"),
    ("Sorghum",  "Mabele",   7.80,  "kg"),
    ("Beans",    "Linaoa",   18.00, "kg"),
    ("Potatoes", "Litapole", 6.50,  "kg"),
    ("Tomatoes", "Tamati",   12.00, "kg"),
    ("Cabbage",  "Khabeche", 7.00,  "head"),
    ("Spinach",  "Seruoe",   5.50,  "bunch"),
]

LOCATIONS = ["Maseru", "Leribe", "Mafeteng", "Berea"]

def main():
    app = create_app()
    with app.app_context():
        today = date.today()
        count = 0
        # Insert weekly history for the last 4 weeks
        for weeks_ago in range(4):
            d = today - timedelta(weeks=weeks_ago)
            for name, name_st, base_price, unit in CROPS:
                for loc in LOCATIONS:
                    # Slight weekly variation
                    price = round(base_price * (1 + (weeks_ago * 0.02) - 0.03), 2)
                    exists = MarketPrice.query.filter_by(
                        crop_name=name, location=loc, recorded_date=d
                    ).first()
                    if exists:
                        continue
                    db.session.add(MarketPrice(
                        crop_name=name, crop_name_st=name_st,
                        price_per_unit=price, unit=unit,
                        location=loc,
                        source="Sample seed (replace with real prices)",
                        recorded_date=d,
                    ))
                    count += 1
        db.session.commit()
        print(f"✓ Inserted {count} sample price records.")


if __name__ == "__main__":
    main()