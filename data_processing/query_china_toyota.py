"""Query people who live in China and cars by brand Toyota.

Usage examples (PowerShell):
  # dry-run (print counts and samples)
  python data_processing/query_china_toyota.py --dry-run

  # export to CSV
  python data_processing/query_china_toyota.py --out-people data\\people_china.csv --out-cars data\\cars_toyota.csv

Edit DEFAULT_DB_CONFIG in this file if your DB credentials differ.
"""

import csv
import argparse
import psycopg2
import psycopg2.extras
from pathlib import Path


DEFAULT_DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432",
}


def detect_city_table(conn):
    with conn.cursor() as cur:
        cur.execute("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name IN ('cities', 'city')
        """)
        rows = [r[0] for r in cur.fetchall()]
        if 'cities' in rows:
            return 'cities'
        if 'city' in rows:
            return 'city'
        return None


def fetch_people_in_country(conn, country_pattern='china', limit=None):
    city_table = detect_city_table(conn)
    if not city_table:
        raise RuntimeError('No city/cities table found in public schema')

    sql = f"SELECT p.* FROM people p JOIN {city_table} c ON p.id_city = c.id " \
          "WHERE (c.country ILIKE %s OR COALESCE(c.iso2,'') ILIKE %s OR COALESCE(c.iso3,'') ILIKE %s)"
    params = (f"%{country_pattern}%", country_pattern.upper(), country_pattern.upper())
    if limit:
        sql += " LIMIT %s"
        params = params + (int(limit),)

    with conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        return cols, rows


def fetch_cars_by_brand(conn, brand_pattern='toyota', limit=None):
    sql = "SELECT * FROM cars WHERE brand ILIKE %s"
    params = (f"%{brand_pattern}%",)
    if limit:
        sql += " LIMIT %s"
        params = params + (int(limit),)
    with conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        return cols, rows


def write_csv(path: Path, cols, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf-8') as fh:
        writer = csv.writer(fh)
        writer.writerow(cols)
        for r in rows:
            writer.writerow(list(r))


def main():
    p = argparse.ArgumentParser(description='Fetch people in China and Toyota cars from DB')
    p.add_argument('--db-name', default=None, help='Optional DB name to override')
    p.add_argument('--dry-run', action='store_true', help='Do not write files; print counts and sample rows')
    p.add_argument('--out-people', default=None, help='Path to write people CSV')
    p.add_argument('--out-cars', default=None, help='Path to write cars CSV')
    p.add_argument('--limit', type=int, default=None, help='Limit rows returned for each query (useful for preview)')
    args = p.parse_args()

    db_config = DEFAULT_DB_CONFIG.copy()
    if args.db_name:
        db_config['dbname'] = args.db_name

    conn = psycopg2.connect(**db_config)
    try:
        people_cols, people_rows = fetch_people_in_country(conn, 'china', limit=args.limit)
        car_cols, car_rows = fetch_cars_by_brand(conn, 'toyota', limit=args.limit)

        print(f"People in China: {len(people_rows)} rows")
        print(f"Toyota cars: {len(car_rows)} rows")

        if args.dry_run or (not args.out_people and not args.out_cars):
            # print small sample (up to 10)
            sample_n = min(10, len(people_rows))
            if sample_n:
                print('\nSample people (first {}):'.format(sample_n))
                print(people_cols)
                for r in people_rows[:sample_n]:
                    print(r)

            sample_n = min(10, len(car_rows))
            if sample_n:
                print('\nSample cars (first {}):'.format(sample_n))
                print(car_cols)
                for r in car_rows[:sample_n]:
                    print(r)

        if args.out_people:
            write_csv(Path(args.out_people), people_cols, people_rows)
            print(f"Wrote people CSV to {args.out_people}")

        if args.out_cars:
            write_csv(Path(args.out_cars), car_cols, car_rows)
            print(f"Wrote cars CSV to {args.out_cars}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
