"""Streamlit dashboard for sales aggregation and simple visual exploration.

Usage:
  1) Install dependencies (once):
       pip install streamlit psycopg2-binary pandas

  2) Run locally from repo root:
       streamlit run data_processing/sales_dashboard.py

This app connects to the same DB used by the scripts, runs geographic aggregations,
shows a simple bar chart and a table, and can export CSV for the chosen grouping.

Notes:
- It uses psycopg2 to query the DB directly (same DB_CONFIG defaults as other scripts).
- If you want a standalone executable UI instead, we can build a Tkinter/Qt app instead.
"""
from __future__ import annotations
from pathlib import Path
try:
    import streamlit as st
    STREAMLIT_AVAILABLE = True
except Exception:
    st = None
    STREAMLIT_AVAILABLE = False
import pandas as pd
import psycopg2
import csv


DEFAULT_DB_CONFIG = {
    "dbname": "Car_Sales",
    "user": "postgres",
    "password": "iulica",
    "host": "localhost",
    "port": "5432",
}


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


def query_aggregation(db_config, group_by):
    conn = psycopg2.connect(**db_config)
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


def main():
    if not STREAMLIT_AVAILABLE:
        print("Streamlit is not installed in this Python environment.\nInstall with: pip install streamlit pandas psycopg2-binary\nOr run via: streamlit run data_processing/sales_dashboard.py")
        return

    st.set_page_config(page_title="Sales Dashboard", layout="wide")
    st.title("Car Sales — Geographic Aggregation")

    # Top navigation tabs (horizontal). Default is Geographical Sales.
    tabs = st.tabs(["Geographical Sales", "Analytics"])
    tab_geo, tab_analytics = tabs

    # Sidebar: Settings header and aggregation parameters (left side controls)
    st.sidebar.header("Aggregation parameters")
    db = DEFAULT_DB_CONFIG.copy()
    group_by = st.sidebar.selectbox("Group by", ["country", "iso3", "iso2", "city"], index=0, key="group_by")
    top_n = st.sidebar.number_input("Top N rows (0 = all)", min_value=0, value=50, key="top_n")
    min_count = st.sidebar.number_input("Min sales count", min_value=0, value=0, key="min_count")

    # Geographical Sales tab content
    with tab_geo:
        st.header("Geographical Sales")
        if st.button("Run aggregation"):
            with st.spinner("Querying database..."):
                try:
                    df = query_aggregation(db, group_by)
                except Exception as e:
                    st.error(f"DB query failed: {e}")
                else:
                    if df.empty:
                        st.info("No results")
                    else:
                        # apply filters
                        if min_count > 0:
                            df = df[df["sales_count"] >= min_count]
                        if top_n > 0:
                            df = df.head(top_n)
                        st.subheader(f"Top {len(df)} by {group_by}")
                        st.dataframe(df)
                        st.subheader("Bar chart: sales_count")
                        st.bar_chart(df.set_index("geo_key")["sales_count"])

                        # Export
                        out_path = Path("out") / f"sales_by_{group_by}.csv"
                        if st.button("Export CSV"):
                            write_csv(out_path, df)
                            st.success(f"Wrote {out_path}")

    # Analytics tab content
    with tab_analytics:
        st.header("Analytics")
        st.markdown("Additional analytics views. Use sidebar to change aggregation parameters.")
        if st.button("Run analytics"):
            with st.spinner("Querying database for analytics..."):
                try:
                    df = query_aggregation(db, group_by)
                except Exception as e:
                    st.error(f"DB query failed: {e}")
                else:
                    if df.empty:
                        st.info("No data returned")
                    else:
                        if top_n > 0:
                            df = df.head(top_n)
                        st.subheader("Top results")
                        st.dataframe(df)
                        st.subheader("Sales count chart")
                        st.bar_chart(df.set_index("geo_key")["sales_count"])
                        out = Path("out") / f"analytics_by_{group_by}.csv"
                        if st.button("Export CSV (analytics)"):
                            write_csv(out, df)
                            st.success(f"Wrote {out}")

    # No duplicate main-area controls — aggregation controls are only in the sidebar now

    st.markdown("---")
    st.markdown("Quick actions")
    st.markdown("Use the scripts in `data_processing/` to generate sales, populate people/cities etc. This dashboard reads the DB to show aggregated results.")


if __name__ == "__main__":
    main()
