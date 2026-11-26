#!/usr/bin/env python3
"""
Initialize the MAIMS database.
Usage:
    python scripts/init_db.py              # create tables (safe if exist)
    python scripts/init_db.py --drop       # DROP ALL TABLES first (DANGER)
    python scripts/init_db.py --seed       # also insert sample data
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.extensions import db


def main():
    parser = argparse.ArgumentParser(description="Initialize MAIMS database.")
    parser.add_argument("--drop", action="store_true",
                        help="Drop all tables before recreating (DESTRUCTIVE).")
    parser.add_argument("--seed", action="store_true",
                        help="Insert sample crop rates, prices and demo data.")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        if args.drop:
            confirm = input("This will DROP ALL TABLES. Type 'yes' to continue: ")
            if confirm.strip().lower() != "yes":
                print("Aborted.")
                return
            db.drop_all()
            print("✓ All tables dropped.")

        db.create_all()
        print("✓ Tables created:")
        for table in sorted(db.metadata.tables.keys()):
            print(f"   - {table}")

        if args.seed:
            _seed_sample_data()
            print("✓ Sample data inserted.")

        print("\nDone. Run 'python scripts/create_admin.py' next to create your admin account.")


def _seed_sample_data():
    """Insert sample market prices and a demo device."""
    from datetime import date
    from app.models import MarketPrice, User, IrrigationDevice

    # Sample crop prices (replace with real ones from ingest_prices.py)
    samples = [
        ("Maize",    "Poone",    8.50,  "kg",    "Maseru", "Ministry of Agriculture (sample)", date.today()),
        ("Wheat",    "Korong",   9.20,  "kg",    "Maseru", "Ministry of Agriculture (sample)", date.today()),
        ("Sorghum",  "Mabele",   7.80,  "kg",    "Maseru", "Ministry of Agriculture (sample)", date.today()),
        ("Beans",    "Linaoa",   18.00, "kg",    "Maseru", "Ministry of Agriculture (sample)", date.today()),
        ("Potatoes", "Litapole", 6.50,  "kg",    "Maseru", "Ministry of Agriculture (sample)", date.today()),
        ("Tomatoes", "Tamati",   12.00, "kg",    "Maseru", "Ministry of Agriculture (sample)", date.today()),
        ("Cabbage",  "Khabeche", 7.00,  "head",  "Maseru", "Ministry of Agriculture (sample)", date.today()),
        ("Spinach",  "Seruoe",   5.50,  "bunch", "Maseru", "Ministry of Agriculture (sample)", date.today()),
    ]
    for name, name_st, price, unit, loc, src, dt in samples:
        if not MarketPrice.query.filter_by(crop_name=name, recorded_date=dt).first():
            db.session.add(MarketPrice(
                crop_name=name, crop_name_st=name_st,
                price_per_unit=price, unit=unit, location=loc,
                source=src, recorded_date=dt,
            ))

    # Demo device for testing (only if a farmer user exists)
    farmer = User.query.filter_by(role="farmer").first()
    if farmer and not IrrigationDevice.query.filter_by(device_uid="demo-dev-001").first():
        db.session.add(IrrigationDevice(
            user_id=farmer.id,
            device_uid="demo-dev-001",
            device_name="Demo Field A",
            field_name="North plot",
            threshold=35.0,
        ))

    db.session.commit()


if __name__ == "__main__":
    main()