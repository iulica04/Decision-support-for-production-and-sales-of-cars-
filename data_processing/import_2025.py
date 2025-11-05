"""Import 2025 CSV into existing `cars` table.

Usage: run this script from the repository root or call the python executable with the script path.

By default the script will perform DB inserts when run without flags. Use --dry-run to do a dry run.

Behavior:
- Reads CSV (tries utf-8, cp1252, latin1 and falls back to replacement decoding).
- Forces `year` = 2025 for all rows.
- Maps CSV columns to the DB columns: brand, model, year, price, type, subtype, engine_size, transmission.
- Unknown / missing values are inserted as NULL.
- Does NOT create or modify the table schema.
"""
from pathlib import Path
import argparse
import pandas as pd
import psycopg2
import psycopg2.extras
import sys
import io
import importlib.util


DEFAULT_DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432",
}


def read_csv_with_fallback(path: Path) -> pd.DataFrame:
    encodings = ["utf-8", "cp1252", "latin1"]
    last_exc = None
    for enc in encodings:
        try:
            df = pd.read_csv(path, encoding=enc)
            return df
        except Exception as e:
            last_exc = e
            # keep failure messages minimal
            pass

    # fallback: replacement-decoding
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8", errors="replace")
    df = pd.read_csv(io.StringIO(text))
    return df


def clean_and_map_df(df: pd.DataFrame) -> pd.DataFrame:
    # Ensure we have the columns we might use; coerce numerics and normalize strings.
    df = df.copy()
    # Normalize known alternate column names from the CSV
    col_map = {
        "Company Names": "brand",
        "Cars Names": "model",
        "Cars Prices": "price_in_euro",
        "HorsePower": "power_ps",
        "Fuel Types": "fuel_type",
        "Engines": "engine_size",
    }
    for src, dst in col_map.items():
        if src in df.columns and dst not in df.columns:
            df[dst] = df[src]
    # coerce price: extract first numeric value (removes $ and ranges like 12,000-15,000)
    if "price_in_euro" in df.columns:
        # extract first number-like group (with commas or dots)
        df["price_in_euro"] = df["price_in_euro"].astype(str).str.extract(r"([0-9]+(?:[\,\.][0-9]+)*)")[0]
        df["price_in_euro"] = pd.to_numeric(df["price_in_euro"].str.replace(",", "", regex=False), errors="coerce")
    # coerce power (horsepower) if present: extract numeric part (e.g. '963 hp' -> 963)
    if "power_ps" in df.columns:
        df["power_ps"] = df["power_ps"].astype(str).str.extract(r"([0-9]+(?:[\,\.][0-9]+)*)")[0]
        df["power_ps"] = pd.to_numeric(df["power_ps"].str.replace(",", "", regex=False), errors="coerce")
    # coerce year if present, but we'll overwrite anyway
    if "year" in df.columns:
        df["year"] = pd.to_numeric(df["year"], errors="coerce").astype(pd.Int64Dtype())

    for c in ["brand", "model", "fuel_type", "transmission_type", "engine_size"]:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip()

    # Force year=2025 for all rows
    df["year"] = 2025

    return df


def load_body_type_function():
    """Attempt to load get_body_type from populate_car_table.py if present.

    Returns a callable(brand, model) -> type_string_or_None or None if not available.
    """
    module_path = Path(__file__).resolve().parent / "populate_car_table.py"
    if not module_path.exists():
        return None
    spec = importlib.util.spec_from_file_location("populate_car_table", str(module_path))
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:
        print(f"Warning: could not import populate_car_table module: {e}")
        return None
    return getattr(mod, "get_body_type", None)


def rows_to_db_tuples(df: pd.DataFrame, get_body_type_fn=None):
    tuples = []
    for _, r in df.iterrows():
        brand = r.get("brand") if pd.notna(r.get("brand")) else None
        model = r.get("model") if pd.notna(r.get("model")) else None
        year = int(2025)
        price = r.get("price_in_euro") if "price_in_euro" in r.index and pd.notna(r.get("price_in_euro")) else None

        vtype = None
        if get_body_type_fn and brand is not None and model is not None:
            try:
                vtype = get_body_type_fn(brand, model)
            except Exception:
                vtype = None

        subtype = r.get("fuel_type") if "fuel_type" in r.index and pd.notna(r.get("fuel_type")) else None
        engine_size = None
        if "engine_size" in r.index and pd.notna(r.get("engine_size")):
            engine_size = r.get("engine_size")
        power_ps = r.get("power_ps") if "power_ps" in r.index and pd.notna(r.get("power_ps")) else None
        transmission = r.get("transmission_type") if "transmission_type" in r.index and pd.notna(r.get("transmission_type")) else None

        # Skip rows where brand == model (after strip/lower)
        if brand is not None and model is not None:
            try:
                if str(brand).strip().lower() == str(model).strip().lower():
                    continue
            except Exception:
                # if any unexpected type issues, don't skip
                pass

        # order: brand, model, year, price, type, subtype, engine_size, power_ps, transmission
        tuples.append((brand, model, year, price, vtype, subtype, engine_size, power_ps, transmission))
    return tuples


def insert_into_db(tuples, db_config, batch_size=500):
    # Use execute_values with RETURNING id so we can show assigned ids per inserted row.
    insert_sql = (
        "INSERT INTO cars (brand, model, year, price, type, subtype, engine_size, power_ps, transmission) "
        "VALUES %s RETURNING id"
    )
    conn = psycopg2.connect(**db_config)
    cur = conn.cursor()
    try:
        inserted_count = 0
        for i in range(0, len(tuples), batch_size):
            batch = tuples[i : i + batch_size]
            psycopg2.extras.execute_values(cur, insert_sql, batch, template=None, page_size=len(batch))
            # fetch returned ids
            returned = cur.fetchall()
            conn.commit()
            # Print each inserted id (one line per row) as requested
            for row in returned:
                try:
                    _id = row[0]
                except Exception:
                    _id = None
                print(f"inserted id {_id}")
            inserted_count += len(returned)
        return inserted_count
    except psycopg2.errors.UndefinedTable:
        conn.rollback()
        print("The target table 'cars' does not exist. Please create it before running this script.")
        raise
    finally:
        cur.close()
        conn.close()


def main():
    p = argparse.ArgumentParser(description="Import 2025 CSV into cars table (force year=2025).")
    repo_root = Path(__file__).resolve().parent.parent
    default_csv = repo_root / "dates" / "data_2025.csv"
    p.add_argument("--csv", default=str(default_csv), help="Path to CSV file (default: dates/data_2025.csv)")
    p.add_argument("--dry-run", action="store_true", dest="dry_run", help="Do not perform DB inserts; show a sample and exit.")
    p.add_argument("--batch-size", type=int, default=500)
    args = p.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"CSV not found: {csv_path}")
        sys.exit(1)

    print(f"Loading CSV: {csv_path}")
    df = read_csv_with_fallback(csv_path)
    df = clean_and_map_df(df)

    get_body_type_fn = load_body_type_function()
    tuples = rows_to_db_tuples(df, get_body_type_fn)

    if args.dry_run:
        print("Dry-run: not inserting into DB. Exiting.")
        return

    # Insert into DB
    db_config = DEFAULT_DB_CONFIG
    try:
        inserted = insert_into_db(tuples, db_config, batch_size=args.batch_size)
        # Minimal output per user's request
        print("done")
        return
    except Exception as e:
        print(f"Error inserting into DB: {e}")


if __name__ == "__main__":
    main()
