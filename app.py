import hashlib
import uuid

import streamlit as st
from ui import render_analysis, render_delete_page
from utils.loader import CSVLoadError, load_csv
from utils.usage import log_event

st.set_page_config(layout="wide")


@st.cache_data(show_spinner="Reading file...")
def cached_load(source):
    """Cache by file content: interacting with the page no longer re-reads the CSV."""
    return load_csv(source)


def log_once(kind, key, **shape):
    """Count an event once per browser session (Streamlit reruns the script on every click)."""
    session = st.session_state.setdefault("usage_session", uuid.uuid4().hex[:12])
    logged = st.session_state.setdefault("usage_logged", set())
    if (kind, key) not in logged:
        logged.add((kind, key))
        log_event(kind, session, **shape)


if "delete" in st.query_params:  # opened from a share link's delete address
    render_delete_page(st.query_params.get("delete", ""), st.query_params.get("key", ""))
    st.stop()

st.title("CSV Analyzer") # Title
log_once("visit", "page")

demo, user = st.tabs(["Demonstration", "Try it yourself"])

with demo: # DEMO
    try:
        loaded = cached_load("data/clients_purchases.csv")
    except CSVLoadError as e:
        st.error(str(e))
    else:
        render_analysis(loaded.df, key_prefix="demo", file_name="clients_purchases.csv",
                        data_key="demo:clients_purchases.csv")

with user: # USER
    st.header("Try it yourself")

    st.text("Upload any CSV with a header row. Separator, encoding and column types are detected automatically.")
    st.caption("Files are analysed in memory and never stored. Only anonymous counts (rows, columns, size) "
               "are kept. [Privacy](https://csv.jlbou.dev/privacy)")

    uploaded_file = st.file_uploader("Upload your CSV file here (.csv, .tsv, .txt or .csv.gz).",
                                     type=["csv", "tsv", "txt", "gz"])
    if uploaded_file is not None:
        content = uploaded_file.getvalue()
        data_key = hashlib.sha256(content).hexdigest()
        try:
            loaded = cached_load(content)
        except CSVLoadError as e:
            log_once("upload_error", data_key, size_bytes=len(content))
            st.error(str(e))
            st.stop()
        log_once("upload", data_key, rows=loaded.df.shape[0], columns=loaded.df.shape[1], size_bytes=len(content))

        separator = "tab" if loaded.separator == "\t" else f"'{loaded.separator}'"
        st.success(f"File loaded. Detected separator: {separator}, encoding: {loaded.encoding}.")
        render_analysis(loaded.df, key_prefix="user", file_name=uploaded_file.name, data_key=data_key)
