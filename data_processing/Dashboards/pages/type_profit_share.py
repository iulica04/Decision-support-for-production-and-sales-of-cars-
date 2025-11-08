import streamlit as st
import pandas as pd
import altair as alt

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
    st.title("Type & Subtype: Share of Sales and Profit")
    st.markdown("Use this page to inspect the share of total sales and profit by car Type or Subtype.")

    # year selector: include All
    conn = db.connect()
    try:
        tables = _existing_sales_tables(conn)
    finally:
        conn.close()

    if not tables:
        st.info("No sales tables found (sales, sales_2020, ...).")
        return

    # build years list from sales
    conn = db.connect()
    try:
        union_sql = "\nUNION ALL\n".join([f"SELECT sale_date FROM {t}" for t in tables])
        sql_years = f"WITH all_sales AS ({union_sql}) SELECT DISTINCT COALESCE(EXTRACT(YEAR FROM sale_date)::int,0) AS year FROM all_sales ORDER BY year"
        years_df = pd.read_sql(sql_years, conn)
    finally:
        conn.close()

    years = years_df["year"].dropna().astype(int).tolist()
    if not years:
        st.info("No sale years found in data.")
        return
    min_year, max_year = min(years), max(years)
    # year range slider instead of single year; user asked for interval
    year_range = st.slider("Select year range", min_value=int(min_year), max_value=int(max_year), value=(int(min_year), int(max_year)))
    year_start, year_end = year_range

    group_by = st.radio("Group by", ["Type", "Subtype"], index=0, horizontal=True)

    # estimate: production cost as percentage of car.price
    pct = st.slider("Estimated production cost (% of car price)", min_value=0, max_value=100, value=60, step=1)
    pct_f = float(pct) / 100.0

    # SQL aggregation
    conn = db.connect()
    try:
        union_sales = "\nUNION ALL\n".join([f"SELECT id, car_id, sale_date, sale_price FROM {t}" for t in tables])
                # compute profit as sale_price - (pct * car.price). If car.price is NULL, use sale_price as base for pct
                # i.e. cost_basis = COALESCE(car.price, s.sale_price) * pct
        sql = f"""
        WITH all_sales AS (
        {union_sales}
        )
        SELECT
          COALESCE(car.type, 'Unknown') AS car_type,
          COALESCE(car.subtype, 'Unknown') AS car_subtype,
          COUNT(s.id) AS sales_count,
          SUM(s.sale_price) AS total_sales,
                    SUM( COALESCE(s.sale_price,0) - (COALESCE(car.price, s.sale_price) * {pct_f}) ) AS total_profit
        FROM all_sales s
        LEFT JOIN cars car ON car.id = s.car_id
        """
        # filter by selected range (inclusive)
        sql += f" WHERE EXTRACT(YEAR FROM s.sale_date) BETWEEN {int(year_start)} AND {int(year_end)}"
        sql += " GROUP BY COALESCE(car.type,'Unknown'), COALESCE(car.subtype,'Unknown') ORDER BY sales_count DESC"

        df = pd.read_sql(sql, conn)
    finally:
        conn.close()

    if df.empty:
        st.info("No sales found for the selection.")
        return

    if group_by == "Type":
        agg = df.groupby("car_type", as_index=False).agg({"sales_count": "sum", "total_sales": "sum", "total_profit": "sum"}).rename(columns={"car_type": "group"})
    else:
        agg = df.groupby("car_subtype", as_index=False).agg({"sales_count": "sum", "total_sales": "sum", "total_profit": "sum"}).rename(columns={"car_subtype": "group"})

    total_sales_count = agg["sales_count"].sum()
    total_profit_sum = agg["total_profit"].sum()
    # show ratios (0..1) instead of percentages as requested
    agg["sales_share"] = (agg["sales_count"] / total_sales_count).round(4) if total_sales_count else 0.0
    agg["profit_share"] = (agg["total_profit"] / total_profit_sum).round(4) if total_profit_sum else 0.0

    display = agg.sort_values("sales_count", ascending=False).reset_index(drop=True)
    st.dataframe(display[["group", "sales_count", "sales_share", "total_sales", "total_profit", "profit_share"]])

    left, right = st.columns(2)
    with left:
        chart = (
            alt.Chart(display.sort_values("sales_share", ascending=True))
            .mark_bar()
            .encode(
                x=alt.X("sales_share:Q", title="Sales share (ratio, 0..1)"),
                y=alt.Y("group:N", sort=alt.EncodingSortField(field="sales_share", order="ascending"), title=group_by),
                tooltip=["group:N", "sales_count:Q", "sales_share:Q"],
            )
            .properties(height=400)
        )
        st.altair_chart(chart, use_container_width=True)

    with right:
        chart2 = (
            alt.Chart(display.sort_values("profit_share", ascending=True))
            .mark_bar(color="#ff7f0e")
            .encode(
                x=alt.X("profit_share:Q", title="Profit share (ratio, 0..1)"),
                y=alt.Y("group:N", sort=alt.EncodingSortField(field="profit_share", order="ascending"), title=group_by),
                tooltip=["group:N", "total_profit:Q", "profit_share:Q"],
            )
            .properties(height=400)
        )
        st.altair_chart(chart2, use_container_width=True)

    st.markdown("---")

    st.markdown("### Heatmap: Type vs Subtype (Sales Count)")

    # Pivot pentru heatmap: rând = Type, col = Subtype, valoare = sales_count
    heat_df = df.pivot_table(
        index="car_type",
        columns="car_subtype",
        values="sales_count",
        aggfunc="sum",
        fill_value=0
    ).reset_index()

    # Altair heatmap
    heatmap = alt.Chart(heat_df.melt(id_vars="car_type", var_name="subtype", value_name="sales_count")).mark_rect().encode(
        x=alt.X("subtype:N", title="Subtype"),
        y=alt.Y("car_type:N", title="Type"),
        color=alt.Color("sales_count:Q", scale=alt.Scale(scheme="blues"), title="Sales Count"),
        tooltip=["car_type:N", "subtype:N", "sales_count:Q"]
    ).properties(height=400, width=700)

    st.altair_chart(heatmap, use_container_width=True)

