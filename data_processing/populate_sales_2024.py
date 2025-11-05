"""Populate a sales table with synthetic sales: pick random person from a country and random cars by brand.

Behavior:
- Ensures `sales_2024` table exists (creates it if missing).
- Selects people who live in China (joins `people` -> `cities`/`city`).
- Selects cars with brand like 'toyota' and year <= 2024.
- Generates N sales (default 26000). For each sale:
  - pick random person and random car
  - sale_date: random date in 2024
  - sale_price: car.price * random factor in [0.8, 1.2] (rounded to 2 decimals) or NULL
- Inserts rows in batches.

Usage (PowerShell):
    # dry-run only (no inserts)
    python data_processing/populate_sales_2024.py --dry-run --country China --brand BYD --count 58500

    # perform inserts into a custom table
    python data_processing/populate_sales_2024.py --create-table --table sales_byd_2024 --country China --brand BYD --count 58500

Options:
    --country NAME    Country to select people from (case-insensitive, ILIKE match; default: China)
    --brand NAME      Brand to select cars by (case-insensitive, ILIKE match; default: toyota)
    --year YEAR       Max car year and target sale year (default: 2024)
    --table NAME      Destination table name (default: sales_2024)
    --count N         Number of sales to generate (default: 26000)
    --batch-size N    Batch size for inserts (default: 1000)
    --dry-run         Do not insert, only report planned counts
    --create-table    Create destination table if missing

Edit DEFAULT_DB_CONFIG at top if your DB credentials differ.
"""

from pathlib import Path
import argparse
import random
import datetime
import psycopg2
import psycopg2.extras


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


def ensure_sales_table(conn, table_name: str):
    create_sql = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id SERIAL PRIMARY KEY,
        person_id INTEGER REFERENCES people(id) ON DELETE SET NULL,
        car_id INTEGER REFERENCES cars(id) ON DELETE SET NULL,
        sale_date DATE,
        sale_price NUMERIC(10,2)
    )
    """
    with conn.cursor() as cur:
        cur.execute(create_sql)
        conn.commit()


def get_people_in_country(conn, country_like='china'):
    city_table = detect_city_table(conn)
    if not city_table:
        return []
    sql = f"SELECT p.id FROM people p JOIN {city_table} c ON p.id_city = c.id WHERE c.country ILIKE %s"
    with conn.cursor() as cur:
        cur.execute(sql, (f"%{country_like}%",))
        return [r[0] for r in cur.fetchall()]


def get_cars_by_brand(conn, brand_like='toyota', max_year=2024):
    sql = "SELECT id, year, price FROM cars WHERE brand ILIKE %s AND (year IS NULL OR year <= %s)"
    with conn.cursor() as cur:
        cur.execute(sql, (f"%{brand_like}%", max_year))
        rows = cur.fetchall()
        cars = []
        for cid, year, price in rows:
            try:
                y = int(year) if year is not None else None
            except Exception:
                y = None
            cars.append({"id": cid, "year": y, "price": price})
        return cars


def random_date_in_year(year=2024):
    start = datetime.date(year, 1, 1)
    end = datetime.date(year, 12, 31)
    days = (end - start).days
    return start + datetime.timedelta(days=random.randint(0, days))


def make_sale_tuple(person_id, car, target_year=2024):
    sale_date = random_date_in_year(target_year)
    base_price = car.get('price')
    if base_price is None:
        sale_price = None
    else:
        try:
            p = float(base_price)
            sale_price = round(p * random.uniform(0.8, 1.2), 2)
        except Exception:
            sale_price = None
    return (person_id, car['id'], sale_date, sale_price)


def insert_sales(conn, sales, table_name='sales_2024', batch_size=1000):
    if not sales:
        return 0
    # validate table_name conservative pattern: letters, numbers, underscore
    import re
    if not re.match(r"^[A-Za-z0-9_]+$", table_name):
        raise ValueError('Invalid table name')
    sql = f"INSERT INTO {table_name} (person_id, car_id, sale_date, sale_price) VALUES %s"
    cur = conn.cursor()
    try:
        for i in range(0, len(sales), batch_size):
            batch = sales[i:i+batch_size]
            psycopg2.extras.execute_values(cur, sql, batch, template=None, page_size=len(batch))
            conn.commit()
        return len(sales)
    finally:
        cur.close()


def main():
    p = argparse.ArgumentParser(description='Populate a sales table with random country->brand sales')
    p.add_argument('--country', type=str, default='China', help='Country to pick people from (ILIKE match)')
    p.add_argument('--brand', type=str, default='toyota', help='Brand to pick cars from (ILIKE match)')
    p.add_argument('--year', type=int, default=2024, help='Target sale year and max car year (default 2024)')
    p.add_argument('--table', type=str, default='sales_2024', help='Destination table name (default sales_2024)')
    p.add_argument('--count', type=int, default=26000, help='Number of sales to generate (default 26000)')
    p.add_argument('--batch-size', type=int, default=1000)
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--create-table', action='store_true', help='Create destination table if missing')
    args = p.parse_args()

    conn = psycopg2.connect(**DEFAULT_DB_CONFIG)
    try:
        # create table if requested
        table_name = args.table
        if args.create_table:
            ensure_sales_table(conn, table_name)

        people = get_people_in_country(conn, args.country)
        cars = get_cars_by_brand(conn, args.brand, args.year)

        if not people:
            print(f"No people found in {args.country}. Aborting.")
            return
        if not cars:
            print(f"No cars found for brand '{args.brand}' (<= {args.year}). Aborting.")
            return

        total = args.count
        print(f"Preparing {total} sales using {len(people)} people and {len(cars)} cars (country={args.country}, brand={args.brand}, year={args.year})")

        sales = []
        for _ in range(total):
            person_id = random.choice(people)
            car = random.choice(cars)
            sales.append(make_sale_tuple(person_id, car, args.year))

        if args.dry_run:
            print(f"dry-run: prepared {len(sales)} sales (not inserting)")
            for s in sales[:5]:
                print(s)
            return

        inserted = insert_sales(conn, sales, table_name=table_name, batch_size=args.batch_size)
        print(f"Inserted {inserted} rows into {table_name}")

    finally:
        conn.close()


if __name__ == '__main__':
    main()
