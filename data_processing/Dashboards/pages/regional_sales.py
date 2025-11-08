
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
        '<h1 style="text-align: center; margin-bottom: 0.25rem;">Car Sales Overview</h1>',
        unsafe_allow_html=True,
    )
    # Subtitle (smaller, muted) centered under the main title
    st.markdown(
        '<h3 style="text-align:left; color:#6c757d; margin-top:0.2rem;">1. Global Car Sales Over the Years</h3>',
        unsafe_allow_html=True,
    )

    # Detect which sales tables exist (supporting multiple year-specific tables)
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
            # use parameterized IN list
            placeholders = ",".join(["%s"] * len(candidates))
            cur.execute(
                f"""
                SELECT table_name FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name IN ({placeholders})
                """,
                candidates,
            )
            rows = [r[0] for r in cur.fetchall()]
        finally:
            try:
                cur.close()
            except Exception:
                pass

        # preserve candidate order
        return [t for t in candidates if t in rows]

    conn = db.connect()
    try:
        tables = _existing_sales_tables(conn)

        if not tables:
            df = pd.DataFrame()
        else:
            # build a UNION ALL of existing tables into a CTE called all_sales
            select_parts = [f"SELECT id, person_id, sale_date, sale_price FROM {t}" for t in tables]
            union_sql = "\nUNION ALL\n".join(select_parts)
            sql = f"""
            WITH all_sales AS (
            {union_sql}
            )
            SELECT
              COALESCE(EXTRACT(YEAR FROM sale_date)::int, 0) AS year,
              COUNT(*) AS sales_count,
              SUM(sale_price) AS total_sales
            FROM all_sales
            GROUP BY year
            ORDER BY year
            """
            df = pd.read_sql(sql, conn)
    finally:
        conn.close()

    if df.empty:
        st.info("Nu există înregistrări în tabelele de vânzări (ex: sales, sales_2020 ...).")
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


    # ------------------------------------------------------------------------
    # 2.a Car Sales Distribution Across Countries 
    # ------------------------------------------------------------------------
    st.markdown(
        '<h3 style="text-align:left; color:#6c757d; margin-top:0.2rem;">2. Car Sales Distribution Across Countries</h3>',
        unsafe_allow_html=True,
    )

    st.write("**Filters**")

    # 1️⃣ Define columns for filters
    cols = st.columns(4)
    years = list(range(1995, 2026))
    top_options = ["1-25", "25-100", "100-200", "All"]
    default_year_index = years.index(2024)
    default_top_index = 0

    # 2️⃣ Get distinct car types and subtypes
    conn_filter = db.connect()
    try:
        types_df = pd.read_sql("SELECT DISTINCT type, subtype FROM cars ORDER BY type, subtype", conn_filter)
    finally:
        conn_filter.close()

    # Keep only the "major" car types requested by the user and match DB values
    main_types = [
        "sedan",
        "cabrio",
        "convertible",
        "coupe",
        "hatchback",
        "hypercar",
        "limo",
        "minivan",
        "vam",
        "suv",
        "wagon",
    ]

    def _normalize_type(raw):
        """Normalize a raw car.type string to one of the main_types display labels.
        Returns a display label (e.g. 'Sedan' or 'SUV') or None if no match.
        Matching is case-insensitive and uses substring membership so values like
        'wagon/sport' or 'Sport Wagon' will map to 'Wagon'.
        """
        if pd.isna(raw) or raw is None:
            return None
        s = str(raw).lower()
        for mt in main_types:
            if mt in s:
                # display label: uppercase for SUV, otherwise capitalized
                return mt.upper() if mt == "suv" else mt.capitalize()
        return None

    # Build selectbox options from the main types (display-friendly labels)
    display_main = [mt.upper() if mt == "suv" else mt.capitalize() for mt in main_types]
    type_options = ["All"] + display_main
    subtype_options = ["All"] + types_df["subtype"].dropna().unique().tolist()

    # 3️⃣ Streamlit selectboxes
    with cols[0]:
        year_selected = st.selectbox("Year", options=years, index=default_year_index, key="regional_year")
    with cols[1]:
        top_choice = st.selectbox("Number of countries to show", options=top_options, index=default_top_index, key="regional_top")
    with cols[2]:
        car_type_selected = st.selectbox("Car Type", options=type_options, key="regional_car_type")
    with cols[3]:
        car_subtype_selected = st.selectbox("Car Subtype", options=subtype_options, key="regional_car_subtype")

    # Map top_choice to numeric limit
    bucket_map = {"1-25": 25, "25-100": 100, "100-200": 200, "All": None}
    top_n = bucket_map.get(top_choice, 25)

    # ------------------------------------------------------------------------
    # SQL query: aggregate sales by country
    # ------------------------------------------------------------------------
    conn2 = db.connect()
    try:
        city_table = lib.detect_city_table(conn2)
        tables = _existing_sales_tables(conn2)

        if not tables:
            df_countries = pd.DataFrame([{"country": "UNKNOWN", "sales_count": 0}])
        else:
            select_parts = [f"SELECT id, person_id, car_id, sale_date FROM {t}" for t in tables]
            union_sql = "\nUNION ALL\n".join(select_parts)

            if city_table:
                sql_countries = f"""
                WITH all_sales AS (
                    {union_sql}
                ), countries AS (
                    SELECT DISTINCT COALESCE(country, 'UNKNOWN') AS country FROM {city_table}
                ), agg AS (
                    SELECT 
                        COALESCE(c.country, 'UNKNOWN') AS country, 
                        COUNT(s.id) AS sales_count,
                        car.type AS car_type,
                        car.subtype AS subtype
                    FROM all_sales s
                    JOIN people p ON p.id = s.person_id
                    LEFT JOIN {city_table} c ON c.id = p.id_city
                    LEFT JOIN cars car ON car.id = s.car_id
                    WHERE EXTRACT(YEAR FROM s.sale_date) = {year_selected}
                    GROUP BY COALESCE(c.country, 'UNKNOWN'), car.type, car.subtype
                )
                SELECT countries.country, agg.sales_count, agg.car_type, agg.subtype
                FROM countries
                LEFT JOIN agg ON agg.country = countries.country
                """
                df_countries = pd.read_sql(sql_countries, conn2)
            else:
                sql_fallback = f"""
                WITH all_sales AS (
                    {union_sql}
                )
                SELECT 
                    COALESCE(c.country, 'UNKNOWN') AS country,
                    COUNT(s.id) AS sales_count,
                    car.type AS car_type,
                    car.subtype AS subtype
                FROM all_sales s
                LEFT JOIN people p ON p.id = s.person_id
                LEFT JOIN cities c ON c.id = p.id_city
                LEFT JOIN cars car ON car.id = s.car_id
                WHERE EXTRACT(YEAR FROM s.sale_date) = {year_selected}
                GROUP BY COALESCE(c.country, 'UNKNOWN'), car.type, car.subtype
                """
                df_countries = pd.read_sql(sql_fallback, conn2)

        # 🔹 Aplicăm filtre doar dacă coloanele există
        if "car_type" in df_countries.columns and car_type_selected != "All":
            # normalize raw car_type values and filter by the selected main type
            df_countries = df_countries.copy()
            df_countries["car_type_norm"] = df_countries["car_type"].apply(_normalize_type)
            df_countries = df_countries[df_countries["car_type_norm"] == car_type_selected]

        if "subtype" in df_countries.columns and car_subtype_selected != "All":
            df_countries = df_countries[df_countries["subtype"] == car_subtype_selected]

        # 🔹 Agregăm pe country
        df_countries = df_countries.groupby("country", as_index=False)["sales_count"].sum().sort_values("sales_count", ascending=False)

    finally:
        conn2.close()

    # Limit top N countries
    display_df = df_countries.copy()
    if top_n:
        display_df = display_df.head(top_n)

    # Show table
    st.dataframe(display_df.reset_index(drop=True))

    

    st.markdown(
        '<hr style="border:0; height:2px; background:#e1e1e1; margin-top:1rem; margin-bottom:1rem;">',
        unsafe_allow_html=True,
    )

    # ------------------------------------------------------------------------
    # 3. Highlight: Regional Sales by Car Type and Subtype
    # ------------------------------------------------------------------------
    st.markdown(
        '<h3 style="text-align:left; color:#6c757d; margin-top:1.5rem;">3. Regional Highlights by Car Type</h3>',
        unsafe_allow_html=True,
    )

    # 🔹 Filtre: Year, Car Type, Car Subtype
    cols2 = st.columns(3)
    with cols2[0]:
        st.selectbox("Year", options=years, index=default_year_index, key="highlight_year")

    with cols2[1]:
        # Selectează tipul de mașină
        conn3 = db.connect()
        try:
            types_df = pd.read_sql("SELECT DISTINCT type FROM cars WHERE type IS NOT NULL ORDER BY type", conn3)
        finally:
            conn3.close()
        # reuse the main type display list so highlight filter shows only the major types
        st.selectbox("Car Type", options=type_options, key="highlight_type")

    with cols2[2]:
        # Selectează subtipul
        conn_sub = db.connect()
        try:
            subtypes_df = pd.read_sql("SELECT DISTINCT subtype FROM cars WHERE subtype IS NOT NULL ORDER BY subtype", conn_sub)
        finally:
            conn_sub.close()
        subtype_options = ["All"] + (subtypes_df["subtype"].dropna().tolist() or ["Unknown"])
        st.selectbox("Car Subtype", options=subtype_options, key="highlight_subtype")

    highlight_year = int(st.session_state["highlight_year"])
    highlight_type = st.session_state["highlight_type"]
    highlight_subtype = st.session_state["highlight_subtype"]

    # ----------------------------------------------------------
    # SQL query – similară cu celelalte, dar filtrată pe type/subtype
    # ----------------------------------------------------------
    conn4 = db.connect()
    try:
        tables = _existing_sales_tables(conn4)
        if not tables:
            df_highlight = pd.DataFrame(columns=["country", "sales_count"])
        else:
            union_sales = "\nUNION ALL\n".join([f"SELECT id, person_id, car_id, sale_date FROM {t}" for t in tables])
            # include car.type and group by it so we can normalize and filter in Python
            sql_highlight = f"""
            WITH all_sales AS (
            {union_sales}
            )
            SELECT 
            COALESCE(c.country, 'UNKNOWN') AS country,
            COALESCE(car.type, 'Unknown') AS car_type,
            COALESCE(car.subtype, 'Unknown') AS subtype,
            COUNT(s.id) AS sales_count
            FROM all_sales s
            JOIN people p ON p.id = s.person_id
            LEFT JOIN cities c ON c.id = p.id_city
            LEFT JOIN cars car ON car.id = s.car_id
            WHERE EXTRACT(YEAR FROM s.sale_date) = {highlight_year}
            GROUP BY COALESCE(c.country, 'UNKNOWN'), COALESCE(car.type, 'Unknown'), COALESCE(car.subtype, 'Unknown')
            ORDER BY sales_count DESC
            LIMIT 100
            """

            df_highlight = pd.read_sql(sql_highlight, conn4)
            # normalize and filter in Python (so values like 'wagon/sport' match 'Wagon')
            if not df_highlight.empty:
                df_highlight["car_type_norm"] = df_highlight["car_type"].apply(_normalize_type)
                if highlight_type != "All":
                    df_highlight = df_highlight[df_highlight["car_type_norm"] == highlight_type]
                if highlight_subtype != "All":
                    df_highlight = df_highlight[df_highlight["subtype"] == highlight_subtype] if "subtype" in df_highlight.columns else df_highlight
                # aggregate again by country after filtering
                df_highlight = df_highlight.groupby("country", as_index=False)["sales_count"].sum().sort_values("sales_count", ascending=False).head(10)
    finally:
        conn4.close()

    # ----------------------------------------------------------
    # Afișare rezultate
    # ----------------------------------------------------------
    if df_highlight.empty:
        st.info("Nu există vânzări pentru selecția curentă.")
    else:
        chart_highlight = (
            alt.Chart(df_highlight)
            .mark_bar()
            .encode(
                x=alt.X("country:N", sort="-y", title="Country"),
                y=alt.Y("sales_count:Q", title="Sales Count"),
                color=alt.value("#0077b6"),
                tooltip=["country:N", "sales_count:Q"],
            )
            .properties(height=400, width="container")
        )

        st.altair_chart(chart_highlight, use_container_width=True)

    st.markdown(
        '<hr style="border:0; height:2px; background:#e1e1e1; margin-top:1rem; margin-bottom:1rem;">',
        unsafe_allow_html=True,
    )

    # ------------------------------------------------------------------------
    # 4. Car Sales Distribution Across Continents (computed in Python)
    # ------------------------------------------------------------------------
    st.markdown(
        '<h3 style="text-align:left; color:#6c757d; margin-top:1.5rem;">4. Car Sales Distribution Across Continents</h3>',
        unsafe_allow_html=True,
    )

    st.write("**Filters**")

    cols_cont = st.columns(3)
    with cols_cont[0]:
        st.selectbox("Year", options=years, index=default_year_index, key="continent_year")
    with cols_cont[1]:
        car_type_selected = st.selectbox("Car Type", options=type_options, key="continent_car_type")
    with cols_cont[2]:
        car_subtype_selected = st.selectbox("Car Subtype", options=subtype_options, key="continent_car_subtype")

    continent_year = int(st.session_state["continent_year"])

    # ----------------------------------------------------------
    # SQL query (same as countries) – we reuse logic
    # ----------------------------------------------------------
    conn_cont = db.connect()
    try:
        tables = _existing_sales_tables(conn_cont)
        if not tables:
            df_cont = pd.DataFrame([{"country": "UNKNOWN", "sales_count": 0}])
        else:
            union_sql = "\nUNION ALL\n".join([f"SELECT id, person_id, car_id, sale_date FROM {t}" for t in tables])
            sql_cont = f"""
            WITH all_sales AS (
                {union_sql}
            )
            SELECT 
                COALESCE(c.country, 'UNKNOWN') AS country,
                COUNT(s.id) AS sales_count,
                car.type AS car_type,
                car.subtype AS car_subtype
            FROM all_sales s
            JOIN people p ON p.id = s.person_id
            LEFT JOIN cities c ON c.id = p.id_city
            LEFT JOIN cars car ON car.id = s.car_id
            WHERE EXTRACT(YEAR FROM s.sale_date) = {continent_year}
            GROUP BY COALESCE(c.country, 'UNKNOWN'), car.type, car.subtype
            ORDER BY sales_count DESC
            """
            df_cont = pd.read_sql(sql_cont, conn_cont)
    finally:
        conn_cont.close()

    if df_cont.empty:
        st.info("Nu există date disponibile pentru continențe.")
        st.stop()

    # ----------------------------------------------------------
    # Aplicăm filtrele selectate
    # ----------------------------------------------------------
    if car_type_selected != "All":
        df_cont = df_cont.copy()
        df_cont["car_type_norm"] = df_cont["car_type"].apply(_normalize_type)
        df_cont = df_cont[df_cont["car_type_norm"] == car_type_selected]

    if car_subtype_selected != "All":
        df_cont = df_cont[df_cont["car_subtype"] == car_subtype_selected]

    # ----------------------------------------------------------
    # Map countries to continents
    # ----------------------------------------------------------
    country_to_continent = {
        # 🌏 Asia
        "Afghanistan": "Asia", "Armenia": "Asia", "Azerbaijan": "Asia", "Bahrain": "Asia",
        "Bangladesh": "Asia", "Bhutan": "Asia", "Brunei": "Asia", "Cambodia": "Asia",
        "China": "Asia", "Cyprus": "Asia", "Georgia": "Asia", "India": "Asia", 
        "Indonesia": "Asia", "Iran": "Asia", "Iraq": "Asia", "Israel": "Asia", "Japan": "Asia",
        "Jordan": "Asia", "Kazakhstan": "Asia", "Kuwait": "Asia", "Kyrgyzstan": "Asia",
        "Laos": "Asia", "Lebanon": "Asia", "Malaysia": "Asia", "Maldives": "Asia",
        "Mongolia": "Asia", "Myanmar": "Asia", "Nepal": "Asia", "North Korea": "Asia",
        "Oman": "Asia", "Pakistan": "Asia", "Palestine": "Asia", "Philippines": "Asia",
        "Qatar": "Asia", "Saudi Arabia": "Asia", "Singapore": "Asia", "South Korea": "Asia",
        "Sri Lanka": "Asia", "Syria": "Asia", "Taiwan": "Asia", "Tajikistan": "Asia",
        "Thailand": "Asia", "Timor-Leste": "Asia", "Turkey": "Asia", "Turkmenistan": "Asia",
        "United Arab Emirates": "Asia", "UAE": "Asia", "Uzbekistan": "Asia", "Vietnam": "Asia",
        "Yemen": "Asia",

        # 🌍 Europe
        "Albania": "Europe", "Andorra": "Europe", "Austria": "Europe", "Belarus": "Europe",
        "Belgium": "Europe", "Bosnia and Herzegovina": "Europe", "Bulgaria": "Europe",
        "Croatia": "Europe", "Czech Republic": "Europe", "Denmark": "Europe", "Estonia": "Europe",
        "Finland": "Europe", "France": "Europe", "Germany": "Europe", "Greece": "Europe",
        "Hungary": "Europe", "Iceland": "Europe", "Ireland": "Europe", "Italy": "Europe",
        "Kosovo": "Europe", "Latvia": "Europe", "Liechtenstein": "Europe", "Lithuania": "Europe",
        "Luxembourg": "Europe", "Malta": "Europe", "Moldova": "Europe", "Monaco": "Europe",
        "Montenegro": "Europe", "Netherlands": "Europe", "North Macedonia": "Europe", "Norway": "Europe",
        "Poland": "Europe", "Portugal": "Europe", "Romania": "Europe", "Russia": "Europe",
        "San Marino": "Europe", "Serbia": "Europe", "Slovakia": "Europe", "Slovenia": "Europe",
        "Spain": "Europe", "Sweden": "Europe", "Switzerland": "Europe", "Ukraine": "Europe",
        "United Kingdom": "Europe", "UK": "Europe", "Vatican": "Europe",

        # 🌎 North America
        "Antigua and Barbuda": "North America", "Bahamas": "North America", "Barbados": "North America",
        "Belize": "North America", "Canada": "North America", "Costa Rica": "North America",
        "Cuba": "North America", "Dominica": "North America", "Dominican Republic": "North America",
        "El Salvador": "North America", "Grenada": "North America", "Guatemala": "North America",
        "Haiti": "North America", "Honduras": "North America", "Jamaica": "North America",
        "Mexico": "North America", "Nicaragua": "North America", "Panama": "North America",
        "Saint Kitts and Nevis": "North America", "Saint Lucia": "North America",
        "Saint Vincent and the Grenadines": "North America", "Trinidad and Tobago": "North America",
        "USA": "North America", "United States": "North America", "United States of America": "North America",

        # 🌎 South America
        "Argentina": "South America", "Bolivia": "South America", "Brazil": "South America",
        "Chile": "South America", "Colombia": "South America", "Ecuador": "South America",
        "Guyana": "South America", "Paraguay": "South America", "Peru": "South America",
        "Suriname": "South America", "Uruguay": "South America", "Venezuela": "South America",

        # 🌍 Africa
        "Algeria": "Africa", "Angola": "Africa", "Benin": "Africa", "Botswana": "Africa",
        "Burkina Faso": "Africa", "Burundi": "Africa", "Cabo Verde": "Africa", "Cameroon": "Africa",
        "Central African Republic": "Africa", "Chad": "Africa", "Comoros": "Africa", "Congo": "Africa",
        "DR Congo": "Africa", "Djibouti": "Africa", "Egypt": "Africa", "Equatorial Guinea": "Africa",
        "Eritrea": "Africa", "Eswatini": "Africa", "Ethiopia": "Africa", "Gabon": "Africa",
        "Gambia": "Africa", "Ghana": "Africa", "Guinea": "Africa", "Guinea-Bissau": "Africa",
        "Ivory Coast": "Africa", "Kenya": "Africa", "Lesotho": "Africa", "Liberia": "Africa",
        "Libya": "Africa", "Madagascar": "Africa", "Malawi": "Africa", "Mali": "Africa",
        "Mauritania": "Africa", "Mauritius": "Africa", "Morocco": "Africa", "Mozambique": "Africa",
        "Namibia": "Africa", "Niger": "Africa", "Nigeria": "Africa", "Rwanda": "Africa",
        "Sao Tome and Principe": "Africa", "Senegal": "Africa", "Seychelles": "Africa",
        "Sierra Leone": "Africa", "Somalia": "Africa", "South Africa": "Africa", "South Sudan": "Africa",
        "Sudan": "Africa", "Tanzania": "Africa", "Togo": "Africa", "Tunisia": "Africa", "Uganda": "Africa",
        "Zambia": "Africa", "Zimbabwe": "Africa",

        # 🌏 Oceania
        "Australia": "Oceania", "Fiji": "Oceania", "Kiribati": "Oceania", "Marshall Islands": "Oceania",
        "Micronesia": "Oceania", "Nauru": "Oceania", "New Zealand": "Oceania", "Palau": "Oceania",
        "Papua New Guinea": "Oceania", "Samoa": "Oceania", "Solomon Islands": "Oceania",
        "Tonga": "Oceania", "Tuvalu": "Oceania", "Vanuatu": "Oceania",
    }

    df_cont["continent"] = df_cont["country"].map(country_to_continent)
    df_cont = df_cont[df_cont["continent"].notna()]

    # ----------------------------------------------------------
    # Aggregate by continent
    # ----------------------------------------------------------
    df_continent = (
        df_cont.groupby("continent", as_index=False)["sales_count"]
        .sum()
        .sort_values("sales_count", ascending=False)
    )

    # ----------------------------------------------------------
    # Show table and chart
    # ----------------------------------------------------------
    st.dataframe(df_continent.reset_index(drop=True))

    st.markdown("\n\n")
    st.markdown("---")
    st.markdown("\n\n")

    if not df_continent.empty:
        df_continent_sorted = df_continent.sort_values("sales_count", ascending=False)

        chart_continent = (
            alt.Chart(df_continent_sorted)
            .mark_bar()
            .encode(
                x=alt.X("continent:N", title="Continent", axis=alt.Axis(labelAngle=0)),
                y=alt.Y("sales_count:Q", title="Sales Count"),
                color=alt.value("#00a6fb"),
                tooltip=["continent:N", "sales_count:Q"],
            )
            .properties(height=400, width="container")
        )

        st.altair_chart(chart_continent, use_container_width=True)




