"""Aggregate and export sales by geographic level.

Produces counts, total and average sale_price grouped by a geographic key
(country, iso2, iso3, or city). Useful to highlight sales on maps or reports.

Usage examples (from repo root):
  python data_processing/aggregate_sales.py --by country --top 20 --output out/sales_by_country.csv
  python data_processing/aggregate_sales.py --by iso3 --min-count 50

The script expects the following relationships in the DB:
 - `sales` table with sales.person_id and sales.sale_price
 - `people` table with people.id and people.id_city
 - `city` table with city.id, city.country, city.iso2, city.iso3, city.city

If a person has no linked city, their sale will be grouped under 'UNKNOWN'.
"""
from pathlib import Path
import argparse
import csv
import psycopg2


DEFAULT_DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432",
}


def build_query(group_by_key: str, city_table: str | None = None):
    # map requested key to city table column or derived value
    col_map = {
        "country": "COALESCE(c.country, 'UNKNOWN')",
        "iso2": "COALESCE(c.iso2, 'UNK')",
        "iso3": "COALESCE(c.iso3, 'UNK')",
        "city": "COALESCE(c.city, 'UNKNOWN')",
    }
    if group_by_key not in col_map:
        raise ValueError(f"Unsupported group key: {group_by_key}")

    key_expr = col_map[group_by_key]
    if city_table:
        sql = f"""
        SELECT
          {key_expr} AS geo_key,
          COUNT(s.id) AS sales_count,
          SUM(s.sale_price) AS total_sales,
          AVG(s.sale_price) AS avg_price
        FROM sales s
        JOIN people p ON p.id = s.person_id
        LEFT JOIN {city_table} c ON c.id = p.id_city
        GROUP BY geo_key
        ORDER BY sales_count DESC
        """
    else:
        # No city table available — group all sales under a single key (UNKNOWN)
        sql = f"""
        SELECT
          'UNKNOWN'::text AS geo_key,
          COUNT(s.id) AS sales_count,
          SUM(s.sale_price) AS total_sales,
          AVG(s.sale_price) AS avg_price
        FROM sales s
        JOIN people p ON p.id = s.person_id
        """
    return sql


def run_aggregation(db_config, group_by, min_count=0, top=None):
    conn = psycopg2.connect(**db_config)
    try:
        # detect whether a city table exists (try 'city' then 'cities')
        city_table = None
        with conn.cursor() as cur:
            # to_regclass returns the qualified name if exists, else NULL
            cur.execute("SELECT to_regclass('public.city')")
            if cur.fetchone()[0]:
                city_table = 'city'
            else:
                cur.execute("SELECT to_regclass('public.cities')")
                if cur.fetchone()[0]:
                    city_table = 'cities'

        if city_table is None:
            print("Warning: no 'city' or 'cities' table found — grouping all sales under 'UNKNOWN'.")

        sql = build_query(group_by, city_table=city_table)
        with conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()

        # rows: (geo_key, sales_count, total_sales, avg_price)
        # apply filters
        if min_count:
            rows = [r for r in rows if (r[1] or 0) >= min_count]
        if top:
            rows = rows[:top]
        return rows
    finally:
        conn.close()


def write_csv(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline='', encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["geo_key", "sales_count", "total_sales", "avg_price"])
        for r in rows:
            # Ensure numeric formatting for totals
            geo, cnt, total, avg = r
            writer.writerow([geo, int(cnt), float(total) if total is not None else "", float(avg) if avg is not None else ""]) 


def main():
    p = argparse.ArgumentParser(description="Aggregate sales by geographic key and optionally export to CSV")
    p.add_argument("--by", choices=["country", "iso2", "iso3", "city"], default="country", help="Group by this geographic key")
    p.add_argument("--min-count", type=int, default=0, help="Minimum sales count to include a row")
    p.add_argument("--top", type=int, default=None, help="Return top N rows by sales_count")
    p.add_argument("--output", type=Path, default=None, help="Path to write CSV output (optional)")
    args = p.parse_args()

    db_config = DEFAULT_DB_CONFIG
    rows = run_aggregation(db_config, args.by, min_count=args.min_count, top=args.top)

    if not rows:
        print("No aggregation results (empty).")
        return

    # Print a brief table top
    print(f"Aggregated by '{args.by}' — rows: {len(rows)}")
    print(f"{'geo_key':40} {'count':>8} {'total':>12} {'avg':>10}")
    for geo, cnt, total, avg in rows[:50]:
        total_s = f"{total:.2f}" if total is not None else ""
        avg_s = f"{avg:.2f}" if avg is not None else ""
        print(f"{str(geo)[:40]:40} {int(cnt):8d} {total_s:12} {avg_s:10}")

    if args.output:
        write_csv(args.output, rows)
        print(f"Wrote CSV to {args.output}")


if __name__ == "__main__":
    main()
