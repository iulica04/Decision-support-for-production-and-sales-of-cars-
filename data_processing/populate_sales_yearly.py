"""Populate the `sales` table with synthetic sales per year.

Behavior
- For each requested year, insert N sales (default 10_000) into the provided table.
- Each sale chooses a random car and a random person. The car's `year` is guaranteed to be <= sale year.
- sale_date is a random date within the target year.
- sale_price is derived from car.price with a random multiplier (configurable range).

Usage examples (PowerShell):
  # dry-run (no DB writes)
  python .\data_processing\populate_sales_yearly.py --years 2020-2024 --per-year 10000

  # actually apply
  python .\data_processing\populate_sales_yearly.py --years 2020-2024 --per-year 10000 --apply

Options
- --table: target table name (default: sales)
- --years: list or range, e.g. 2020-2024 or 2020,2021,2022
- --per-year: rows per year (default 10000)
- --batch-size: commit batch size (default 1000)
- --min-mult/--max-mult: sale_price multiplier range (default 0.7 - 1.2)
"""

from __future__ import annotations

import argparse
import random
import datetime
from typing import List, Tuple
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

# DB config - match your other scripts or edit as needed
DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432",
}


def parse_years(s: str) -> List[int]:
    s = s.strip()
    if "," in s:
        parts = [p.strip() for p in s.split(",") if p.strip()]
        return [int(p) for p in parts]
    if "-" in s:
        a, b = s.split("-", 1)
        return list(range(int(a), int(b) + 1))
    return [int(s)]


def random_date_in_year(year: int) -> datetime.date:
    start = datetime.date(year, 1, 1)
    end = datetime.date(year, 12, 31)
    days = (end - start).days
    return start + datetime.timedelta(days=random.randint(0, days))


def fetch_people(conn) -> List[int]:
    cur = conn.cursor()
    cur.execute("SELECT id FROM people")
    rows = cur.fetchall()
    cur.close()
    return [r[0] for r in rows]


def fetch_cars(conn) -> List[Tuple[int, int, float]]:
    # return list of (car_id, car_year, car_price)
    cur = conn.cursor()
    cur.execute("SELECT id, year, price FROM cars WHERE id IS NOT NULL")
    rows = cur.fetchall()
    cur.close()
    # ensure numeric types
    result = []
    for cid, yr, pr in rows:
        try:
            y = int(yr) if yr is not None else None
        except Exception:
            y = None
        try:
            p = float(pr) if pr is not None else None
        except Exception:
            p = None
        result.append((cid, y, p))
    return result


def prepare_sales_for_year(year: int, count: int, cars: List[Tuple[int, int, float]], people_ids: List[int], min_mult: float, max_mult: float) -> List[Tuple[int, int, datetime.date, float]]:
    # Filter cars with car_year <= year and car_year not None
    eligible = [c for c in cars if (c[1] is None or c[1] <= year) or (c[1] is None and True)]
    # Also include cars with year None as eligible (we can't check)
    if not eligible:
        raise RuntimeError(f"No eligible cars for year {year}. Aborting.")

    sales: List[Tuple[int, int, datetime.date, float]] = []
    for _ in range(count):
        car_id, car_year, car_price = random.choice(eligible)
        person_id = random.choice(people_ids) if people_ids else None
        sale_date = random_date_in_year(year)
        if car_price is None:
            sale_price = round(random.uniform(500, 50000), 2)
        else:
            mult = random.uniform(min_mult, max_mult)
            sale_price = round(car_price * mult, 2)
        sales.append((car_id, person_id, sale_date, sale_price))
    return sales


def insert_sales(conn, table: str, rows: List[Tuple[int, int, datetime.date, float]], batch_size: int = 1000):
    cur = conn.cursor()
    sql = f"INSERT INTO {table} (car_id, person_id, sale_date, sale_price) VALUES %s"
    for i in range(0, len(rows), batch_size):
        chunk = rows[i : i + batch_size]
        # psycopg2.execute_values is efficient for bulk inserts
        execute_values(cur, sql, chunk)
        conn.commit()
    cur.close()


def main():
    parser = argparse.ArgumentParser(description="Populate sales table with synthetic sales per year.")
    parser.add_argument("--years", default="2020-2024", help="Years to populate, e.g. 2020-2024 or 2020,2021")
    parser.add_argument("--per-year", type=int, default= 200000, help="Number of sales per year")
    parser.add_argument("--table", default="sales", help="Target sales table name")
    parser.add_argument("--batch-size", type=int, default=1000, help="Batch size for DB commits")
    parser.add_argument("--min-mult", type=float, default=0.7, help="Min multiplier for sale_price from car.price")
    parser.add_argument("--max-mult", type=float, default=1.2, help="Max multiplier for sale_price from car.price")
    parser.add_argument("--dry-run", action="store_true", help="Dry-run: don't write to DB (default False). Use --apply instead to write")
    parser.add_argument("--apply", action="store_true", help="Apply changes to DB (writes). If not set script only shows counts.")
    parser.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")
    args = parser.parse_args()

    if args.seed is not None:
        random.seed(args.seed)

    years = parse_years(args.years)
    per_year = args.per_year

    conn = psycopg2.connect(**DB_CONFIG)
    try:
        people = fetch_people(conn)
        cars = fetch_cars(conn)
        if not people:
            raise RuntimeError("No people rows found in DB. Populate people first.")
        if not cars:
            raise RuntimeError("No cars rows found in DB. Populate cars first.")

        total_to_insert = 0
        for y in years:
            # ensure we use cars with year <= y (but include cars with NULL year)
            eligible = [c for c in cars if (c[1] is None) or (c[1] <= y)]
            if not eligible:
                print(f"Warning: no eligible cars for year {y}. Skipping.")
                continue
            print(f"Year {y}: eligible cars={len(eligible)}, people={len(people)} -> will generate {per_year} sales")
            total_to_insert += per_year

        print(f"Total sales to generate: {total_to_insert}")
        if not args.apply:
            print("Dry-run mode; no DB writes will be performed. Re-run with --apply to commit.")
            return

        # Apply: generate and insert per-year
        for y in years:
            eligible = [c for c in cars if (c[1] is None) or (c[1] <= y)]
            if not eligible:
                continue
            sales_rows = prepare_sales_for_year(y, per_year, eligible, people, args.min_mult, args.max_mult)
            print(f"Inserting {len(sales_rows)} rows for year {y} into {args.table}...")
            insert_sales(conn, args.table, sales_rows, batch_size=args.batch_size)
            print(f"Year {y} done.")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
