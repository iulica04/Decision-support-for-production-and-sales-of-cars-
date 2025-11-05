"""Shared helpers for the Streamlit dashboards.

DB connection is centralized in `db.py`. This module contains helpers for
building aggregation queries and lightweight utilities used by pages.
"""
from pathlib import Path
import pandas as pd
import psycopg2

try:
    # package relative import when Dashboards is a package
    from . import db
except Exception:
    # fallback when modules are executed in a flat path
    import db


def detect_city_table(conn) -> str | None:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.cities')")
        if cur.fetchone()[0]:
            return 'cities'
        cur.execute("SELECT to_regclass('public.city')")
        if cur.fetchone()[0]:
            return 'city'
    return None


def build_query(group_by_key: str, city_table: str | None):
    col_map = {
        "country": "COALESCE(c.country, 'UNKNOWN')",
        "iso2": "COALESCE(c.iso2, 'UNK')",
        "iso3": "COALESCE(c.iso3, 'UNK')",
        "city": "COALESCE(c.city, 'UNKNOWN')",
    }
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


def query_aggregation(group_by: str, db_config: dict | None = None):
    """Run the geographic aggregation.

    If db_config is not provided, the connection from `db.connect()` is used.
    """
    if db_config:
        conn = psycopg2.connect(**db_config)
    else:
        conn = db.connect()
    try:
        city_table = detect_city_table(conn)
        sql = build_query(group_by, city_table)
        df = pd.read_sql(sql, conn)
        return df
    finally:
        conn.close()


def write_csv(path: Path, df: pd.DataFrame):
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
