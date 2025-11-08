import argparse
import io
from pathlib import Path
from typing import Dict, Optional, Tuple, Any, List

import pandas as pd
import psycopg2

# DB config (edit if needed)
DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432",
}


def resolve_data_path() -> Path:
    BASE_DIR = Path(__file__).resolve().parent
    possible_paths = [
        BASE_DIR / "data.csv",
        BASE_DIR / "cars.csv",
        BASE_DIR.parent / "dates" / "data.csv",
        BASE_DIR.parent / "dates" / "cars.csv",
    ]
    for p in possible_paths:
        if p.exists():
            return p
    raise FileNotFoundError("CSV not found. Checked: " + ", ".join(str(p) for p in possible_paths))


def load_csv(path: Path) -> pd.DataFrame:
    encodings = [None, "utf-8", "cp1252", "latin1"]
    df = None
    for enc in encodings:
        try:
            if enc is None:
                df = pd.read_csv(path)
            else:
                df = pd.read_csv(path, encoding=enc)
            break
        except Exception:
            df = None
    if df is None:
        with open(path, "rb") as f:
            raw = f.read()
        text = raw.decode("utf-8", errors="replace")
        df = pd.read_csv(io.StringIO(text))

    # normalize model and clean numeric/fields we may use
    if "model" in df.columns:
        df["model_norm"] = df["model"].astype(str).str.strip().str.lower()
    else:
        df["model_norm"] = ""

    if "year" in df.columns:
        df["year_clean"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    else:
        df["year_clean"] = pd.Series([pd.NA] * len(df), dtype="Int64")

    # price column may be named price_in_euro or price; try both
    price_col = None
    for c in ["price_in_euro", "price"]:
        if c in df.columns:
            price_col = c
            break
    if price_col:
        # coerce to float
        df["price_clean"] = pd.to_numeric(df[price_col].astype(str).str.replace(",", ".", regex=False), errors="coerce")
    else:
        df["price_clean"] = pd.Series([pd.NA] * len(df), dtype="float")

    # fuel_type / subtype
    if "fuel_type" in df.columns:
        df["subtype_clean"] = df["fuel_type"].astype(str).str.strip()
    elif "subtype" in df.columns:
        df["subtype_clean"] = df["subtype"].astype(str).str.strip()
    else:
        df["subtype_clean"] = ""

    return df


def build_model_year_map(df: pd.DataFrame) -> Dict[str, int]:
    """Return mapping model_norm -> most common year (int). Ignore missing years."""
    pairs = df.dropna(subset=["year_clean"])  # drop rows without year
    mapping: Dict[str, int] = {}
    if pairs.empty:
        return mapping

    grp = pairs.groupby(["model_norm", "year_clean"]).size().reset_index(name="count")
    for model_norm, sub in grp.groupby("model_norm"):
        sub_sorted = sub.sort_values(["count", "year_clean"], ascending=[False, False])
        chosen_year = int(sub_sorted.iloc[0]["year_clean"])
        mapping[model_norm] = chosen_year
    return mapping


def build_model_price_map(df: pd.DataFrame) -> Dict[str, float]:
    """Return mapping model_norm -> median price (float)."""
    if "price_clean" not in df.columns:
        return {}
    pairs = df.dropna(subset=["price_clean"]).copy()
    if pairs.empty:
        return {}
    # compute median price per model_norm
    med = pairs.groupby("model_norm")["price_clean"].median().reset_index()
    return {row["model_norm"]: float(row["price_clean"]) for _, row in med.iterrows()}


def build_model_subtype_map(df: pd.DataFrame) -> Dict[str, str]:
    """Return mapping model_norm -> most common subtype (fuel_type) string."""
    if "subtype_clean" not in df.columns:
        return {}
    pairs = df[pd.Series(df["subtype_clean"]).notna() & (df["subtype_clean"] != "")]
    if pairs.empty:
        return {}
    grp = pairs.groupby(["model_norm", "subtype_clean"]).size().reset_index(name="count")
    mapping: Dict[str, str] = {}
    for model_norm, sub in grp.groupby("model_norm"):
        sub_sorted = sub.sort_values(["count"], ascending=[False])
        chosen = str(sub_sorted.iloc[0]["subtype_clean"]).strip()
        mapping[model_norm] = chosen
    return mapping


def prepare_updates_for_row(
    row: Tuple[Any, Any, Any, Any, Any],
    model_year_map: Dict[str, int],
    model_price_map: Dict[str, float],
    model_subtype_map: Dict[str, str],
    update_year: bool,
    update_price: bool,
    update_subtype: bool,
    force: bool,
) -> Tuple[Optional[Tuple], Optional[str]]:
    """Given a DB row (id, model, year, price, subtype) decide update tuple and return (values_tuple, debug_str).
    values_tuple is ordered as (maybe year, maybe price, maybe subtype, id) depending on which fields selected.
    Returns (None, reason) if nothing to update or unmatched.
    """
    car_id, model, year, price, subtype = row
    model_norm = (model or "").strip().lower()
    if not model_norm:
        return None, "no model"

    values: List[Any] = []
    changed = False

    # year
    if update_year:
        if model_norm in model_year_map:
            tgt_year = model_year_map[model_norm]
            if force or year is None or year == 0:
                values.append(int(tgt_year))
                changed = True
            else:
                values.append(None)
        else:
            values.append(None)

    # price
    if update_price:
        if model_norm in model_price_map:
            tgt_price = model_price_map[model_norm]
            if force or price is None:
                values.append(float(tgt_price))
                changed = True
            else:
                values.append(None)
        else:
            values.append(None)

    # subtype
    if update_subtype:
        if model_norm in model_subtype_map:
            tgt_sub = model_subtype_map[model_norm]
            if force or (subtype is None) or (str(subtype).strip() == ""):
                values.append(tgt_sub)
                changed = True
            else:
                values.append(None)
        else:
            values.append(None)

    if not changed:
        return None, "no change needed"

    # append id at the end (for WHERE id=%s)
    values.append(car_id)
    return tuple(values), f"will update id={car_id}"


def main():
    parser = argparse.ArgumentParser(
        description="Fill cars.year/price/subtype from CSV by matching model (case-insensitive). Dry-run by default."
    )
    parser.add_argument("--csv", help="CSV path (optional). If omitted, script will try to locate data.csv/cars.csv in repo).")
    parser.add_argument("--apply", action="store_true", help="Apply updates to DB (default: dry-run)")
    parser.add_argument("--force", action="store_true", help="Overwrite existing values (default only fills NULL/0).")
    parser.add_argument("--update-price", action="store_true", help="Also update cars.price from CSV mapping based on model.")
    parser.add_argument("--update-subtype", action="store_true", help="Also update cars.subtype from CSV mapping based on model.")
    parser.add_argument("--limit", type=int, default=0, help="Limit number of updates processed (0 = all). Useful for testing.")
    args = parser.parse_args()

    # Resolve CSV path with helpful fallbacks when user supplies a relative path that doesn't exist
    if args.csv:
        p = Path(args.csv)
        if not p.exists():
            # try relative to repository root (two levels up from this script)
            repo_root = Path(__file__).resolve().parent.parent
            alt1 = repo_root / args.csv
            alt2 = repo_root / "dates" / Path(args.csv).name
            alt3 = Path(__file__).resolve().parent / args.csv
            chosen = None
            for candidate in (alt1, alt2, alt3):
                if candidate.exists():
                    chosen = candidate
                    break
            if chosen is None:
                raise FileNotFoundError(f"CSV not found at {p!s} and tried: {alt1!s}, {alt2!s}, {alt3!s}")
            p = chosen
        csv_path = p
    else:
        csv_path = resolve_data_path()

    print(f"Using CSV: {csv_path}")
    df = load_csv(csv_path)

    model_year_map = build_model_year_map(df)
    model_price_map = build_model_price_map(df) if args.update_price else {}
    model_subtype_map = build_model_subtype_map(df) if args.update_subtype else {}

    print(f"Built mapping: years={len(model_year_map)} models, prices={len(model_price_map)}, subtypes={len(model_subtype_map)}")

    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()

    # select cars to consider
    if args.force:
        select_sql = "SELECT id, model, year, price, subtype FROM cars ORDER BY id"
    else:
        # default: rows with year NULL/0 OR price NULL OR subtype NULL/empty depending on flags
        conditions = ["(year IS NULL OR year = 0)"]
        if args.update_price:
            conditions.append("(price IS NULL)")
        if args.update_subtype:
            conditions.append("(subtype IS NULL OR subtype = '')")
        where_clause = " OR ".join(conditions)
        select_sql = f"SELECT id, model, year, price, subtype FROM cars WHERE {where_clause} ORDER BY id"

    cur.execute(select_sql)
    rows = cur.fetchall()
    print(f"Found {len(rows)} cars to consider for update (force={args.force}).")

    updates: List[Tuple] = []
    update_field_names: List[str] = []
    # Determine order of update fields for SQL
    if True:
        # Always include year field (script originally for year); user can choose price/subtype via flags
        update_year = True
        update_price = bool(args.update_price)
        update_subtype = bool(args.update_subtype)

    # Build list of field names in the same order as prepare_updates_for_row builds values
    if update_year:
        update_field_names.append("year")
    if update_price:
        update_field_names.append("price")
    if update_subtype:
        update_field_names.append("subtype")

    unmatched = []
    prepared_rows = []
    processed = 0
    for r in rows:
        if args.limit and processed >= args.limit:
            break
        vals_tuple, reason = prepare_updates_for_row(
            r,
            model_year_map,
            model_price_map,
            model_subtype_map,
            update_year,
            update_price,
            update_subtype,
            args.force,
        )
        if vals_tuple is None:
            unmatched.append((r[0], r[1], reason))
        else:
            prepared_rows.append(vals_tuple)
        processed += 1

    print(f"Prepared {len(prepared_rows)} updates; {len(unmatched)} unmatched.")
    if prepared_rows:
        print("Sample updates:")
        for u in prepared_rows[:20]:
            print(f"  {u}")

    if unmatched:
        print("Sample unmatched (first 20):")
        for u in unmatched[:20]:
            print(f"  id={u[0]} model={u[1]} reason={u[2]}")

    if not args.apply:
        print("Dry-run complete. No changes applied. Re-run with --apply to commit.")
        cur.close()
        conn.close()
        return

    # Build dynamic update SQL
    if not update_field_names:
        print("No fields selected to update. Use --update-price and/or --update-subtype (year is always considered).")
        cur.close()
        conn.close()
        return

    set_parts = [f"{f} = %s" for f in update_field_names]
    update_sql = "UPDATE cars SET " + ", ".join(set_parts) + " WHERE id = %s"

    # apply updates in batches
    batch_size = 500
    total = 0
    try:
        for i in range(0, len(prepared_rows), batch_size):
            chunk = prepared_rows[i : i + batch_size]
            cur.executemany(update_sql, chunk)
            conn.commit()
            total += len(chunk)
            print(f"Applied {total}/{len(prepared_rows)} updates...")
    except Exception as e:
        conn.rollback()
        print("Error applying updates:", e)
    finally:
        cur.close()
        conn.close()

    print(f"Done. Applied {total} updates. {len(unmatched)} cars remain unmatched.")


if __name__ == "__main__":
    main()
