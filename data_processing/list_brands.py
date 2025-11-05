"""List distinct brands in the `cars` table and optionally search by pattern.

Usage:
  # list all brands
  python data_processing/list_brands.py

  # search brands containing 'vw'
  python data_processing/list_brands.py --pattern vw

  # write results to CSV
  python data_processing/list_brands.py --pattern gm --out reports\brands_gm.csv
"""

import argparse
import csv
from pathlib import Path
import psycopg2

DEFAULT_DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432",
}


def main():
    p = argparse.ArgumentParser(description='List distinct brands in cars table')
    p.add_argument('--pattern', type=str, default=None, help='ILIKE pattern to filter brands')
    p.add_argument('--out', type=str, default=None, help='Optional CSV output path')
    args = p.parse_args()

    conn = psycopg2.connect(**DEFAULT_DB_CONFIG)
    try:
        with conn.cursor() as cur:
            if args.pattern:
                cur.execute("SELECT brand, COUNT(*) as cnt FROM cars WHERE brand ILIKE %s GROUP BY brand ORDER BY cnt DESC, brand", (f"%{args.pattern}%",))
            else:
                cur.execute("SELECT brand, COUNT(*) as cnt FROM cars GROUP BY brand ORDER BY cnt DESC, brand")
            rows = cur.fetchall()

        if args.out:
            p = Path(args.out)
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open('w', encoding='utf-8', newline='') as fh:
                writer = csv.writer(fh)
                writer.writerow(['brand', 'count'])
                for r in rows:
                    writer.writerow(r)
            print(f'Wrote {len(rows)} rows to {args.out}')
        else:
            for brand, cnt in rows:
                print(f'{cnt:7d}  {brand}')

    finally:
        conn.close()


if __name__ == '__main__':
    main()
