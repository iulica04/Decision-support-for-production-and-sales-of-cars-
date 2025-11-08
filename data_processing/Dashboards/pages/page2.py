import streamlit as st
import pandas as pd
import altair as alt

try:
    from .. import db
except Exception:
    import db

def app():
    st.markdown(
        '<h1 style="text-align:center; margin-bottom:0.25rem;">Customer Category Analysis</h1>',
        unsafe_allow_html=True
    )
    st.markdown(
        '<h3 style="color:#6c757d;">Highlighting sales by gender, age, and customer category</h3>',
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
        p.gender,
        p.customer_category,
        EXTRACT(YEAR FROM AGE(p.birthdate)) AS age,
        COUNT(s.id) AS sales_count,
        SUM(s.sale_price) AS total_sales
    FROM people p
    LEFT JOIN all_sales s ON p.id = s.person_id
    GROUP BY p.gender, p.customer_category, age
    ORDER BY p.customer_category, p.gender;
    """

    conn = db.connect()
    try:
        df = pd.read_sql(sql, conn)
    finally:
        conn.close()

    if df.empty:
        st.info("No sales data available for customer category analysis.")
        return

    bins = [0, 20, 30, 40, 50, 60, 100]
    labels = ["<20", "20-30", "30-40", "40-50", "50-60", "60+"]
    df["age_group"] = pd.cut(df["age"], bins=bins, labels=labels, right=False)


    metric_label_to_col = {
        "Number of Sales": "sales_count",
        "Total Sales Value": "total_sales",
    }
    metric_label = st.selectbox("Select metric", list(metric_label_to_col.keys()))
    metric_col = metric_label_to_col[metric_label]

    # Sales by gender and category
    chart = (
        alt.Chart(df)
        .mark_bar()
        .encode(
            x=alt.X("customer_category:N", title="Customer Category"),
            y=alt.Y(f"{metric_col}:Q", title=metric_label),
            color=alt.Color("gender:N", title="Gender"),
            tooltip=["customer_category", "gender", metric_col]
        )
        .properties(width="container", height=400)
    )
    st.altair_chart(chart, use_container_width=True)

    st.markdown("<hr>", unsafe_allow_html=True)

    #  Sales by age group
    age_chart = (
        alt.Chart(df)
        .mark_bar()
        .encode(
            x=alt.X("age_group:N", title="Age Group"),
            y=alt.Y(f"{metric_col}:Q", title=metric_label),
            color=alt.Color("customer_category:N", title="Customer Category"),
            tooltip=["age_group", "customer_category", metric_col]
        )
        .properties(width="container", height=400)
    )
    st.altair_chart(age_chart, use_container_width=True)

    #Table
    st.markdown("<hr>", unsafe_allow_html=True)
    st.markdown(
        "<h3 style='color:#6c757d;'>Summary Table: Sales by Gender and Customer Category</h3>",
        unsafe_allow_html=True
    )

    summary = (
        df.groupby(["gender", "customer_category"])
        .agg(
            total_sales=("total_sales", "sum"),
            number_of_sales=("sales_count", "sum")
        )
        .reset_index()
        .sort_values(by=["customer_category", "gender"])
    )

    summary.loc["Total"] = [
        "All",
        "All Categories",
        summary["total_sales"].sum(),
        summary["number_of_sales"].sum()
    ]

    st.dataframe(
        summary.style.format(
            {
                "total_sales": "{:,.0f}",
                "number_of_sales": "{:,.0f}"
            }
        ),
        use_container_width=True
    )
