import streamlit as st
import pandas as pd
import altair as alt

try:
    from .. import db
except Exception:
    import db


def app():
    st.markdown(
        '<h1 style="text-align:center; margin-bottom:0.25rem;">Most Profitable Car Models</h1>',
        unsafe_allow_html=True
    )
    st.markdown(
        '<h3 style="color:#6c757d;">Highlighting the most profitable car models based on total and average profit</h3>',
        unsafe_allow_html=True
    )

    sql = """
    WITH all_sales AS (
        SELECT id, person_id, car_id, sale_date, sale_price FROM sales
        UNION ALL
        SELECT id, person_id, car_id, sale_date, sale_price FROM sales_2020
        UNION ALL
        SELECT id, person_id, car_id, sale_date, sale_price FROM sales_2021
        UNION ALL
        SELECT id, person_id, car_id, sale_date, sale_price FROM sales_2022
        UNION ALL
        SELECT id, person_id, car_id, sale_date, sale_price FROM sales_2023
        UNION ALL
        SELECT id, person_id, car_id, sale_date, sale_price FROM sales_2024
    )
    SELECT
        c.brand,
        c.model,
        COUNT(s.id) AS sales_count,
        AVG(s.sale_price - c.price) AS avg_profit,
        SUM(s.sale_price - c.price) AS total_profit
    FROM cars c
    JOIN all_sales s ON c.id = s.car_id
    GROUP BY c.brand, c.model
    ORDER BY total_profit DESC;
    """

    conn = db.connect()
    try:
        df = pd.read_sql(sql, conn)
    finally:
        conn.close()

    if df.empty:
        st.info("No sales data available to compute profits.")
        return

    df["avg_profit"] = df["avg_profit"].round(2)
    df["total_profit"] = df["total_profit"].round(2)

    top_total = df.nlargest(10, "total_profit")
    top_avg = df.nlargest(10, "avg_profit")

    st.markdown("<h4 style='margin-top:1rem;'>Top 10 Models by Total Profit</h4>", unsafe_allow_html=True)
    chart_total = (
        alt.Chart(top_total)
        .mark_bar()
        .encode(
            x=alt.X("total_profit:Q", title="Total Profit"),
            y=alt.Y("model:N", sort='-x', title="Model"),
            color=alt.Color("brand:N", title="Brand"),
            tooltip=["brand", "model", "sales_count", "total_profit"]
        )
        .properties(width="container", height=400)
    )
    st.altair_chart(chart_total, use_container_width=True)


    st.markdown("<h4 style='margin-top:1rem;'>Top 10 Models by Average Profit per Sale</h4>", unsafe_allow_html=True)
    chart_avg = (
        alt.Chart(top_avg)
        .mark_bar()
        .encode(
            x=alt.X("avg_profit:Q", title="Average Profit per Sale"),
            y=alt.Y("model:N", sort='-x', title="Model"),
            color=alt.Color("brand:N", title="Brand"),
            tooltip=["brand", "model", "avg_profit", "sales_count"]
        )
        .properties(width="container", height=400)
    )
    st.altair_chart(chart_avg, use_container_width=True)


    st.markdown("<hr>", unsafe_allow_html=True)
    st.markdown(
        "<h4 style='color:#6c757d;'>Complete Profit Table (All Models)</h4>",
        unsafe_allow_html=True
    )

    st.dataframe(
        df.style.format({
            "avg_profit": "{:,.2f}",
            "total_profit": "{:,.2f}",
            "sales_count": "{:,.0f}"
        }),
        use_container_width=True
    )
