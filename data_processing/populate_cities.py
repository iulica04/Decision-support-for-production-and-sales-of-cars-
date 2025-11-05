"""Populate `city` table from a worldcities CSV.

Usage: run from repository root or call the python executable with the script path.

By default this script inserts into the DB when run without flags. Use --dry-run to avoid writing.

It maps common CSV column names to the DB columns: city, country, lat, long, iso2, iso3.
Missing values are inserted as NULL. The script does NOT create the table.
"""
from pathlib import Path
import argparse
import pandas as pd
import psycopg2
import psycopg2.extras
import io
import sys


DEFAULT_DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432",
}


def read_csv_with_fallback(path: Path) -> pd.DataFrame:
    encodings = ["utf-8", "cp1252", "latin1"]
    for enc in encodings:
        try:
            return pd.read_csv(path, encoding=enc)
        except Exception:
            pass
    # fallback: replacement-decoding
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8", errors="replace")
    return pd.read_csv(io.StringIO(text))


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    # Map common variants to canonical names
    col_map = {
        "city": "city",
        "city_ascii": "city",
        "city name": "city",
        "country": "country",
        "country name": "country",
        "lat": "lat",
        "latitude": "lat",
        "lng": "long",
        "long": "long",
        "longitude": "long",
        "iso2": "iso2",
        "iso_2": "iso2",
        "iso3": "iso3",
        "iso_3": "iso3",
    }

    # case-insensitive matching of columns
    existing = {c.lower(): c for c in df.columns}
    for src_lower, dst in list(col_map.items()):
        if src_lower in existing and dst not in df.columns:
            df[dst] = df[existing[src_lower]]

    # strip strings
    for c in ["city", "country", "iso2", "iso3"]:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip()

    # coerce lat/long to numeric
    for c in ["lat", "long"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ".", regex=False), errors="coerce")

    # Normalize iso codes: extract expected-length alpha codes and uppercase them.
    if "iso2" in df.columns:
        # keep only first two letters, uppercased; set invalid to NaN
        df["iso2"] = df["iso2"].astype(str).str.extract(r"([A-Za-z]{2})")[0].str.upper()
    if "iso3" in df.columns:
        df["iso3"] = df["iso3"].astype(str).str.extract(r"([A-Za-z]{3})")[0].str.upper()

    return df


def rows_to_tuples(df: pd.DataFrame):
    tuples = []
    for _, r in df.iterrows():
        city = r.get("city") if "city" in r.index and pd.notna(r.get("city")) else None
        country = r.get("country") if "country" in r.index and pd.notna(r.get("country")) else None
        lat = r.get("lat") if "lat" in r.index and pd.notna(r.get("lat")) else None
        long = r.get("long") if "long" in r.index and pd.notna(r.get("long")) else None
        iso2 = r.get("iso2") if "iso2" in r.index and pd.notna(r.get("iso2")) else None
        iso3 = r.get("iso3") if "iso3" in r.index and pd.notna(r.get("iso3")) else None

        tuples.append((city, country, lat, long, iso2, iso3))
    return tuples


def insert_into_db(tuples, db_config, batch_size=500):
    insert_sql = (
        "INSERT INTO city (city, country, lat, long, iso2, iso3) VALUES %s"
    )
    conn = psycopg2.connect(**db_config)
    cur = conn.cursor()
    try:
        for i in range(0, len(tuples), batch_size):
            batch = tuples[i : i + batch_size]
            psycopg2.extras.execute_values(cur, insert_sql, batch, template=None, page_size=len(batch))
            conn.commit()
        return len(tuples)
    except psycopg2.errors.UndefinedTable:
        conn.rollback()
        print("The target table 'city' does not exist. Please create it before running this script.")
        raise
    finally:
        cur.close()
        conn.close()


def main():
    p = argparse.ArgumentParser(description="Populate `city` table from worldcities CSV.")
    repo_root = Path(__file__).resolve().parent.parent
    default_csv = repo_root / "dates" / "worldcities.csv"
    p.add_argument("--csv", default=str(default_csv), help="Path to CSV file (default: dates/worldcities.csv)")
    p.add_argument("--dry-run", action="store_true", help="Do not insert, only validate and show count")
    p.add_argument("--batch-size", type=int, default=500)
    args = p.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"CSV not found: {csv_path}")
        sys.exit(1)

    df = read_csv_with_fallback(csv_path)
    df = normalize_columns(df)
    tuples = rows_to_tuples(df)

    if args.dry_run:
        print(f"Prepared {len(tuples)} rows (dry-run).")
        print("done")
        return

    inserted = insert_into_db(tuples, DEFAULT_DB_CONFIG, batch_size=args.batch_size)
    print("done")


if __name__ == "__main__":
    main()
