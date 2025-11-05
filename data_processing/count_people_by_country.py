"""Count people grouped by country (from city/cities) and optionally search by pattern.

Usage:
  python data_processing/count_people_by_country.py
  python data_processing/count_people_by_country.py --pattern "South Korea"
"""

import argparse
from pathlib import Path
import csv
import psycopg2

DEFAULT_DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432",
}


def get_city_table(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name IN ('cities','city')")
        r = cur.fetchone()
        return r[0] if r else None


def main():
    p = argparse.ArgumentParser(description='Count people by country')
    p.add_argument('--pattern', type=str, default=None, help='ILIKE pattern to filter countries')
    p.add_argument('--out', type=str, default=None, help='Optional CSV output path')
    args = p.parse_args()

    conn = psycopg2.connect(**DEFAULT_DB_CONFIG)
    try:
        city_table = get_city_table(conn)
        if not city_table:
            print('No city/cities table found in public schema')
            return

        with conn.cursor() as cur:
            sql = f"SELECT COALESCE(c.country,'UNKNOWN') AS country, COUNT(p.id) AS people_count FROM people p JOIN {city_table} c ON p.id_city = c.id"
            params = []
            if args.pattern:
                sql += " WHERE c.country ILIKE %s"
                params.append(f"%{args.pattern}%")
            sql += " GROUP BY COALESCE(c.country,'UNKNOWN') ORDER BY people_count DESC"
            cur.execute(sql, tuple(params))
            rows = cur.fetchall()

        if args.out:
            p = Path(args.out)
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open('w', encoding='utf-8', newline='') as fh:
                w = csv.writer(fh)
                w.writerow(['country','people_count'])
                for r in rows:
                    w.writerow(r)
            print(f'Wrote {len(rows)} rows to {args.out}')
        else:
            for country, cnt in rows:
                print(f'{cnt:7d}  {country}')

    finally:
        conn.close()


if __name__ == '__main__':
    main()
