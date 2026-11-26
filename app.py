import streamlit as st

st.set_page_config(page_title="EV Charger Planner", page_icon="🔌", layout="wide")

st.navigation([
    st.Page("views/explorer.py", title="US county explorer", icon="🗺️", default=True),
    st.Page("views/coronado.py", title="Coronado (paper mode)", icon="📄", url_path="coronado"),
    st.Page("views/national.py", title="National overview", icon="🇺🇸", url_path="national"),
    st.Page("views/method.py", title="Method and limits", icon="ℹ️", url_path="method"),
]).run()
