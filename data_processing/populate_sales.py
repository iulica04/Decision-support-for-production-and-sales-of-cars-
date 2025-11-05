"""Populate `sales` table by linking people and cars.

Behavior:
- Reads people ids and cars (id, year, price) from the database.
- Generates N random sales (default 100). For each sale:
  - pick a random person and a random car
  - generate a random sale_date between Jan 1 of car.year and today (if car.year present)
  - sale_price is based on car.price if available (random ±20%), else NULL
- Inserts rows in batches. Use --dry-run to preview counts without inserting.

Usage: run from repo root:
  python data_processing/populate_sales.py --count 200
  python data_processing/populate_sales.py --dry-run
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


def get_people(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM people WHERE id IS NOT NULL")
        return [r[0] for r in cur.fetchall()]


def get_cars(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT id, year, price FROM cars")
        rows = cur.fetchall()
        cars = []
        for cid, year, price in rows:
            try:
                y = int(year) if year is not None else None
            except Exception:
                y = None
            cars.append({"id": cid, "year": y, "price": price})
        return cars


def random_date_between(start_date: datetime.date, end_date: datetime.date) -> datetime.date:
    if start_date > end_date:
        # fallback to end_date
        return end_date
    days = (end_date - start_date).days
    r = random.randint(0, max(days, 0))
    return start_date + datetime.timedelta(days=r)


def prepare_sales(people, cars, count, per_person=5, allow_duplicates=False):
    """Prepare sales.

    - If allow_duplicates is True: sample with replacement until `count` sales are produced.
    - If allow_duplicates is False: try to assign up to `per_person` unique cars per person.
      If there are not enough unique cars to reach `count`, the function will fall back to
      sampling with replacement for the remaining needed sales (and returns a total of
      exactly `count` tuples).

    Returns a list of tuples: (person_id, car_id, sale_date, sale_price)
    """
    sales = []
    today = datetime.date.today()
    if not people or not cars or count <= 0:
        return sales

    # Prepare a working copy of cars
    car_pool = list(cars)

    def make_sale_tuple(person_id, car):
        car_id = car["id"]
        year = car.get("year")
        if year is None:
            start_date = datetime.date(2000, 1, 1)
        else:
            sy = max(1900, int(year))
            start_date = datetime.date(sy, 1, 1)
        sale_date = random_date_between(start_date, today)
        base_price = car.get("price")
        if base_price is None:
            sale_price = None
        else:
            try:
                p = float(base_price)
                factor = random.uniform(0.8, 1.2)
                sale_price = round(p * factor, 2)
            except Exception:
                sale_price = None
        return (person_id, car_id, sale_date, sale_price)

    # Fast path: allow duplicates -> simple sampling with replacement
    if allow_duplicates:
        for _ in range(count):
            person_id = random.choice(people)
            car = random.choice(car_pool)
            sales.append(make_sale_tuple(person_id, car))
        return sales

    # No duplicates requested: try to allocate unique cars per person
    random.shuffle(car_pool)
    car_index = 0
    total_needed = count

    # Assign up to per_person cars per person until we run out or reach total_needed
    for person_id in people:
        assigned = 0
        while assigned < per_person and len(sales) < total_needed and car_index < len(car_pool):
            car = car_pool[car_index]
            car_index += 1
            sales.append(make_sale_tuple(person_id, car))
            assigned += 1
        if len(sales) >= total_needed or car_index >= len(car_pool):
            break

    # If we didn't reach the requested count, fall back to sampling with replacement
    if len(sales) < total_needed:
        remaining = total_needed - len(sales)
        # Informational: we fell back because there were not enough unique cars
        print(f"Not enough unique cars for per-person allocation; generating {remaining} additional sales with duplicated cars.")
        for _ in range(remaining):
            person_id = random.choice(people)
            car = random.choice(cars)
            sales.append(make_sale_tuple(person_id, car))

    # Ensure exact requested number returned
    return sales[:total_needed]


def insert_sales(conn, sales, batch_size=500):
    insert_sql = (
        "INSERT INTO sales (person_id, car_id, sale_date, sale_price) VALUES %s"
    )
    cur = conn.cursor()
    try:
        for i in range(0, len(sales), batch_size):
            batch = sales[i : i + batch_size]
            psycopg2.extras.execute_values(cur, insert_sql, batch, template=None, page_size=len(batch))
            conn.commit()
        return len(sales)
    finally:
        cur.close()


def main():
    p = argparse.ArgumentParser(description="Populate sales table linking people and cars.")
    p.add_argument("--count", type=int, default=10000, help="Number of random sales to generate (default: 10000)")
    p.add_argument("--per-person", type=int, default=5, help="Number of different cars to assign per person (default: 5).")
    p.add_argument("--allow-duplicates", action="store_true", help="Allow the same car to be sold multiple times to different people (default: off).")
    p.add_argument("--dry-run", action="store_true", help="Do not insert, only show counts")
    p.add_argument("--batch-size", type=int, default=500)
    args = p.parse_args()

    db_config = DEFAULT_DB_CONFIG
    conn = psycopg2.connect(**db_config)
    try:
        people = get_people(conn)
        cars = get_cars(conn)

        if not people:
            print("No people found in database. Aborting.")
            return
        if not cars:
            print("No cars found in database. Aborting.")
            return

        sales = prepare_sales(
            people,
            cars,
            args.count,
            per_person=args.per_person,
            allow_duplicates=args.allow_duplicates,
        )
        print(f"Prepared {len(sales)} sales to insert.")

        if args.dry_run:
            print("dry-run: not inserting")
            return

        inserted = insert_sales(conn, sales, batch_size=args.batch_size)
        print(f"done: inserted {inserted} sales")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
