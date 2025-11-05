import streamlit as st
from streamlit_option_menu import option_menu
from pages import regional_sales

# try importing optional pages (user will add them later); fall back to stubs
try:
    from pages import page2
except Exception:
    page2 = None
try:
    from pages import page3
except Exception:
    page3 = None
try:
    from pages import page4
except Exception:
    page4 = None
try:
    from pages import page5
except Exception:
    page5 = None


st.set_page_config(page_title="Demo App", layout="wide", initial_sidebar_state="collapsed")

# Ascunde complet bara laterală implicită
st.markdown("""
    <style>
        [data-testid="stSidebar"] {display: none;}
        [data-testid="stAppViewContainer"] {margin-left: 0;}
    </style>
""", unsafe_allow_html=True)

# Navbar orizontal
selected = option_menu(
    menu_title=None,
    options=["1", "2", "3", "4", "5"],
    icons=["house", "bar-chart", "gear", "person", "info-circle"],
    orientation="horizontal",
    default_index=0,  # 👈 face ca "1" să fie selectată implicit
    styles={
        "container": {"padding": "0!important", "background-color": "#f8f9fa"},
        "icon": {"color": "black", "font-size": "20px"},
        "nav-link": {
            "font-size": "18px",
            "text-align": "center",
            "margin": "0px",
            "--hover-color": "#e9ecef",
        },
        "nav-link-selected": {"background-color": "#dee2e6"},
    },
)

if selected == "1":
    regional_sales.app()
elif selected == "2":
    if page2:
        page2.app()
    else:
        st.write("Pagina 2 nu este implementată încă.")
elif selected == "3":
    if page3:
        page3.app()
    else:
        st.write("Pagina 3 nu este implementată încă.")
elif selected == "4":
    if page4:
        page4.app()
    else:
        st.write("Pagina 4 nu este implementată încă.")
elif selected == "5":
    if page5:
        page5.app()
    else:
        st.write("Pagina 5 nu este implementată încă.")
