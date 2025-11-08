import streamlit as st
import pandas as pd
import altair as alt
import numpy as np

try:
    from .. import db
except Exception:
    import db


def _existing_sales_tables(conn):
    candidates = [
        "sales",
        "sale_2020", "sales_2020",
        "sale_2021", "sales_2021",
        "sale_2022", "sales_2022",
        "sale_2023", "sales_2023",
        "sale_2024", "sales_2024",
    ]
    try:
        cur = conn.cursor()
        placeholders = ",".join(["%s"] * len(candidates))
        cur.execute(
            f"SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_name IN ({placeholders})",
            candidates,
        )
        rows = [r[0] for r in cur.fetchall()]
    finally:
        try:
            cur.close()
        except Exception:
            pass
    return [t for t in candidates if t in rows]


def app():
    st.markdown(
        '<h1 style="text-align:center; margin-bottom:0.25rem;">Sales Forecast for the Next Period</h1>',
        unsafe_allow_html=True
    )
    st.markdown(
        '<h3 style="color:#6c757d;">Estimating next year’s sales using a linear trendline (simple linear regression)</h3>',
        unsafe_allow_html=True
    )


    # detect which sales tables actually exist and let user pick an interval
    conn = db.connect()
    try:
        tables = _existing_sales_tables(conn)
    finally:
        conn.close()

    if not tables:
        st.warning("No sales tables available (e.g. sales, sales_2020, ...).")
        return

    # build a union of sale_date from existing tables to discover available years
    conn = db.connect()
    try:
        union_all = "\nUNION ALL\n".join([f"SELECT sale_date FROM {t}" for t in tables])
        sql_years = f"WITH all_sales AS ({union_all}) SELECT DISTINCT COALESCE(EXTRACT(YEAR FROM sale_date)::int, 0) AS year FROM all_sales ORDER BY year"
        years_df = pd.read_sql(sql_years, conn)
    finally:
        conn.close()

    years = years_df["year"].dropna().astype(int).tolist()
    if not years:
        st.warning("No sales data available to compute the trendline.")
        return

    min_year, max_year = min(years), max(years)
    year_start, year_end = st.slider("Select year range for prediction", min_value=int(min_year), max_value=int(max_year), value=(int(min_year), int(max_year)))
    # how many years to forecast ahead (user requested e.g. 3 years)
    forecast_horizon = st.slider("Forecast horizon (years ahead)", min_value=1, max_value=10, value=3, step=1)

    # Now query sales counts only for the selected interval
    conn = db.connect()
    try:
        union_filtered = "\nUNION ALL\n".join([
            f"SELECT sale_date FROM {t} WHERE EXTRACT(YEAR FROM sale_date) BETWEEN {int(year_start)} AND {int(year_end)}"
            for t in tables
        ])
        sql = f"""
        WITH all_sales AS (
        {union_filtered}
        )
        SELECT
            EXTRACT(YEAR FROM sale_date)::int AS year,
            COUNT(*) AS sales_count
        FROM all_sales
        GROUP BY year
        ORDER BY year
        """
        df = pd.read_sql(sql, conn)
    finally:
        conn.close()

    if df.empty:
        st.warning("No sales data available to compute the trendline.")
        return


    df = df.sort_values("year")
    df["x"] = range(1, len(df) + 1)
    x = df["x"]
    y = df["sales_count"]

    n = len(x)
    sum_x = x.sum()
    sum_y = y.sum()
    sum_xy = (x * y).sum()
    sum_x2 = (x ** 2).sum()

    # Compute (slope) and (intercept)
    alpha = (n * sum_xy - sum_x * sum_y) / (n * sum_x2 - sum_x**2)
    beta = (sum_y - alpha * sum_x) / n


    x_next = n + 1
    # compute multiple future points according to forecast_horizon
    future_rows = []
    for k in range(1, int(forecast_horizon) + 1):
        x_k = n + k
        pred = alpha * x_k + beta
        pred = max(pred, 0)
        pred_int = int(round(pred))
        future_year = int(df["year"].max()) + k
        future_rows.append({"year": future_year, "sales_count": pred_int})

    st.markdown(f"**Trendline equation:**  y = {alpha:.2f}·x + {beta:.2f}")
    if forecast_horizon == 1:
        st.markdown(f"**Predicted sales for {int(df['year'].max()) + 1}:**  ≈ **{future_rows[0]['sales_count']} sales**")
    else:
        yrs = f"{future_rows[0]['year']} - {future_rows[-1]['year']}"
        st.markdown(f"**Predicted sales for {yrs}:**  ≈ **{', '.join(str(r['sales_count']) for r in future_rows)}** (one value per year)")

    df_future = pd.DataFrame(future_rows)
    df_future["Type"] = "Predicted"
    df["Type"] = "Actual"
    df_combined = pd.concat([df, df_future], ignore_index=True)

    chart = (
        alt.Chart(df_combined)
        .mark_line(point=True)
        .encode(
            x=alt.X("year:O", title="Year"),
            y=alt.Y("sales_count:Q", title="Number of Sales"),
            color=alt.Color("Type:N", title="Data Type"),
            tooltip=["year", "sales_count"]
        )
        .properties(height=400, width="container")
    )

    st.altair_chart(chart, use_container_width=True)

    st.markdown("<hr>", unsafe_allow_html=True)

