import streamlit as st
import pandas as pd
import altair as alt

try:
    # when executed as a package from the Dashboards folder
    from .. import db
    from .. import lib
except Exception:
    # fallback when imports are executed differently
    import db
    import lib


def app():
    # Center the page title using an HTML-styled markdown line so it appears
    # centered in the Streamlit layout.
    st.markdown(
        '<h1 style="text-align: center; margin-bottom: 0.25rem;">Automotive Sales Overview</h1>',
        unsafe_allow_html=True,
    )
    # Subtitle (smaller, muted) centered under the main title
    st.markdown(
        '<h3 style="text-align:left; color:#6c757d; margin-top:0.2rem;">1. Global Car Sales Over the Years</h3>',
        unsafe_allow_html=True,
    )

    sql = """
    SELECT
      COALESCE(EXTRACT(YEAR FROM sale_date)::int, 0) AS year,
      COUNT(*) AS sales_count,
      SUM(sale_price) AS total_sales
    FROM sales
    GROUP BY year
    ORDER BY year
    """

    conn = db.connect()
    try:
        df = pd.read_sql(sql, conn)
    finally:
        conn.close()

    if df.empty:
        st.info("Nu există înregistrări în tabela `sales`.")
        return

    df = df.sort_values("year")
    df["year"] = df["year"].astype(int)

    # Give the user a choice which metric to plot (friendly labels mapped to DB columns)
    metric_label_to_col = {
        "Number of Cars Sold": "sales_count",
        "Total Sales": "total_sales",
    }
    metric_label = st.selectbox("Metrica", list(metric_label_to_col.keys()), index=0)
    metric_col = metric_label_to_col[metric_label]

    # enforce axis limits: y >= 0, x (year) <= 2025
    min_year = int(df["year"].min())
    max_year_in_data = int(df["year"].max())
    plot_max_year = min(max_year_in_data, 2025)

    # compute y max for plotting (ensure some positive range)
    observed_ymax = float(df[metric_col].max())
    plot_ymax = max(observed_ymax, 1.0)

    if max_year_in_data > 2025:
        st.warning(f"Există date până în {max_year_in_data}; afișarea va fi limitată la anul 2025.")

    chart_df = df[["year", metric_col]].copy()

    # Fixed X domain requested by user
    FIXED_MIN_YEAR = 1995
    FIXED_MAX_YEAR = 2025

    # warn if data lies outside the fixed X range
    data_min_year = int(chart_df["year"].min())
    data_max_year = int(chart_df["year"].max())
    if data_min_year < FIXED_MIN_YEAR or data_max_year > FIXED_MAX_YEAR:
        st.warning(
            f"Datele conțin ani în afara intervalului {FIXED_MIN_YEAR}-{FIXED_MAX_YEAR}. "
            "Vizualizarea va afișa doar anii din acest interval."
        )

    # clip data to allowed range so the chart only plots points inside domain
    chart_df = chart_df[(chart_df["year"] >= FIXED_MIN_YEAR) & (chart_df["year"] <= FIXED_MAX_YEAR)].copy()

    chart = (
        alt.Chart(chart_df)
        .mark_line(point=True)
        .encode(
            x=alt.X("year:Q", title="Year", scale=alt.Scale(domain=[FIXED_MIN_YEAR, FIXED_MAX_YEAR])),
            y=alt.Y(f"{metric_col}:Q", title=metric_label, scale=alt.Scale(domain=[0, plot_ymax], clamp=True)),
            tooltip=[alt.Tooltip("year:Q"), alt.Tooltip(f"{metric_col}:Q")],
        )
        .properties(height=400, width="container")
    )

    st.altair_chart(chart, use_container_width=True)

    # visual separator under the chart
    st.markdown(
        '<hr style="border:0; height:2px; background:#e1e1e1; margin-top:1rem; margin-bottom:1rem;">',
        unsafe_allow_html=True,
    )

    # Subtitle (smaller, muted) centered under the main title
    st.markdown(
        "<h3 style=\"text-align:left; color:#6c757d; margin-top:0.2rem;\">2. Car Sales Distribution Across Countries</h3>",
        unsafe_allow_html=True,
    )

    # Filters (placed above the table) — change triggers a rerun and updates table
    year_key = "regional_year"
    top_key = "regional_top"

    st.markdown("---")
    st.write("**Filters**")
    cols = st.columns(2)
    years = list(range(1995, 2026))
    top_options = ["1-25", "25-100", "100-200", "All"]
    default_year_index = years.index(2024)
    default_top_index = 0

    with cols[0]:
        st.selectbox("Year", options=years, index=default_year_index, key=year_key)
    with cols[1]:
        st.selectbox("Number of countries to show", options=top_options, index=default_top_index, key=top_key)

    # read selected values from session_state (widgets create the keys)
    year_selected = int(st.session_state[year_key])
    top_choice = st.session_state[top_key]

    conn2 = db.connect()
    try:
        city_table = lib.detect_city_table(conn2)

        if city_table:
            sql_countries = f"""
            WITH countries AS (
              SELECT DISTINCT COALESCE(country, 'UNKNOWN') AS country FROM {city_table}
            ), agg AS (
              SELECT COALESCE(c.country, 'UNKNOWN') AS country, COUNT(s.id) AS sales_count
              FROM sales s
              JOIN people p ON p.id = s.person_id
              LEFT JOIN {city_table} c ON c.id = p.id_city
              WHERE EXTRACT(YEAR FROM s.sale_date) = {year_selected}
              GROUP BY COALESCE(c.country, 'UNKNOWN')
            )
            SELECT countries.country, COALESCE(agg.sales_count, 0) AS sales_count
            FROM countries
            LEFT JOIN agg ON agg.country = countries.country
            ORDER BY sales_count DESC NULLS LAST
            """
            df_countries = pd.read_sql(sql_countries, conn2)
        else:
            # No city table present: fall back to aggregating by country if available or show UNKNOWN
            sql_fallback = f"""
            SELECT COALESCE(c.country, 'UNKNOWN') AS country, COUNT(s.id) AS sales_count
            FROM sales s
            LEFT JOIN people p ON p.id = s.person_id
            LEFT JOIN city c ON c.id = p.id_city
            WHERE EXTRACT(YEAR FROM s.sale_date) = {year_selected}
            GROUP BY COALESCE(c.country, 'UNKNOWN')
            ORDER BY sales_count DESC
            """
            try:
                df_countries = pd.read_sql(sql_fallback, conn2)
            except Exception:
                # worst case: no city table at all; show single UNKNOWN bucket
                df_countries = pd.DataFrame([{"country": "UNKNOWN", "sales_count": 0}])
    finally:
        conn2.close()

    # Map top_choice to numeric limit
    bucket_map = {"1-25": 25, "25-100": 100, "100-200": 200, "All": None}
    top_n = bucket_map.get(top_choice, 25)

    display_df = df_countries.copy()
    if top_n:
        display_df = display_df.head(top_n)

    # show the table
    st.dataframe(display_df.reset_index(drop=True))

    