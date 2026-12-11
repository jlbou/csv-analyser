import streamlit as st
from ui import render_analysis
from utils.loader import CSVLoadError, load_csv

st.set_page_config(layout="wide")


@st.cache_data(show_spinner="Reading file...")
def cached_load(source):
    """Cache by file content: interacting with the page no longer re-reads the CSV."""
    return load_csv(source)


st.title("CSV Analyzer") # Title

demo, user = st.tabs(["Demonstration", "Try it yourself"])

with demo: # DEMO
    try:
        loaded = cached_load("data/clients_purchases.csv")
    except CSVLoadError as e:
        st.error(str(e))
    else:
        render_analysis(loaded.df, key_prefix="demo")

with user: # USER
    st.header("Try it yourself")

    st.text("If you want to try it, your file must be a CSV with headers and contain the next ones: age, category, region, total_purchase, purchase_date and quantity.")

    uploaded_file = st.file_uploader("Upload your CSV file here.", type="csv")
    if uploaded_file is not None:
        try:
            loaded = cached_load(uploaded_file.getvalue())
        except CSVLoadError as e:
            st.error(str(e))
            st.stop()

        separator = "tab" if loaded.separator == "\t" else f"'{loaded.separator}'"
        st.success(f"File loaded. Detected separator: {separator}, encoding: {loaded.encoding}.")
        render_analysis(loaded.df, key_prefix="user")
