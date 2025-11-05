"""Populate `people` table from `dates/MOCK_DATA (3).csv`.

Maps CSV columns: first_name,last_name,email,gender,birthdate,customer_category,id_city -> people table.
By default the script inserts when run without flags. Use --dry-run to validate only.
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
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8", errors="replace")
    return pd.read_csv(io.StringIO(text))


def clean_and_map_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    # Normalize column names to expected canonical names (case-insensitive)
    lower_map = {c.lower(): c for c in df.columns}
    def get_col(name):
        return lower_map.get(name.lower())

    # If columns are present under other names, map them
    for src in ["first_name", "firstname", "first name"]:
        c = get_col(src)
        if c:
            df["first_name"] = df[c]
            break
    for src in ["last_name", "lastname", "last name"]:
        c = get_col(src)
        if c:
            df["last_name"] = df[c]
            break
    for src in ["email"]:
        c = get_col(src)
        if c:
            df["email"] = df[c]
            break
    for src in ["gender"]:
        c = get_col(src)
        if c:
            df["gender"] = df[c]
            break
    for src in ["birthdate", "date_of_birth", "dob"]:
        c = get_col(src)
        if c:
            df["birthdate"] = df[c]
            break
    for src in ["customer_category", "category"]:
        c = get_col(src)
        if c:
            df["customer_category"] = df[c]
            break
    # id_city column (may appear as id_city or city_id)
    for src in ["id_city", "city_id", "id city"]:
        c = get_col(src)
        if c:
            df["id_city"] = df[c]
            break

    # Strip strings
    for c in ["first_name", "last_name", "email", "gender", "customer_category"]:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip()

    # Parse birthdate - dayfirst format (CSV uses D/M/YYYY)
    if "birthdate" in df.columns:
        df["birthdate_parsed"] = pd.to_datetime(df["birthdate"], dayfirst=True, errors="coerce")
    else:
        df["birthdate_parsed"] = pd.NaT

    # coerce id_city to integer where present
    if "id_city" in df.columns:
        df["id_city"] = pd.to_numeric(df["id_city"], errors="coerce").astype(pd.Int64Dtype())

    return df


def rows_to_tuples(df: pd.DataFrame):
    tuples = []
    for _, r in df.iterrows():
        first_name = r.get("first_name") if "first_name" in r.index and pd.notna(r.get("first_name")) else None
        last_name = r.get("last_name") if "last_name" in r.index and pd.notna(r.get("last_name")) else None
        email = r.get("email") if "email" in r.index and pd.notna(r.get("email")) else None
        gender = r.get("gender") if "gender" in r.index and pd.notna(r.get("gender")) else None
        bd = r.get("birthdate_parsed") if "birthdate_parsed" in r.index and pd.notna(r.get("birthdate_parsed")) else None
        # convert to date string YYYY-MM-DD for safe insertion
        birthdate = bd.date() if bd is not None else None
        customer_category = r.get("customer_category") if "customer_category" in r.index and pd.notna(r.get("customer_category")) else None

    # Truncate string fields to reasonable maxima to avoid DB errors if schema has short VARCHARs
        def _truncate(val, maxlen):
            if val is None:
                return None
            s = str(val)
            return s if len(s) <= maxlen else s[:maxlen]

        first_name = _truncate(first_name, 100)
        last_name = _truncate(last_name, 100)
        email = _truncate(email, 255)
        gender = _truncate(gender, 10)
        customer_category = _truncate(customer_category, 50)

        # id_city (nullable int)
        id_city = None
        if "id_city" in r.index and pd.notna(r.get("id_city")):
            try:
                id_city = int(r.get("id_city"))
            except Exception:
                id_city = None

        tuples.append((first_name, last_name, email, gender, birthdate, customer_category, id_city))
    return tuples


def insert_into_db(tuples, db_config, batch_size=500):
    # Use ON CONFLICT on email to skip duplicates (assumes unique constraint on email)
    insert_sql = (
        "INSERT INTO people (first_name, last_name, email, gender, birthdate, customer_category, id_city) VALUES %s "
        "ON CONFLICT (email) DO NOTHING"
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
        print("The target table 'people' does not exist. Please create it before running this script.")
        raise
    finally:
        cur.close()
        conn.close()


def main():
    p = argparse.ArgumentParser(description="Import people CSV into people table.")
    repo_root = Path(__file__).resolve().parent.parent
    default_csv = repo_root / "dates" / "MOCK_DATA (3).csv"
    p.add_argument("--csv", default=str(default_csv), help="Path to people CSV (default: dates/MOCK_DATA (3).csv). If omitted the script will auto-detect all MOCK_DATA (*.csv) files in dates/ and process them.")
    p.add_argument("--dry-run", action="store_true", help="Do not insert, only validate and show count")
    p.add_argument("--batch-size", type=int, default=500)
    p.add_argument("--many", type=int, default=None, help="(optional) Process files MOCK_DATA (1)..MOCK_DATA (N). If not set the script auto-detects all matching files.")
    args = p.parse_args()
    total_inserted = 0
    processed_files = 0

    # If --many specified use numeric sequence; otherwise auto-detect files matching MOCK_DATA (N).csv
    dates_dir = Path(default_csv).parent
    files_to_process = []
    if args.many and args.many > 0:
        for i in range(1, args.many + 1):
            csv_path = dates_dir / f"MOCK_DATA ({i}).csv"
            if csv_path.exists():
                files_to_process.append(csv_path)
    else:
        # auto-detect all files named like MOCK_DATA (NUMBER).csv or starting with MOCK_DATA
        for p in sorted(dates_dir.iterdir()):
            if not p.is_file():
                continue
            name = p.name
            if name.startswith("MOCK_DATA") and name.endswith(".csv"):
                files_to_process.append(p)

    if not files_to_process:
        # fallback to single csv provided
        csv_path = Path(args.csv)
        if not csv_path.exists():
            print(f"CSV not found: {csv_path}")
            sys.exit(1)
        files_to_process = [csv_path]

    for csv_path in files_to_process:
        processed_files += 1
        df = read_csv_with_fallback(csv_path)
        df = clean_and_map_df(df)
        tuples = rows_to_tuples(df)

        if args.dry_run:
            print(f"Prepared {len(tuples)} rows for {csv_path.name} (dry-run).")
            continue

        inserted = insert_into_db(tuples, DEFAULT_DB_CONFIG, batch_size=args.batch_size)
        total_inserted += inserted

    # final summary
    print("done")


if __name__ == "__main__":
    main()
